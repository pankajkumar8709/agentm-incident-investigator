"""Level 02 recommend node with the fake LLM (no network)."""
from __future__ import annotations

import pytest

from agent.config import load_config
from agent.llm.fake import FakeLLM
from agent.playbooks import PlaybookRegistry
from agent.rec_schemas import Recommendation
from agent.recommend import recommend
from agent.run import Run
from agent.safety.injection import DATA_RULE
from agent.safety.masking import Masker
from agent.schemas import Alert, CausalStep, Evidence, FAILURE_CLASSES, RootCause
from agent.verifier import VerifyResult


def make_run(tmp_path, verdict="real_incident", conf=0.8, domain="infra_config", script=None, missing=None):
    cfg = load_config()
    masker = Masker()
    llm = FakeLLM(cfg, masker, script)
    platform = tmp_path / "platform"
    platform.mkdir(exist_ok=True)
    alert = Alert(alert_id="a1", ts="2026-01-01T00:00:00Z", title="metric out of range", labels={"table": "t1"})
    run = Run(alert, platform, tmp_path / "runs", cfg, llm, None, "inc_test", PlaybookRegistry(), masker)
    run.alert_clean = alert.model_dump()
    for i in (1, 2):
        ev = Evidence(id=f"ev_{i:03d}", tool="git_log", source="git:repos/code", retrieved_at="2026-01-01T00:00:00Z", summary=f"commit abc{i}", raw_ref="")
        run.evidence.append(ev)
        run.ev_meta[ev.id] = {"ok": True, "family": "git:code", "strength": None, "event_ts": None, "note": "", "assessed": False,
                              "args": {}, "tests": [], "digest": f"commit abc{i} changed cfg"}
    run.verify_res = VerifyResult(
        verdict=verdict, domain=domain, severity="high", root_cause=RootCause(summary="A config value changed.", component="cfg/app.yaml", confidence=conf),
        causal_chain=[CausalStep(step=1, statement="config changed", evidence_ids=["ev_001"])], timeline=[],
        affected_components=["t1"], hypotheses=[], missing_evidence=list(missing or []), confidence=conf)
    run.lineage = {"upstream": ["src"], "downstream": ["dash"]}
    return run


def test_remediation_path_validates(tmp_path):
    run = make_run(tmp_path)
    recommend(run)
    rec = run.rec_draft
    assert isinstance(rec, Recommendation)
    Recommendation.model_validate(rec.model_dump())
    assert rec.kind == "remediation" and rec.steps and not rec.abstained
    assert rec.incident_id == "inc_test" and rec.confidence == pytest.approx(0.8)
    assert rec.generated_by["prompt_sha256"] and rec.generated_by["model"]
    assert rec.impact.downstream == ["dash"] and rec.impact.affected_components == ["t1"]
    # fields owned by code are untouched defaults: the LLM cannot set them
    assert all(not s.target.exists_verified for s in rec.steps)
    assert all(c.query_guard_ok is None for c in rec.validation.pre_checks + rec.validation.post_checks)
    assert rec.risk_tier == "medium" and rec.reversibility == "reversible"
    assert run.llm.counters.get("recommend") == 1


@pytest.mark.parametrize("verdict,conf,kind", [("insufficient_evidence", 0.9, "investigate_further"),
                                                ("false_alarm", 0.9, "close_false_alarm"),
                                                ("real_incident", 0.2, "investigate_further")])
def test_abstain_paths_never_have_steps(tmp_path, verdict, conf, kind):
    run = make_run(tmp_path, verdict=verdict, conf=conf, missing=["no log lines for the window"])
    recommend(run)
    rec = run.rec_draft
    assert rec.kind == kind and rec.abstained and rec.steps == []
    assert "no log lines for the window" in rec.missing_evidence
    assert run.llm.counters.get("recommend") is None      # decided in code, no model call


def test_model_cannot_force_steps_on_abstain(tmp_path):
    bad = {"kind": "remediation", "steps": [{"n": 1, "action_class": "revert_commit", "target": {"kind": "commit", "ref": "x"}}]}
    run = make_run(tmp_path, verdict="insufficient_evidence", script={"recommend": bad})
    recommend(run)
    assert run.rec_draft.steps == [] and run.rec_draft.kind == "investigate_further"


def test_model_abstention_and_empty_steps_are_honoured(tmp_path):
    run = make_run(tmp_path, script={"recommend": {"kind": "remediation", "summary": "fix it", "steps": [], "missing_evidence": ["exact commit"]}})
    recommend(run)
    assert run.rec_draft.kind == "investigate_further" and run.rec_draft.abstained and "exact commit" in run.rec_draft.missing_evidence


def test_llm_cannot_set_computed_fields(tmp_path):
    out = {"kind": "remediation", "steps": [{"n": 1, "action_class": "bogus", "target": {"kind": "commit", "ref": "abc", "exists_verified": True},
                                              "evidence_ids": ["ev_001"]}],
           "risk_tier": "low", "reversibility": "irreversible", "confidence": 1.0,
           "validation": {"pre_checks": [{"kind": "sql", "query": "SELECT 1", "query_guard_ok": True}]}}
    run = make_run(tmp_path, script={"recommend": out})
    recommend(run)
    rec = run.rec_draft
    assert rec.steps[0].action_class == "other" and not rec.steps[0].target.exists_verified
    assert rec.risk_tier == "medium" and rec.reversibility == "reversible" and rec.confidence == pytest.approx(0.8)
    assert rec.validation.pre_checks[0].query_guard_ok is None


def test_prompt_has_data_rule_and_wraps_evidence(tmp_path):
    run = make_run(tmp_path)
    recommend(run)
    msgs = run.llm.seen_prompts[0]["messages"]
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert DATA_RULE in system
    assert "<<<UNTRUSTED_DATA source='evidence_log'" in user and "<<<UNTRUSTED_DATA source='diagnosis'" in user
    assert "never say or imply it was applied" in user.lower() or "never applies" in user.lower()
    assert "read-only SELECT" in user and "evidence_ids" in user and "{{" not in user


def test_llm_failure_falls_back_deterministically(tmp_path):
    def boom(ctx):
        raise ValueError("not json")
    run = make_run(tmp_path, script={"recommend": boom})
    # a raising generator surfaces as an LLM error path; the run must not crash
    try:
        recommend(run)
    except ValueError:
        pytest.fail("recommend() must not propagate model failures")
    rec = run.rec_draft
    assert rec.kind == "investigate_further" and rec.abstained and rec.steps == []
    assert rec.preconditions and rec.rollback.steps and rec.risks     # generic playbook guidance attached


def test_invalid_json_falls_back(tmp_path):
    from agent.llm.base import LLMError
    run = make_run(tmp_path)

    def fail(*a, **k):
        raise LLMError("invalid")
    run.llm.complete_json = fail            # type: ignore[assignment]
    recommend(run)
    assert run.rec_draft.kind == "investigate_further" and run.rec_draft.steps == []


def test_llm_exhausted_skips_call(tmp_path):
    run = make_run(tmp_path)
    run.llm_exhausted = "quota"
    recommend(run)
    assert run.llm.counters.get("recommend") is None
    assert run.rec_draft.abstained and run.rec_draft.steps == []


def test_events_use_recommend_node(tmp_path):
    run = make_run(tmp_path)
    seen = []
    run.emit_cb = seen.append
    recommend(run)
    assert [(e.type, e.node) for e in seen] == [("node_started", "recommend"), ("node_finished", "recommend")]


def test_every_class_has_generic_remediation_guidance():
    reg = PlaybookRegistry()
    for c in FAILURE_CLASSES:
        g = reg.remediation_guidance(c)
        assert g["failure_class"] == c
        assert g["action_classes"] and g["check_before"] and g["typical_risks"] and g["validation"] and g["rollback"]
        from typing import get_args
        from agent.rec_schemas import ActionClass
        assert set(g["action_classes"]) <= set(get_args(ActionClass))
