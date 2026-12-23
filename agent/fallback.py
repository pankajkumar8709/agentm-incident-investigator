"""Deterministic draft diagnosis built from collected evidence only (no LLM).

Used when every model in the chain is out of quota or the wall-clock deadline passed. The verdict is always
insufficient_evidence and missing_evidence says why; the chain cites real evidence so a reader can still see what was found.
"""
from __future__ import annotations

import re

from .llm.outputs import ChainItem, DiagnoseOut, RC
from .run import Run

_ERR = re.compile(r"error|exception|denied|failed|not found|missing|does not have", re.I)


def budget_reason(run: Run) -> str:
    if run.time_left() <= 0:
        return f"LLM budget cut: per-run deadline of {run.cfg.get('run', {}).get('deadline_s')} s reached; analysis finished deterministically"
    if run.llm_exhausted:
        ex = ", ".join(f"{m}" for m in run.llm.exhausted) or "configured models"
        return f"LLM budget cut: quota exhausted on {ex}; analysis finished deterministically from collected evidence"
    return "diagnosis model unavailable (LLM error); evidence was collected but not synthesised"


def deterministic_draft(run: Run, reason: str = "") -> DiagnoseOut:
    reason = reason or budget_reason(run)
    chain: list[ChainItem] = []
    pick = [("get_pipeline_runs", "failing task run"), ("query_logs", "log error"), ("git_diff", "recent change"),
            ("get_iam_events", "audit events"), ("get_service_status", "service status")]
    for tool, label in pick:
        for e in run.evidence:
            dg = run.ev_meta[e.id].get("digest") or e.summary
            if e.tool == tool and run.ev_meta[e.id]["ok"] and (_ERR.search(dg) or tool == "git_diff"):
                chain.append(ChainItem(step=len(chain) + 1, statement=f"{label}: {dg[:230]}", evidence_ids=[e.id]))
                break
    text = " ".join(run.ev_meta[e.id].get("digest", "") for e in run.evidence)
    scores = run.playbooks.score_text(text, keywords=False)
    domain = next((c for c in scores if c != "other"), run.triage.get("domain", "other"))
    comp = run.known().get("component", "")
    summary = "Evidence was collected but not synthesised into a root cause."
    if run.local.available():   # optional local model: compaction only, unverified, never changes verdict/domain/chain
        dg = "\n".join(f"[{e.id}] {run.ev_meta[e.id].get('digest') or e.summary}" for e in run.evidence if run.ev_meta[e.id]["ok"])
        s = run.local.summarize(dg)
        if s:
            summary += f" Unverified local-model ({run.local.model}) digest of the collected evidence: {s}"
    return DiagnoseOut(
        verdict="insufficient_evidence", domain=domain, severity=run.triage.get("severity", "medium"),
        root_cause=RC(summary=summary, component=comp, self_confidence=0.0),
        causal_chain=chain, missing_evidence=[reason, "LLM synthesis of the collected evidence (rerun when quota/time is available)"])
