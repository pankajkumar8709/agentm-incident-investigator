"""SSE replay + live, bounded concurrency, persistence across restart, end-to-end with the agent's FakeLLM."""
import json
import threading
import time

import pytest

from agent.schemas import AgentEvent
from tests.api.conftest import sse_events, tree_hash


def ev(iid, seq, typ, **payload):
    return AgentEvent(seq=seq, ts="2026-01-05T10:00:00.000Z", incident_id=iid, type=typ, payload=payload)


def make_stub(gate: threading.Event, started: threading.Event | None = None, fail: bool = False):
    def stub(alert, platform_dir=None, emit=None, out_dir=None, incident_id=None, overrides=None, **kw):
        emit(ev(incident_id, 1, "run_started", alert_id=alert["alert_id"]))
        emit(ev(incident_id, 2, "node_started", node="triage"))
        if started:
            started.set()
        gate.wait(10)
        if fail:
            raise RuntimeError("boom with secret path C:\\x")
        emit(ev(incident_id, 3, "diagnosis_ready", verdict="real_incident"))
    return stub


def post_run(c, alert_id):
    r = c.post("/incidents/run", json={"alert_id": alert_id})
    assert r.status_code == 200, r.text
    return r.json()["incident_id"]


def test_replay_then_live_then_close(client_factory, fx_platform):
    root, alert = fx_platform
    gate, started = threading.Event(), threading.Event()
    c = client_factory(root, investigate=make_stub(gate, started))
    iid = post_run(c, alert["alert_id"])
    assert started.wait(5)
    threading.Timer(0.3, gate.set).start()   # live event arrives after the subscriber attached
    with c.stream("GET", f"/incidents/{iid}/stream") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        evs = sse_events(r)
    assert [e["type"] for e in evs] == ["run_started", "node_started", "diagnosis_ready"]
    assert [e["seq"] for e in evs] == [1, 2, 3]
    # late subscriber after completion gets the full replay and the stream closes
    c.app.state.manager.join(iid, 5)
    with c.stream("GET", f"/incidents/{iid}/stream") as r:
        assert [e["type"] for e in sse_events(r)] == ["run_started", "node_started", "diagnosis_ready"]
    # Last-Event-ID resumes after the given seq
    with c.stream("GET", f"/incidents/{iid}/stream", headers={"Last-Event-ID": "2"}) as r:
        assert [e["seq"] for e in sse_events(r)] == [3]


def test_events_persisted_and_survive_restart(client_factory, fx_platform, tmp_path):
    root, alert = fx_platform
    gate = threading.Event()
    gate.set()
    c = client_factory(root, investigate=make_stub(gate))
    iid = post_run(c, alert["alert_id"])
    c.app.state.manager.join(iid, 5)
    lines = (tmp_path / "runs" / iid / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    c2 = client_factory(root)  # fresh app instance = restart; same runs dir
    with c2.stream("GET", f"/incidents/{iid}/stream") as r:
        assert len(sse_events(r)) == 3
    listing = c2.get("/incidents").json()
    assert listing[0]["incident_id"] == iid and listing[0]["alert_id"] == alert["alert_id"]


def test_failure_becomes_run_failed_without_leaking_details(client_factory, fx_platform):
    root, alert = fx_platform
    gate = threading.Event()
    gate.set()
    c = client_factory(root, investigate=make_stub(gate, fail=True))
    iid = post_run(c, alert["alert_id"])
    with c.stream("GET", f"/incidents/{iid}/stream") as r:
        evs = sse_events(r)
    assert evs[-1]["type"] == "run_failed"
    assert "Traceback" not in json.dumps(evs)
    c.app.state.manager.join(iid, 5)
    assert c.get("/incidents").json()[0]["status"] == "failed"


def test_bounded_concurrency_and_idempotent_alert(client_factory, fx_platform):
    root, alert = fx_platform
    # add two more alerts so three different alerts are available
    with open(root / "alerts" / "alerts.jsonl", "a", encoding="utf-8") as f:
        for n in (2, 3):
            f.write(json.dumps({**alert, "alert_id": f"alr_000{n}"}) + "\n")
    gate, started = threading.Event(), threading.Event()
    c = client_factory(root, investigate=make_stub(gate, started), max_concurrent=2)
    a = post_run(c, alert["alert_id"])
    assert post_run(c, alert["alert_id"]) == a          # same alert already running -> same incident
    b = post_run(c, "alr_0002")
    assert a != b
    r = c.post("/incidents/run", json={"alert_id": "alr_0003"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_investigations"
    gate.set()
    for i in (a, b):
        c.app.state.manager.join(i, 5)
    assert post_run(c, "alr_0003")
    # a re-run of a finished alert gets a fresh incident id
    gate.set()
    c.app.state.manager.join(a, 5)
    again = post_run(c, alert["alert_id"])
    assert again != a


def test_artifacts_in_progress_vs_missing(client_factory, fx_platform):
    root, alert = fx_platform
    gate, started = threading.Event(), threading.Event()
    c = client_factory(root, investigate=make_stub(gate, started))
    iid = post_run(c, alert["alert_id"])
    assert started.wait(5)
    r = c.get(f"/incidents/{iid}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "run_in_progress"
    assert c.get(f"/incidents/{iid}/trace").json() == []
    gate.set()
    c.app.state.manager.join(iid, 5)
    assert c.get(f"/incidents/{iid}").status_code == 404   # stub wrote no diagnosis.json


@pytest.mark.parametrize("scenario", ["schema", "injection"])
def test_end_to_end_fake_llm_on_fixture_platform(client_factory, tmp_path, scenario):
    from tests.agent.fixtures import builder
    root = tmp_path / "platform"
    alert = builder.build(root, scenario)
    before = tree_hash(root)
    c = client_factory(root)  # real agent, AGENT_LLM=fake via settings
    iid = post_run(c, alert["alert_id"])
    t0 = time.time()
    with c.stream("GET", f"/incidents/{iid}/stream") as r:
        evs = sse_events(r)
    assert time.time() - t0 < 120
    types = [e["type"] for e in evs]
    assert types[0] == "run_started" and types[-1] == "diagnosis_ready"
    assert {"tool_called", "evidence_added", "hypothesis_updated", "verifier_result"} <= set(types)
    seqs = [e["seq"] for e in evs]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    c.app.state.manager.join(iid, 10)

    dg = c.get(f"/incidents/{iid}").json()
    assert dg["incident_id"] == iid and dg["verdict"] in ("real_incident", "false_alarm", "insufficient_evidence")
    assert dg == evs[-1]["payload"] or dg["incident_id"] == evs[-1]["payload"]["incident_id"]
    assert len(c.get(f"/incidents/{iid}/trace").json()) > 5
    u = c.get(f"/incidents/{iid}/usage").json()
    assert u["tokens"]["total"] > 0 and u["tool_calls"]["total"] > 0

    stats = c.get("/safety/stats").json()
    assert stats["tool_calls"] == u["tool_calls"]["total"]
    assert stats["writes_blocked"] == u["writes_blocked"] == 0
    assert stats["secrets_masked"] == sum(u["secrets_masked"].values())
    assert stats["injections_flagged"] == u["injections_flagged"]
    if scenario == "injection":
        assert stats["injections_flagged"] > 0 and any(e["type"] == "security_flag" for e in evs)

    assert tree_hash(root) == before, "an investigation must not change PLATFORM_DATA_DIR"
    assert not any(p.name == "events.jsonl" for p in root.rglob("*"))
    assert (tmp_path / "runs" / iid / "events.jsonl").exists()


def test_writes_blocked_reflects_real_counters(client_factory, fx_platform, tmp_path):
    runs = tmp_path / "runs" / "inc_x"
    runs.mkdir(parents=True)
    (runs / "audit.jsonl").write_text("\n".join(json.dumps(x) for x in (
        {"event": "tool_call", "tool": "query_logs"}, {"event": "write_blocked", "kind": "sql"},
        {"event": "write_blocked", "kind": "tool_not_allowed"})), encoding="utf-8")
    c = client_factory(fx_platform[0])
    s = c.get("/safety/stats").json()
    assert s["writes_blocked"] == 2 and s["tool_calls"] == 1


def test_real_platform_end_to_end_fake(client_factory, real_platform, tmp_path):
    """Real dataplatform output (not the fixture builder): alert written, agent runs read-only with FakeLLM."""
    from dataplatform.config import append_jsonl
    alert = {"alert_id": "alr_9001", "ts": "2026-01-05T10:05:00.000Z", "source": "monitor", "check": "freshness",
             "title": "Freshness breach on marts.delivery_sla", "description": "freshness_seconds high",
             "severity_hint": "high", "labels": {"table": "marts.delivery_sla"},
             "window": {"start": "2026-01-05T09:50:00.000Z", "end": "2026-01-05T10:05:00.000Z"}}
    append_jsonl(real_platform / "alerts" / "alerts.jsonl", alert)
    before = tree_hash(real_platform)
    c = client_factory(real_platform)
    iid = post_run(c, "alr_9001")
    with c.stream("GET", f"/incidents/{iid}/stream") as r:
        evs = sse_events(r)
    assert evs[-1]["type"] in ("diagnosis_ready", "run_failed"), evs[-1]
    assert evs[-1]["type"] == "diagnosis_ready", evs[-1]["payload"]
    c.get("/platform/health")
    assert tree_hash(real_platform) == before
