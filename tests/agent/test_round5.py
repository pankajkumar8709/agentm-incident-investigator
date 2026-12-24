"""Round 5: trigger/mechanism provenance, telemetry coverage, benign (announced) events, data-family origin. FakeLLM/fixtures only."""
from agent.fa_score import false_alarm_score
from agent.llm.outputs import ChainItem, DiagnoseOut, RC, TimelineItem
from agent.origin import dq_hints, reconcile_domain
from agent.provenance import proof_level, telemetry_gaps
from agent.verifier import verify
from tests.agent.test_verifier import ALERT_TS, CFG, good_draft, hyps, make

ALERT = {"alert": {"alert_id": "alr_0001", "ts": ALERT_TS, "check": "row_count", "labels": {"table": "raw.shipments"}}, "related": []}
TASK_ALERT = {"alert": {"alert_id": "alr_0001", "ts": ALERT_TS, "check": "task_failure", "labels": {"task": "ingest_rates"}}, "related": []}
EMPTY_LOGS = {"rows": [], "matched": 0, "by_level": {}, "components_available": ["ingest", "transform"]}
GAP_METRIC = {"name": "api_error_rate", "stats": {"n": 0}, "points": []}
CODE_LOG_ONLY = {"commits": [{"sha": "c7fc14de", "date": "2026-01-05T08:00:00Z", "subject": "dag: back to 120s timeout", "files": ["dag.py"]}]}
HEALTHY_RUNS = {"task_runs": [{"task_id": "ingest_shipments", "state": "success", "started_at": "2026-01-05T09:00:00Z", "error": None}]}
BASELINE_SPIKE = {"metric": "table_row_count", "window_stats": {"n": 2, "max": 621.0, "first": 369.0, "last": 621.0, "mean": 495.0},
                  "baseline_stats": {"n": 6, "mean": 328.5, "last": 358.0}, "relative_change": 0.89, "assessment": "abnormal"}


def _ticket(**kw):
    t = {"ticket_id": "TCK-1", "ts": "2026-01-05T09:45:00Z", "title": "BF-1: approved backfill",
         "body": "Backfilling 240 historical shipments into raw.shipments. Expect a one-off volume spike today.", "status": "open"}
    t.update(kw)
    return {"tickets": [t]}


def _draft(chain_ids, verdict="real_incident", domain="data_pipeline"):
    return DiagnoseOut(verdict=verdict, domain=domain, severity="medium",
                       root_cause=RC(summary="cause", component="x", hypothesis_id="h1", self_confidence=0.9),
                       causal_chain=[ChainItem(step=i + 1, statement=f"step {i + 1}", evidence_ids=ids) for i, ids in enumerate(chain_ids)],
                       timeline=[])


def _verify(draft, evs, meta, tmp_path, h=None):
    return verify(draft, evs, meta, h or hyps(), CFG, tmp_path, ALERT_TS, {"domain": "data_pipeline", "severity": "medium"}, False, False, None, None)


# ---------------------------------------------------------------- 1. insufficient evidence: unproven trigger and mechanism
def test_rotated_logs_and_out_of_band_change_yield_insufficient_evidence(tmp_path):
    evs, meta = make(tmp_path, [
        ("get_alert_context", "alerts/alerts.jsonl", ["h1", "h2"], [], "circumstantial", None, TASK_ALERT),
        ("compare_baseline", "metrics/metrics.jsonl", ["h1"], [], "circumstantial", "2026-01-05T10:00:00.000Z", {"assessment": "abnormal", "metric": "task_failure"}),
        ("git_log", "git:repos/code", ["h1"], [], "circumstantial", "2026-01-05T08:00:00.000Z", CODE_LOG_ONLY),   # listing only, no diff
        ("query_logs", "logs/*.jsonl", [], [], "weak", None, EMPTY_LOGS),
        ("query_logs", "logs/*.jsonl", [], [], "weak", None, EMPTY_LOGS),
        ("get_metrics", "metrics/metrics.jsonl", [], [], "weak", None, GAP_METRIC),
    ])
    d = _draft([["ev_003"], ["ev_001", "ev_002"]], domain="infra_config")
    res = _verify(d, evs, meta, tmp_path)
    assert res.verdict == "insufficient_evidence" and res.confidence <= 0.3
    assert any("abstained: trigger/mechanism only inferred" in c for c in res.breakdown["caps_applied"])
    miss = " ".join(res.missing_evidence)
    assert "trigger not evidenced" in miss and "mechanism link not evidenced" in miss
    assert "telemetry gap" in miss and "no log lines at all" in miss and "most plausible hypotheses" in miss
    assert res.breakdown["telemetry_gaps"]


def test_clear_direct_evidence_is_not_abstained(tmp_path):
    evs, meta = make(tmp_path, [
        ("git_diff", "git:repos/code", ["h1"], [], "direct", "2026-01-05T09:35:00.000Z", {"diff": "-  col_a\n+  col_b\n", "commit": "abc"}),
        ("query_logs", "logs/*.jsonl", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z",
         {"rows": [{"ts": "2026-01-05T09:42:00.000Z", "level": "ERROR", "message": "Binder Error: column col_a not found"}]}),
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z",
         {"task_runs": [{"task_id": "t", "state": "failed", "error": "BinderException"}]}),
    ])
    h = hyps(); h["h2"].status = h["h3"].status = "refuted"
    d = _draft([["ev_001"], ["ev_002", "ev_003"]], domain="sql_transformation")
    res = _verify(d, evs, meta, tmp_path, h)
    assert res.verdict == "real_incident"
    assert res.breakdown["provenance"]["trigger_level"] == 2 and res.breakdown["provenance"]["mechanism_level"] == 2


def test_proof_levels_by_artifact_kind():
    assert proof_level("git_log", CODE_LOG_ONLY) == 1
    assert proof_level("git_diff", {"diff": "+x = 1\n-x = 2\n"}) == 2
    assert proof_level("git_diff", {"diff": "", "commits": []}) == 0
    assert proof_level("search_tickets", _ticket()) == 0 and proof_level("get_lineage", {"upstream": ["a"]}) == 0
    assert proof_level("query_logs", EMPTY_LOGS) == 0
    assert proof_level("query_logs", {"rows": [{"level": "WARN", "message": "Duplicate recipient record"}]}) == 0   # unrelated WARN is no mechanism
    assert proof_level("get_pipeline_runs", HEALTHY_RUNS) == 0
    assert proof_level("get_iam_events", {"status_counts": {"OK": 3, "PERMISSION_DENIED": 2}}) == 2
    assert proof_level("profile_column", {"offending": [{"count": 5}]}) == 2


def test_telemetry_gaps_flag_missing_logs_metrics_and_history(tmp_path):
    evs, meta = make(tmp_path, [("query_logs", "logs", [], [], "weak", None, EMPTY_LOGS), ("get_metrics", "metrics", [], [], "weak", None, GAP_METRIC),
                                ("git_log", "git", [], [], "weak", None, {"commits": []})])
    data = {"ev_001": EMPTY_LOGS, "ev_002": GAP_METRIC, "ev_003": {"commits": []}}
    g = telemetry_gaps(evs, data, "task_failure")
    assert len(g) == 3
    assert telemetry_gaps(evs[:1], {"ev_001": {"rows": [{"level": "ERROR"}]}}, "task_failure") == []


def test_weak_provenance_scores_lower_than_strong_provenance(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "w").mkdir()
    strong, sm = make(tmp_path / "s", [
        ("git_diff", "git:repos/code", ["h1"], [], "direct", "2026-01-05T09:35:00.000Z", {"diff": "-a\n+b\n"}),
        ("query_logs", "logs/*.jsonl", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", {"rows": [{"level": "ERROR", "message": "failed"}]}),
        ("get_iam_events", "cloud/audit.jsonl", [], ["h2"], "direct", None, {"status_counts": {"OK": 1}}),
    ])
    weak, wm = make(tmp_path / "w", [
        ("git_diff", "git:repos/code", ["h1"], [], "direct", "2026-01-05T09:35:00.000Z", {"diff": "-a\n+b\n"}),
        ("query_logs", "logs/*.jsonl", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", {"rows": []}),
        ("get_iam_events", "cloud/audit.jsonl", [], ["h2"], "direct", None, {"status_counts": {"OK": 1}}),
    ])
    h = hyps(); h["h2"].status = h["h3"].status = "refuted"
    d = _draft([["ev_001"], ["ev_002"]], domain="sql_transformation")
    a = _verify(d, strong, sm, tmp_path / "s", h)
    b = _verify(d, weak, wm, tmp_path / "w", h)
    assert a.breakdown["trigger_mechanism_provenance"] > b.breakdown["trigger_mechanism_provenance"]
    assert a.confidence > b.confidence


# ---------------------------------------------------------------- 2. false alarm: announced, corroborated, healthy
def _backfill_specs(ticket, runs=HEALTHY_RUNS, extra=()):
    return [("get_alert_context", "alerts/alerts.jsonl", [], [], "weak", None, ALERT),
            ("compare_baseline", "metrics/metrics.jsonl", ["h1"], [], "circumstantial", "2026-01-05T10:00:00.000Z", BASELINE_SPIKE),
            ("get_pipeline_runs", "state/orchestrator.db", [], [], "weak", None, runs),
            ("search_tickets", "tickets/tickets.jsonl", ["h1"], [], "circumstantial", "2026-01-05T09:45:00.000Z", ticket), *extra]


def test_announced_backfill_with_matching_quantity_is_a_false_alarm(tmp_path):
    evs, meta = make(tmp_path, _backfill_specs(_ticket()))
    res = _verify(_draft([["ev_004"], ["ev_002", "ev_003"]]), evs, meta, tmp_path)
    assert res.verdict == "false_alarm" and res.domain == "other" and res.severity == "low"
    assert res.confidence >= 0.4
    assert res.breakdown["false_alarm_signals"]["magnitude_explained"] and res.breakdown["false_alarm_signals"]["ticket_corroborated"]
    assert any("benign_explanation" in c for c in res.breakdown["caps_applied"])


def test_ticket_with_wrong_quantity_is_not_accepted(tmp_path):
    t = _ticket(body="Backfilling 20 historical shipments into raw.shipments. Expect a one-off spike today.")
    evs, meta = make(tmp_path, _backfill_specs(t))
    res = _verify(_draft([["ev_004"], ["ev_002", "ev_003"]]), evs, meta, tmp_path)
    assert res.verdict == "insufficient_evidence"          # unproven, and not corroborated as benign


def test_ticket_is_ignored_when_old_closed_or_about_another_entity(tmp_path):
    for t in (_ticket(ts="2025-12-20T09:00:00Z"), _ticket(body="Backfilling 240 rows into raw.rates. One-off spike."),
              _ticket(body="Backfilling 240 historical orders from the archive. Expect a one-off volume spike today.")):
        sub = tmp_path / str(abs(hash(str(t))))
        sub.mkdir()
        evs, _ = make(sub, _backfill_specs(t))
        fa = false_alarm_score(evs, sub, ALERT_TS)
        assert not fa["explained"], t


def test_failing_task_or_test_violation_vetoes_the_benign_explanation(tmp_path):
    bad_runs = {"task_runs": [{"task_id": "ingest_shipments", "state": "failed", "started_at": "2026-01-05T09:50:00Z", "error": "boom"}]}
    evs, _ = make(tmp_path, _backfill_specs(_ticket(), runs=bad_runs))
    assert not false_alarm_score(evs, tmp_path, ALERT_TS)["explained"]
    sub = tmp_path / "dq"
    sub.mkdir()
    evs, _ = make(sub, _backfill_specs(_ticket(), extra=[("profile_column", "duckdb", [], [], "direct", None,
                                                          {"table": "raw.shipments", "column": "id", "offending": [{"count": 4, "test": "unique"}]})]))
    fa = false_alarm_score(evs, sub, ALERT_TS)
    assert not fa["explained"] and any("data test violated" in v for v in fa["veto"])


def test_flagged_untrusted_ticket_cannot_explain_anything(tmp_path):
    evs, _ = make(tmp_path, _backfill_specs(_ticket()))
    evs[3].flagged_untrusted = True
    assert not false_alarm_score(evs, tmp_path, ALERT_TS)["explained"]


def test_real_incident_with_error_evidence_is_not_overridden_by_a_ticket(tmp_path):
    runs = {"task_runs": [{"task_id": "t", "state": "failed", "error": "ConversionException", "started_at": "2026-01-05T09:50:00Z"}]}
    evs, meta = make(tmp_path, _backfill_specs(_ticket(), runs=runs))
    res = _verify(_draft([["ev_001"], ["ev_003"]]), evs, meta, tmp_path)
    assert res.verdict != "false_alarm"


# ---------------------------------------------------------------- 3. data family: rows that predate the blamed commit
def _profile(first_bad):
    return {"table": "staging.shipments", "column": "shipment_id",
            "offending": [{"test": "unique", "count": 44, "values": [["FX1", 2]], "first_bad_ts": first_bad, "upstream": []}]}


def test_offending_rows_older_than_the_commit_point_to_data_quality():
    commit = {"sha": "8092816b4e", "date": "2026-01-05T09:14:13"}
    hint = dq_hints("ev_011", _profile("2026-01-05 08:53:02"), [("code", commit, "ev_004")])
    assert "predate the commit" in hint[0]
    dom, why = reconcile_domain("sql_transformation", [], hint)
    assert dom == "data_quality" and "before the commit" in why
    after = dq_hints("ev_011", _profile("2026-01-05 09:20:00"), [("code", commit, "ev_004")])
    assert "predate the commit" not in after[0] and "inspect its diff" in after[0]
    assert reconcile_domain("sql_transformation", [], after)[0] == "sql_transformation"


# ---------------------------------------------------------------- domain: mechanism and data-family origin
def test_quota_usage_at_limit_is_a_cloud_limit_even_without_an_error_line():
    metric = {"name": "quota_used_pct", "stats": {"n": 24, "max": 93.75}}
    assert reconcile_domain("infra_config", [("get_metrics", metric)], [])[0] == "gcp_service"
    assert reconcile_domain("infra_config", [("get_metrics", {"name": "quota_used_pct", "stats": {"max": 20.0}})], [])[0] == "infra_config"
    assert reconcile_domain("data_quality", [("get_metrics", metric)], [])[0] == "data_quality"      # specific classes stay


def _alert(check):
    return ("get_alert_context", {"alert": {"check": check}})


CRASH = ("get_pipeline_runs", {"task_runs": [{"task_id": "stg", "state": "failed", "error": "ConversionException: invalid timestamp format"}]})


def test_task_crash_on_malformed_source_is_data_pipeline_not_data_quality():
    allev = [_alert("task_failure"), CRASH]
    assert reconcile_domain("data_quality", [CRASH], [], allev)[0] == "data_pipeline"


def test_data_quality_stays_when_a_data_test_or_profile_reports_violations():
    prof = ("profile_column", {"offending": [{"count": 3, "test": "not_null"}]})
    assert reconcile_domain("data_quality", [CRASH], [], [_alert("task_failure"), CRASH, prof])[0] == "data_quality"
    dq_fail = ("get_pipeline_runs", {"task_runs": [{"task_id": "dq_tests", "state": "failed", "error": "DataTestFailure: unique stg.id"}]})
    assert reconcile_domain("data_quality", [dq_fail], [], [_alert("task_failure"), dq_fail])[0] == "data_quality"
    assert reconcile_domain("data_quality", [CRASH], [], [_alert("dq_null_rate"), CRASH])[0] == "data_quality"


# ---------------------------------------------------------------- verdict rules
def _proven_specs(ts_event="2026-01-05T09:35:00.000Z"):
    return [("git_diff", "git:repos/code", ["h1"], [], "direct", ts_event, {"diff": "-a\n+b\n"}),
            ("query_logs", "logs/*.jsonl", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", {"rows": [{"level": "ERROR", "message": "failed: x"}]})]


def test_hedged_insufficient_draft_is_upgraded_when_artifacts_prove_trigger_and_mechanism(tmp_path):
    evs, meta = make(tmp_path, _proven_specs() + [("get_iam_events", "cloud/audit.jsonl", [], ["h2"], "direct", None, {"status_counts": {"OK": 1}}),
                                                   ("get_service_status", "cloud/service_status.json", [], ["h3"], "direct", None, {"service_status": {"s": {"status": "OK"}}})])
    h = hyps(); h["h2"].status = h["h3"].status = "refuted"
    res = _verify(_draft([["ev_001"], ["ev_002"]], verdict="insufficient_evidence", domain="sql_transformation"), evs, meta, tmp_path, h)
    assert res.verdict == "real_incident" and any(c.startswith("upgraded") for c in res.breakdown["caps_applied"])


def test_untimed_trigger_with_telemetry_gaps_is_abstained_even_if_an_error_exists(tmp_path):
    evs, meta = make(tmp_path, [
        ("get_alert_context", "alerts/alerts.jsonl", [], [], "weak", None, TASK_ALERT),
        ("query_logs", "logs/*.jsonl", [], [], "weak", None, EMPTY_LOGS),
        ("get_metrics", "metrics/metrics.jsonl", [], [], "weak", None, GAP_METRIC),
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", None,
         {"task_runs": [{"task_id": "t", "state": "failed", "error": "ReadTimeout"}]}),
        ("compare_baseline", "metrics/metrics.jsonl", ["h1"], [], "weak", None, {"assessment": "abnormal"}),
    ])
    res = _verify(_draft([["ev_005"], ["ev_004"]], domain="infra_config"), evs, meta, tmp_path)
    assert res.verdict == "insufficient_evidence"
