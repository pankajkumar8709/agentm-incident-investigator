"""Config loading. Single source: config/agent.yaml (+ optional override dict)."""
from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "config" / "agent.yaml"
PROMPTS_DIR = REPO_ROOT / "prompts"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config(dict):
    """Dict with attribute-free dotted access helper."""

    def get_path(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def digest(self) -> str:
        return hashlib.sha256(repr(sorted(self.items(), key=lambda kv: kv[0])).encode()).hexdigest()[:16]


def load_config(overrides: dict | None = None, path: Path | None = None) -> Config:
    with open(path or CONFIG_PATH, "r", encoding="utf-8") as f:
        base = yaml.safe_load(f)
    return Config(_merge(base, overrides or {}))


def load_env() -> None:
    """Load GROQ_API_KEY etc. from repo-root .env (never printed)."""
    try:
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")
    except Exception:  # pragma: no cover
        pass


def platform_dir(cfg: Config, explicit: str | os.PathLike | None = None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    env = os.environ.get(cfg.get_path("paths.platform_data_dir_env", "PLATFORM_DATA_DIR"))
    return Path(env or cfg.get_path("paths.platform_data_default", "./platform_data")).resolve()
