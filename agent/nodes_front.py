"""Front half of the graph: ingest_and_mask, triage (deterministic sweep + one LLM call), hypothesize."""
from __future__ import annotations

import json
import re
from typing import Any

from .llm.base import LLMError, QuotaExhausted
from .llm.outputs import HypItem, HypothesizeOut, StepOut, TriageOut
from .prompts import load_prompt, render
from .run import Run
from .safety.injection import record_flags, sanitize_obj
from .sweep import first_sweep


def _j(o: Any, n: int = 4000) -> str:
    s = json.dumps(o, default=str, separators=(",", ":"), ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "."


def ask(run: Run, task: str, template: str, out_model, variables: dict, context: dict, system_template: str = "system_base.v2.txt"):
    role = run.cfg["llm"]["task_roles"][task]
    system = run.system_prompt(load_prompt(system_template))
    user = render(load_prompt(template), **variables)
    try:
        return run.llm.complete_json(task, role, system, user, out_model, context)
    except QuotaExhausted as e:
        run.llm_exhausted = run.llm_exhausted or str(e)[:200]
        raise


def guidance(run: Run, classes: list[str], map_tests: bool = True) -> list[dict]:
    g = run.playbooks.guidance(classes)
    for item in g:
        item["hypothesis_templates"] = [{"id": t["id"], "statement": t["statement"], "prior": t["prior"]} for t in item["hypothesis_templates"]]
        if map_tests:
            for ch in item["checks"]:
                ch["tests"] = [run.tpl_to_h[t] for t in ch["tests"] if t in run.tpl_to_h]
    return g


def ingest_and_mask(run: Run) -> None:
    run.event("node_started", "ingest", {"node": "ingest"})
    raw = run.masker.mask(run.alert.model_dump())
    clean, findings = sanitize_obj(raw, run.cfg["safety"]["injection_replacement"])
    record_flags(findings)
    for f in findings:
        run.flag_injection(f, f"alert:{run.alert.alert_id} (alert title/description/labels)", "ingest", "alert text")
    run.alert_clean = clean
    w = run.alert.window or {}
    run.ctx.alert = clean
    run.ctx.alert_ts = run.alert.ts
    run.ctx.window_start = w.get("start", "") or run.alert.ts
    run.ctx.window_end = w.get("end", "") or run.alert.ts
    run.event("node_finished", "ingest", {"node": "ingest", "injection_findings": len(findings)})


def _benign_abnormal(run: Run) -> tuple[int, int]:
    benign = abnormal = 0
    for e in run.evidence:
        d = run.ev_data.get(e.id)
        if e.tool == "compare_baseline" and isinstance(d, dict):
            asm = d.get("assessment")
            benign += asm in ("within_normal_range", "abnormal_but_seasonal")
            abnormal += asm == "abnormal"
        if e.tool == "search_tickets" and isinstance(d, dict) and any(
                re.search(r"maintenance|planned|scheduled", json.dumps(t, default=str), re.I) for t in d.get("tickets", [])):
            benign += 1
    return benign, abnormal


def triage(run: Run) -> None:
    run.event("node_started", "triage", {"node": "triage"})
    a = run.alert
    run.sweep = first_sweep(run)
    kn = run.known()
    benign, abnormal = _benign_abnormal(run)
    text = " ".join([a.title, a.description, a.check, json.dumps(a.labels, default=str)] +
                    [run.ev_meta[e.id].get("digest") or e.summary for e in run.evidence])
    scores = run.playbooks.score_text(text)
    ctx = {"domain_scores": scores, "benign_signals": benign, "abnormal_signals": abnormal, "severity_hint": a.severity_hint, "known": kn}
    top = [c for c in list(scores)[:2] if c != "other"]
    templates = [f"{t['id']}: {t['statement'][:90]}" for g in guidance(run, top + ["other"], False) for t in g["hypothesis_templates"][:3]]
    hyps: list[HypItem] = []
    try:
        out = ask(run, "triage", "triage.v2.txt", TriageOut,
                  {"guide": run.playbooks.domain_guide(False), "domain_scores": _j(scores, 300), "templates": _j(templates, 800), "tools": _j(run.registry.compact_catalogue(), 1300),
                   "alert_block": run.alert_block(), "evidence_block": run.evidence_block(n=380, collapse_unassessed=True)}, ctx)
        hyps = out.hypotheses
        if out.assessments and len(hyps) >= 2:      # the model also did the first investigation step: no separate LLM call for it
            for e in run.evidence:                  # empty/failed results were shown collapsed (NO-SIGNAL) and need no assessment
                if run.low_signal(e) and not run.ev_meta[e.id]["assessed"]:
                    run.ev_meta[e.id]["assessed"] = True
                    run.ev_meta[e.id]["note"] = "no signal: " + (e.summary or "")[:120]
            run.first_step = StepOut(assessments=out.assessments, hypothesis_updates=out.hypothesis_updates, decision=out.decision,
                                     stop_reason=out.stop_reason, next_call=out.next_call)
        t = out.model_dump(include={"verdict", "domain", "severity", "confidence", "reasons", "entity"})
    except LLMError as e:
        run.trace({"kind": "llm_failure", "task": "triage", "error": str(e)[:300]})
        top = next(iter(scores), "other")
        t = {"verdict": "real_incident", "domain": top, "severity": a.severity_hint if a.severity_hint in ("low", "medium", "high", "critical") else "medium",
             "confidence": 0.3, "reasons": ["LLM triage unavailable; defaulted from keyword scores"], "entity": kn.get("component", "")}
    if t["domain"] not in run.playbooks.classes():
        t["domain"] = "other"
    run.triage = t
    run.triage_hyps = hyps
    classes = [t["domain"]] + [c for c in run.playbooks.top_classes(text, 3) if c != t["domain"]]
    run.domain_classes = [c for c in classes if c != "other"][:2] + ["other"]
    run.event("node_finished", "triage", {"node": "triage", **{k: t[k] for k in ("verdict", "domain", "severity", "confidence")},
                                          "reasons": t["reasons"][:5], "sweep_evidence": len(run.evidence)})


def hypothesize(run: Run) -> None:
    run.event("node_started", "hypothesize", {"node": "hypothesize"})
    g = guidance(run, run.domain_classes, map_tests=False)
    items: list[HypItem] = list(getattr(run, "triage_hyps", []) or [])
    if len(items) < 2:   # triage did not supply hypotheses: ask separately
        items = []
        try:
            out = ask(run, "hypothesize", "hypothesize.v2.txt", HypothesizeOut,
                      {"triage": _j(run.triage, 500), "guidance": _j([{"class": x["failure_class"], "templates": x["hypothesis_templates"]} for x in g], 2200),
                       "alert_block": run.alert_block(), "evidence_block": run.evidence_block(n=300)}, {"guidance": g, "triage": run.triage})
            items = out.hypotheses
        except LLMError as e:
            run.trace({"kind": "llm_failure", "task": "hypothesize", "error": str(e)[:300]})
    if len(items) < 2:  # fall back to playbook templates so the loop can still run
        for x in g:
            for t in x["hypothesis_templates"][:3]:
                items.append(HypItem(statement=t["statement"], playbook_id=t["id"], prior=t["prior"]))
    seen: set = set()
    idmap: dict[str, str] = {}
    for n, it in enumerate(items[:7], 1):
        key = it.statement.strip().lower()[:80]
        if not key or (key in seen and not run.first_step):
            continue
        seen.add(key)
        pid = it.playbook_id if run.playbooks.template_class(it.playbook_id) else None
        h = run.add_hypothesis(it.statement, pid, it.prior)
        run.hyp_meta[h.id]["failure_class"] = run.playbooks.template_class(pid) if pid else None
        idmap[f"h{n}"] = h.id
    fs = run.first_step
    if fs is not None:      # ids in the model's first-step answer are positions in its hypothesis list
        for a in fs.assessments:
            a.supports = [idmap[x] for x in a.supports if x in idmap]
            a.contradicts = [idmap[x] for x in a.contradicts if x in idmap]
        fs.hypothesis_updates = [u.model_copy(update={"id": idmap[u.id]}) for u in fs.hypothesis_updates if u.id in idmap]
    run.event("node_finished", "hypothesize", {"node": "hypothesize", "hypotheses": len(run.hyps)})
