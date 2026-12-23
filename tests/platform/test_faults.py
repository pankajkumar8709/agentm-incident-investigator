"""Mutation hooks used by chaos must produce organic failures, alerts and recoveries."""
import json

import yaml

from dataplatform import repos
from dataplatform.config import read_json, read_jsonl, write_json_atomic

from conftest import cycles

SA = "sa-ingest@fedex-sim.iam"


def one(p):
    return cycles(p, 1)[0]


def test_iam_revoke_fails_then_recovers(plat):
    one(plat)
    iam = read_json(plat.env.paths.iam)
    saved = json.loads(json.dumps(iam))
    iam["service_accounts"][SA]["roles"] = ["roles/bigquery.jobUser"]
    write_json_atomic(plat.env.paths.iam, iam)
    r = one(plat)
    assert r["tasks"]["ingest_shipments"]["state"] == "failed"
    assert "PERMISSION_DENIED" in r["tasks"]["ingest_shipments"]["error"]
    assert r["tasks"]["stg_shipments"]["state"] == "upstream_failed"
    assert any(a["status"] == "PERMISSION_DENIED" for a in read_jsonl(plat.env.paths.audit))
    assert any(a["check"] == "task_failure" for a in read_jsonl(plat.env.paths.alerts))
    assert plat.health()["nodes"]["cloud.iam"] == "failing"
    assert plat.health()["nodes"]["ingest_shipments"] == "failing"
    write_json_atomic(plat.env.paths.iam, saved)
    assert one(plat)["state"] == "success"  # backlog drains, nothing lost


def test_sql_commit_breaks_model(plat):
    f = "models/marts/mart_delivery_sla.sql"
    orig = (plat.env.paths.code_repo / f).read_text(encoding="utf-8")
    repos.commit_files(plat.env.paths.code_repo, {f: orig.replace("s.service_level", "s.service_levl")}, "refactor: tidy sla mart")
    r = one(plat)
    assert r["tasks"]["mart_delivery_sla"]["state"] == "failed"
    assert "Binder Error" in r["tasks"]["mart_delivery_sla"]["error"] or "not found" in r["tasks"]["mart_delivery_sla"]["error"]
    assert r["tasks"]["dq_tests"]["state"] == "upstream_failed"
    repos.commit_files(plat.env.paths.code_repo, {f: orig}, "Revert refactor")
    assert one(plat)["state"] == "success"


def test_partner_api_modes_and_config_commit(plat):
    cfgp = plat.env.paths.config_repo / "partner_api.yaml"
    orig = cfgp.read_text(encoding="utf-8")
    for mode, needle in (("rate_limited", "429"), ("server_error", "500"), ("auth_failure", "401")):
        cfg = yaml.safe_load(orig)
        cfg["mode"] = mode
        repos.commit_files(plat.env.paths.config_repo, {"partner_api.yaml": yaml.safe_dump(cfg)}, f"partner api {mode}")
        r = one(plat)
        assert r["tasks"]["ingest_rates"]["state"] == "failed", mode
        assert needle in r["tasks"]["ingest_rates"]["error"], (mode, r["tasks"]["ingest_rates"]["error"])
        assert r["tasks"]["ingest_shipments"]["state"] == "success"
    assert any(m["name"] == "api_429_count" and m["value"] > 0 for m in read_jsonl(plat.env.paths.metrics))
    repos.commit_files(plat.env.paths.config_repo, {"partner_api.yaml": orig}, "restore partner api")
    assert one(plat)["state"] == "success"


def test_schema_rename_and_quota(plat):
    con = plat.wh.raw_connection(read_only=False)
    con.execute("ALTER TABLE raw.scan_events RENAME COLUMN event_type TO event_kind")
    con.close()
    r = one(plat)
    assert r["tasks"]["ingest_scans"]["state"] == "failed" and "event_type" in r["tasks"]["ingest_scans"]["error"]
    con = plat.wh.raw_connection(read_only=False)
    con.execute("ALTER TABLE raw.scan_events RENAME COLUMN event_kind TO event_type")
    con.close()
    q = plat.env.paths.config_repo / "quotas.yaml"
    orig = q.read_text(encoding="utf-8")
    repos.commit_files(plat.env.paths.config_repo, {"quotas.yaml": orig.replace("limit: 600\n", "limit: 20\n")}, "lower query quota")
    r = one(plat)
    assert r["state"] == "failed" and "RESOURCE_EXHAUSTED" in json.dumps(r["tasks"])
    assert any(a["check"] == "quota" for a in read_jsonl(plat.env.paths.alerts)) or \
        any(a["status"] == "RESOURCE_EXHAUSTED" for a in read_jsonl(plat.env.paths.audit))
    repos.commit_files(plat.env.paths.config_repo, {"quotas.yaml": orig}, "restore quota")
    assert one(plat)["state"] == "success"


def test_service_outage_and_corrupt_batch(plat):
    plat.cloud.set_service_status("bigquery", "UNAVAILABLE", "regional incident")
    r = one(plat)
    assert r["state"] == "failed" and "UNAVAILABLE" in json.dumps(r["tasks"])
    assert plat.health()["nodes"]["cloud.bigquery"] == "failing"
    plat.cloud.set_service_status("bigquery", "OK")
    batch = sorted((plat.env.paths.source_dir / "scans").glob("scans_*.jsonl"))[-1]
    plat.source.generate_cycle(900, "run_9999")
    bad = plat.env.paths.source_dir / "scans" / "scans_run_9999.jsonl"
    bad.write_text(bad.read_text(encoding="utf-8") + "{not json\n", encoding="utf-8")
    r = one(plat)
    assert "Malformed JSON" in r["tasks"]["ingest_scans"]["error"]
    bad.unlink()
    assert batch.exists()
    assert one(plat)["state"] == "success"
