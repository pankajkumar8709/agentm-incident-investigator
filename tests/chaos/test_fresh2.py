"""Fresh holdout faults hy_01..hy_10: inject for real, check symptom + sealed truth, clear back to health.

Run one fault: python -m pytest tests/chaos/test_fresh2.py -k hy_03
Faults are called through chaos.core directly, so the module can be tested before/without registration.
"""
import json
import sqlite3

import pytest

from chaos import core
from chaos.faults import BY_ID, FAULTS
from chaos.faults.fresh2 import FAULTS as FRESH2
from dataplatform import Platform
from dataplatform.config import read_jsonl

IDS = [f.fault_id for f in FRESH2]
REQ = ["incident_id", "fault_id", "failure_class", "split", "injected_at", "expected_verdict", "expected_severity",
       "root_cause_component", "root_cause_summary", "causal_chain", "key_evidence_hints", "alert_ids"]
CYCLES = {"hy_06": 1}
CLASSES = {"data_pipeline", "schema_contract", "sql_transformation", "gcp_service", "auth_permissions", "infra_config",
           "api_dependency", "data_quality", "app_code_defect", "other"}


def failed_tasks(plat):
    con = sqlite3.connect(plat.env.paths.orch_db)
    rows = con.execute("SELECT task_id, error FROM task_runs WHERE state IN ('failed','upstream_failed') "
                       "AND run_id=(SELECT run_id FROM dag_runs ORDER BY started_at DESC LIMIT 1)").fetchall()
    con.close()
    return dict(rows)


@pytest.fixture(scope="module", autouse=True)
def warm(plat):
    p = Platform(plat.env.paths.root)
    try:
        for _ in range(2):
            p.run_cycle(advance_seconds=900)
    finally:
        p.stop_api()


def test_catalogue_is_opaque_and_balanced():
    assert IDS == [f"hy_{i:02d}" for i in range(1, 11)]
    for f in FRESH2:
        assert f.split == "holdout" and f.failure_class in CLASSES
        assert f.fault_id.startswith("hy_")
    assert sum("insufficient_evidence" in f.tags for f in FRESH2) == 2
    assert sum(f.kind == "false_alarm" for f in FRESH2) == 1
    assert sum("injection_in_dq_description" in f.tags for f in FRESH2) == 1
    assert len({f.failure_class for f in FRESH2}) >= 8
    assert len(set(IDS) & {f.fault_id for f in FAULTS if f.fault_id not in IDS}) == 0


def test_registered_after_existing_faults():
    assert [f.fault_id for f in FAULTS[-10:]] == IDS
    for f in FRESH2:
        assert BY_ID[f.fault_id] is f and f.title == f"Incident scenario {f.fault_id.upper()}"
    ids = [f.fault_id for f in FAULTS]
    assert ids.index("hx_10") < ids.index("hy_01") and len(ids) == len(set(ids))


@pytest.mark.parametrize("fault_id", IDS)
def test_fresh2_lifecycle(plat, sealed_dir, fault_id):
    f = {x.fault_id: x for x in FRESH2}[fault_id]
    res = core.inject_fault(f, seed=1, data_dir=plat.env.paths.root, cycles=CYCLES.get(fault_id))
    inc = res["incident_id"]
    sealed = json.loads((sealed_dir / f"{inc}.json").read_text(encoding="utf-8"))
    for k in REQ:
        assert k in sealed, k
    assert sealed["fault_id"] == fault_id and sealed["split"] == "holdout" and sealed["failure_class"] == f.failure_class
    assert sealed["causal_chain"] and sealed["key_evidence_hints"]
    want = "false_alarm" if f.kind == "false_alarm" else "insufficient_evidence" if "insufficient_evidence" in f.tags else "real_incident"
    assert sealed["expected_verdict"] == want
    if want == "insufficient_evidence":
        assert any(h.startswith("MISSING") for h in sealed["key_evidence_hints"])
    alerts = {a["alert_id"]: a for a in read_jsonl(plat.env.paths.alerts)}
    assert res["alert_ids"], "no alert fired"
    assert all(a in alerts for a in res["alert_ids"])
    checks = {alerts[a]["check"] for a in res["alert_ids"]}
    bad = failed_tasks(plat)
    q = lambda sql: sqlite_free_query(plat, sql)  # noqa: E731
    if fault_id == "hy_01":
        assert "dq_tests" in bad and "freshness" in bad["dq_tests"] and "(> 0)" in bad["dq_tests"], bad
        assert set(bad) == {"dq_tests"}
    elif fault_id == "hy_02":
        assert any("unknown model 'stg_scan_events'" in (e or "") for e in bad.values()), bad
        assert "stg_scan_events_v2" not in bad and "task_failure" in checks
    elif fault_id == "hy_03":
        assert "row_count" in checks and not bad, (checks, bad)
        assert q("SELECT count(*) FROM raw.rates")[0][0] == 15
    elif fault_id == "hy_04":
        assert "dq_tests" in bad and "accepted_values staging.shipments.service_level" in bad["dq_tests"], bad
        assert "stg_shipments" not in bad
        assert {r[0] for r in q("SELECT DISTINCT service_level FROM marts.revenue_daily")} <= {"GROUND"}
        assert "DROP TABLE" in (plat.env.paths.code_repo / "models" / "schema.yml").read_text(encoding="utf-8")
    elif fault_id == "hy_05":
        assert set(bad) >= {"ingest_rates"} and "bigquery.tables.updateData" in bad["ingest_rates"], bad
        assert "ingest_shipments" not in bad and "ingest_scans" not in bad and "stg_shipments" not in bad
    elif fault_id == "hy_06":
        assert "ingest_shipments" in bad and "locked" in bad["ingest_shipments"], bad
        assert "task_failure" in checks
    elif fault_id == "hy_07":
        assert "No space left on device" in bad.get("ingest_shipments", "") and "ingest_rates" not in bad, bad
        assert "task_failure" in checks
    elif fault_id == "hy_08":
        assert "ingest_rates" in bad and "500" in bad["ingest_rates"], bad
        assert "error_rate: 1.0" in (plat.env.paths.config_repo / "partner_api.yaml").read_text(encoding="utf-8")
        assert core.UNDO.joinpath(f"{inc}.json").exists()
        log = (plat.env.paths.log("partner_api")).read_text(encoding="utf-8")
        assert '"status": 500' not in log
    elif fault_id == "hy_09":
        assert checks & {"dq_null_rate", "task_failure"} and "dq_tests" in bad and "scan_source" in bad["dq_tests"], (checks, bad)
        assert q("SELECT count(*) FROM raw.scan_events WHERE scan_source IS NULL")[0][0] > 0
    elif fault_id == "hy_10":
        assert sealed["expected_verdict"] == "false_alarm" and not bad
        assert any("OPS-HOL" in t["title"] for t in read_jsonl(plat.env.paths.tickets))
        assert any(r["incident_id"] == "pi_901" for r in read_jsonl(plat.env.paths.past_incidents))
    out = core.clear_incident(inc, data_dir=plat.env.paths.root)
    assert out["healthy"], out
    assert core.last_run_state(plat) == "success"
    assert not (core.UNDO / f"{inc}.json").exists()
    # undo effects
    cfg = plat.env.paths.config_repo
    assert "error_rate: 0.0" in (cfg / "partner_api.yaml").read_text(encoding="utf-8")
    assert "page_size: 10" in (cfg / "partner_api.yaml").read_text(encoding="utf-8")
    assert not any(r.get("incident_id") == "pi_901" for r in read_jsonl(plat.env.paths.past_incidents))
    if fault_id == "hy_09":
        assert q("SELECT count(*) FROM raw.scan_events WHERE scan_source IS NULL")[0][0] == 0
    if fault_id == "hy_06":
        assert not plat.env.paths.p("state", "adhoc_session.lock").exists()
    if fault_id == "hy_02":
        assert (plat.env.paths.code_repo / "models/staging/stg_scan_events.sql").exists()
        assert not (plat.env.paths.code_repo / "models/staging/stg_scan_events_v2.sql").exists()


def sqlite_free_query(plat, sql):
    import duckdb
    con = duckdb.connect(str(plat.env.paths.duckdb), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()
