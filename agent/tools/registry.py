"""Tool registry: explicit allow-list, guarded execution, masking, injection sanitising, truncation, audit."""
from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from pydantic import ValidationError

from ..safety.guard import AuditLog, WriteBlocked
from ..safety.injection import InjectionFinding, record_flags, sanitize_obj
from ..safety.masking import Masker
from ..safety.stats import STATS
from ..schemas import ToolResult
from ..timeutil import now_iso
from .base import BaseTool, ToolContext
from .impl import ALL_TOOL_CLASSES

ALLOWED_TOOL_NAMES = frozenset({
    "query_logs", "get_metrics", "get_pipeline_runs", "run_sql_select", "describe_schema", "schema_diff",
    "get_config_history", "git_log", "git_diff", "get_iam_events", "get_service_status", "get_lineage",
    "search_past_incidents", "compare_baseline", "get_alert_context", "search_tickets", "profile_column",
})


_CATALOGUE_NOISE = frozenset({"until", "include_iam_state", "include_quotas", "baseline_hours", "window_start", "window_end", "minutes", "depth",
                             "top_n", "sample_rows", "trace_upstream", "base_ref", "run_id"})   # optional tuning args: still accepted, not advertised in prompts


@dataclass
class CallOutcome:
    tool: str
    args: dict
    result: ToolResult
    flagged: bool = False
    findings: list[InjectionFinding] = field(default_factory=list)
    blocked: bool = False
    invalid: bool = False
    duration_s: float = 0.0
    event_ts_hint: str = ""


def _clip_strings(o: Any, n: int) -> tuple[Any, bool]:
    changed = False

    def walk(x: Any) -> Any:
        nonlocal changed
        if isinstance(x, str):
            if len(x) > n:
                changed = True
                return x[:n] + "…[truncated]"
            return x
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x

    return walk(o), changed


def shrink(data: Any, max_chars: int, str_max: int = 700) -> tuple[Any, bool]:
    """Bound a JSON-like payload: clip long strings, then shorten the longest list until it fits.

    A shortened list keeps its head AND its tail: lists are often chronological, so the newest items (usually the ones that
    matter for an incident) must survive as well as the oldest. Items are dropped from the middle."""
    d, changed = _clip_strings(copy.deepcopy(data), str_max)
    for _ in range(40):
        s = json.dumps(d, default=str)
        if len(s) <= max_chars:
            return d, changed
        best: Optional[tuple[list, int]] = None

        def find(x: Any) -> None:
            nonlocal best
            if isinstance(x, list):
                if len(x) > 2 and (best is None or len(x) > len(best[0])):
                    best = (x, len(x))
                for v in x:
                    find(v)
            elif isinstance(x, dict):
                for v in x.values():
                    find(v)

        find(d)
        if best is None:
            d, _ = _clip_strings(d, max(80, str_max // 3))
            s = json.dumps(d, default=str)
            if len(s) > max_chars:
                return {"_truncated_json": s[:max_chars]}, True
            return d, True
        lst = best[0]
        keep = max(2, len(lst) // 2)
        head = (keep + 1) // 2
        del lst[head:len(lst) - (keep - head)]
        changed = True
    return d, True


class ToolRegistry:
    def __init__(self, ctx: ToolContext, run_dir: Path, audit: AuditLog, masker: Masker, cfg: dict,
                 extra_tools: Optional[list[type[BaseTool]]] = None):
        self.ctx, self.run_dir, self.audit, self.masker, self.cfg = ctx, run_dir, audit, masker, cfg
        self._tools: dict[str, BaseTool] = {}
        self.counts: dict[str, int] = {}
        self.blocked_calls = 0
        for cls in ALL_TOOL_CLASSES + list(extra_tools or []):
            self.register(cls(ctx), extra=cls in (extra_tools or []))

    def register(self, tool: BaseTool, extra: bool = False) -> None:
        if getattr(tool, "read_only", False) is not True:
            raise WriteBlocked("registry", f"tool {tool.name} is not declared read_only")
        if tool.name not in ALLOWED_TOOL_NAMES and not extra:
            raise WriteBlocked("registry", f"tool {tool.name} is not in the allow-list")
        self._tools[tool.name] = tool

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    def _hints(self) -> dict:
        if getattr(self, "_hint_cache", None) is None:
            h: dict = {}
            try:
                ad = self.ctx.adapters
                h["query_logs"] = {"component values": ad.logs.components()}
                h["get_metrics"] = {"name values": ad.metrics.names()}
                h["git_log"] = {"repo values": [k for k, g in ad.git.items() if g.available()]}
            except Exception:
                pass
            self._hint_cache = h
        return self._hint_cache

    def catalogue(self) -> list[dict]:
        out = []
        for t in self._tools.values():
            props = t.args_model.model_json_schema().get("properties", {})
            args = {k: (v.get("type") or v.get("anyOf", [{}])[0].get("type", "any")) + (f" - {v['description']}" if v.get("description") else "")
                    for k, v in props.items()}
            entry = {"name": t.name, "description": t.description, "args": args}
            if t.name in self._hints():
                entry["hints"] = self._hints()[t.name]
            out.append(entry)
        return out

    def compact_catalogue(self) -> list[str]:
        """One short string per tool: name(arg,...) plus value hints. Used in prompts to save tokens."""
        out = []
        for t in self._tools.values():
            props = [k for k in t.args_model.model_json_schema().get("properties", {}) if k not in _CATALOGUE_NOISE]
            h = self._hints().get(t.name)
            out.append(f"{t.name}({','.join(props)})" + (f" {json.dumps(h, separators=(',', ':'))}" if h else ""))
        return out

    def total_calls(self) -> int:
        return sum(self.counts.values())

    # ------------------------------------------------------------------
    def call(self, name: str, args: dict | None, ref_id: str) -> CallOutcome:
        args = dict(args or {})
        masked_args = self.masker.mask(args)
        t0 = time.time()
        if name not in self._tools:
            self.blocked_calls += 1
            STATS.inc("writes_blocked")
            self.audit.record({"event": "write_blocked", "kind": "tool_not_allowed", "tool": name, "args": masked_args})
            return CallOutcome(name, masked_args, ToolResult(ok=False, summary=f"BLOCKED: tool '{name}' is not in the read-only allow-list.",
                                                             source="guard"), blocked=True)
        tool = self._tools[name]
        try:
            parsed = tool.args_model(**args)
        except ValidationError as e:
            msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())[:300]
            self.audit.record({"event": "invalid_args", "tool": name, "args": masked_args, "error": msg})
            return CallOutcome(name, masked_args, ToolResult(ok=False, summary=f"invalid arguments for {name}: {msg}", source="guard"),
                               invalid=True)
        self.counts[name] = self.counts.get(name, 0) + 1
        STATS.inc("tool_calls")
        args_hash = hashlib.sha256(json.dumps(masked_args, sort_keys=True, default=str).encode()).hexdigest()[:12]
        self.audit.record({"event": "tool_call", "tool": name, "args": masked_args, "args_hash": args_hash, "ref": ref_id})
        blocked = False
        try:
            res = tool.run(parsed)
        except WriteBlocked as e:
            blocked = True
            self.blocked_calls += 1
            res = ToolResult(ok=False, summary=f"BLOCKED by read-only guard: {e.reason}", source="guard")
        except Exception as e:  # tool/adapter failure is information, not a crash
            res = ToolResult(ok=False, summary=f"tool error: {type(e).__name__}: {str(e)[:240]}", source=f"tool:{name}")
        dur = round(time.time() - t0, 3)

        ev = self.cfg.get("evidence", {})
        repl = self.cfg.get("safety", {}).get("injection_replacement", "[REDACTED: instruction-like text removed]")
        # 1) mask everything, 2) persist the full masked snippet, 3) sanitize injection text for the LLM view
        data_m = self.masker.mask(res.data)
        summary_m = self.masker.mask_text(res.summary)
        raw_rel = f"evidence/{ref_id}.json"
        raw_path = self.run_dir / raw_rel
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        with open(raw_path, "w", encoding="utf-8") as f:
            json.dump({"id": ref_id, "tool": name, "args": masked_args, "retrieved_at": now_iso(), "ok": res.ok,
                       "summary": summary_m, "source": res.source, "data": data_m}, f, indent=1, default=str)
        data_s, f1 = sanitize_obj(data_m, repl)
        summary_s, f2 = sanitize_obj(summary_m, repl)
        findings = f1 + f2
        record_flags(findings)
        data_t, trunc = shrink(data_s, ev.get("data_max_chars", 6000))
        out = ToolResult(ok=res.ok, summary=summary_s[: ev.get("summary_max_chars", 600)], data=data_t, source=res.source,
                         raw_ref=raw_rel, truncated=trunc)
        self.audit.record({"event": "tool_result", "tool": name, "ok": out.ok, "ref": ref_id, "flagged": bool(findings),
                           "blocked": blocked, "duration_s": dur})
        return CallOutcome(name, masked_args, out, flagged=bool(findings), findings=findings, blocked=blocked, duration_s=dur)
