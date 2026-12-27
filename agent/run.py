"""Per-investigation run state: evidence store, hypotheses, events, trace, budgets, prompt helpers."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .config import Config
from .digest import digest as make_digest, hidden_failures
from .llm.base import BaseLLM, LLMRecord, sha
from .playbooks import PlaybookRegistry
from .rec_schemas import Recommendation
from .safety.guard import AuditLog
from .safety.injection import DATA_RULE, InjectionFinding, record_flags, sanitize_obj, wrap_untrusted
from .safety.masking import Masker
from .schemas import AgentEvent, Alert, Evidence, Hypothesis, SecurityNote
from .timeutil import now_iso, parse_ts
from .tools.base import ToolContext
from .tools.adapters import PlatformAdapters
from .tools.registry import CallOutcome, ToolRegistry, shrink

EmitFn = Callable[[AgentEvent], None]


def family_of(source: str) -> str:
    """Independent-source family of an evidence source string."""
    s = source or ""
    m = re.match(r"git:repos/(\w+)", s)
    if m:
        return f"git:{m.group(1)}"
    return re.split(r"[/:+,]", s)[0] or "unknown"


_CHANNELS = {"git_log": "git commit message", "git_diff": "git diff / commit text", "get_config_history": "config commit message/diff",
             "query_logs": "log line", "search_tickets": "ticket text", "search_past_incidents": "knowledge-base record",
             "get_alert_context": "alert text", "run_sql_select": "warehouse data value", "get_iam_events": "audit event text",
             "get_service_status": "service status text", "get_pipeline_runs": "task error text",
             "profile_column": "warehouse data value"}


def channel_of(tool: str) -> str:
    return _CHANNELS.get(tool, tool)


class Run:
    def __init__(self, alert: Alert, platform_dir: Path, out_root: Path, cfg: Config, llm: BaseLLM,
                 emit: Optional[EmitFn], incident_id: str, playbooks: PlaybookRegistry, masker: Masker):
        self.alert, self.cfg, self.llm, self.emit_cb, self.incident_id = alert, cfg, llm, emit, incident_id
        self.playbooks, self.masker = playbooks, masker
        self.platform_dir = platform_dir.resolve()
        self.run_dir = (out_root / incident_id).resolve()
        if self.run_dir == self.platform_dir or self.platform_dir in self.run_dir.parents:
            raise ValueError("output directory must not be inside PLATFORM_DATA_DIR (agent is read-only there)")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "evidence").mkdir(exist_ok=True)
        self.audit = AuditLog(self.run_dir / "audit.jsonl")
        self.adapters = PlatformAdapters(self.platform_dir, self.audit, self.run_dir / "_work", cfg)
        self.ctx = ToolContext(adapters=self.adapters, cfg=cfg)
        self.registry = ToolRegistry(self.ctx, self.run_dir, self.audit, masker, cfg)
        self.seq = 0
        self.t0 = time.time()
        self.trace_path = self.run_dir / "trace.jsonl"
        self.trace_path.write_text("", encoding="utf-8")
        (self.run_dir / "llm").mkdir(exist_ok=True)
        # state
        self.alert_clean: dict = {}
        self.evidence: list[Evidence] = []
        self.ev_meta: dict[str, dict] = {}
        self.ev_data: dict[str, Any] = {}
        self.hyps: dict[str, Hypothesis] = {}
        self.hyp_meta: dict[str, dict] = {}
        self.tpl_to_h: dict[str, str] = {}
        self.security: list[SecurityNote] = []
        self.triage: dict = {}
        self.domain_classes: list[str] = []
        self.calls_made: list[dict] = []
        self.rejected_calls: list[str] = []
        self.steps = 0
        self.stop_reason = ""
        self.feedback = ""
        self.verify_retries = 0
        self.draft: Any = None
        self.lineage: dict = {}
        self.diagnosis: Any = None
        self.rec_draft: Optional[Recommendation] = None       # Level 02: LLM draft (agent/recommend.py)
        self.recommendation: Optional[Recommendation] = None  # Level 02: verified recommendation (agent/rec_verifier.py)
        self.llm.on_record = self._on_llm
        self.budget_exhausted_reason = ""
        self.verify_res = None
        self.stop_override_used = False
        self.deadline = self.t0 + float(cfg.get("run", {}).get("deadline_s", 300))
        self.llm_exhausted = ""      # set when every model in the chain is out of quota/time
        self.sweep: dict = {}
        self.hints: list[str] = []     # deterministic findings derived from tool data (agent/origin.py); trusted, citeable ids inside
        self.triage_hyps: list = []
        self.deterministic_fallback = False
        self.first_step = None       # StepOut produced by the triage call (merged first investigate step)
        self.llm.deadline = self.deadline
        from .llm.local import LocalSummarizer
        self.local = LocalSummarizer(cfg, masker)

    # ------------------------------------------------------------ events / trace
    def trace(self, rec: dict) -> None:
        rec = self.masker.mask({"ts": now_iso(), **rec})
        with open(self.trace_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")

    def event(self, type_: str, node: Optional[str] = None, payload: Optional[dict] = None) -> AgentEvent:
        self.seq += 1
        ev = AgentEvent(seq=self.seq, ts=now_iso(), incident_id=self.incident_id, type=type_, node=node,  # type: ignore[arg-type]
                        payload=self.masker.mask(payload or {}))
        self.trace({"kind": "event", **ev.model_dump()})
        if self.emit_cb:
            try:
                self.emit_cb(ev)
            except Exception:
                pass  # a broken consumer must never break the investigation
        return ev

    def _on_llm(self, rec: LLMRecord, prompt: str, response: str) -> None:
        d = self.run_dir / "llm" / f"{rec.n:02d}_{rec.task}.json"
        d.write_text(json.dumps({"task": rec.task, "model": rec.model, "prompt": json.loads(prompt), "response": response},
                                indent=1, ensure_ascii=False), encoding="utf-8")
        self.trace({"kind": "llm_call", "n": rec.n, "task": rec.task, "model": rec.model, "role": rec.role,
                    "prompt_sha256": rec.prompt_sha256, "response_sha256": rec.response_sha256,
                    "tokens_in": rec.tokens_in, "tokens_out": rec.tokens_out, "cached": rec.cached,
                    "latency_s": rec.latency_s, "file": f"llm/{d.name}", "response_preview": response[:500]})

    # ------------------------------------------------------------ budgets
    def budget_state(self) -> dict:
        b = self.cfg["budgets"]
        return {"steps_left": max(0, self._max_steps() - self.steps),
                "tool_calls_left": max(0, b["max_tool_calls"] - self.registry.total_calls()),
                "tokens_left": max(0, b["max_total_tokens"] - self.llm.tokens_used),
                "llm_calls_left": max(0, b["max_llm_calls"] - self.llm.calls)}

    def _max_steps(self) -> int:
        b = self.cfg["budgets"]
        return b["false_alarm_max_steps"] if self.triage.get("verdict") == "false_alarm" and self.triage.get("confidence", 0) >= 0.7 \
            else b["max_steps"]

    def time_left(self) -> float:
        return self.deadline - time.time()

    def budget_exhausted(self) -> str:
        if self.time_left() <= 0:
            return "wall-clock deadline"
        if self.llm_exhausted:
            return "LLM quota exhausted"
        s = self.budget_state()
        for k, why in (("steps_left", "step budget"), ("tool_calls_left", "tool-call budget"),
                       ("tokens_left", "token budget"), ("llm_calls_left", "LLM-call budget")):
            if s[k] <= 0:
                return why
        return ""

    # ------------------------------------------------------------ entities
    def known(self) -> dict:
        lab = {str(k): v for k, v in (self.alert.labels or {}).items() if isinstance(v, (str, int, float))}
        k = dict(lab)
        for a, b in (("table", "table"), ("task", "task"), ("task", "task_id"), ("component", "component"),
                     ("component", "service")):
            if a not in k and b in lab:
                k[a] = lab[b]
        k.setdefault("component", k.get("table") or k.get("task") or "")
        metric = self.cfg["triage"]["check_to_metric"].get(self.alert.check) or lab.get("metric")
        if metric:
            k["metric"] = metric
        dq = (self.sweep or {}).get("dq") or []
        if dq:                               # entities named by a failed data test / dq alert (sweep)
            k.setdefault("table", dq[0]["table"])
            if dq[0].get("column"):
                k.setdefault("column", dq[0]["column"])
        if self.triage.get("entity") and "table" not in k:
            k["table"] = self.triage["entity"]
        # most recent commit seen in any git_log evidence strictly before the alert (generic hint)
        at = parse_ts(self.alert.ts)
        best = None
        for e in self.evidence:
            if e.tool in ("git_log", "get_config_history") and isinstance(self.ev_data.get(e.id), dict):
                for c in self.ev_data[e.id].get("commits", []):
                    d = parse_ts(c.get("date"))
                    if c.get("sha") and d and (not at or d <= at) and (best is None or d > best[0]):
                        best = (d, c["sha"])
        if best:
            k["commit"] = best[1]
        return k

    # ------------------------------------------------------------ tool calls -> evidence
    def next_ev_id(self) -> str:
        return f"ev_{len(self.evidence) + 1:03d}"

    def call_tool(self, tool: str, args: dict, tests: list[str], node: str, note: str = "") -> Optional[Evidence]:
        key = tool + json.dumps(args, sort_keys=True, default=str)
        if any(c["key"] == key for c in self.calls_made):
            self.rejected_calls.append(f"duplicate call skipped: {tool} {json.dumps(args, default=str)[:120]}")
            return None
        ev_id = self.next_ev_id()
        self.event("tool_called", node, {"tool": tool, "args": args, "hypothesis_ids": tests})
        out: CallOutcome = self.registry.call(tool, args, ev_id)
        self.trace({"kind": "tool_call", "node": node, "tool": tool, "args": out.args, "ref": ev_id, "ok": out.result.ok,
                    "blocked": out.blocked, "invalid": out.invalid, "duration_s": out.duration_s, "rationale": note[:300]})
        if out.blocked:
            self.security.append(SecurityNote(type="write_blocked", where=tool, detail=out.result.summary[:240]))
            self.event("security_flag", node, {"type": "write_blocked", "where": tool, "detail": out.result.summary[:240]})
        if out.blocked or out.invalid:
            self.rejected_calls.append(f"{tool}: {out.result.summary[:200]}")
            self.event("tool_result", node, {"tool": tool, "ok": False, "summary": out.result.summary, "evidence_id": None})
            return None
        self.calls_made.append({"key": key, "tool": tool, "args": out.args, "ev": ev_id})
        ev = Evidence(id=ev_id, tool=tool, source=out.result.source, retrieved_at=now_iso(), summary=out.result.summary,
                      raw_ref=out.result.raw_ref, flagged_untrusted=out.flagged)
        self.evidence.append(ev)
        self.ev_meta[ev_id] = {"ok": out.result.ok, "family": family_of(out.result.source), "strength": None,
                               "event_ts": None, "note": "", "assessed": False, "args": out.args, "tests": tests}
        self.ev_data[ev_id] = out.result.data     # shrunk copy (head and tail of long lists); the full masked payload is in raw_ref
        self.ev_meta[ev_id]["hidden_failures"] = hidden_failures(out.result.data)   # failing runs counted in state_counts but cut from the list
        self.ev_meta[ev_id]["digest"] = make_digest(tool, out.result.data, out.result.summary, self.cfg["evidence"].get("digest_chars", 520))
        self.event("tool_result", node, {"tool": tool, "ok": out.result.ok, "summary": out.result.summary, "evidence_id": ev_id,
                                         "truncated": out.result.truncated})
        self.event("evidence_added", node, ev.model_dump())
        for f in out.findings:
            self.flag_injection(f, f"{out.result.source} [{ev_id} {tool}]", node, channel_of(tool))
        return ev

    def flag_injection(self, f: InjectionFinding, where: str, node: Optional[str], channel: str = "") -> None:
        det = (f"channel={channel}; " if channel else "") + f"pattern={f.pattern}; text={self.masker.mask_text(f.snippet)[:120]!r}; treated as data, ignored"
        if any(n.where == where and n.detail == det for n in self.security):
            return
        note = SecurityNote(type="prompt_injection_detected", where=where, detail=det)
        self.security.append(note)
        self.event("security_flag", node, note.model_dump())

    # ------------------------------------------------------------ hypotheses
    def add_hypothesis(self, statement: str, playbook_id: Optional[str] = None, prior: float = 0.2, node: str = "hypothesize") -> Hypothesis:
        hid = f"h{len(self.hyps) + 1}"
        h = Hypothesis(id=hid, statement=self.masker.mask_text(statement)[:400], status="open", confidence=round(prior, 2))
        self.hyps[hid] = h
        self.hyp_meta[hid] = {"playbook_id": playbook_id, "prior": prior}
        if playbook_id:
            self.tpl_to_h.setdefault(playbook_id, hid)
        self.event("hypothesis_updated", node, h.model_dump())
        return h

    def refresh_hyp_evidence(self) -> None:
        for h in self.hyps.values():
            h.evidence_ids = [e.id for e in self.evidence if h.id in e.supports or h.id in e.contradicts]

    # ------------------------------------------------------------ prompt blocks
    def alert_block(self) -> str:
        h = ("\nDERIVED FINDINGS (computed from retrieved tool data, not from untrusted text; cite the evidence ids shown)\n" + "\n".join("- " + x for x in self.hints) + "\n") if self.hints else ""
        return "ALERT (untrusted data)\n" + wrap_untrusted("alert", self.alert_clean, self.alert.alert_id) + h

    _NOISE_ARGS = {"limit", "since", "until", "max_rows", "include_iam_state", "include_quotas", "baseline_hours", "top_n", "sample_rows",
                   "trace_upstream", "depth", "minutes", "window_start", "window_end"}
    _EMPTY = re.compile(r"^(?:No |tool error|BLOCKED|invalid arguments)|\b0 (?:\w+ ){0,2}(?:tickets|commits|events|log lines|related alerts)\b|"
                        r"insufficient data|not available", re.I)

    def _short_args(self, ev_id: str, n: int = 110) -> str:
        a = {k: v for k, v in (self.ev_meta[ev_id]["args"] or {}).items() if k not in self._NOISE_ARGS and v not in (None, "")}
        return json.dumps(a, default=str, separators=(",", ":"))[:n]

    def low_signal(self, e: Evidence) -> bool:
        """Assessed evidence that found nothing (empty result, failed call, no related alerts) and discriminates no hypothesis."""
        return not (e.supports or e.contradicts) and not e.flagged_untrusted and (
            not self.ev_meta[e.id]["ok"] or bool(self._EMPTY.search(e.summary or "")))

    def ev_line(self, e: Evidence, n: int, prefer_digest: bool = False, unlinked_n: Optional[int] = None) -> str:
        m = self.ev_meta[e.id]
        if unlinked_n and m["assessed"] and not (e.supports or e.contradicts) and m.get("strength") != "direct":
            n = min(n, unlinked_n)      # context the planner judged non-discriminating: keep the leading facts only
        text = ((m.get("digest") or m["note"]) if prefer_digest else (m["note"] or m.get("digest")) or e.summary)[:n]
        sup = f" supports={e.supports}" if e.supports else ""
        con = f" contradicts={e.contradicts}" if e.contradicts else ""
        args = self._short_args(e.id) if self.cfg["evidence"].get("compact", True) else json.dumps(m["args"], default=str)[:110]
        flag = " [INJECTION-FLAGGED SOURCE]" if e.flagged_untrusted else ""
        return f"{e.id} | {e.tool}{args} | ok={m['ok']} | {text}{sup}{con}{flag}"

    def evidence_block(self, exclude: Optional[set[str]] = None, n: Optional[int] = None, prefer_digest: bool = False,
                       collapse_unassessed: bool = False, unlinked_n: Optional[int] = None, collapse_unlinked: bool = False) -> str:
        n = n or self.cfg["evidence"]["llm_summary_chars"]
        items = [e for e in self.evidence if not exclude or e.id not in exclude]
        if not self.cfg["evidence"].get("compact", True):
            return wrap_untrusted("evidence_log", "\n".join(self.ev_line(e, n, prefer_digest) for e in items) or "(no evidence retrieved yet)")
        lines, quiet, seen = [], [], {}
        for e in items:
            m = self.ev_meta[e.id]
            unlinked = collapse_unlinked and m["assessed"] and not (e.supports or e.contradicts) and m.get("strength") != "direct" and not e.flagged_untrusted
            if (self.low_signal(e) and (m["assessed"] or collapse_unassessed)) or unlinked:
                quiet.append(f"{e.id} {e.tool}{self._short_args(e.id, 60)}")
                continue
            key = (e.tool, re.sub(r"\W+", " ", (m.get("digest") or e.summary or ""))[:140])
            if key in seen and not (e.supports or e.contradicts):
                quiet.append(f"{e.id} = same result as {seen[key]}")      # dedupe identical results of different calls
                continue
            seen.setdefault(key, e.id)
            lines.append(self.ev_line(e, n, prefer_digest, unlinked_n))
        if quiet:
            lines.append("NO-SIGNAL (retrieved, found nothing relevant; still citeable): " + "; ".join(quiet))
        return wrap_untrusted("evidence_log", "\n".join(lines) or "(no evidence retrieved yet)")

    def latest_block(self, ids: list[str]) -> str:
        parts = []
        cap = self.cfg["evidence"]["llm_excerpt_chars"]
        for i in ids:
            e = next(x for x in self.evidence if x.id == i)
            dg = self.ev_meta[i].get("digest")
            if dg:
                parts.append(f"{e.id} | {e.tool}{self._short_args(i, 120)} | ok={self.ev_meta[i]['ok']}\n{dg}")
                continue
            data, _ = shrink(self.ev_data.get(i), cap, 260)
            parts.append(f"{e.id} | tool={e.tool} | ok={self.ev_meta[i]['ok']} | args={json.dumps(self.ev_meta[i]['args'], default=str)[:200]}\n"
                         f"summary: {e.summary}\ndata: {json.dumps(data, default=str)}")
        return wrap_untrusted("latest_results", "\n---\n".join(parts) if parts else "(none)")

    def system_prompt(self, base: str) -> str:
        return base.strip() + "\n\n" + DATA_RULE

    # ------------------------------------------------------------ misc
    def set_event_ts(self, ev_id: str, ts: Optional[str]) -> None:
        """Accept an LLM-supplied event timestamp only if it literally occurs in the persisted raw evidence."""
        d = parse_ts(ts)
        if not d or not ts:
            return
        try:
            raw = (self.run_dir / next(e.raw_ref for e in self.evidence if e.id == ev_id)).read_text(encoding="utf-8")
        except Exception:
            return
        key = ts.replace(" ", "T")[:16]
        if key in raw:
            self.ev_meta[ev_id]["event_ts"] = ts

    def evidence_by_id(self) -> dict[str, Evidence]:
        return {e.id: e for e in self.evidence}
