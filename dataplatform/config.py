"""Paths, accelerated clock, seeded RNG and Windows-safe JSONL/JSON writers."""
from __future__ import annotations

import json
import os
import random
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SEED = 42
STEP_SECONDS = 900          # simulated seconds per pipeline cycle
DEFAULT_CYCLE_SECONDS = 15  # wall seconds per cycle in `up`

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    key = str(path)
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def iso(dt: datetime) -> str:
    dt = dt.astimezone(UTC)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def append_jsonl(path: Path, obj: dict) -> None:
    """Append one JSON line with a single write call (safe for concurrent readers)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(obj, ensure_ascii=False, default=str) + "\n").encode("utf-8")
    with _lock_for(path):
        with open(path, "ab") as f:
            f.write(line)


def read_jsonl(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    out = []
    with open(path, "rb") as f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            try:
                out.append(json.loads(raw))
            except json.JSONDecodeError:
                continue  # partially written trailing line
    return out


def write_text_atomic(path: Path, text: str, retries: int = 40) -> None:
    """Write via temp file + os.replace. Retries when a reader holds the file open (Windows)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with _lock_for(path):
        tmp.write_text(text, encoding="utf-8")
        for i in range(retries):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.05)
        path.write_text(text, encoding="utf-8")  # last resort: in-place
        try:
            tmp.unlink()
        except OSError:
            pass


def write_json_atomic(path: Path, obj) -> None:
    write_text_atomic(path, json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def read_json(path: Path, default=None):
    for _ in range(10):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.03)
    return default


class Paths:
    def __init__(self, root: Path):
        self.root = Path(root)

    def p(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    logs_dir = property(lambda s: s.p("logs"))
    metrics = property(lambda s: s.p("metrics", "metrics.jsonl"))
    duckdb = property(lambda s: s.p("warehouse", "warehouse.duckdb"))
    orch_db = property(lambda s: s.p("state", "orchestrator.db"))
    state_dir = property(lambda s: s.p("state"))
    audit = property(lambda s: s.p("cloud", "audit.jsonl"))
    iam = property(lambda s: s.p("cloud", "iam.json"))
    service_status = property(lambda s: s.p("cloud", "service_status.json"))
    quotas = property(lambda s: s.p("cloud", "quotas.jsonl"))
    code_repo = property(lambda s: s.p("repos", "code"))
    config_repo = property(lambda s: s.p("repos", "config"))
    alerts = property(lambda s: s.p("alerts", "alerts.jsonl"))
    lineage = property(lambda s: s.p("lineage.json"))
    past_incidents = property(lambda s: s.p("kb", "past_incidents.jsonl"))
    tickets = property(lambda s: s.p("tickets", "tickets.jsonl"))
    source_dir = property(lambda s: s.p("source"))

    def log(self, component: str) -> Path:
        return self.p("logs", f"{component}.jsonl")


class Clock:
    """Accelerated simulated clock persisted in state/clock.json (shared across processes)."""

    def __init__(self, path: Path):
        self.path = path

    def _load(self) -> dict:
        d = read_json(self.path)
        if not d:
            d = self._init(datetime.now(UTC), 1.0)
        return d

    def _init(self, sim_start: datetime, accel: float) -> dict:
        d = {"sim_base": iso(sim_start), "real_base": time.time(), "accel": accel}
        write_json_atomic(self.path, d)
        return d

    def reset(self, sim_start: datetime | None = None, accel: float = STEP_SECONDS / DEFAULT_CYCLE_SECONDS):
        self._init(sim_start or datetime.now(UTC), accel)

    def now(self) -> datetime:
        d = self._load()
        return parse_ts(d["sim_base"]) + timedelta(seconds=(time.time() - d["real_base"]) * d["accel"])

    def now_iso(self) -> str:
        return iso(self.now())

    def advance(self, seconds: float) -> None:
        d = self._load()
        new_base = self.now() + timedelta(seconds=seconds)
        d.update(sim_base=iso(new_base), real_base=time.time())
        write_json_atomic(self.path, d)

    def set_accel(self, accel: float) -> None:
        d = self._load()
        d.update(sim_base=iso(self.now()), real_base=time.time(), accel=accel)
        write_json_atomic(self.path, d)


class Env:
    """Shared handle: paths, clock, seed. Passed to every component."""

    def __init__(self, data_dir: str | Path | None = None, seed: int | None = None):
        root = data_dir or os.environ.get("PLATFORM_DATA_DIR") or (PROJECT_ROOT / "platform_data")
        self.paths = Paths(Path(root).resolve())
        self.clock = Clock(self.paths.state_dir / "clock.json")
        self._seed = seed

    @property
    def seed(self) -> int:
        if self._seed is not None:
            return self._seed
        return int((read_json(self.paths.p("state", "platform.json"), {}) or {}).get("seed", DEFAULT_SEED))

    def rng(self, *keys) -> random.Random:
        return random.Random(f"{self.seed}:" + ":".join(str(k) for k in keys))

    def now(self) -> datetime:
        return self.clock.now()

    def now_iso(self) -> str:
        return self.clock.now_iso()
