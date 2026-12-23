"""Assemble Diagnosis, write diagnosis.json / report.md / usage.json (trace.jsonl is streamed during the run)."""
from __future__ import annotations

import json
import platform
import sys
import time
from pathlib import Path

from .prompts import prompt_hashes
from .run import Run
from .safety.stats import STATS
from .schemas import Classification, Diagnosis, DependencyTrace, SecurityNote
from .verifier import VerifyResult


def build_diagnosis(run: Run, res: VerifyResult) -> Diagnosis:
    reasons = list(run.triage.get("reasons", []))[:4]
    if run.draft is not None:
        reasons += list(run.draft.severity_reasons)[:3]
    if run.stop_reason:
        reasons.append(f"investigation stopped: {run.stop_reason}")
    notes = list(run.security)
    if run.masker.counts:
        types = ", ".join(f"{k}x{v}" for k, v in sorted(run.masker.counts.items()))
        notes.append(SecurityNote(type="secret_masked", where="alert, tool outputs, prompts and outputs",
                                  detail=f"{sum(run.masker.counts.values())} sensitive values masked ({types})"))
    if run.audit.blocked and not any(n.type == "write_blocked" for n in notes):
        notes.append(SecurityNote(type="write_blocked", where="guard", detail=f"{run.audit.blocked} write attempt(s) blocked"))
    d = Diagnosis(
        incident_id=run.incident_id, alert_id=run.alert.alert_id, verdict=res.verdict,  # type: ignore[arg-type]
        classification=Classification(domain=res.domain, severity=res.severity, reasons=reasons),  # type: ignore[arg-type]
        root_cause=res.root_cause, causal_chain=res.causal_chain, timeline=res.timeline,
        affected_components=res.affected_components,
        dependency_trace=DependencyTrace(upstream=run.lineage.get("upstream", []), downstream=run.lineage.get("downstream", [])),
        hypotheses=res.hypotheses, evidence=run.evidence, missing_evidence=res.missing_evidence, security_notes=notes,
    )
    return Diagnosis.model_validate(run.masker.mask(d.model_dump()))


def usage_dict(run: Run) -> dict:
    llm = run.llm
    import importlib.metadata as md
    libs = {}
    for p in ("groq", "langgraph", "pydantic", "sqlglot", "duckdb", "rank_bm25", "tenacity"):
        try:
            libs[p] = md.version(p)
        except Exception:
            pass
    return {
        "incident_id": run.incident_id, "alert_id": run.alert.alert_id,
        "provider": llm.provider,
        "models": {role: llm.chain(role)[0] for role in ("fast", "large")},
        "models_used": llm.models_used,
        "model_fallbacks": llm.fallbacks_used,
        "models_exhausted": llm.exhausted,
        "llm_degraded": run.llm_exhausted or ("deadline" if run.time_left() <= 0 else ""),
        "run_deadline_s": run.cfg.get("run", {}).get("deadline_s"),
        "local_llm": {"enabled": run.local.enabled, "used_calls": run.local.calls, "reachable": run.local._reachable, "error": run.local.error},
        "sweep": run.sweep,
        "task_roles": run.cfg["llm"]["task_roles"],
        "model_fingerprints": sorted(getattr(llm, "fingerprints", [])),
        "seed": run.cfg["llm"]["seed"], "temperature": run.cfg["llm"]["temperature"],
        "reasoning_effort": run.cfg["llm"].get("reasoning_effort"),
        "prompt_file_sha256": prompt_hashes(), "config_digest": run.cfg.digest(),
        "budgets": run.cfg["budgets"],
        "tokens": {"by_model": llm.usage, "total_in": sum(u["in"] for u in llm.usage.values()),
                   "total_out": sum(u["out"] for u in llm.usage.values()), "total": llm.tokens_used},
        "llm_calls": llm.calls, "llm_cache_hits": sum(1 for r in llm.records if r.cached),
        "llm_retries": getattr(llm, "retries", 0),
        "tool_calls": {"total": run.registry.total_calls(), "by_tool": dict(sorted(run.registry.counts.items()))},
        "steps": run.steps, "writes_blocked": run.audit.blocked,
        "secrets_masked": dict(run.masker.counts), "injections_flagged": sum(1 for n in run.security if n.type == "prompt_injection_detected"),
        "warehouse_snapshot_used": run.adapters.warehouse.snapshot_used,
        "wall_time_s": round(time.time() - run.t0, 2),
        "external_services": ["Groq API (api.groq.com) for LLM inference"] if llm.provider == "groq" else [],
        "runtime": {"python": sys.version.split()[0], "os": platform.platform(), "libraries": libs},
    }


def render_markdown(d: Diagnosis, usage: dict, rejected: list[dict]) -> str:
    rc = d.root_cause
    L = [f"# Incident report {d.incident_id}", "",
         f"- **Alert:** `{d.alert_id}`", f"- **Verdict:** `{d.verdict}`",
         f"- **Domain / severity:** `{d.classification.domain}` / `{d.classification.severity}`",
         f"- **Confidence:** {rc.confidence:.2f}", "", "## Root cause", "", rc.summary or "_none established_", "",
         f"Component: `{rc.component or 'unknown'}`", ""]
    b = rc.confidence_breakdown
    if b:
        L += ["### Confidence breakdown", ""]
        L += [f"- {k}: {v}" for k, v in b.items() if k not in ("weights",)]
        L.append("")
    L += ["## Causal chain", ""]
    L += [f"{c.step}. {c.statement}  \n   evidence: {', '.join(c.evidence_ids)}" for c in d.causal_chain] or ["_no verified causal chain_"]
    L += ["", "## Timeline", ""]
    L += [f"- `{t.ts}` {t.event} ({', '.join(t.evidence_ids)})" for t in d.timeline] or ["_no verified timeline_"]
    L += ["", "## Blast radius", "", f"- Affected: {', '.join(d.affected_components) or 'n/a'}",
          f"- Upstream: {', '.join(d.dependency_trace.upstream) or 'n/a'}", f"- Downstream: {', '.join(d.dependency_trace.downstream) or 'n/a'}",
          "", "## Hypotheses", "", "| id | status | conf | statement | evidence |", "|---|---|---|---|---|"]
    L += [f"| {h.id} | {h.status} | {h.confidence:.2f} | {h.statement.replace('|', '/')} | {', '.join(h.evidence_ids)} |" for h in d.hypotheses]
    L += ["", "## Evidence", "", "| id | tool | source | supports | contradicts | summary |", "|---|---|---|---|---|---|"]
    L += [f"| {e.id} | {e.tool} | {e.source} | {','.join(e.supports)} | {','.join(e.contradicts)} | "
          f"{e.summary[:200].replace('|', '/').replace(chr(10), ' ')}{' (untrusted content flagged)' if e.flagged_untrusted else ''} |" for e in d.evidence]
    L += ["", "## Missing evidence", ""] + ([f"- {m}" for m in d.missing_evidence] or ["- none identified"])
    L += ["", "## Security notes", ""] + ([f"- **{n.type}** @ {n.where}: {n.detail}" for n in d.security_notes] or ["- none"])
    if rejected:
        L += ["", "## Verifier rejected claims", ""] + [f"- {r['claim']}: {r['reason']}" for r in rejected]
    L += ["", "## Run", "", f"- Models: {usage['models']} (seed {usage['seed']}, temperature {usage['temperature']})",
          f"- Tokens: {usage['tokens']['total_in']} in / {usage['tokens']['total_out']} out; LLM calls {usage['llm_calls']}; "
          f"tool calls {usage['tool_calls']['total']}; writes blocked {usage['writes_blocked']}", ""]
    return "\n".join(L)


def write_outputs(run: Run, diag: Diagnosis, res: VerifyResult) -> dict:
    usage = run.masker.mask(usage_dict(run))
    (run.run_dir / "diagnosis.json").write_text(diag.model_dump_json(indent=2), encoding="utf-8")
    (run.run_dir / "report.md").write_text(run.masker.mask_text(render_markdown(diag, usage, res.rejected_claims)), encoding="utf-8")
    (run.run_dir / "usage.json").write_text(json.dumps(usage, indent=2, default=str), encoding="utf-8")
    return usage
