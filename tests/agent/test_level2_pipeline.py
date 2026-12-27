"""Level 02 end to end (FakeLLM): investigate -> recommend -> rec_verify -> approval package -> STOP at the gate."""
import json

from agent.package import load_package, record_decision
from agent.rec_schemas import Decision, InvalidTransition, content_hash
from tests.agent.test_graph_e2e import go, lock, unlock

import pytest


def test_pipeline_writes_pending_package_and_applies_nothing(make_platform, tmp_path):
    root, alert = make_platform("schema")
    lock(root)                                   # platform files are read-only on disk: any write would raise
    try:
        diag, events, llm = go(root, alert, tmp_path / "runs")
    finally:
        unlock(root)
    run_dir = tmp_path / "runs" / diag.incident_id

    for f in ("approval_package.json", "approval_package.md", "diagnosis.json", "trace.jsonl"):
        assert (run_dir / f).exists(), f
    pkg = load_package(run_dir)
    assert pkg.state == "PENDING_APPROVAL" and pkg.applied_changes == 0 and pkg.agent_stopped_at == "human_approval_gate"
    assert content_hash(pkg) == pkg.content_sha256
    assert diag.approval.state == "PENDING_APPROVAL" and diag.approval.package_id == pkg.package_id
    assert diag.recommendation and diag.recommendation["kind"] == pkg.recommendation.kind
    assert "NOT EXECUTED" in (run_dir / "approval_package.md").read_text(encoding="utf-8") or pkg.recommendation.kind != "remediation"

    # every evidence id cited by the recommendation exists in the diagnosis evidence
    ids = {e.id for e in diag.evidence}
    for s in pkg.recommendation.steps:
        assert s.evidence_ids and set(s.evidence_ids) <= ids
        assert s.target.exists_verified
    assert pkg.recommendation.rollback.steps or pkg.recommendation.kind != "remediation"

    nodes = [e.node for e in events if e.type == "node_started"]
    assert nodes.index("recommend") < nodes.index("rec_verify") < nodes.index("report")
    trace = [json.loads(x) for x in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(t.get("kind") == "approval_gate" and t["applied_changes"] == 0 for t in trace)

    # a human decision changes only the approval record
    out = record_decision(run_dir, Decision(decision="approve", reviewer="alice"))
    assert out.state == "APPROVED" and out.applied_changes == 0
    with pytest.raises(InvalidTransition):
        record_decision(run_dir, Decision(decision="reject", reviewer="bob", comment="late"))


def test_recommendation_disabled_keeps_level1_behaviour(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, _, _ = go(root, alert, tmp_path / "runs", overrides={"recommend": {"enabled": False}})
    run_dir = tmp_path / "runs" / diag.incident_id
    assert diag.recommendation is None and diag.approval.state == "NOT_STARTED"
    assert not (run_dir / "approval_package.json").exists()
