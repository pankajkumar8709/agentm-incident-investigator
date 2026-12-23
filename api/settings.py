"""Runtime settings, resolved from the environment on every app creation (tests override via env)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


@dataclass(frozen=True)
class Settings:
    platform_dir: Path
    runs_dir: Path
    eval_results: Path
    max_concurrent: int
    agent_llm: str | None          # None -> agent config (groq); "fake" -> FakeLLM
    cors_origins: tuple[str, ...]
    heartbeat_s: float
    poll_s: float

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ
        plat = Path(env.get("PLATFORM_DATA_DIR") or PROJECT_ROOT / "platform_data").resolve()
        runs = Path(env.get("API_RUNS_DIR") or PROJECT_ROOT / "runs").resolve()
        return cls(
            platform_dir=plat,
            runs_dir=runs,
            eval_results=Path(env.get("API_EVAL_RESULTS") or PROJECT_ROOT / "eval" / "results" / "latest.json").resolve(),
            max_concurrent=max(1, int(env.get("API_MAX_CONCURRENT", "2"))),
            agent_llm=(env.get("AGENT_LLM") or "").strip().lower() or None,
            cors_origins=tuple(o.strip() for o in env.get("API_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()),
            heartbeat_s=float(env.get("API_HEARTBEAT_S", "10")),
            poll_s=float(env.get("API_POLL_S", "0.1")),
        )
