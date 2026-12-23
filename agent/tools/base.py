"""Tool interface (CONTRACTS.md section 3)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional, Protocol

from pydantic import BaseModel

from ..schemas import ToolResult
from ..timeutil import iso, parse_ts, shift

__all__ = ["ToolResult", "Tool", "ToolContext", "BaseTool"]


@dataclass
class ToolContext:
    adapters: Any                       # PlatformAdapters
    cfg: dict
    alert_ts: str = ""
    window_start: str = ""
    window_end: str = ""
    alert: Optional[dict] = None

    def default_since(self) -> str:
        base = self.window_start or self.alert_ts
        hrs = self.cfg.get("evidence", {}).get("default_lookback_hours", 6)
        return shift(base, hours=-hrs) if base else ""

    def since(self, v: Optional[str]) -> Optional[str]:
        return v or self.default_since() or None

    def limit(self, v: Optional[int], default: int = 30) -> int:
        cap = self.cfg.get("evidence", {}).get("max_rows", 200)
        return max(1, min(int(v or default), cap))


class Tool(Protocol):
    name: str
    description: str
    args_model: type[BaseModel]
    read_only: Literal[True]

    def run(self, args: BaseModel) -> ToolResult: ...


class BaseTool:
    name = ""
    description = ""
    args_model: type[BaseModel] = BaseModel
    read_only: Literal[True] = True

    def __init__(self, ctx: ToolContext):
        self.ctx = ctx

    def run(self, args: BaseModel) -> ToolResult:  # pragma: no cover - abstract
        raise NotImplementedError

    @staticmethod
    def result(ok: bool, summary: str, data: Any, source: str) -> ToolResult:
        return ToolResult(ok=ok, summary=summary[:600], data=data, source=source, raw_ref="")
