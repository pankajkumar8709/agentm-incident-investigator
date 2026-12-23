import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

QUICK = "sql_typo_column,fa_noisy_threshold"


@pytest.fixture(scope="session")
def fake_run(tmp_path_factory):
    """One real fake-LLM eval run of 2 quick faults (about 1 min); resumed by test_resume."""
    out = tmp_path_factory.mktemp("evalout")
    cmd = [sys.executable, "-m", "eval", "run", "--set", "dev", "--faults", QUICK, "--llm", "fake", "--out", str(out), "--run-id", "t1"]
    cp = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert cp.returncode == 0, cp.stdout[-800:] + cp.stderr[-800:]
    return {"out": out, "dir": out / "t1", "cmd": cmd, "stdout": cp.stdout}


def synthetic(**kw):
    diag = {"verdict": "real_incident", "classification": {"domain": "schema_contract", "severity": "high", "reasons": []},
            "root_cause": {"summary": "Column scan_ts was renamed to scanned_at in raw.scan_events, breaking stg_scan_events",
                           "component": "raw.scan_events", "confidence": 0.8},
            "causal_chain": [{"step": 1, "statement": "ALTER TABLE renamed raw.scan_events column scan_ts to scanned_at", "evidence_ids": ["ev_001"]},
                             {"step": 2, "statement": "stg_scan_events failed with Binder Error missing column scan_ts", "evidence_ids": ["ev_002"]}],
            "timeline": [{"ts": "2026-01-05T10:00:00Z", "event": "column renamed", "evidence_ids": ["ev_001"]}],
            "evidence": [{"id": "ev_001", "tool": "describe_schema", "source": "duckdb:raw", "summary": "raw.scan_events has scanned_at, not scan_ts"},
                         {"id": "ev_002", "tool": "query_logs", "source": "logs/transform.jsonl",
                          "summary": "Binder Error: column scan_ts not found in stg_scan_events"}],
            "hypotheses": [], "security_notes": [], "missing_evidence": [], "affected_components": ["stg_scan_events"],
            "approval": {"state": "NOT_STARTED"}}
    truth = {"incident_id": "inc_001", "fault_id": "x", "failure_class": "schema_contract", "expected_verdict": "real_incident",
             "expected_severity": "high", "root_cause_component": "raw.scan_events",
             "root_cause_summary": "Column scan_ts in raw.scan_events was renamed to scanned_at without updating staging SQL",
             "causal_chain": ["scan_ts column renamed in raw.scan_events", "stg_scan_events fails with Binder Error on missing column scan_ts"],
             "key_evidence_hints": ["Binder Error in transform.jsonl", "describe_schema shows scanned_at"], "tags": []}
    return diag, truth
