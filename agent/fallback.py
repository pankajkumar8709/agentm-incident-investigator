"""Deterministic draft diagnosis built from collected evidence only (no LLM).

Used when every model in the chain is out of quota or the wall-clock deadline passed. The verdict is always
insufficient_evidence and missing_evidence says why; the chain cites real evidence so a reader can still see what was found.
"""
from __future__ import annotations

import re

from .llm.outputs import ChainItem, DiagnoseOut, RC
from .origin import mechanism_domain, reconcile_domain
from .run import Run

_ERR = re.compile(r"error|exception|denied|failed|not found|missing|does not have", re.I)


def budget_reason(run: Run) -> str:
    if run.time_left() <= 0:
        return f"LLM budget cut: per-run deadline of {run.cfg.get('run', {}).get('deadline_s')} s reached; analysis finished deterministically"
    if run.llm_exhausted:
        ex = ", ".join(f"{m}" for m in run.llm.exhausted) or "configured models"
        return f"LLM budget cut: quota exhausted on {ex}; analysis finished deterministically from collected evidence"
    return "diagnosis model unavailable (LLM error); evidence was collected but not synthesised"


_RUNTIME = {"query_logs", "get_pipeline_runs", "get_iam_events", "get_service_status"}


def best_effort_domain(run: Run) -> tuple[str, str]:
    """Domain for an unsynthesised report: sweep signatures + triage + the same mechanism rules diagnose uses."""
    ok = [e for e in run.evidence if run.ev_meta[e.id]["ok"] and e.tool not in ("get_alert_context", "get_lineage", "search_past_incidents")]
    text = " ".join(run.ev_meta[e.id].get("digest") or e.summary for e in ok)
    scores = {c: s for c, s in run.playbooks.score_text(text, keywords=False).items() if c != "other" and s >= 1.0}
    top = next(iter(scores), None)
    tri = run.triage.get("domain")
    if tri and tri not in ("other", "infra_config"):
        domain, basis = tri, "triage"
    elif top:   # triage fell into a catch-all class: a specific sweep signature (429, RESOURCE_EXHAUSTED, ...) is the better guess
        domain, basis = top, "sweep signatures" + (f" (triage said {tri})" if tri and tri != top else "")
    else:
        domain, basis = (tri or "other"), ("triage" if tri else "no signal")
    runtime = [(e.tool, run.ev_data.get(e.id)) for e in ok if e.tool in _RUNTIME]
    d2, why = reconcile_domain(domain, runtime, run.hints, [(e.tool, run.ev_data.get(e.id)) for e in ok])
    if not why:
        d2, why = mechanism_domain(domain, runtime, [(e.tool, run.ev_data.get(e.id)) for e in ok])
    if why and d2 in run.playbooks.classes():
        return d2, f"{basis}, then {why}"
    return domain, basis + (f"; top sweep signature: {top}" if top and top != domain else "")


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
    domain, basis = best_effort_domain(run)
    comp = run.known().get("component", "")
    summary = (f"Evidence was collected but not synthesised into a root cause. Best-effort classification (unverified): {domain}"
               f" (basis: {basis}).")
    if chain:
        summary += " Strongest collected findings: " + " | ".join(c.statement[:120] for c in chain[:2])
    if run.local.available():   # optional local model: compaction only, unverified, never changes verdict/domain/chain
        dg = "\n".join(f"[{e.id}] {run.ev_meta[e.id].get('digest') or e.summary}" for e in run.evidence if run.ev_meta[e.id]["ok"])
        s = run.local.summarize(dg)
        if s:
            summary += f" Unverified local-model ({run.local.model}) digest of the collected evidence: {s}"
    return DiagnoseOut(
        verdict="insufficient_evidence", domain=domain, severity=run.triage.get("severity", "medium"),
        root_cause=RC(summary=summary, component=comp, self_confidence=0.0),
        causal_chain=chain, missing_evidence=[reason, f"domain '{domain}' is a best-effort classification from sweep evidence ({basis}), not verified by LLM reasoning",
                          "LLM synthesis of the collected evidence (rerun when quota/time is available)"])
