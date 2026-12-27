"""Versioned prompt files in prompts/. Hashes are recorded in usage.json."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .config import PROMPTS_DIR

_USED: dict[str, str] = {}


def load_prompt(name: str) -> str:
    path = PROMPTS_DIR / name
    text = path.read_text(encoding="utf-8")
    _USED[name] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return text


def render(template: str, **vars: object) -> str:
    def sub(m: re.Match) -> str:
        v = vars.get(m.group(1), "")
        return v if isinstance(v, str) else str(v)
    return re.sub(r"\{\{(\w+)\}\}", sub, template)


def prompt_hashes() -> dict[str, str]:
    for p in PROMPTS_DIR.glob("*.txt"):
        _USED.setdefault(p.name, hashlib.sha256(p.read_text(encoding="utf-8").encode("utf-8")).hexdigest())   # same as load_prompt: LF-normalised, platform independent
    return dict(sorted(_USED.items()))
