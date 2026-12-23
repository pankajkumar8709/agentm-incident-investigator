"""Confidence behaviour: no collapse with a clear error + matching change; false alarms scored on their own evidence."""
import json

from agent.llm.outputs import ChainItem, DiagnoseOut, RC, TimelineItem
from agent.schemas import Hypothesis
from tests.agent.test_verifier import ALERT_TS, CFG, good_draft, hyps, make, run
from agent.verifier import verify


def test_clear_error_plus_recent_change_does_not_collapse(tmp_path):
    # LLM left every alternative 'open' and gave a modest self-assessment: old formula gave ~0.3 -> abstain
    evs, meta = make(tmp_path, [
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", "task failed 2026-01-05T09:42:00.000Z Binder Error"),
        ("git_diff", "git:repos/code", ["h1"], [], "direct", "2026-01-05T09:35:00.000Z", "2026-01-05T09:35:00.000Z -a +b"),
        ("get_lineage", "lineage.json", [], [], "weak", None, "lineage"),
    ])
    draft = good_draft(root_cause=RC(summary="x", component="c", hypothesis_id="h1", self_confidence=0.3),
                       causal_chain=[ChainItem(step=1, statement="commit", evidence_ids=["ev_002"]),
                                     ChainItem(step=2, statement="error", evidence_ids=["ev_001"])],
                       timeline=[TimelineItem(ts="2026-01-05T09:35:00.000Z", event="commit", evidence_ids=["ev_002"])])
    res = run(draft, evs, meta, hyps(4), tmp_path)
    assert res.verdict == "real_incident"
    assert res.confidence >= 0.45, res.breakdown


def test_floor_does_not_apply_to_fabricated_or_single_source_claims(tmp_path):
    evs, meta = make(tmp_path, [("query_logs", "logs/transform.jsonl", ["h1"], [], "direct", None, "error text")])
    draft = good_draft(causal_chain=[ChainItem(step=1, statement="a", evidence_ids=["ev_001"]), ChainItem(step=2, statement="b", evidence_ids=["ev_099"])],
                       timeline=[])
    res = run(draft, evs, meta, hyps(), tmp_path)
    assert "corroboration_floor" not in " ".join(res.breakdown["caps_applied"])
    assert res.rejected_claims


def fa_evidence(tmp_path, runs=None, logs=None):
    return make(tmp_path, [
        ("compare_baseline", "metrics/metrics.jsonl", ["h1"], [], "direct", None,
         {"assessment": "within_normal_range", "metric": "freshness_seconds"}),
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", None,
         {"task_runs": runs if runs is not None else [{"task_id": "t", "state": "success", "started_at": "2026-01-05T09:00:00Z"}]}),
        ("git_log", "git:repos/code", [], [], "direct", None, {"commits": [{"sha": "a", "date": "2025-12-01T00:00:00Z", "subject": "old"}]}),
        ("get_iam_events", "cloud/audit.jsonl", [], [], "direct", None, {"events": [{"ts": "2026-01-05T09:50:00Z", "status": "OK"}]}),
        ("query_logs", "logs/x.jsonl", [], [], "direct", None, {"rows": logs or []}),
        ("search_tickets", "tickets/tickets.jsonl", ["h1"], [], "direct", None,
         {"tickets": [{"ts": "2026-01-05T09:00:00Z", "title": "Planned maintenance window", "body": "expected jitter"}]}),
    ])


def fa_draft():
    return DiagnoseOut(verdict="false_alarm", domain="other", severity="low",
                       root_cause=RC(summary="metric within baseline during planned maintenance", component="", hypothesis_id="h1", self_confidence=0.5),
                       causal_chain=[ChainItem(step=1, statement="baseline normal", evidence_ids=["ev_001"]),
                                     ChainItem(step=2, statement="no failing tasks", evidence_ids=["ev_002"])])


def test_correct_false_alarm_is_reachable_with_its_own_confidence(tmp_path):
    evs, meta = fa_evidence(tmp_path)
    for e in evs:   # the real-incident formula would see no 'direct' sources here
        meta[e.id]["strength"] = "weak"
    res = run(fa_draft(), evs, meta, hyps(3), tmp_path)
    assert res.verdict == "false_alarm", res.breakdown
    assert res.confidence >= 0.7
    assert res.breakdown["false_alarm_signals"]["metric_within_baseline"] is True
    assert "false_alarm_scored_on_own_evidence" in res.breakdown["caps_applied"]


def test_false_alarm_is_vetoed_by_a_task_failing_now(tmp_path):
    runs = [{"task_id": "t", "state": "failed", "started_at": "2026-01-05T10:00:00Z", "error": "boom"}]
    evs, meta = fa_evidence(tmp_path, runs=runs)
    res = run(fa_draft(), evs, meta, hyps(3), tmp_path)
    assert res.verdict == "insufficient_evidence" and res.confidence <= 0.3
    assert any("failing" in m for m in res.missing_evidence)


def test_false_alarm_with_a_task_that_recovered_is_not_vetoed(tmp_path):
    runs = [{"task_id": "t", "state": "failed", "started_at": "2026-01-05T08:00:00Z"},
            {"task_id": "t", "state": "success", "started_at": "2026-01-05T09:00:00Z"}]
    evs, meta = fa_evidence(tmp_path, runs=runs)
    assert run(fa_draft(), evs, meta, hyps(3), tmp_path).verdict == "false_alarm"


def test_false_alarm_with_error_logs_near_alert_is_vetoed(tmp_path):
    evs, meta = fa_evidence(tmp_path, logs=[{"ts": "2026-01-05T10:00:00Z", "level": "ERROR", "message": "x"}])
    assert run(fa_draft(), evs, meta, hyps(3), tmp_path).verdict == "insufficient_evidence"


def test_false_alarm_with_thin_evidence_abstains_and_lists_unchecked(tmp_path):
    evs, meta = make(tmp_path, [("get_alert_context", "alerts/alerts.jsonl", ["h1"], [], "weak", None, {"alert": 1})])
    d = fa_draft()
    d.causal_chain = [ChainItem(step=1, statement="alert only", evidence_ids=["ev_001"])]
    res = run(d, evs, meta, hyps(3), tmp_path)
    assert res.verdict == "insufficient_evidence"
    assert any("not run" in m for m in res.missing_evidence)
