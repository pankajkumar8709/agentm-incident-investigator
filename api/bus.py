"""In-memory event bus per incident, persisted to runs/<id>/events.jsonl (replay survives restarts)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

TERMINAL = ("diagnosis_ready", "run_failed")


class EventBus:
    def __init__(self, runs_dir: Path):
        self.runs_dir = runs_dir
        self._events: dict[str, list[dict]] = {}
        self._lock = threading.Lock()

    def _path(self, incident_id: str) -> Path:
        return self.runs_dir / incident_id / "events.jsonl"

    def _load(self, incident_id: str) -> list[dict]:
        """Caller holds the lock. Loads persisted events once; tolerates a torn last line."""
        if incident_id in self._events:
            return self._events[incident_id]
        evs: list[dict] = []
        p = self._path(incident_id)
        if p.exists():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    evs.append(json.loads(line))
                except ValueError:
                    continue
        self._events[incident_id] = evs
        return evs

    def publish(self, incident_id: str, event: dict) -> None:
        with self._lock:
            evs = self._load(incident_id)
            evs.append(event)
            p = self._path(incident_id)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")

    def since(self, incident_id: str, index: int) -> list[dict]:
        with self._lock:
            return list(self._load(incident_id)[index:])

    def count(self, incident_id: str) -> int:
        with self._lock:
            return len(self._load(incident_id))

    def has_terminal(self, incident_id: str) -> bool:
        with self._lock:
            evs = self._load(incident_id)
            return bool(evs) and evs[-1].get("type") in TERMINAL or any(e.get("type") in TERMINAL for e in evs)

    def last_seq(self, incident_id: str) -> int:
        with self._lock:
            evs = self._load(incident_id)
            return max((int(e.get("seq", 0)) for e in evs), default=0)

    def known(self, incident_id: str) -> bool:
        return self.count(incident_id) > 0 or self._path(incident_id).exists()
