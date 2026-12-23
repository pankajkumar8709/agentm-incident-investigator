"""Re-verification of the round-2 mechanisms that were never run live: own-task log query, failing-task ordering, domain reconciliation."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from agent.config import load_config
from agent.llm.fake import FakeLLM
from agent.origin import reconcile_domain
from agent.runner import run_investigation
from agent.safety.masking import Masker
from agent.sweep import _failing
from tests.agent.fixtures import builder
from tests.agent.test_graph_e2e import go


def _calls(events):
    return [(e.payload["tool"], e.payload.get("args", {})) for e in events if e.type == "tool_called"]


# ---------------------------------------------------------------- own-task log query
def test_alerted_task_error_lines_are_queried_when_noise_fills_the_generic_query(make_platform, tmp_path):
    root, alert = make_platform("schema")
    noise_t = datetime(2026, 1, 5, 5, 0, tzinfo=timezone.utc)
    noise = [{"ts": builder.z(noise_t + timedelta(minutes=i)), "level": "WARN", "component": "transform", "run_id": "run_0001",
              "task_id": "other_task", "message": f"slow query on staging.scan_events {i}", "attrs": {}} for i in range(40)]
    p = root / "logs" / "transform.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in noise) + p.read_text(encoding="utf-8"), encoding="utf-8")
    _, events, llm = go(root, alert, tmp_path / "runs")
    own = [a for t, a in _calls(events) if t == "query_logs" and a.get("task_id") == "stg_scan_events"]
    assert own and own[0]["level"] == "WARN" and own[0]["limit"] == 10
    triage_prompt = next(p for p in llm.seen_prompts if p["task"] == "triage")["messages"][1]["content"]
    assert "Binder Error" in triage_prompt            # the alerted task's own error reached the model despite the noisy generic query


def test_alerted_task_query_is_skipped_when_generic_query_already_returned_its_lines(make_platform, tmp_path):
    root, alert = make_platform("schema")
    _, events, _ = go(root, alert, tmp_path / "runs")
    assert not [a for t, a in _calls(events) if t == "query_logs" and a.get("task_id") == "stg_scan_events"]


# ---------------------------------------------------------------- failing-task ordering
def _run_with(task_runs):
    ev = SimpleNamespace(id="ev_1")
    return SimpleNamespace(ev_data={"ev_1": {"task_runs": task_runs}}), ev


def test_failing_tasks_are_listed_most_recent_first_and_stale_runs_do_not_crowd_out_current_ones():
    runs = [
        {"task_id": "old_ingest", "state": "failed", "started_at": "2026-01-01T08:00:00Z"},
        {"task_id": "cur_stage", "state": "failed", "started_at": "2026-01-05T09:41:00Z"},
        {"task_id": "mid_task", "state": "failed", "started_at": "2026-01-03T08:00:00Z"},
        {"task_id": "cur_mart", "state": "upstream_failed", "started_at": "2026-01-05T09:43:00Z"},
        {"task_id": "recovered", "state": "failed", "started_at": "2026-01-02T08:00:00Z"},
        {"task_id": "recovered", "state": "success", "started_at": "2026-01-04T08:00:00Z"},      # latest state of a task wins
    ]
    run, ev = _run_with(runs)
    order = [r["task_id"] for r in _failing(run, ev)]
    assert order == ["cur_stage", "mid_task", "old_ingest", "cur_mart"]       # failed first, each group newest first; recovered task absent
    assert _failing(SimpleNamespace(ev_data={}), None) == []


def test_pipeline_digest_lists_newest_failure_first():
    from agent.digest import digest
    d = {"task_runs": [{"task_id": "a_old", "state": "failed", "started_at": "2026-01-01T00:00:00Z", "error": "e1"},
                       {"task_id": "b_new", "state": "failed", "started_at": "2026-01-05T00:00:00Z", "error": "e2"}], "state_counts": {"failed": 2}}
    out = digest("get_pipeline_runs", d, "")
    assert out.index("b_new") < out.index("a_old")


# ---------------------------------------------------------------- reconcile_domain
def _diff(*files):
    return ("get_diff_placeholder", None), ("git_diff", {"diff": "\n".join(f"diff --git a/{f} b/{f}\n+x" for f in files)})


def test_reconcile_sql_only_diff_becomes_sql_transformation():
    cited = [_diff("models/a.sql")[1]]
    for dom in ("app_code_defect", "other", "data_pipeline"):
        assert reconcile_domain(dom, cited, [])[0] == "sql_transformation"
    assert reconcile_domain("app_code_defect", [_diff("models/a.sql", "docs/readme.md")[1]], [])[0] == "sql_transformation"   # docs ignored


def test_reconcile_does_not_override_specific_or_mixed_cases():
    assert reconcile_domain("app_code_defect", [_diff("models/a.sql", "ingest/x.py")[1]], [])[0] == "app_code_defect"
    assert reconcile_domain("app_code_defect", [_diff("docs/readme.md")[1]], [])[0] == "app_code_defect"
    assert reconcile_domain("data_quality", [_diff("models/a.sql")[1]], ["... schema-contract origin ..."])[0] == "data_quality"
    assert reconcile_domain("infra_config", [_diff("models/a.sql")[1]], [])[0] == "infra_config"
    assert reconcile_domain("other", [], [])[0] == "other"


def test_reconcile_schema_permission_and_source_data_hints():
    assert reconcile_domain("data_pipeline", [], ["x ... (schema-contract origin; ...)"])[0] == "schema_contract"
    gap = [("get_iam_events", {"permission_gaps": ["sa lacks m: current roles [r] do not grant it"]})]
    assert reconcile_domain("other", gap, [])[0] == "auth_permissions"
    still = [("get_iam_events", {"permission_gaps": ["sa denied m although a current role grants it"]})]
    assert reconcile_domain("other", still, [])[0] == "other"
    assert reconcile_domain("other", [], ["... source-data origin (data_quality)."])[0] == "data_quality"
    assert reconcile_domain("sql_transformation", [], ["... source-data origin (data_quality)."])[0] == "sql_transformation"


def _go_scripted(root, alert, out, mutate):
    cfg = load_config(None)
    llm = FakeLLM(cfg, Masker(), {})

    def diagnose(c):
        d = FakeLLM._default_diagnose(None, c)
        prompt = llm.seen_prompts[-1]["messages"][1]["content"]
        mutate(d, prompt, out)
        return d
    llm.script["diagnose"] = diagnose
    events = []
    diag = run_investigation(alert, root, emit=events.append, out_dir=out, llm=llm, config=cfg, raise_errors=True)
    return diag, out


def _cite_sql_diff(d, prompt, out):
    import re
    for i in re.findall(r"(ev_\d+) \| git_diff", prompt):
        for p in out.glob(f"*/evidence/{i}.json"):
            if ".sql" in json.loads(p.read_text(encoding="utf-8"))["data"].get("diff", ""):
                d["causal_chain"] = [{"step": 1, "statement": "a SQL model commit changed the model", "evidence_ids": [i]}]
                return
    raise AssertionError("no SQL git_diff evidence in the run")


def test_diagnose_reclassifies_llm_domain_when_the_cited_diff_is_sql_only(make_platform, tmp_path):
    root, alert = make_platform("schema")
    t = builder.T0
    builder.make_repo(root, "code", [(t - timedelta(minutes=30), "edit stg model", {"transform/stg_scan_events.sql": builder.STG_SQL_OLD + "-- edit\n"})])

    def mut(d, prompt, out):
        _cite_sql_diff(d, prompt, out)
        d["domain"], d["verdict"] = "app_code_defect", "real_incident"
    diag, out = _go_scripted(root, alert, tmp_path / "runs", mut)
    assert diag.classification.domain == "sql_transformation"
    trace = [json.loads(l) for l in (out / diag.incident_id / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    rec = next(t for t in trace if t.get("kind") == "domain_reclassified")
    assert rec["from"] == "app_code_defect" and rec["to"] == "sql_transformation"


def test_diagnose_keeps_data_quality_even_when_cited_diff_is_sql_only(make_platform, tmp_path):
    root, alert = make_platform("schema")
    builder.make_repo(root, "code", [(builder.T0 - timedelta(minutes=30), "edit stg model", {"transform/stg_scan_events.sql": builder.STG_SQL_OLD + "-- edit\n"})])

    def mut(d, prompt, out):
        _cite_sql_diff(d, prompt, out)
        d["domain"], d["verdict"] = "data_quality", "real_incident"
    diag, out = _go_scripted(root, alert, tmp_path / "runs", mut)
    assert diag.classification.domain == "data_quality"


def test_diagnose_reclassifies_to_schema_contract_from_the_hint(make_platform, tmp_path):
    import sqlite3
    root, alert = make_platform("schema")
    err = 'Binder Error: Table "scan_events" does not have a column named "scan_ts"'      # names the table, so the origin hint can be computed
    db = sqlite3.connect(str(root / "state" / "orchestrator.db"))
    db.execute("UPDATE task_runs SET error=? WHERE state='failed'", (err,))
    db.commit()
    db.close()

    def mut(d, prompt, out):
        d["domain"], d["verdict"] = "data_pipeline", "real_incident"
    diag, out = _go_scripted(root, alert, tmp_path / "runs", mut)
    assert diag.classification.domain == "schema_contract"
    trace = [json.loads(l) for l in (out / diag.incident_id / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(t.get("kind") == "domain_reclassified" and t["to"] == "schema_contract" for t in trace)


def test_origin_hint_points_to_a_consumer_commit_only_when_it_postdates_the_last_good_run(make_platform, tmp_path):
    import sqlite3
    err = 'Binder Error: Table "scan_events" does not have a column named "scan_ts"'

    def hints(commit_offset_min):
        root = tmp_path / f"plat{commit_offset_min}"
        alert = builder.build(root, "schema")
        db = sqlite3.connect(str(root / "state" / "orchestrator.db"))
        db.execute("UPDATE task_runs SET error=? WHERE state='failed'", (err,))
        db.commit()
        db.close()
        builder.make_repo(root, "code", [(builder.T0 + timedelta(minutes=commit_offset_min), "edit stg model",
                                          {"transform/stg_scan_events.sql": builder.STG_SQL_OLD + "-- edit\n"})])
        _, _, llm = go(root, alert, tmp_path / f"runs{commit_offset_min}")
        p = next(p for p in llm.seen_prompts if p["task"] == "triage")["messages"][1]["content"]
        i = p.find("DERIVED FINDINGS")
        return p[i:i + 900] if i >= 0 else ""
    after = hints(-10)       # last good run of the consumer is at T0-20min: this edit can explain the failure
    assert "inspect its diff" in after and "schema-contract origin" not in after
    before = hints(-60)      # edit predates the last good run: the consumer worked with it
    assert "schema-contract origin" in before
