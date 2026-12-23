"""Starts investigations in background threads with bounded concurrency.

The agent is called only through ``agent.run_investigation`` (read-only adapters inside the agent). This module
writes solely under ``runs/<incident_id>/`` (events.jsonl and a reservation directory), never to PLATFORM_DATA_DIR.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from . import platform_view
from .bus import EventBus
from .errors import ApiError
from .settings import Settings


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class RunManager:
    def __init__(self, settings: Settings, bus: EventBus, investigate: Optional[Callable] = None):
        self.s, self.bus = settings, bus
        self._investigate = investigate
        self._lock = threading.Lock()
        self._active: dict[str, str] = {}   # incident_id -> alert_id
        self._threads: dict[str, threading.Thread] = {}

    # ---- queries -------------------------------------------------------------
    def is_active(self, incident_id: str) -> bool:
        with self._lock:
            return incident_id in self._active

    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    def join(self, incident_id: str, timeout: float | None = None) -> None:
        t = self._threads.get(incident_id)
        if t:
            t.join(timeout)

    # ---- start ---------------------------------------------------------------
    def _reserve_id(self, alert_id: str) -> str:
        base = "inc_" + re.sub(r"[^A-Za-z0-9_-]", "", alert_id.replace("alr_", ""))
        cand, n = base, 1
        while (self.s.runs_dir / cand).exists() or cand in self._active:
            n += 1
            cand = f"{base}_r{n}"
        (self.s.runs_dir / cand).mkdir(parents=True, exist_ok=True)
        return cand

    def start(self, alert_id: str) -> str:
        alert = platform_view.get_alert(self.s.platform_dir, alert_id)  # 404 if unknown
        with self._lock:
            for iid, aid in self._active.items():
                if aid == alert_id:
                    return iid  # idempotent: the alert is already being investigated
            if len(self._active) >= self.s.max_concurrent:
                raise ApiError(429, "too_many_investigations",
                               f"At most {self.s.max_concurrent} investigations run at once. Retry later.")
            iid = self._reserve_id(alert_id)
            self._active[iid] = alert_id
        t = threading.Thread(target=self._run, args=(iid, alert), name=f"investigation-{iid}", daemon=True)
        self._threads[iid] = t
        t.start()
        return iid

    # ---- worker --------------------------------------------------------------
    def _run(self, iid: str, alert: dict) -> None:
        def emit(ev) -> None:
            d = ev.model_dump(mode="json") if hasattr(ev, "model_dump") else dict(ev)
            self.bus.publish(iid, d)

        try:
            fn = self._investigate
            if fn is None:
                from agent import run_investigation as fn  # lazy: keeps API import light
            overrides = {"llm": {"provider": self.s.agent_llm}} if self.s.agent_llm else None
            fn(alert, platform_dir=self.s.platform_dir, emit=emit, out_dir=self.s.runs_dir,
               incident_id=iid, overrides=overrides)
        except Exception as e:  # agent normally emits run_failed itself; this covers failures before/around it
            if not self.bus.has_terminal(iid):
                self.bus.publish(iid, {"seq": self.bus.last_seq(iid) + 1, "ts": _now(), "incident_id": iid,
                                       "type": "run_failed", "node": None,
                                       "payload": {"error": f"{type(e).__name__}: {str(e)[:200]}"}})
        finally:
            if not self.bus.has_terminal(iid):
                self.bus.publish(iid, {"seq": self.bus.last_seq(iid) + 1, "ts": _now(), "incident_id": iid,
                                       "type": "run_failed", "node": None,
                                       "payload": {"error": "run ended without a terminal event"}})
            with self._lock:
                self._active.pop(iid, None)

    # ---- summaries -----------------------------------------------------------
    def status(self, incident_id: str) -> str:
        if self.is_active(incident_id):
            return "running"
        d = self.s.runs_dir / incident_id
        evs = self.bus.since(incident_id, 0)
        last = evs[-1].get("type") if evs else None
        if last == "run_failed":
            return "failed"
        if (d / "diagnosis.json").exists():
            return "completed"
        return "interrupted"
