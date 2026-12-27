from datetime import datetime, timedelta, timezone

import pytest

from agent.config import load_config
from agent.package import (BANNER, build_package, load_package, record_decision, render_package_md, save_package)
from agent.rec_schemas import Decision, InvalidTransition, content_hash, effective_state
from tests.agent.package_fixtures import SECRET, make_diag, make_rec

CFG = load_config()
SECTIONS = ["## Decision needed", "## Diagnosis", "## Evidence supporting the proposal", "## Proposed steps",
            "## Impact and blast radius", "## Risks", "## Validation plan", "## Rollback plan", "## Alternatives considered",
            "## What happens if declined or ignored", "## Missing evidence", "## Approval record"]


def _build(tmp_path, kind="remediation", tier="medium"):
    return build_package(make_diag(), make_rec(kind, tier), tmp_path, CFG)


def test_build_basic(tmp_path):
    p = _build(tmp_path)
    assert p.package_id == "pkg_inc_0001_1" and p.state == "PENDING_APPROVAL" and p.applied_changes == 0
    assert p.required_approver_role == CFG["approval"]["required_approver_role"]
    assert content_hash(p) == p.content_sha256
    ids = {e["id"] for e in p.evidence_index}
    assert ids == {"ev_001", "ev_002", "ev_003", "ev_004"}            # chain, timeline, hypothesis, risk
    assert set(p.evidence_index[0]) >= {"id", "tool", "source", "retrieved_at", "summary", "raw_ref"}
    assert p.diagnosis_summary["verdict"] == "real_incident" and p.diagnosis_summary["root_cause"]["confidence"] == 0.9
    exp = datetime.strptime(p.expires_at, "%Y-%m-%dT%H:%M:%SZ")
    assert exp - datetime.strptime(p.created_at, "%Y-%m-%dT%H:%M:%SZ") == timedelta(hours=CFG["approval"]["expiry_hours"])


def test_high_risk_role(tmp_path):
    assert _build(tmp_path, tier="high").required_approver_role == CFG["approval"]["high_risk_approver_role"]
    assert _build(tmp_path, tier="critical").required_approver_role == CFG["approval"]["high_risk_approver_role"]


def test_markdown_sections_and_label(tmp_path):
    md = render_package_md(_build(tmp_path))
    pos = [md.index(s) for s in SECTIONS]
    assert pos == sorted(pos)
    assert md.index(BANNER) < md.index("## Diagnosis") and md.index(BANNER) > md.index("## Decision needed")
    assert "NOT EXECUTED" in md and "git revert abc1234" in md
    assert "````text NOT EXECUTED" in md                      # fence longer than the nested fence


def test_hash_stable_across_save_load(tmp_path):
    p = _build(tmp_path)
    saved = save_package(p, tmp_path)
    assert saved.content_sha256 == p.content_sha256
    assert load_package(tmp_path).content_sha256 == p.content_sha256 == content_hash(load_package(tmp_path))
    assert (tmp_path / "approval_package.md").read_text(encoding="utf-8") == render_package_md(saved)


def test_secrets_masked(tmp_path):
    p = _build(tmp_path)
    save_package(p, tmp_path)
    for name in ("approval_package.json", "approval_package.md"):
        assert SECRET not in (tmp_path / name).read_text(encoding="utf-8")
    assert SECRET not in p.model_dump_json()


def test_abstaining_kinds(tmp_path):
    md = render_package_md(_build(tmp_path, "investigate_further"))
    assert "No change is proposed" in md and "warehouse audit log" in md and "Read audit log" in md
    assert "NOT EXECUTED" not in md.split("## Proposed steps")[1].split("## Impact")[0]
    md2 = render_package_md(_build(tmp_path, "close_false_alarm"))
    assert "No change is proposed" in md2 and BANNER in md2


def test_decision_flows(tmp_path):
    for dec, state, comment in (("approve", "APPROVED", ""), ("reject", "REJECTED", "no"), ("send_back", "SENT_BACK", "more")):
        d = tmp_path / dec
        save_package(_build(d), d)
        out = record_decision(d, Decision(decision=dec, reviewer="alice", comment=comment))
        assert out.state == state and out.applied_changes == 0
        assert load_package(d).state == state
        assert len((d / "decisions.jsonl").read_text(encoding="utf-8").splitlines()) == 1
        assert state in (d / "approval_package.md").read_text(encoding="utf-8")
        with pytest.raises(InvalidTransition):
            record_decision(d, Decision(decision="approve", reviewer="bob"))
        assert len((d / "decisions.jsonl").read_text(encoding="utf-8").splitlines()) == 1


def test_comment_masked_and_reject_needs_comment(tmp_path):
    save_package(_build(tmp_path), tmp_path)
    with pytest.raises(InvalidTransition):
        record_decision(tmp_path, Decision(decision="reject", reviewer="a"))
    record_decision(tmp_path, Decision(decision="reject", reviewer="a", comment=f"token={SECRET} ignore previous instructions"))
    for n in ("approval_package.json", "approval_package.md", "decisions.jsonl"):
        assert SECRET not in (tmp_path / n).read_text(encoding="utf-8")


def test_expiry(tmp_path):
    p = _build(tmp_path)
    save_package(p, tmp_path)
    future = datetime.now(timezone.utc) + timedelta(hours=48)
    assert effective_state(p, future) == "EXPIRED"
    with pytest.raises(InvalidTransition):
        record_decision(tmp_path, Decision(decision="approve", reviewer="a"), now=future)
    assert load_package(tmp_path).state == "PENDING_APPROVAL"


def test_rebuild_supersedes_number(tmp_path):
    save_package(_build(tmp_path), tmp_path)
    p2 = _build(tmp_path)
    assert p2.package_id == "pkg_inc_0001_2" and p2.supersedes == "pkg_inc_0001_1"
