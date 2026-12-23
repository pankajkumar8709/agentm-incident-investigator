"""GET /incidents/{id}/evidence/{evidence_id}: masked raw snippet from runs/<id>/evidence/."""
import json


def _write_run(runs, incident_id="inc_0099"):
    ev = runs / incident_id / "evidence"
    ev.mkdir(parents=True)
    rec = {"id": "ev_001", "tool": "query_logs", "args": {"q": "x"}, "retrieved_at": "2026-01-01T00:00:00Z", "ok": True,
           "summary": "1 line", "source": "logs/ingest.jsonl",
           "data": {"lines": ["contact ops.lead@example.com token=sk_live_ABCDEF1234567890abcdef ok"]}}
    (ev / "ev_001.json").write_text(json.dumps(rec), encoding="utf-8")
    big = dict(rec, id="ev_002", data={"blob": "y" * 9000})
    (ev / "ev_002.json").write_text(json.dumps(big), encoding="utf-8")
    return incident_id


def test_evidence_snippet_masked(client_factory, fx_platform, tmp_path):
    root, _ = fx_platform
    c = client_factory(root)
    inc = _write_run(tmp_path / "runs")
    r = c.get(f"/incidents/{inc}/evidence/ev_001")
    assert r.status_code == 200
    body = r.json()
    assert body["evidence_id"] == "ev_001" and body["tool"] == "query_logs" and body["source"] == "logs/ingest.jsonl"
    assert body["truncated"] is False
    assert "ops.lead@example.com" not in body["snippet"]
    assert "sk_live_ABCDEF1234567890abcdef" not in body["snippet"]


def test_evidence_truncated_and_errors(client_factory, fx_platform, tmp_path):
    root, _ = fx_platform
    c = client_factory(root)
    inc = _write_run(tmp_path / "runs")
    big = c.get(f"/incidents/{inc}/evidence/ev_002").json()
    assert big["truncated"] is True and len(big["snippet"]) == 4000
    assert c.get(f"/incidents/{inc}/evidence/ev_404").json()["error"]["code"] == "evidence_not_found"
    assert c.get("/incidents/inc_nope/evidence/ev_001").status_code == 404
    assert c.get(f"/incidents/{inc}/evidence/..%2Fx").status_code in (404, 422)


def test_chaos_clear_all_only_clears_own_injections(client_factory, fx_platform, monkeypatch):
    import sys
    import types
    from api import chaos_bridge
    calls = []
    fake = types.SimpleNamespace(
        list_faults=lambda: [{"fault_id": "f1", "failure_class": "x", "title": "t", "split": "dev"}],
        inject_full=lambda fid, seed, d: {"incident_id": f"inc_{len(calls) + 100}", "alert_ids": ["alr_0009"]},
        clear=lambda inc, d: calls.append(inc) or {"healthy": True},
    )
    monkeypatch.setitem(sys.modules, "chaos.api", fake)
    monkeypatch.setattr(chaos_bridge, "_ACTIVE", [])
    c = client_factory(fx_platform[0])
    r = c.post("/chaos/inject", json={"fault_id": "f1"})
    assert r.json() == {"incident_id": "inc_100", "alert_ids": ["alr_0009"]}
    for body in ({}, None):
        r = c.post("/chaos/clear", json=body) if body is not None else c.post("/chaos/clear")
        assert r.status_code == 200, r.text
    assert calls == ["inc_100"]  # second clear-all has nothing left to clear
    assert c.post("/chaos/clear", json={}).json()["cleared_ids"] == []
