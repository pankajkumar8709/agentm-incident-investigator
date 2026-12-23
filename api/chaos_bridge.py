"""Bridge to chaos.api (the lab's fault injector).

SEPARATION OF DUTIES: the chaos endpoints are the ONLY code path in this package that may change the platform, and
they do so through chaos.api, i.e. the fault injector that simulates an outage. The investigating agent never
calls this module and has no write path to PLATFORM_DATA_DIR. chaos is imported lazily; if it is missing the
endpoints answer 503 with a clear message.
"""
from __future__ import annotations

import importlib
import threading
from pathlib import Path

from .errors import ApiError

_LOCK = threading.Lock()   # one fault mutation at a time
_ACTIVE: list[str] = []    # chaos incident ids injected through this process and not yet cleared (for clear-all)


def _chaos():
    try:
        return importlib.import_module("chaos.api")
    except Exception as e:  # ImportError or a broken module
        raise ApiError(503, "chaos_unavailable",
                       f"Fault injection is not available ({type(e).__name__}). The chaos package is missing or broken.")


def list_faults() -> list[dict]:
    c = _chaos()
    return [{"fault_id": f["fault_id"], "failure_class": f["failure_class"], "title": f["title"], "split": f["split"]}
            for f in c.list_faults()]


def inject(fault_id: str | None, random_: bool, split: str | None, seed: int, data_dir: Path) -> dict:
    c = _chaos()
    if random_:
        fault_id = c.random_fault(split, seed)
    known = {f["fault_id"] for f in c.list_faults()}
    if fault_id not in known:
        raise ApiError(404, "fault_not_found", f"Unknown fault {fault_id}.")
    if not _LOCK.acquire(blocking=False):
        raise ApiError(409, "chaos_busy", "Another fault operation is in progress.")
    try:
        try:
            res = c.inject_full(fault_id, seed, data_dir) if hasattr(c, "inject_full") else {
                "incident_id": c.inject(fault_id, seed, data_dir)}
        except ApiError:
            raise
        except Exception as e:
            raise ApiError(502, "chaos_failed", f"Fault injection failed ({type(e).__name__}): {str(e)[:200]}")
    finally:
        _LOCK.release()
    _ACTIVE.append(res["incident_id"])
    return {"incident_id": res["incident_id"], "alert_ids": list(res.get("alert_ids") or [])}  # fault_id is not echoed


def clear_all(data_dir: Path) -> dict:
    """Clears every fault injected through this API process (never faults injected by other tools or platforms)."""
    cleared, healthy = [], None
    for inc in list(_ACTIVE):
        try:
            healthy = clear(inc, data_dir)["healthy"]
            cleared.append(inc)
        except ApiError as e:
            if e.code != "chaos_incident_not_found":
                raise
    return {"incident_id": None, "cleared": True, "cleared_ids": cleared, "healthy": healthy}


def clear(incident_id: str, data_dir: Path) -> dict:
    c = _chaos()
    if not _LOCK.acquire(blocking=False):
        raise ApiError(409, "chaos_busy", "Another fault operation is in progress.")
    try:
        try:
            res = c.clear(incident_id, data_dir)
        except KeyError:
            if incident_id in _ACTIVE:
                _ACTIVE.remove(incident_id)
            raise ApiError(404, "chaos_incident_not_found", f"No injected incident {incident_id}.")
        except Exception as e:
            raise ApiError(502, "chaos_failed", f"Clearing failed ({type(e).__name__}): {str(e)[:200]}")
    finally:
        _LOCK.release()
    if incident_id in _ACTIVE:
        _ACTIVE.remove(incident_id)
    res = res if isinstance(res, dict) else {}
    return {"incident_id": incident_id, "cleared": True, "healthy": res.get("healthy")}
