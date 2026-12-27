"""FastAPI application implementing CONTRACTS.md section 6."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sse_starlette.sse import EventSourceResponse

from . import chaos_bridge, platform_view, runfiles
from .bus import TERMINAL, EventBus
from .errors import ApiError, install
from .manager import RunManager
from agent.package import PACKAGE_JSON, load_package, record_decision, render_package_md
from agent.rec_schemas import ApprovalPackage, Decision, InvalidTransition, effective_state
from agent.safety.masking import Masker

from .models import ClearRequest, DecisionRequest, InjectRequest, RunRequest, RunResponse
from .settings import ID_RE, Settings

EMPTY_EVAL = {"sets": {"dev": {}, "holdout": {}}, "per_class": {}, "calibration": [], "read_only_violations": 0}


def create_app(settings: Optional[Settings] = None, investigate=None) -> FastAPI:
    s = settings or Settings.from_env()
    if s.runs_dir == s.platform_dir or s.platform_dir in s.runs_dir.parents:
        raise RuntimeError("API_RUNS_DIR must not be inside PLATFORM_DATA_DIR")
    s.runs_dir.mkdir(parents=True, exist_ok=True)
    bus = EventBus(s.runs_dir)
    mgr = RunManager(s, bus, investigate)

    app = FastAPI(title="AgentM API", version="0.1.0")
    app.state.settings, app.state.bus, app.state.manager = s, bus, mgr
    app.add_middleware(CORSMiddleware, allow_origins=list(s.cors_origins), allow_methods=["GET", "POST"],
                       allow_headers=["*"])
    install(app)

    def check_id(incident_id: str) -> str:
        if not ID_RE.match(incident_id):
            raise ApiError(422, "invalid_id", "Invalid id.")
        return incident_id

    # ---- platform (read-only) -------------------------------------------------
    @app.get("/platform/topology")
    def topology():
        return platform_view.topology(s.platform_dir)

    @app.get("/platform/health")
    def health():
        return platform_view.health(s.platform_dir)

    @app.get("/alerts")
    def alerts(limit: int = Query(500, ge=1, le=5000), offset: int = Query(0, ge=0)):
        return platform_view.read_alerts(s.platform_dir)[offset:offset + limit]

    @app.get("/alerts/{alert_id}")
    def alert(alert_id: str):
        return platform_view.get_alert(s.platform_dir, check_id(alert_id))

    # ---- incidents ------------------------------------------------------------
    @app.post("/incidents/run", response_model=RunResponse)
    def run(body: RunRequest):
        return {"incident_id": mgr.start(body.alert_id)}

    @app.get("/incidents")
    def incidents():
        out = []
        for d in sorted(s.runs_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not d.is_dir() or d.name.startswith(".") or not ID_RE.match(d.name):
                continue
            row = {"incident_id": d.name, "status": mgr.status(d.name), "alert_id": None, "verdict": None,
                   "severity": None, "domain": None}
            evs = bus.since(d.name, 0)
            if evs:
                row["alert_id"] = (evs[0].get("payload") or {}).get("alert_id")
                row["started_at"] = evs[0].get("ts")
            try:
                dg = json.loads((d / "diagnosis.json").read_text(encoding="utf-8"))
                row.update(alert_id=dg.get("alert_id") or row["alert_id"], verdict=dg.get("verdict"),
                           severity=(dg.get("classification") or {}).get("severity"),
                           domain=(dg.get("classification") or {}).get("domain"))
            except (OSError, ValueError):
                pass
            out.append(row)
        return out

    @app.get("/incidents/{incident_id}/stream")
    async def stream(incident_id: str, request: Request):
        check_id(incident_id)
        if not (s.runs_dir / incident_id).is_dir() and not mgr.is_active(incident_id):
            raise ApiError(404, "incident_not_found", f"No incident {incident_id}.")
        try:
            last_id = int(request.headers.get("last-event-id", "0"))
        except ValueError:
            last_id = 0

        async def gen():
            idx = 0
            while True:
                evs = bus.since(incident_id, idx)
                for e in evs:
                    idx += 1
                    if int(e.get("seq", 0)) <= last_id:
                        continue
                    yield {"id": str(e.get("seq", idx)), "data": json.dumps(e, ensure_ascii=False)}
                    if e.get("type") in TERMINAL:
                        return
                if not evs:
                    if not mgr.is_active(incident_id):
                        if bus.since(incident_id, idx):
                            continue  # event landed between the two checks
                        return  # nothing running and nothing left to replay (e.g. interrupted run)
                    await asyncio.sleep(s.poll_s)

        return EventSourceResponse(gen(), ping=s.heartbeat_s)

    def _artifact(incident_id: str, name: str, what: str):
        check_id(incident_id)
        d = runfiles.run_dir(s.runs_dir, incident_id)
        return d / name, what

    @app.get("/incidents/{incident_id}")
    def diagnosis(incident_id: str):
        p, what = _artifact(incident_id, "diagnosis.json", "Diagnosis")
        return runfiles.read_json_file(p, what, incident_id, mgr.is_active(incident_id))

    @app.get("/incidents/{incident_id}/trace")
    def trace(incident_id: str):
        p, _ = _artifact(incident_id, "trace.jsonl", "Trace")
        if not p.exists() and mgr.is_active(incident_id):
            return []
        if not p.exists():
            raise ApiError(404, "artifact_not_found", f"Trace not found for {incident_id}.")
        return runfiles.read_jsonl(p)

    @app.get("/incidents/{incident_id}/usage")
    def usage(incident_id: str):
        p, what = _artifact(incident_id, "usage.json", "Usage")
        return runfiles.read_json_file(p, what, incident_id, mgr.is_active(incident_id))

    # ---- Level 02 approval package (reads/writes only inside runs/<id>/, never the platform) ----
    def _load_pkg(incident_id: str) -> tuple:
        check_id(incident_id)
        d = runfiles.run_dir(s.runs_dir, incident_id)
        if not (d / PACKAGE_JSON).is_file():
            raise ApiError(404, "package_not_found", f"No approval package for {incident_id}.")
        try:
            return d, load_package(d)
        except (OSError, ValueError):
            raise ApiError(500, "artifact_unreadable", "Approval package could not be read.")

    def _shown(pkg: ApprovalPackage) -> ApprovalPackage:
        return pkg.model_copy(update={"state": effective_state(pkg)})   # expiry fails closed

    @app.get("/incidents/{incident_id}/package", response_model=ApprovalPackage)
    def package(incident_id: str):
        return _shown(_load_pkg(incident_id)[1])

    @app.get("/incidents/{incident_id}/package.md", response_class=PlainTextResponse)
    def package_md(incident_id: str):
        return PlainTextResponse(Masker(count=False).mask_text(render_package_md(_shown(_load_pkg(incident_id)[1]))),
                                 media_type="text/markdown; charset=utf-8")

    @app.post("/incidents/{incident_id}/decision", response_model=ApprovalPackage)
    def decide(incident_id: str, body: DecisionRequest):
        d, _ = _load_pkg(incident_id)
        try:
            new = record_decision(d, Decision(decision=body.decision, reviewer=body.reviewer.strip(), comment=body.comment))
        except InvalidTransition as e:
            raise ApiError(409, "invalid_transition", str(e))
        return _shown(new)

    @app.get("/incidents/{incident_id}/evidence/{evidence_id}")
    def evidence(incident_id: str, evidence_id: str):
        check_id(incident_id)
        check_id(evidence_id)
        d = runfiles.run_dir(s.runs_dir, incident_id)
        return runfiles.read_evidence(d / "evidence", evidence_id)

    # ---- chaos (the lab's fault injector; the only mutating endpoints) ---------
    @app.get("/chaos/faults")
    def faults():
        return chaos_bridge.list_faults()

    @app.post("/chaos/inject")
    def inject(body: InjectRequest):
        return chaos_bridge.inject(body.fault_id, body.random, body.split, body.seed, s.platform_dir)

    @app.post("/chaos/clear")
    def clear(body: Optional[ClearRequest] = None):
        body = body or ClearRequest()
        if not body.incident_id:
            return chaos_bridge.clear_all(s.platform_dir)
        return chaos_bridge.clear(body.incident_id, s.platform_dir)

    # ---- safety / eval --------------------------------------------------------
    @app.get("/safety/stats")
    def safety():
        return runfiles.safety_stats(s.runs_dir)

    @app.get("/eval/results")
    def eval_results():
        p = s.eval_results
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return json.loads(json.dumps(EMPTY_EVAL))

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "active_investigations": mgr.active_count(), "ts": time.time()}

    return app

