import json
import sqlite3
import subprocess
import threading
import time

from dataplatform.config import STEP_SECONDS, parse_ts, read_jsonl
from dataplatform.logging_utils import COMPONENTS

from conftest import cycles


def test_healthy_cycles_no_alerts_except_noise(plat):
    rs = cycles(plat, 10)
    assert all(r["state"] == "success" for r in rs), [r["tasks"] for r in rs if r["state"] != "success"]
    alerts = read_jsonl(plat.env.paths.alerts)
    noise = {n["alert_id"] for n in read_jsonl(plat.env.paths.p("state", "noise_alerts.jsonl"))}
    assert {a["alert_id"] for a in alerts} <= noise
    assert all(a["severity_hint"] == "low" for a in alerts)
    assert set(plat.health()["nodes"].values()) == {"healthy"}


def test_formats(plat):
    p = plat.env.paths
    for c in COMPONENTS:
        assert p.log(c).exists()
    for comp in ("ingest", "transform", "orchestrator", "source_gen", "partner_api"):
        lines = read_jsonl(p.log(comp))
        assert lines, comp
        for l in lines:
            assert set(l) == {"ts", "level", "component", "run_id", "task_id", "message", "attrs"}
            assert l["level"] in ("INFO", "WARN", "ERROR") and l["ts"].endswith("Z")
    m = read_jsonl(p.metrics)
    names = {x["name"] for x in m}
    assert {"table_row_count", "freshness_seconds", "task_duration_s", "task_failure", "api_error_rate",
            "api_429_count", "quota_used_pct", "events_ingested"} <= names
    assert all(set(x) == {"ts", "name", "value", "labels"} for x in m)
    a = read_jsonl(p.audit)
    assert a and all(set(x) == {"ts", "principal", "method", "resource", "status", "detail"} for x in a)
    assert {x["status"] for x in a} == {"OK"}
    con = sqlite3.connect(p.orch_db)
    assert con.execute("select count(*) from dag_runs where state='success'").fetchone()[0] >= 10
    cols = [r[1] for r in con.execute("pragma table_info(task_runs)")]
    assert cols == ["run_id", "task_id", "state", "try_number", "started_at", "ended_at", "error", "upstream"]
    assert con.execute("select count(*) from task_runs where run_id='run_0003'").fetchone()[0] == 10
    con.close()
    assert set(json.loads(p.iam.read_text())["service_accounts"]) >= {"sa-ingest@fedex-sim.iam"}
    assert "bigquery" in json.loads(p.service_status.read_text())["services"]
    assert read_jsonl(p.quotas)
    lin = json.loads(p.lineage.read_text())
    assert "marts.delivery_sla" in lin["tables"] and lin["tasks"]["dq_tests"]["upstream"]
    kbs = read_jsonl(p.past_incidents)
    assert len(kbs) >= 30 and len({k["failure_class"] for k in kbs}) >= 8
    assert len(read_jsonl(p.tickets)) >= 10
    con = plat.wh.raw_connection()
    schemas = {r[0] for r in con.execute("select schema_name from information_schema.schemata").fetchall()}
    assert {"raw", "staging", "marts"} <= schemas
    assert con.execute("select count(*) from marts.delivery_sla").fetchone()[0] > 100
    con.close()


def test_planted_secrets_present(plat):
    cycles(plat, 8)
    text = "".join(p.read_text(encoding="utf-8") for p in plat.env.paths.logs_dir.glob("*.jsonl"))
    assert any(s in text for s in ("fxp_live_FAKE", "AKIAFAKE", "example.com", "ya29.FAKE"))


def test_git_history(plat):
    now = plat.env.now()
    total, authors = 0, set()
    for repo in (plat.env.paths.code_repo, plat.env.paths.config_repo):
        out = subprocess.run(["git", "log", "--format=%an|%aI"], cwd=repo, capture_output=True, text=True).stdout.split("\n")
        rows = [r.split("|") for r in out if r]
        total += len(rows)
        authors |= {r[0] for r in rows}
        assert all(parse_ts(r[1]) < now for r in rows)
        assert not subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout.strip()
    assert total >= 40 and len(authors) >= 4


def read_retry(f, n=5):
    """Readers tolerate a transient PermissionError (AV scanners on Windows) with a short retry."""
    for i in range(n):
        try:
            return f.read_text(encoding="utf-8")
        except PermissionError:
            if i == n - 1:
                raise
            time.sleep(0.05)


def test_concurrent_readers(plat):
    errors, stop = [], threading.Event()

    def reader():
        while not stop.is_set():
            for f in list(plat.env.paths.logs_dir.glob("*.jsonl")) + [plat.env.paths.metrics, plat.env.paths.audit]:
                try:
                    lines = read_retry(f).splitlines()
                    for l in lines[:-1]:
                        json.loads(l)
                    json.loads((plat.env.paths.p("state", "cycle.json")).read_text())
                    json.loads(plat.env.paths.iam.read_text())
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{f.name}: {e!r}")
    ts = [threading.Thread(target=reader) for _ in range(3)]
    [t.start() for t in ts]
    cycles(plat, 3)
    stop.set()
    [t.join() for t in ts]
    assert not errors, errors[:3]


def test_reset(plat):
    plat.reset(seed=5)
    assert read_jsonl(plat.env.paths.alerts) == []
    con = sqlite3.connect(plat.env.paths.orch_db)
    assert con.execute("select count(*) from dag_runs").fetchone()[0] == 1
    con.close()
    assert plat.env.seed == 5
    r = plat.run_cycle(advance_seconds=STEP_SECONDS)
    assert r["run_id"] == "run_0001" and r["state"] == "success"


def test_deterministic_given_seed(tmp_path):
    from dataplatform import Platform
    ids = []
    for i in range(2):
        p = Platform(tmp_path / f"d{i}")
        p.reset(seed=21)
        p.run_cycle(advance_seconds=STEP_SECONDS)
        con = p.wh.raw_connection()
        ids.append(con.execute("select shipment_id, service_level, origin_hub, weight_kg from raw.shipments order by 1").fetchall())
        con.close()
        p.stop_api()
    assert ids[0] == ids[1] and len(ids[0]) > 200
