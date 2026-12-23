"""Structured log, metric and audit writers (contract 2.1, 2.2, 2.4)."""
from __future__ import annotations

from .config import Env, append_jsonl

COMPONENTS = ("source_gen", "ingest", "transform", "orchestrator", "partner_api", "cloud")


class Telemetry:
    def __init__(self, env: Env):
        self.env = env

    def log(self, component: str, level: str, message: str, run_id: str | None = None,
            task_id: str | None = None, ts: str | None = None, **attrs) -> None:
        append_jsonl(self.env.paths.log(component), {
            "ts": ts or self.env.now_iso(), "level": level, "component": component,
            "run_id": run_id, "task_id": task_id, "message": message, "attrs": attrs})

    def metric(self, name: str, value: float, **labels) -> None:
        append_jsonl(self.env.paths.metrics, {
            "ts": self.env.now_iso(), "name": name, "value": float(value), "labels": labels})

    def audit(self, principal: str, method: str, resource: str, status: str = "OK", detail: str = "") -> None:
        append_jsonl(self.env.paths.audit, {
            "ts": self.env.now_iso(), "principal": principal, "method": method,
            "resource": resource, "status": status, "detail": detail})
