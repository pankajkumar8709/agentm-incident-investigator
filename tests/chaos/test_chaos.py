"""Every fault injects for real, shows its symptom, writes valid sealed truth and clears back to health."""
import json

import pytest

from chaos import api, core
from dataplatform import Platform
from chaos.faults import BY_ID, FAULTS
from dataplatform.config import read_json, read_jsonl

CLASSES = ["data_pipeline", "schema_contract", "sql_transformation", "gcp_service", "auth_permissions", "infra_config",
           "api_dependency", "data_quality", "app_code_defect"]
REQ = ["incident_id", "fault_id", "failure_class", "split", "injected_at", "expected_verdict", "expected_severity",
       "root_cause_component", "root_cause_summary", "causal_chain", "key_evidence_hints", "alert_ids"]


FEW_CYCLES = {"ho_14": 2}  # keep the suite fast; the stale-marts alert needs ~5 cycles live


def one_cycle(plat):
    p = Platform(plat.env.paths.root)  # own partner API server, like a standalone chaos process
    try:
        return p.run_cycle(advance_seconds=900)
    finally:
        p.stop_api()


def failed_tasks(plat):
    import sqlite3
    con = sqlite3.connect(plat.env.paths.orch_db)
    rows = con.execute("SELECT task_id, error FROM task_runs WHERE state='failed' AND run_id=(SELECT run_id FROM dag_runs ORDER BY started_at DESC LIMIT 1)").fetchall()
    con.close()
    return dict(rows)


def test_catalogue_shape():
    by_class = {}
    for f in FAULTS:
        by_class.setdefault(f.failure_class, []).append(f)
    for c in CLASSES:
        assert len([f for f in by_class[c] if f.kind == "real"]) >= 2, c
    tags = {t for f in FAULTS for t in f.tags}
    assert {"noisy_threshold", "seasonal_peak", "planned_maintenance", "injection_in_commit", "injection_in_log",
            "logs_rotated", "partial_telemetry", "compound"} <= tags
    assert sum(f.split == "holdout" for f in FAULTS) >= 6
    assert sum("compound" in f.tags for f in FAULTS) >= 2
    for e in api.list_faults("holdout"):
        assert e["fault_id"].startswith("ho_") and "scenario" in e["title"].lower() or "Incident" in e["title"]
    assert set(api.list_faults()[0]) == {"fault_id", "failure_class", "title", "split"}


@pytest.mark.parametrize("fault_id", [f.fault_id for f in FAULTS])
def test_fault_lifecycle(plat, sealed_dir, fault_id):
    f = BY_ID[fault_id]
    res = api.inject_full(fault_id, seed=1, data_dir=plat.env.paths.root, cycles=FEW_CYCLES.get(fault_id))
    inc = res["incident_id"]
    sealed = json.loads((sealed_dir / f"{inc}.json").read_text(encoding="utf-8"))
    for k in REQ:
        assert k in sealed, k
    assert sealed["fault_id"] == fault_id and sealed["failure_class"] == f.failure_class and sealed["split"] == f.split
    assert sealed["expected_verdict"] in ("real_incident", "false_alarm", "insufficient_evidence")
    assert sealed["expected_severity"] in ("low", "medium", "high", "critical")
    assert sealed["causal_chain"] and sealed["key_evidence_hints"]
    alerts = {a["alert_id"]: a for a in read_jsonl(plat.env.paths.alerts)}
    assert res["alert_ids"], "no alert fired"
    assert all(a in alerts for a in res["alert_ids"])
    if f.kind == "false_alarm":
        assert sealed["expected_verdict"] == "false_alarm"
        r = one_cycle(plat)
        assert r["state"] == "success", f"false alarm must leave the system healthy: {failed_tasks(plat)}"
    else:
        assert plat.health()["nodes"] and (failed_tasks(plat) or any(a["check"] != "task_failure" for a in map(alerts.get, res["alert_ids"])))
    out = api.clear(inc, data_dir=plat.env.paths.root)
    assert out["healthy"], out
    assert core.last_run_state(plat) == "success"
    assert not (core.UNDO / f"{inc}.json").exists()


def test_random_and_secret_hygiene(plat):
    for split in ("dev", "holdout"):
        fid = api.random_fault(split, seed=3)
        assert BY_ID[fid].split == split
    assert api.random_fault(None, seed=1) in BY_ID
    txt = json.dumps(api.list_faults())
    assert "GROQ" not in txt





