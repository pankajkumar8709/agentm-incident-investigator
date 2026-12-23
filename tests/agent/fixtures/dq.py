"""Synthetic data-quality scenarios for tests (generic names; nothing here exists in the agent code).

'dq'           : a source batch carries values outside the accepted set while code and config are unchanged.
'dq_transform' : the raw data is clean; a SQL commit makes the staging model emit an out-of-set value.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from .builder import ALERT_TS, jl, make_repo, z

DQ_SCHEMA_YML = """tests:
  staging.sensor_readings:
    not_null: [reading_id, device_id]
    unique: [reading_id]
    accepted_values: {status: [OK, WARN, FAIL]}
    row_count_min: 1
  raw.sensor_readings:
    freshness: _ingested_at
"""
DQ_STG_OLD = "SELECT reading_id, device_id, status, reading_ts, _ingested_at\nFROM raw.sensor_readings\n"
DQ_STG_NEW = ("SELECT reading_id, device_id, COALESCE(status, 'N/A') AS status, reading_ts, _ingested_at\n"
              "FROM raw.sensor_readings\n")
DQ_ERR = "Data test failed: accepted_values staging.sensor_readings.status: 4 rows outside expected set"
BAD_BATCH = "batch_0004"


def build_dq(root: Path, scenario: str) -> dict:
    from_code = scenario == "dq_transform"
    (root / "alerts").mkdir(parents=True, exist_ok=True)
    b0 = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
    batches = [("batch_0001", b0), ("batch_0002", b0 + timedelta(minutes=30)), ("batch_0003", b0 + timedelta(minutes=90)),
               (BAD_BATCH, datetime(2026, 1, 5, 9, 55, tzinfo=timezone.utc))]
    rows, rid = [], 0
    for bi, (b, t) in enumerate(batches):
        for k in range(6):
            rid += 1
            status = ["OK", "WARN", "FAIL"][k % 3]
            if bi == 3 and k in (0, 2, 3, 5):
                status = None if from_code else ["N/A", "ERR", "N/A", "N/A"][[0, 2, 3, 5].index(k)]
            rows.append((rid, 100 + k, status, z(t + timedelta(seconds=k)), z(t + timedelta(minutes=1)), b))
    (root / "warehouse").mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(root / "warehouse" / "warehouse.duckdb"))
    for s in ("raw", "staging", "marts"):
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {s}")
    con.execute("CREATE TABLE raw.sensor_readings (reading_id INTEGER, device_id INTEGER, status VARCHAR, reading_ts VARCHAR, "
                "_ingested_at VARCHAR, _batch_id VARCHAR)")
    con.execute("CREATE TABLE staging.sensor_readings (reading_id INTEGER, device_id INTEGER, status VARCHAR, reading_ts TIMESTAMP, "
                "_ingested_at VARCHAR)")
    for r in rows:
        con.execute("INSERT INTO raw.sensor_readings VALUES (?,?,?,?,?,?)", list(r))
        st = "N/A" if (from_code and r[2] is None) else r[2]
        con.execute("INSERT INTO staging.sensor_readings VALUES (?,?,?,?,?)", [r[0], r[1], st, r[3].replace("Z", ""), r[4]])
    con.close()
    t_fail = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    jl(root / "logs" / "ingest.jsonl", [
        {"ts": z(t + timedelta(minutes=1)), "level": "INFO", "component": "ingest", "run_id": f"run_{i}", "task_id": "ingest_readings",
         "message": f"Loaded 6 rows into raw.sensor_readings from 1 batch file(s)", "attrs": {"rows": 6, "table": "raw.sensor_readings"}}
        for i, (b, t) in enumerate(batches)])
    jl(root / "logs" / "transform.jsonl", [{"ts": z(t_fail), "level": "ERROR", "component": "transform", "run_id": "run_9",
                                            "task_id": "dq_tests", "message": DQ_ERR, "attrs": {"error_type": "DataTestFailure"}}])
    (root / "state").mkdir(exist_ok=True)
    db = sqlite3.connect(str(root / "state" / "orchestrator.db"))
    db.execute("CREATE TABLE dag_runs(run_id TEXT PRIMARY KEY, dag_id TEXT, started_at TEXT, ended_at TEXT, state TEXT)")
    db.execute("CREATE TABLE task_runs(run_id TEXT, task_id TEXT, state TEXT, try_number INT, started_at TEXT, ended_at TEXT, error TEXT, upstream TEXT)")
    db.execute("INSERT INTO dag_runs VALUES('run_9','daily',?,?,'failed')", (z(t_fail - timedelta(minutes=3)), z(t_fail + timedelta(seconds=5))))
    for tid, up, err, stt, off in (("ingest_readings", "", None, "success", -3), ("stg_sensor_readings", "ingest_readings", None, "success", -2),
                                   ("dq_tests", "stg_sensor_readings", DQ_ERR, "failed", 0)):
        db.execute("INSERT INTO task_runs VALUES('run_9',?,?,1,?,?,?,?)",
                   (tid, stt, z(t_fail + timedelta(minutes=off)), z(t_fail + timedelta(minutes=off, seconds=2)), err, up))
    db.commit()
    db.close()
    (root / "lineage.json").write_text(json.dumps({"edges": [
        {"from": "ingest_readings", "to": "raw.sensor_readings"}, {"from": "raw.sensor_readings", "to": "stg_sensor_readings"},
        {"from": "stg_sensor_readings", "to": "staging.sensor_readings"}, {"from": "staging.sensor_readings", "to": "dq_tests"}]}), encoding="utf-8")
    jl(root / "kb" / "past_incidents.jsonl", [{"id": "pi_9", "summary": "accepted_values test failed after producer change", "resolution": "fix source"}])
    jl(root / "tickets" / "tickets.jsonl", [{"ticket_id": "T-1", "ts": z(b0 - timedelta(days=1)), "title": "Weekly report request", "body": "chart"}])
    (root / "cloud").mkdir(exist_ok=True)
    (root / "cloud" / "iam.json").write_text(json.dumps({}), encoding="utf-8")
    (root / "cloud" / "service_status.json").write_text(json.dumps({"services": {"warehouse": {"status": "healthy", "history": []}}}), encoding="utf-8")
    jl(root / "cloud" / "audit.jsonl", [{"ts": z(b0), "principal": "svc-loader@example.iam", "method": "tables.insert", "resource": "raw.sensor_readings", "status": "OK"}])
    jl(root / "cloud" / "quotas.jsonl", [{"ts": z(b0), "service": "warehouse", "quota_used_pct": 5.0}])
    code = [(b0 - timedelta(days=5), "initial pipeline", {"models/schema.yml": DQ_SCHEMA_YML, "ingest/readings.py": "COLUMNS = ['reading_id']\n",
                                                          "models/staging/stg_sensor_readings.sql": DQ_STG_OLD}),
            (b0 - timedelta(days=2), "docs: update readme", {"README.md": "pipeline docs\n"})]
    if from_code:
        code.append((datetime(2026, 1, 5, 9, 50, tzinfo=timezone.utc), "stg_sensor_readings: default missing status",
                     {"models/staging/stg_sensor_readings.sql": DQ_STG_NEW}))
    make_repo(root, "code", code)
    make_repo(root, "config", [(b0 - timedelta(days=3), "initial config", {"thresholds.yaml": "freshness_s: 300\n"})])
    alert = {"alert_id": "alr_0100", "ts": ALERT_TS, "source": "monitor", "check": "task_failure", "title": "Task failed: dq_tests",
             "description": "dq_tests failed: " + DQ_ERR, "severity_hint": "high", "labels": {"task": "dq_tests", "dag": "daily"},
             "window": {"start": z(datetime(2026, 1, 5, 9, 50, tzinfo=timezone.utc)), "end": ALERT_TS}}
    jl(root / "alerts" / "alerts.jsonl", [alert])
    return alert
