"""Public API: list_faults(), inject(), clear(), random_fault()."""
from __future__ import annotations

import random

from . import core
from .faults import BY_ID, FAULTS


def list_faults(split: str | None = None) -> list[dict]:
    """Contract 6: fault_id, failure_class, title, split. Titles never name the root cause."""
    return [{"fault_id": f.fault_id, "failure_class": f.failure_class, "title": f.title, "split": f.split}
            for f in FAULTS if split in (None, f.split)]


def inject(fault_id: str, seed: int = 0, data_dir=None, cycles: int | None = None) -> str:
    return inject_full(fault_id, seed, data_dir, cycles)["incident_id"]


def inject_full(fault_id: str, seed: int = 0, data_dir=None, cycles: int | None = None) -> dict:
    """Like inject() but returns incident_id, alert_ids, cycles_run, live."""
    if fault_id not in BY_ID:
        raise KeyError(f"unknown fault {fault_id}")
    return core.inject_fault(BY_ID[fault_id], seed, data_dir, cycles)


def clear(incident_id: str, data_dir=None) -> dict:
    return core.clear_incident(incident_id, data_dir)


def random_fault(split: str | None = None, seed: int | None = None) -> str:
    pool = [f.fault_id for f in FAULTS if split in (None, f.split)]
    return random.Random(seed).choice(pool)
