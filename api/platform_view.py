"""Read-only views of the live platform.

NOTHING here writes to PLATFORM_DATA_DIR. We reuse dataplatform.runtime.Platform.health()/topology() on an instance
built with ``Platform.__new__`` and only the attributes those methods need (env, tel, cloud). The normal constructor
is avoided because it creates/opens the warehouse and orchestrator DB in write mode (CREATE TABLE IF NOT EXISTS).
Missing state files are checked first so the clock/sqlite helpers never create files.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .errors import ApiError

_REQUIRED = ("state/clock.json", "state/orchestrator.db")


def _platform(data_dir: Path):
    from dataplatform.config import Env
    from dataplatform.logging_utils import Telemetry
    from dataplatform.cloud import Cloud
    from dataplatform.runtime import Platform

    missing = [r for r in _REQUIRED if not (data_dir / r).exists()]
    if missing:
        raise ApiError(503, "platform_unavailable",
                       "Platform is not initialised. Start it with `python -m dataplatform up`.")
    p = Platform.__new__(Platform)
    p.env = Env(data_dir)
    p.tel = Telemetry(p.env)
    p.cloud = Cloud(p.env, p.tel)
    return p


def _retry(fn, tries: int = 6):
    last = None
    for _ in range(tries):
        try:
            return fn()
        except (PermissionError, OSError, ValueError) as e:  # transient during atomic file replace on Windows
            last = e
            time.sleep(0.05)
    raise ApiError(503, "platform_busy", f"Platform state is being updated, retry shortly ({type(last).__name__}).")


def health(data_dir: Path) -> dict:
    return _retry(lambda: _platform(data_dir).health())


def topology(data_dir: Path) -> dict:
    return _retry(lambda: _platform(data_dir).topology())


def read_alerts(data_dir: Path) -> list[dict]:
    p = data_dir / "alerts" / "alerts.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue  # torn last line while the platform is appending
    return out


def get_alert(data_dir: Path, alert_id: str) -> dict:
    for a in read_alerts(data_dir):
        if a.get("alert_id") == alert_id:
            return a
    raise ApiError(404, "alert_not_found", f"No alert {alert_id}.")
