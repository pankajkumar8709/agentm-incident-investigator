"""Deterministic first sweep: generic, read-only, runs before LLM planning, 14-day change lookback."""
import json
from datetime import datetime, timedelta, timezone

from tests.agent.fixtures import builder
from tests.agent.test_graph_e2e import go

SWEEP_TOOLS = {"get_alert_context", "compare_baseline", "get_pipeline_runs", "query_logs", "git_log", "git_diff", "get_iam_events",
               "get_service_status", "get_lineage", "search_tickets", "search_past_incidents"}


def tools_in_order(events):
    return [(e.payload["tool"], e.payload.get("args", {})) for e in events if e.type == "tool_called"]


def test_sweep_runs_before_any_llm_call_and_covers_the_generic_sources(make_platform, tmp_path):
    root, alert = make_platform("schema")
    before = builder.snapshot(root)
    diag, events, llm = go(root, alert, tmp_path / "runs")
    calls = tools_in_order(events)
    assert SWEEP_TOOLS <= {t for t, _ in calls}
    first_llm_event = next(i for i, e in enumerate(events) if e.type == "node_finished" and e.node == "triage")
    sweep_calls_before_triage_end = [e for e in events[:first_llm_event] if e.type == "tool_called"]
    assert len(sweep_calls_before_triage_end) >= 10            # the whole sweep precedes the first planner decision
    assert llm.seen_prompts[0]["task"] == "triage"            # first LLM call is the triage, after the sweep
    prompt = llm.seen_prompts[0]["messages"][1]["content"]
    assert "Binder Error" in prompt and "stg_scan_events" in prompt   # failing run + error text reached the model as a compact digest
    assert builder.snapshot(root) == before                    # read-only


def test_sweep_uses_14_day_lookback_for_both_repos(make_platform, tmp_path):
    root, alert = make_platform("schema")
    _, events, _ = go(root, alert, tmp_path / "runs")
    logs = [a for t, a in tools_in_order(events) if t == "git_log"][:2]
    assert [a["repo"] for a in logs] == ["code", "config"]
    for a in logs:
        since = datetime.fromisoformat(a["since"].replace("Z", "+00:00"))
        at = datetime.fromisoformat(alert["ts"].replace("Z", "+00:00"))
        assert 13.5 <= (at - since).days + (at - since).seconds / 86400 <= 14.5


def test_sweep_diffs_commits_touching_failing_entity_even_when_old(make_platform, tmp_path):
    """A cause that predates the symptom by days is still found (generic lookback), unrelated commits are not diffed first."""
    root, alert = make_platform("schema")
    t = datetime(2026, 1, 5, 9, 40, tzinfo=timezone.utc)
    builder.make_repo(root, "code", [
        (t - timedelta(days=9), "tweak stg model filter", {"transform/stg_scan_events.sql": builder.STG_SQL_OLD + "-- edited\n"}),
        (t - timedelta(days=8), "unrelated: docs", {"docs/notes.txt": "hello\n"}),
    ])
    _, events, _ = go(root, alert, tmp_path / "runs")
    diffs = [a["commit"] for tname, a in tools_in_order(events) if tname == "git_diff" and a.get("repo") == "code"]
    log_ev = json.loads((next((tmp_path / "runs").glob("*/evidence/ev_00*.json"))).read_text(encoding="utf-8"))
    assert diffs, "at least one related code commit diffed"
    shown = []
    for p in sorted((tmp_path / "runs").glob("*/evidence/ev_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        if d["tool"] == "git_diff" and d["args"].get("repo") == "code":
            shown.append(d["data"]["diff"])
    assert any("stg_scan_events.sql" in s and "edited" in s for s in shown)        # the 9-day-old related change
    assert not any("docs/notes.txt" in s for s in shown)                           # unrelated commit skipped


def test_sweep_respects_tool_call_budget(make_platform, tmp_path):
    root, alert = make_platform("schema")
    _, events, _ = go(root, alert, tmp_path / "runs", overrides={"budgets": {"max_tool_calls": 4}})
    assert len([e for e in events if e.type == "tool_called" and e.node == "triage"]) <= 4


def test_sweep_evidence_is_real_and_persisted(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, _, _ = go(root, alert, tmp_path / "runs")
    run_dir = tmp_path / "runs" / diag.incident_id
    for e in diag.evidence:
        assert (run_dir / e.raw_ref).exists()
    usage = json.loads((run_dir / "usage.json").read_text(encoding="utf-8"))
    assert usage["sweep"]["failing"] and "stg_scan_events" in usage["sweep"]["entities"]


def test_sweep_skips_unrelated_old_commits_without_failing_entity(make_platform, tmp_path):
    root, alert = make_platform("false_alarm")
    _, events, _ = go(root, alert, tmp_path / "runs")
    sweep_diffs = [a for t, a in tools_in_order(events) if t == "git_diff"]
    assert len(sweep_diffs) <= 4
