"""Local partner rates API (FastAPI). Behaviour is driven by repos/config/partner_api.yaml (chaos can edit it)."""
from __future__ import annotations

import asyncio
import socket
import threading
import time
from collections import defaultdict, deque

import uvicorn
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import Env, read_json, write_json_atomic
from .logging_utils import Telemetry
from .sources import rate_card

DEFAULTS = {"mode": "normal", "latency_ms": 30, "rate_limit_per_min": 60, "error_rate": 0.0,
            "accepted_tokens": ["fxp_live_FAKE_9f3a1c7d2b"], "page_size": 10}
MODES = ("normal", "rate_limited", "server_error", "slow", "auth_failure", "schema_drift", "flaky")


def load_api_config(env: Env) -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(yaml.safe_load((env.paths.config_repo / "partner_api.yaml").read_text(encoding="utf-8")) or {})
    except (OSError, yaml.YAMLError):
        pass
    return cfg


def create_app(env: Env) -> FastAPI:
    app = FastAPI(title="FedEx Partner Rates API (sim)")
    tel = Telemetry(env)
    hits: dict[str, deque] = defaultdict(deque)
    counter = {"n": 0}

    def log(level, msg, **attrs):
        tel.log("partner_api", level, msg, **attrs)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/v1/rates")
    async def rates(request: Request, page: int = 1):
        cfg = load_api_config(env)
        mode = cfg["mode"]
        counter["n"] += 1
        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else ""
        client = token[-6:] or "anon"
        latency = cfg["latency_ms"] * (25 if mode == "slow" else 1) / 1000
        await asyncio.sleep(latency)

        def done(status, body, headers=None):
            log("INFO" if status < 400 else "WARN", f"GET /v1/rates page={page} -> {status}",
                status=status, latency_ms=round(latency * 1000), client=client, mode=mode)
            return JSONResponse(body, status_code=status, headers=headers or {})

        if mode == "auth_failure" or token not in cfg["accepted_tokens"]:
            return done(401, {"error": {"code": "UNAUTHENTICATED", "message": "invalid or expired bearer token"}})
        now = time.time()
        q = hits[token]
        while q and now - q[0] > 60:
            q.popleft()
        limit = min(cfg["rate_limit_per_min"], 2) if mode == "rate_limited" else cfg["rate_limit_per_min"]
        if len(q) >= limit:
            retry = max(1, int(60 - (now - q[0]))) if q else 1
            return done(429, {"error": {"code": "RATE_LIMITED", "message": "rate limit exceeded"}},
                        {"Retry-After": str(min(retry, 3))})
        q.append(now)
        if mode == "server_error" or (mode == "flaky" and env.rng("flaky", counter["n"]).random() < 0.5) \
                or env.rng("err", counter["n"]).random() < cfg["error_rate"]:
            return done(503 if mode == "flaky" else 500,
                        {"error": {"code": "INTERNAL", "message": "upstream rating engine unavailable"}})
        rows = rate_card(env)
        if mode == "schema_drift":
            rows = [{("price_per_kg" if k == "rate_per_kg" else k): v for k, v in r.items()} for r in rows]
        size = int(cfg["page_size"])
        total_pages = (len(rows) + size - 1) // size
        chunk = rows[(page - 1) * size: page * size]
        return done(200, {"data": chunk, "page": page, "total_pages": total_pages})

    return app


class PartnerApiServer:
    """Runs uvicorn in a background thread; publishes the chosen port to state/partner_api.json."""

    def __init__(self, env: Env, port: int = 8731):
        self.env, self.port = env, port
        self.server: uvicorn.Server | None = None
        self.thread: threading.Thread | None = None

    @staticmethod
    def _free(port: int) -> int:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                s.close()
        with socket.socket() as s2:
            s2.bind(("127.0.0.1", 0))
            return s2.getsockname()[1]

    def start(self) -> str:
        self.port = self._free(self.port)
        cfg = uvicorn.Config(create_app(self.env), host="127.0.0.1", port=self.port, log_level="critical")
        self.server = uvicorn.Server(cfg)
        self.thread = threading.Thread(target=self.server.run, name="partner_api", daemon=True)
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                break
            time.sleep(0.05)
        url = f"http://127.0.0.1:{self.port}"
        write_json_atomic(self.env.paths.p("state", "partner_api.json"), {"url": url, "port": self.port})
        return url

    def stop(self):
        if self.server:
            self.server.should_exit = True
        if self.thread:
            self.thread.join(timeout=5)
        self.server = self.thread = None


def partner_url(env: Env) -> str:
    return (read_json(env.paths.p("state", "partner_api.json"), {}) or {}).get("url", "http://127.0.0.1:8731")
