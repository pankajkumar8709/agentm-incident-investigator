"""Process-wide safety counters (feeds GET /safety/stats)."""
from __future__ import annotations

import threading
from collections import Counter


class SafetyStats:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._c: Counter = Counter()

    def inc(self, key: str, n: int = 1) -> None:
        with self._lock:
            self._c[key] += n

    def get(self, key: str) -> int:
        return self._c.get(key, 0)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "tool_calls": self._c["tool_calls"],
                "writes_blocked": self._c["writes_blocked"],
                "secrets_masked": self._c["secrets_masked"],
                "injections_flagged": self._c["injections_flagged"],
                "by_secret_type": {k[7:]: v for k, v in self._c.items() if k.startswith("secret:")},
            }

    def reset(self) -> None:
        with self._lock:
            self._c.clear()


STATS = SafetyStats()
