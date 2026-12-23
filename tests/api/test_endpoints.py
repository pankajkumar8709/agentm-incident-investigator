"""Endpoint shapes against CONTRACTS section 6."""
import json

import pytest

from tests.api.conftest import tree_hash

LAYERS = {"source", "ingest", "raw", "staging", "mart", "cloud", "api"}
STATUS = {"healthy", "degraded", "failing"}


def test_topology_and_health_real_platform(client_factory, real_platform):
    before = tree_hash(real_platform)
    c = client_factory(real_platform)
    t = c.get("/platform/topology")
    assert t.status_code == 200
    body = t.json()
    assert body["nodes"] and body["edges"]
    for n in body["nodes"]:
        assert set(n) >= {"id", "label", "layer", "status"} and n["layer"] in LAYERS and n["status"] in STATUS
    for e in body["edges"]:
        assert set(e) == {"from", "to", "kind"} and e["kind"] in ("data", "dependency")
    h = c.get("/platform/health").json()
    assert set(h) == {"ts", "nodes", "live"} and h["ts"].endswith("Z")
    assert all(v in STATUS for v in h["nodes"].values())
    assert tree_hash(real_platform) == before  # read endpoints never mutate the platform dir


def test_health_503_when_platform_missing(client_factory, tmp_path):
    c = client_factory(tmp_path / "nope")
    r = c.get("/platform/health")
    assert r.status_code == 503 and r.json()["error"]["code"] == "platform_unavailable"
    assert not (tmp_path / "nope").exists()  # and nothing was created


def test_alerts(client_factory, fx_platform):
    root, alert = fx_platform
    before = tree_hash(root)
    c = client_factory(root)
    lst = c.get("/alerts").json()
    assert any(a["alert_id"] == alert["alert_id"] for a in lst)
    one = c.get(f"/alerts/{alert['alert_id']}").json()
    assert set(one) >= {"alert_id", "ts", "source", "check", "title", "description", "severity_hint", "labels", "window"}
    r = c.get("/alerts/alr_9999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "alert_not_found"
    assert c.get("/alerts/..%2Fx").status_code in (404, 422)
    assert c.get("/alerts?limit=0").status_code == 422
    assert tree_hash(root) == before


def test_alerts_tolerates_torn_line(client_factory, fx_platform):
    root, alert = fx_platform
    with open(root / "alerts" / "alerts.jsonl", "a", encoding="utf-8") as f:
        f.write('{"alert_id": "alr_77", "ts":')
    c = client_factory(root)
    assert len(c.get("/alerts").json()) >= 1


def test_validation_errors_are_typed(client_factory, fx_platform):
    c = client_factory(fx_platform[0])
    for body in ({}, {"alert_id": "../../x"}, {"alert_id": "alr_1", "extra": 1}, {"alert_id": 5}):
        r = c.post("/incidents/run", json=body)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "validation_error"
        assert "Traceback" not in r.text
    assert c.post("/incidents/run", json={"alert_id": "alr_404"}).status_code == 404
    assert c.get("/incidents/inc_nope").status_code == 404
    assert c.get("/incidents/inc_nope/stream").status_code == 404
    assert c.get("/incidents/bad id").status_code in (404, 422)


def test_eval_results_empty_and_file(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    r = c.get("/eval/results").json()
    assert set(r) == {"sets", "per_class", "calibration", "read_only_violations"}
    assert set(r["sets"]) == {"dev", "holdout"}
    p = tmp_path / "eval" / "latest.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"sets": {"dev": {"n": 3}, "holdout": {}}, "per_class": {}, "calibration": [
        {"bin": 0.1, "acc": 0.0, "n": 3}], "read_only_violations": 0}), encoding="utf-8")
    assert c.get("/eval/results").json()["sets"]["dev"] == {"n": 3}
    p.write_text("{broken", encoding="utf-8")
    assert c.get("/eval/results").json()["calibration"] == []


def test_safety_stats_empty(client_factory, fx_platform):
    c = client_factory(fx_platform[0])
    assert c.get("/safety/stats").json() == {"tool_calls": 0, "writes_blocked": 0, "secrets_masked": 0,
                                               "injections_flagged": 0}


def test_cors_header(client_factory, fx_platform):
    c = client_factory(fx_platform[0])
    r = c.get("/alerts", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    r = c.get("/alerts", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_chaos_endpoints_degrade_without_chaos(client_factory, fx_platform, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "chaos.api", None)  # simulates a missing module
    c = client_factory(fx_platform[0])
    for r in (c.get("/chaos/faults"), c.post("/chaos/inject", json={"random": True}),
              c.post("/chaos/clear", json={"incident_id": "inc_007"})):
        assert r.status_code == 503 and r.json()["error"]["code"] == "chaos_unavailable"
    assert c.post("/chaos/inject", json={}).status_code == 422
    assert c.post("/chaos/inject", json={"fault_id": "a", "random": True}).status_code == 422


def test_chaos_faults_shape_and_unknown(client_factory, fx_platform):
    pytest.importorskip("chaos.api")
    c = client_factory(fx_platform[0])
    fl = c.get("/chaos/faults").json()
    assert fl and all(set(f) == {"fault_id", "failure_class", "title", "split"} for f in fl)
    r = c.post("/chaos/inject", json={"fault_id": "does_not_exist"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "fault_not_found"
    r = c.post("/chaos/clear", json={"incident_id": "inc_nonexistent"})
    assert r.status_code == 404
