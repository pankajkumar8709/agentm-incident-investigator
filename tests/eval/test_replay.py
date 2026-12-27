"""Offline replay harness (eval/replay.py): reloads a saved run, re-runs the current verifier, reports flips. No LLM."""
import json
from types import SimpleNamespace

from eval.replay import cmd_replay, format_table, replay_run

ALERT = {"alert": {"alert_id": "a1", "ts": "2026-01-05T10:05:00.000Z", "check": "task_failure", "title": "Task failed: t1",
                   "description": "t1 failed", "labels": {"task": "t1"}}}
LOGS = {"rows": [{"level": "ERROR", "ts": "2026-01-05T09:42:00.000Z", "message": "Binder Error: column x not found", "task_id": "t1"}],
        "matched": 1, "by_level": {"ERROR": 1}}
DIFF = {"commit": "abc", "diff": "commit abc\nDate: 2026-01-05T09:35:00Z\n\ndiff --git a/m.sql b/m.sql\n-select x\n+select y\n"}
RUNS = {"task_runs": [{"task_id": "t1", "state": "failed", "error": "Binder Error", "started_at": "2026-01-05T09:42:00"}], "state_counts": {"failed": 1}}


def _write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj), encoding="utf-8")


def build_run(root, run_id, draft_domain, recorded_domain, truth_domain):
    rd = root / run_id / "agent_runs" / "eval_f1"
    specs = [("ev_001", "get_alert_context", "alerts/alerts.jsonl", ALERT), ("ev_002", "git_diff", "git:repos/code", DIFF),
             ("ev_003", "query_logs", "logs/x.jsonl", LOGS), ("ev_004", "get_pipeline_runs", "state/orchestrator.db", RUNS)]
    evid = []
    for eid, tool, src, data in specs:
        _write(rd / "evidence" / f"{eid}.json", {"id": eid, "tool": tool, "ok": True, "summary": tool, "source": src, "data": data})
        evid.append({"id": eid, "tool": tool, "source": src, "retrieved_at": "x", "summary": tool, "raw_ref": f"evidence/{eid}.json",
                     "supports": ["h1"] if eid != "ev_001" else [], "contradicts": [], "flagged_untrusted": False})
    _write(rd / "diagnosis.json", {"evidence": evid})
    ev = {"type": "hypothesis_updated", "kind": "event", "payload": {"id": "h1", "statement": "s", "status": "confirmed", "confidence": 0.8}}
    (rd / "trace.jsonl").write_text(json.dumps(ev) + "\n", encoding="utf-8")
    _write(rd / "llm" / "01_triage.json", {"response": json.dumps({"verdict": "real_incident", "domain": "schema_contract", "severity": "high"})})
    draft = {"verdict": "real_incident", "domain": draft_domain, "severity": "high",
             "root_cause": {"summary": "a column was renamed", "component": "t1", "hypothesis_id": "h1", "self_confidence": 0.8},
             "causal_chain": [{"step": 1, "statement": "commit changed the model", "evidence_ids": ["ev_002"]},
                              {"step": 2, "statement": "task failed", "evidence_ids": ["ev_003", "ev_004"]}],
             "timeline": [], "hypothesis_status": [{"id": "h1", "status": "confirmed"}]}
    _write(rd / "llm" / "02_diagnose.json", {"prompt": [{"role": "user", "content": "x"}], "response": json.dumps(draft)})
    row = {"fault_id": "f1", "verdict": "real_incident", "domain": recorded_domain, "confidence": 0.9,
           "confidence_breakdown": {"caps_applied": []}, "scores": {"correct": recorded_domain == truth_domain},
           "truth": {"expected_verdict": "real_incident", "failure_class": truth_domain}}
    (root / run_id / "per_incident.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")


def test_replay_reports_before_and_after_without_flip(tmp_path):
    build_run(tmp_path, "r1", "schema_contract", "schema_contract", "schema_contract")
    (row,) = replay_run("r1", tmp_path)
    assert row["after"]["verdict"] == "real_incident" and row["after"]["domain"] == "schema_contract"
    assert not row["flip_to_wrong"] and not row["skipped"]
    assert "f1" in format_table([row]) and "flips to wrong 0" in format_table([row])
    assert cmd_replay(SimpleNamespace(run_id="r1", out=str(tmp_path))) == 0


def test_replay_flags_a_correct_answer_that_becomes_wrong_and_exits_nonzero(tmp_path):
    # recorded as correct (domain schema_contract), but the saved draft says infra_config: the current code keeps that domain
    build_run(tmp_path, "r2", "infra_config", "schema_contract", "schema_contract")
    (row,) = replay_run("r2", tmp_path)
    assert row["flip_to_wrong"]
    assert cmd_replay(SimpleNamespace(run_id="r2", out=str(tmp_path))) == 1


def test_replay_skips_runs_without_a_saved_draft(tmp_path):
    build_run(tmp_path, "r3", "schema_contract", "schema_contract", "schema_contract")
    (tmp_path / "r3" / "agent_runs" / "eval_f1" / "llm" / "02_diagnose.json").unlink()
    (row,) = replay_run("r3", tmp_path)
    assert row["after"] is None and row["skipped"] and not row["flip_to_wrong"]
