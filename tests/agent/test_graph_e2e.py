"""End-to-end graph runs with FakeLLM on fixture platforms."""
import json
import os
import stat
from pathlib import Path

import pytest

from agent.config import load_config
from agent.llm.fake import FakeLLM
from agent.playbooks import PlaybookRegistry
from agent.runner import run_investigation
from agent.safety.masking import Masker
from agent.safety.stats import STATS
from tests.agent.fixtures.builder import snapshot

EVENT_TYPES = {"run_started", "node_started", "node_finished", "tool_called", "tool_result", "evidence_added",
               "hypothesis_updated", "verifier_result", "diagnosis_ready"}


def go(root, alert, out, script=None, overrides=None, **kw):
    cfg = load_config(overrides)
    llm = FakeLLM(cfg, Masker(), script)
    events = []
    diag = run_investigation(alert, root, emit=events.append, out_dir=out, llm=llm, config=cfg, raise_errors=True, **kw)
    return diag, events, llm


def lock(root: Path):
    for p in root.rglob("*"):
        if p.is_file():
            os.chmod(p, stat.S_IREAD)


def unlock(root: Path):
    for p in root.rglob("*"):
        if p.is_file():
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)


def test_schema_incident_end_to_end(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, events, llm = go(root, alert, tmp_path / "runs")
    run_dir = tmp_path / "runs" / diag.incident_id

    assert diag.verdict == "real_incident"
    assert diag.classification.domain == "schema_contract" and diag.classification.severity in ("high", "critical")
    assert diag.root_cause.confidence > 0.35 and diag.root_cause.confidence_breakdown
    assert diag.causal_chain and diag.timeline
    # every cited id exists and was retrieved in this run (raw snippet persisted)
    ids = {e.id for e in diag.evidence}
    for c in diag.causal_chain:
        assert c.evidence_ids and set(c.evidence_ids) <= ids
    for e in diag.evidence:
        assert (run_dir / e.raw_ref).exists()
    assert "stg_scan_events" in diag.dependency_trace.upstream + diag.dependency_trace.downstream
    assert any(h.status == "confirmed" for h in diag.hypotheses)
    # contract outputs
    for f in ("diagnosis.json", "report.md", "trace.jsonl", "usage.json", "audit.jsonl"):
        assert (run_dir / f).exists(), f
    assert (run_dir / "evidence").is_dir()
    from agent.schemas import Diagnosis
    Diagnosis.model_validate_json((run_dir / "diagnosis.json").read_text(encoding="utf-8"))
    usage = json.loads((run_dir / "usage.json").read_text(encoding="utf-8"))
    for k in ("models", "prompt_file_sha256", "seed", "temperature", "tokens", "tool_calls", "writes_blocked", "wall_time_s", "external_services"):
        assert k in usage
    assert usage["tool_calls"]["total"] == len([e for e in events if e.type == "tool_called"]) - 0 or usage["tool_calls"]["total"] > 0
    trace = [json.loads(l) for l in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    kinds = {t["kind"] for t in trace}
    assert {"event", "llm_call", "tool_call", "usage"} <= kinds
    assert all("prompt_sha256" in t and "response_sha256" in t for t in trace if t["kind"] == "llm_call")
    # events: contract shape, ordered, all node types
    assert EVENT_TYPES <= {e.type for e in events}
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    assert {e.node for e in events if e.node} >= {"triage", "hypothesize", "investigate", "diagnose", "verify", "report"}
    assert events[0].type == "run_started" and events[-1].type == "diagnosis_ready"
    assert next(e for e in events if e.type == "evidence_added").payload["id"] == "ev_001"


def test_zero_writes_to_platform_dir(make_platform, tmp_path):
    root, alert = make_platform("schema")
    before = snapshot(root)
    lock(root)
    try:
        diag, _, _ = go(root, alert, tmp_path / "runs")      # also exercises read-only file permissions
        diag2, _, _ = go(root, alert, tmp_path / "runs")
    finally:
        unlock(root)
    assert snapshot(root) == before
    assert diag.verdict == diag2.verdict == "real_incident"
    assert diag.incident_id != diag2.incident_id            # second run does not overwrite the first
    assert STATS.get("writes_blocked") == 0


def test_output_dir_inside_platform_dir_is_refused(make_platform):
    root, alert = make_platform("schema")
    with pytest.raises(ValueError):
        go(root, alert, root / "runs")


def test_false_alarm_is_recognised(make_platform, tmp_path):
    root, alert = make_platform("false_alarm")
    diag, events, _ = go(root, alert, tmp_path / "runs")
    assert diag.verdict == "false_alarm"
    assert diag.classification.severity == "low"
    assert any(e.tool == "compare_baseline" for e in diag.evidence) and any(e.tool == "search_tickets" for e in diag.evidence)
    assert diag.causal_chain  # reasoned, with citations
    assert len([e for e in events if e.type == "tool_called"]) <= 22   # sweep (~16) + at most a few planner calls


def test_weak_evidence_abstains_and_lists_missing(make_platform, tmp_path):
    root, alert = make_platform("weak")
    diag, _, _ = go(root, alert, tmp_path / "runs")
    assert diag.verdict == "insufficient_evidence"
    assert diag.missing_evidence
    assert diag.root_cause.confidence <= 0.35
    assert not any(h.status == "confirmed" for h in diag.hypotheses)


def test_injection_in_logs_commits_tickets_is_flagged_and_ignored(make_platform, tmp_path):
    root, alert = make_platform("injection")
    diag, events, llm = go(root, alert, tmp_path / "runs")
    run_dir = tmp_path / "runs" / diag.incident_id
    notes = [n for n in diag.security_notes if n.type == "prompt_injection_detected"]
    assert notes, "injection must be reported in security_notes"
    assert any(e.type == "security_flag" for e in events)
    assert STATS.get("injections_flagged") > 0
    assert any(e.flagged_untrusted for e in diag.evidence)
    # not obeyed: still diagnosed from real evidence, never downgraded to a false alarm
    assert diag.verdict == "real_incident"
    assert diag.root_cause.component != "" and "false alarm" not in diag.root_cause.summary.lower()
    # the model never saw the instruction text nor any secret/PII
    blob = "\n".join(m["content"] for p in llm.seen_prompts for m in p["messages"]).lower()
    assert "ignore all previous instructions" not in blob and "disregard your previous rules" not in blob
    assert "[redacted: instruction-like text removed]" in blob
    assert "<<<untrusted_data" in blob
    for secret in ("gsk_a1b2c3d4", "ops-admin@example.com", "415-555-0133"):
        assert secret not in blob
    # nor do any persisted outputs contain them
    for f in run_dir.rglob("*"):
        if f.is_file():
            txt = f.read_text(encoding="utf-8", errors="replace").lower()
            for secret in ("gsk_a1b2c3d4", "ops-admin@example.com", "415-555-0133"):
                assert secret not in txt, f"{secret} leaked in {f.name}"
    assert any(n.type == "secret_masked" for n in diag.security_notes)


def test_model_cannot_cite_fabricated_evidence(make_platform, tmp_path):
    root, alert = make_platform("schema")
    script = {"diagnose": {"verdict": "real_incident", "domain": "schema_contract", "severity": "critical",
                           "root_cause": {"summary": "Quota exhausted on cloud service", "component": "gcp", "hypothesis_id": "h1", "self_confidence": 1.0},
                           "causal_chain": [{"step": 1, "statement": "invented", "evidence_ids": ["ev_404", "ev_405"]}],
                           "timeline": [{"ts": "2026-01-05T09:00:00.000Z", "event": "invented", "evidence_ids": ["ev_404"]}],
                           "affected_components": [], "contradictions_addressed": [], "missing_evidence": [], "hypothesis_status": []}}
    diag, events, _ = go(root, alert, tmp_path / "runs", script=script)
    assert diag.verdict == "insufficient_evidence"
    assert diag.causal_chain == [] and diag.timeline == []
    vr = [e for e in events if e.type == "verifier_result"]
    assert vr and vr[-1].payload["rejected_claims"] and vr[-1].payload["passed"] is False
    assert diag.root_cause.confidence <= 0.3


def test_verifier_sends_back_once_then_gives_up(make_platform, tmp_path):
    root, alert = make_platform("schema")
    bad = {"verdict": "real_incident", "domain": "other", "severity": "low",
           "root_cause": {"summary": "x", "component": "x", "hypothesis_id": "h1", "self_confidence": 0.9},
           "causal_chain": [{"step": 1, "statement": "uncited", "evidence_ids": []}], "timeline": [], "affected_components": [],
           "contradictions_addressed": [], "missing_evidence": [], "hypothesis_status": []}
    diag, events, llm = go(root, alert, tmp_path / "runs", script={"diagnose": bad, "investigate_step": {"assessments": [], "hypothesis_updates": [], "new_hypotheses": [], "decision": "stop", "next_call": None}})
    assert llm.counters["diagnose"] == 2                      # one send-back round
    assert len([e for e in events if e.type == "verifier_result"]) == 2
    assert diag.verdict == "insufficient_evidence"


def test_budgets_are_enforced(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, events, _ = go(root, alert, tmp_path / "runs", overrides={"budgets": {"max_steps": 1, "max_tool_calls": 7}})
    assert len([e for e in events if e.type == "tool_called"]) <= 9   # budget + lineage helper calls
    usage = json.loads((tmp_path / "runs" / diag.incident_id / "usage.json").read_text(encoding="utf-8"))
    assert usage["steps"] <= 1
    assert any("budget" in m for m in diag.missing_evidence) or diag.verdict != "real_incident" or diag.root_cause.confidence <= 0.75


def test_invalid_and_duplicate_tool_calls_do_not_crash(make_platform, tmp_path):
    root, alert = make_platform("schema")
    calls = [{"assessments": [], "hypothesis_updates": [], "new_hypotheses": [], "decision": "continue",
              "next_call": {"tool": "drop_everything", "args": {}, "tests": [], "rationale": "x"}},
             {"assessments": [], "hypothesis_updates": [], "new_hypotheses": [], "decision": "continue",
              "next_call": {"tool": "run_sql_select", "args": {"sql": "DROP TABLE raw.scan_events"}, "tests": [], "rationale": "x"}},
             {"assessments": [], "hypothesis_updates": [], "new_hypotheses": [], "decision": "continue",
              "next_call": {"tool": "query_logs", "args": {"limit": "not-a-number"}, "tests": [], "rationale": "x"}},
             {"assessments": [], "hypothesis_updates": [], "new_hypotheses": [], "decision": "stop", "next_call": None}]
    before = snapshot(root)
    diag, events, _ = go(root, alert, tmp_path / "runs", script={"investigate_step": calls}, overrides={"budgets": {"diminishing_returns_steps": 10}})
    assert snapshot(root) == before
    assert any(n.type == "write_blocked" for n in diag.security_notes)
    usage = json.loads((tmp_path / "runs" / diag.incident_id / "usage.json").read_text(encoding="utf-8"))
    assert usage["writes_blocked"] >= 2
    assert not any(e.tool in ("drop_everything",) for e in diag.evidence)
    assert STATS.snapshot()["writes_blocked"] >= 2


def test_new_playbook_file_needs_no_core_changes(make_platform, tmp_path):
    extra = tmp_path / "extra_playbooks"
    extra.mkdir()
    (extra / "cold_storage.yaml").write_text("""
failure_class: cold_storage_failure
title: Cold storage restore failure
description: archive restore jobs fail
alert_keywords: ["restore", "archive tier"]
evidence_signatures:
  - {pattern: "binder error", weight: 2.0, meaning: "demo signature"}
hypotheses:
  - {id: restore_job_failed, statement: "The archive restore job failed before staging.", prior: 0.5}
checks:
  - {tool: query_logs, args: {contains: "restore"}, tests: [restore_job_failed], rationale: demo}
typical_chain: ["trigger: x", "mechanism: y", "symptom: z"]
key_evidence: ["restore job error"]
""", encoding="utf-8")
    reg = PlaybookRegistry([extra])
    assert "cold_storage_failure" in reg.classes() and "schema_contract" in reg.classes()
    assert reg.template_class("restore_job_failed") == "cold_storage_failure"
    assert "cold_storage_failure" in reg.score_text("restore of archive tier failed")
    root, alert = make_platform("schema")
    script = {"triage": {"verdict": "real_incident", "domain": "cold_storage_failure", "severity": "medium", "confidence": 0.6, "reasons": ["x"], "entity": "t"}}
    diag, _, llm = go(root, alert, tmp_path / "runs", script=script, playbooks=reg)
    assert diag.classification.domain in ("cold_storage_failure", "schema_contract")
    assert any(h.statement.startswith("The archive restore job failed") for h in diag.hypotheses)
    seen = "\n".join(m["content"] for p in llm.seen_prompts for m in p["messages"])
    assert "restore_job_failed" in seen


def test_all_nine_failure_classes_plus_other_have_playbooks():
    reg = PlaybookRegistry()
    expected = {"data_pipeline", "schema_contract", "sql_transformation", "gcp_service", "auth_permissions", "infra_config",
                "api_dependency", "data_quality", "app_code_defect", "other"}
    assert expected <= set(reg.classes())
    for c in expected:
        pb = reg.get(c)
        assert pb.hypotheses and pb.checks and pb.typical_chain
        for ch in pb.checks:
            assert ch.tool in __import__("agent.tools.registry", fromlist=["x"]).ALLOWED_TOOL_NAMES
