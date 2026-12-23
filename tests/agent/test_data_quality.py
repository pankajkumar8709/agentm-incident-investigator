"""Generic data-quality investigation: profile_column, sweep extension, upstream batch tracing, read-only guarantees."""
import json
from pathlib import Path

import pytest

from agent.config import load_config
from agent.safety.guard import AuditLog, WriteBlocked
from agent.tools.adapters import PlatformAdapters
from agent.tools.base import ToolContext
from agent.tools.profile import ProfileColumn, ProfileColumnArgs, resolve_test_definitions
from agent.sweep import dq_targets
from tests.agent.fixtures import builder
from tests.agent.fixtures.dq import BAD_BATCH, DQ_ERR
from tests.agent.test_graph_e2e import go


def _tool(root, alert, tmp_path):
    cfg = load_config(None)
    ad = PlatformAdapters(root, AuditLog(tmp_path / "audit.jsonl"), tmp_path / "work", cfg)
    ctx = ToolContext(adapters=ad, cfg=cfg, alert_ts=alert["ts"], window_start=alert["window"]["start"], window_end=alert["window"]["end"])
    return ProfileColumn(ctx), ad


def test_profile_column_reports_offending_values_onset_and_upstream_batch(make_platform, tmp_path):
    root, alert = make_platform("dq")
    before = builder.snapshot(root)
    tool, ad = _tool(root, alert, tmp_path)
    r = tool.run(ProfileColumnArgs(table="staging.sensor_readings", column="status"))
    assert r.ok
    d = r.data
    assert d["stats"]["rows"] == 24 and d["stats"]["distinct"] == 5 and d["stats"]["null_rate"] == 0
    assert dict(d["top_values"])["WARN"] == 8
    assert [t["kind"] for t in d["definition"]["tests"] if t["column"] == "status"] == ["accepted_values"]
    assert d["definition"]["files"] == ["models/schema.yml"]                        # definition resolved from the code repo
    off = d["offending"][0]
    assert off["test"] == "accepted_values" and off["count"] == 4
    assert dict((v, n) for v, n in off["values"]) == {"N/A": 3, "ERR": 1}
    assert len(off["samples"]) == 4 and {s["status"] for s in off["samples"]} == {"N/A", "ERR"}
    assert off["since_first_bad"] == {"rows": 6, "bad": 4, "bad_rate": 0.6667} and off["before_first_bad"]["bad"] == 0
    assert off["window_compare"]["alert_window"]["bad"] == 4 and off["window_compare"]["previous_window"]["bad"] == 0
    up = next(u for u in off["upstream"] if u.get("table") == "raw.sensor_readings")
    assert up["offending_rows"] == 4 and up["batches"][0]["batch"] == BAD_BATCH and up["batches"][0]["bad"] == 4
    assert up["produced_by"] == ["ingest_readings"]
    assert "'N/A'x3" in r.summary and BAD_BATCH in r.summary
    assert builder.snapshot(root) == before                                         # read-only


def test_profile_column_caps_and_handles_bad_input(make_platform, tmp_path):
    root, alert = make_platform("dq")
    tool, _ = _tool(root, alert, tmp_path)
    r = tool.run(ProfileColumnArgs(table="staging.sensor_readings", column="status", top_n=2, sample_rows=1))
    assert len(r.data["top_values"]) == 2 and len(r.data["offending"][0]["samples"]) == 1
    assert not tool.run(ProfileColumnArgs(table="staging.nope", column="x")).ok
    miss = tool.run(ProfileColumnArgs(table="staging.sensor_readings", column="no_such"))
    assert not miss.ok and "device_id" in miss.summary
    inj = tool.run(ProfileColumnArgs(table="staging.sensor_readings; DROP TABLE raw.sensor_readings", column="status"))
    assert not inj.ok                                                               # identifiers come only from information_schema


def test_profile_column_table_level_and_not_null_unique(make_platform, tmp_path):
    root, alert = make_platform("dq")
    tool, _ = _tool(root, alert, tmp_path)
    r = tool.run(ProfileColumnArgs(table="staging.sensor_readings"))
    assert r.ok and r.data["row_count_check"] == {"min": 1, "rows": 24, "violated": False}
    nn = tool.run(ProfileColumnArgs(table="staging.sensor_readings", column="device_id"))
    kinds = {o["test"]: o["count"] for o in nn.data["offending"]}
    assert kinds == {"not_null": 0, "unique": 0} or kinds.get("not_null") == 0


def test_dq_definitions_resolved_from_dbt_style_yaml(tmp_path):
    root = tmp_path / "p"
    builder.make_repo(root, "code", [(builder.T0, "tests", {"models/x.yml": (
        "models:\n  - name: orders\n    columns:\n      - name: state\n        tests:\n          - not_null\n"
        "          - accepted_values:\n              values: [open, closed]\n")})])
    ad = PlatformAdapters.__new__(PlatformAdapters)
    from agent.tools.adapters import GitAdapter
    g = GitAdapter(root / "repos" / "code", AuditLog(tmp_path / "a.jsonl"))
    res = resolve_test_definitions(g, "mart.orders", "state")
    assert {t["kind"] for t in res["tests"]} == {"not_null", "accepted_values"}
    assert next(t for t in res["tests"] if t["kind"] == "accepted_values")["values"] == ["open", "closed"]


def test_dq_targets_from_labels_and_failure_text():
    t = dq_targets({}, "dq_tests failed: " + DQ_ERR, "task_failure")
    assert t == [{"table": "staging.sensor_readings", "column": "status", "test": "accepted_values"}]
    assert dq_targets({"table": "a.b", "column": "c"}, "High null rate", "dq_null_rate")[0] == {"table": "a.b", "column": "c", "test": None}
    assert dq_targets({}, "row_count_min staging.x: 0 rows", "task_failure")[0]["test"] == "row_count_min"
    assert dq_targets({}, "Binder Error: column foo missing in a.b", "task_failure") == []     # not a data-quality signal


def test_sql_guard_is_in_force_for_profile_queries(make_platform, tmp_path):
    root, alert = make_platform("dq")
    tool, ad = _tool(root, alert, tmp_path)
    with pytest.raises(WriteBlocked):
        ad.warehouse.select("DELETE FROM raw.sensor_readings")


def test_dq_incident_end_to_end_profiling_cited_values_in_diagnosis_no_writes(make_platform, tmp_path):
    root, alert = make_platform("dq")
    before = builder.snapshot(root)
    diag, events, llm = go(root, alert, tmp_path / "runs")
    run_dir = tmp_path / "runs" / diag.incident_id
    calls = [(e.payload["tool"], e.payload.get("args", {})) for e in events if e.type == "tool_called"]
    assert any(t == "profile_column" and a["table"] == "staging.sensor_readings" and a["column"] == "status" for t, a in calls)
    prof = next(e for e in diag.evidence if e.tool == "profile_column")
    assert prof.id in {i for c in diag.causal_chain for i in c.evidence_ids}                # profiling evidence is cited
    chain = " ".join(c.statement for c in diag.causal_chain) + diag.root_cause.summary
    assert "N/A" in chain and "ERR" in chain or "'N/A'" in chain                           # offending values appear in the diagnosis
    assert diag.classification.domain == "data_quality" and diag.verdict == "real_incident"
    raw = json.loads((run_dir / prof.raw_ref).read_text(encoding="utf-8"))
    assert raw["data"]["offending"][0]["upstream"][0]["batches"][0]["batch"] == BAD_BATCH
    # the batch id was followed up in the logs and a derived finding names the source batch
    assert any(t == "query_logs" and BAD_BATCH in a.get("contains", "") for t, a in calls) or any(
        t == "query_logs" and a.get("task_id") == "ingest_readings" for t, a in calls)
    first_prompt = next(p for p in llm.seen_prompts if p["task"] == "triage")["messages"][1]["content"]
    assert "source-data origin" in first_prompt and BAD_BATCH in first_prompt
    assert builder.snapshot(root) == before                                                 # no writes to the platform
    assert all(e.payload.get("tool") != "run_sql_select" or "SELECT" in json.dumps(e.payload.get("args")).upper()
               for e in events if e.type == "tool_called")


def test_dq_values_introduced_by_transformation_are_not_blamed_on_the_source(make_platform, tmp_path):
    root, alert = make_platform("dq_transform")
    diag, events, llm = go(root, alert, tmp_path / "runs")
    prof = next(e for e in diag.evidence if e.tool == "profile_column")
    raw = json.loads((tmp_path / "runs" / diag.incident_id / prof.raw_ref).read_text(encoding="utf-8"))
    off = raw["data"]["offending"][0]
    assert off["values"] == [["N/A", 4]]
    assert next(u for u in off["upstream"] if u.get("table")).get("offending_rows") == 0        # raw is clean
    prompt = next(p for p in llm.seen_prompts if p["task"] == "triage")["messages"][1]["content"]
    assert "NOT present upstream" in prompt and "introduced by the transformation" in prompt
    assert "source-data origin" not in prompt
    assert "stg_sensor_readings" in prompt or "sensor_readings" in prompt
    # the commit that touched the model file is diffed and offered as the candidate origin
    assert any(e.tool == "git_diff" for e in diag.evidence)
