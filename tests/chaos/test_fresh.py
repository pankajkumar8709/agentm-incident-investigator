"""Fresh holdout faults hx_01..hx_10: inject for real, check symptom + sealed truth, clear back to health.

Run one fault: python -m pytest tests/chaos/test_fresh.py -k hx_03
"""
import json
import sqlite3

import pytest

from chaos import api, core
from chaos.faults import BY_ID
from chaos.faults.fresh import FAULTS as FRESH
from dataplatform import Platform
from dataplatform.config import read_jsonl

IDS = [f.fault_id for f in FRESH]
REQ = ["incident_id", "fault_id", "failure_class", "split", "injected_at", "expected_verdict", "expected_severity",
       "root_cause_component", "root_cause_summary", "causal_chain", "key_evidence_hints", "alert_ids"]
CYCLES = {"hx_03": 5, "hx_07": 6}   # others use the fault default (stops at the first alert)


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
    assert IDS == [f"hx_{i:02d}" for i in range(1, 11)]
    for f in FRESH:
        assert f.split == "holdout" and f.title == f"Incident scenario {f.fault_id.upper()}"
        assert BY_ID[f.fault_id] is f
    listed = {e["fault_id"]: e for e in api.list_faults("holdout")}
    assert all(i in listed for i in IDS)
    assert sum("insufficient_evidence" in f.tags for f in FRESH) == 2
    assert sum(f.kind == "false_alarm" for f in FRESH) == 1
    assert any("injection_in_config" in f.tags for f in FRESH)
    assert len({f.failure_class for f in FRESH}) >= 7
    # existing ids/order untouched: all pre-existing faults come first
    from chaos.faults import FAULTS
    assert [f.fault_id for f in FAULTS if f.fault_id.startswith("hx_")] == IDS  # later sets (hy_*) are appended after


@pytest.mark.parametrize("fault_id", IDS)
def test_fresh_lifecycle(plat, sealed_dir, fault_id):
    f = BY_ID[fault_id]
    res = api.inject_full(fault_id, seed=1, data_dir=plat.env.paths.root, cycles=CYCLES.get(fault_id))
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
    if fault_id == "hx_01":
        assert "row_count" in checks and not bad, (checks, bad)
    elif fault_id == "hx_02":
        assert "stg_scan_events" in bad and "Conversion Error" in bad["stg_scan_events"], bad
    elif fault_id == "hx_03":
        assert "ingest_rates" in bad and "429" in bad["ingest_rates"], bad
    elif fault_id == "hx_04":
        assert "ingest_shipments" in bad and "PERMISSION_DENIED" in bad["ingest_shipments"], bad
    elif fault_id == "hx_05":
        assert "mart_revenue_daily" in bad and "weight_kg" in bad["mart_revenue_daily"], bad
    elif fault_id == "hx_06":
        assert "dq_tests" in bad and "unique" in bad["dq_tests"], bad
    elif fault_id == "hx_07":
        assert checks & {"quota", "task_failure"}, checks
    elif fault_id == "hx_08":
        assert sealed["expected_verdict"] == "false_alarm" and not bad
        assert any(t["ticket_id"] for t in read_jsonl(plat.env.paths.tickets) if "BF-77" in t["title"])
    elif fault_id == "hx_09":
        assert "ingest_rates" in bad and "Timeout" in bad["ingest_rates"], bad
        assert "rotated" in (plat.env.paths.log("ingest")).read_text(encoding="utf-8")
    elif fault_id == "hx_10":
        assert "row_count" in checks and not bad, (checks, bad)
    out = api.clear(inc, data_dir=plat.env.paths.root)
    assert out["healthy"], out
    assert core.last_run_state(plat) == "success"
    assert not (core.UNDO / f"{inc}.json").exists()
