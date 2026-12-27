"""Level 02 recommend node: the LLM drafts the WORDING of a remediation recommendation; code decides whether one is allowed.

Nothing here applies a change. `proposed_change` is text for a human. Facts (risk tier, reversibility, target existence,
query safety) are computed later by agent/rec_verifier.py, never by the model.
"""
from __future__ import annotations

from typing import Optional

from .llm.outputs import RecommendOut
from .nodes_front import _j, ask
from .prompts import prompt_hashes
from .rec_schemas import (Alternative, Impact, Recommendation, RemediationStep, Risk, RollbackPlan, Target, ValidationCheck,
                          ValidationPlan)
from .run import Run

TEMPLATE = "recommend.v1.txt"
_MAX_CHECKS = 6


# ------------------------------------------------------------------ gate
def _root_confidence(run: Run) -> float:
    res = run.verify_res
    if res is None:
        return 0.0
    rc = getattr(res, "root_cause", None)
    return float(getattr(rc, "confidence", 0.0) or getattr(res, "confidence", 0.0) or 0.0)


def _gate(run: Run) -> tuple[str, str]:
    """(mode, reason). mode: remediation | investigate_further | close_false_alarm. Decided in code, before any LLM call."""
    res = run.verify_res
    thr = float(run.cfg.get("recommend", {}).get("min_root_cause_confidence", 0.55))
    if res is None:
        return "investigate_further", "no verified diagnosis is available"
    if res.verdict == "false_alarm":
        return "close_false_alarm", "diagnosis verdict is false_alarm"
    if res.verdict != "real_incident":
        return "investigate_further", f"diagnosis verdict is {res.verdict}"
    conf = _root_confidence(run)
    if conf < thr:
        return "investigate_further", f"root-cause confidence {conf:.2f} is below the recommendation threshold {thr:.2f}"
    return "remediation", ""


# ------------------------------------------------------------------ helpers
def _cited_ids(run: Run) -> list[str]:
    res = run.verify_res
    ids: list[str] = []
    for c in (getattr(res, "causal_chain", None) or []):
        ids += [i for i in c.evidence_ids if i not in ids]
    return ids


def _domain(run: Run) -> str:
    return getattr(run.verify_res, "domain", None) or run.triage.get("domain", "other")


def _impact(run: Run) -> Impact:
    res = run.verify_res
    lin = run.lineage or {}
    return Impact(affected_components=list(getattr(res, "affected_components", []) or [])[:20],
                  upstream=list(lin.get("upstream", []))[:20], downstream=list(lin.get("downstream", []))[:20],
                  computed_from=(["lineage"] if lin else []) + _cited_ids(run)[:6])


def _generated_by(run: Run, model: Optional[str]) -> dict:
    return {"model": model or "deterministic", "prompt_sha256": prompt_hashes().get(TEMPLATE, "")}


def _diagnosis_block(run: Run) -> str:
    res = run.verify_res
    d = {"verdict": res.verdict, "domain": res.domain, "severity": res.severity,
         "root_cause": {"summary": res.root_cause.summary, "component": res.root_cause.component, "confidence": round(_root_confidence(run), 2)},
         "causal_chain": [{"step": c.step, "statement": c.statement[:240], "evidence_ids": c.evidence_ids} for c in res.causal_chain[:8]],
         "timeline": [{"ts": t.ts, "event": t.event[:140], "evidence_ids": t.evidence_ids} for t in res.timeline[:8]],
         "affected_components": res.affected_components[:10], "missing_evidence": res.missing_evidence[:8]}
    from .safety.injection import wrap_untrusted
    return wrap_untrusted("diagnosis", d)


# ------------------------------------------------------------------ deterministic drafts
def _abstain(run: Run, mode: str, reason: str, model: Optional[str] = None) -> Recommendation:
    """Abstaining recommendation built without a model: never any steps."""
    res = run.verify_res
    pb = run.playbooks.get(_domain(run))
    missing = list(getattr(res, "missing_evidence", []) or [])
    rc_summary = getattr(getattr(res, "root_cause", None), "summary", "") or ""
    if mode == "close_false_alarm":
        summary = ("The diagnosis found no real incident; no remediation is proposed. Close the alert, or tune its threshold or schedule "
                   "if it keeps firing. " + rc_summary).strip()
        pre = ["Confirm with the alert owner that the signal is expected before closing or tuning the alert."]
        alts = [Alternative(description="Keep the alert unchanged and re-check after one more cycle", why_not="No fault was found in the evidence."),
                Alternative(description="Apply a remediation", why_not="There is no confirmed fault to remediate.")]
    else:
        summary = f"Evidence does not support a remediation yet ({reason}). Gather the missing evidence below with read-only checks first."
        for k in pb.key_evidence:
            if k not in missing:
                missing.append(k)
        if reason and reason not in missing:
            missing.insert(0, reason)
        pre = ["Run the read-only checks listed under missing_evidence and re-run the investigation."]
        alts = [Alternative(description="Propose a fix from the leading hypothesis", why_not="The hypothesis is not confirmed by retrieved artifacts; a guessed fix could mask the true cause.")]
    return Recommendation(incident_id=run.incident_id, kind=mode, summary=summary, steps=[],  # type: ignore[arg-type]
                          impact=_impact(run), alternatives=alts, preconditions=pre, abstained=True,
                          missing_evidence=missing[:12], evidence_ids=_cited_ids(run), confidence=_root_confidence(run),
                          generated_by=_generated_by(run, model))


def _generic_draft(run: Run, why: str) -> Recommendation:
    """Fallback when the LLM cannot be used: no steps, generic playbook guidance only. Never a guessed fix."""
    rec = _abstain(run, "investigate_further", why)
    g = run.playbooks.remediation_guidance(_domain(run))
    if g:
        rec.summary = (f"A remediation could not be drafted ({why}). Generic guidance for {g['failure_class']} incidents is attached for "
                       f"the reviewer; it is not specific to this incident.")
        rec.preconditions = [x.strip() for x in g.get("check_before", "").split(";") if x.strip()][:6] or rec.preconditions
        rec.risks = [Risk(id=f"g{i}", description=x.strip(), likelihood="medium", severity="medium", mitigation="Review before any change.")
                     for i, x in enumerate(g.get("typical_risks", "").split(";"), 1) if x.strip()][:run.cfg["recommend"].get("max_risks", 6)]
        rec.validation = ValidationPlan(success_criteria=[g["validation"]] if g.get("validation") else [])
        rec.rollback = RollbackPlan(steps=[g["rollback"]] if g.get("rollback") else [])
        rec.alternatives = [Alternative(description=f"Typical action class: {a}", why_not="Not selected: the target and change are not established by evidence.")
                            for a in g.get("action_classes", [])][:4]
    return rec


# ------------------------------------------------------------------ LLM draft -> Recommendation
def _convert(run: Run, out: RecommendOut, mode: str, model: Optional[str]) -> Recommendation:
    cfg = run.cfg.get("recommend", {})
    kind = out.kind
    base = _abstain(run, "investigate_further", "the model found the evidence insufficient for a fix", model)
    steps = [RemediationStep(n=i, action_class=s.action_class, title=s.title, description=s.description,  # type: ignore[arg-type]
                             target=Target(kind=s.target.kind, ref=s.target.ref), proposed_change=s.proposed_change,  # type: ignore[arg-type]
                             addresses_chain_step=s.addresses_chain_step, expected_effect=s.expected_effect,
                             requires_role=s.requires_role, evidence_ids=s.evidence_ids)
             for i, s in enumerate(out.steps[:int(cfg.get("max_steps", 5))], 1)]
    if kind != "remediation" or not steps:       # model abstained, or promised a fix without any step: never a half recommendation
        base.missing_evidence = list(dict.fromkeys(out.missing_evidence + base.missing_evidence))[:12]
        base.summary = out.summary or base.summary
        base.alternatives = [Alternative(description=a.description, why_not=a.why_not) for a in out.alternatives] or base.alternatives
        base.kind = "close_false_alarm" if kind == "close_false_alarm" else "investigate_further"
        return base

    def checks(items, phase: str) -> list[ValidationCheck]:
        return [ValidationCheck(id=c.id or f"{phase}{i}", phase=phase, kind=c.kind, description=c.description,  # type: ignore[arg-type]
                                query=c.query or None, success_criterion=c.success_criterion)
                for i, c in enumerate(items[:_MAX_CHECKS], 1)]
    v = out.validation
    imp = _impact(run)
    imp.change_blast_radius, imp.user_visible_effect = out.impact.change_blast_radius, out.impact.user_visible_effect
    imp.urgency, imp.cost_of_inaction = out.impact.urgency, out.impact.cost_of_inaction     # type: ignore[assignment]
    return Recommendation(
        incident_id=run.incident_id, kind="remediation", summary=out.summary, steps=steps,
        risks=[Risk(id=r.id or f"r{i}", description=r.description, likelihood=r.likelihood, severity=r.severity,  # type: ignore[arg-type]
                    mitigation=r.mitigation, evidence_ids=r.evidence_ids)
               for i, r in enumerate(out.risks[:int(cfg.get("max_risks", 6))], 1)],
        impact=imp,
        validation=ValidationPlan(pre_checks=checks(v.pre_checks, "pre"), post_checks=checks(v.post_checks, "post"),
                                  observation_window_minutes=v.observation_window_minutes, success_criteria=v.success_criteria),
        rollback=RollbackPlan(trigger_conditions=out.rollback.trigger_conditions, steps=out.rollback.steps,
                              estimated_minutes=out.rollback.estimated_minutes, data_side_effects=out.rollback.data_side_effects,
                              evidence_ids=out.rollback.evidence_ids),
        alternatives=[Alternative(description=a.description, why_not=a.why_not) for a in out.alternatives],
        preconditions=out.preconditions, abstained=False, missing_evidence=out.missing_evidence,
        evidence_ids=list(dict.fromkeys(out.evidence_ids + _cited_ids(run))), confidence=_root_confidence(run),
        generated_by=_generated_by(run, model))


def _llm_unavailable(run: Run) -> str:
    if run.llm_exhausted:
        return "LLM quota exhausted"
    if run.time_left() <= 0:
        return "wall-clock deadline reached"
    s = run.budget_state()
    if s["llm_calls_left"] <= 0:
        return "LLM-call budget exhausted"
    if s["tokens_left"] <= 0:
        return "token budget exhausted"
    return ""


def recommend(run: Run) -> None:
    """Set run.rec_draft. Never raises for LLM problems; the run always continues with a (possibly abstaining) draft."""
    run.event("node_started", "recommend", {"node": "recommend"})
    mode, reason = _gate(run)
    run.trace({"kind": "recommend_gate", "mode": mode, "reason": reason, "root_confidence": _root_confidence(run)})
    if mode != "remediation":
        # Abstaining paths are decided in code; a model call would add no facts and could only add a guessed fix.
        draft = _abstain(run, mode, reason)
    elif not run.cfg.get("recommend", {}).get("enabled", True):
        draft = _generic_draft(run, "recommendation drafting is disabled in config")
    elif _llm_unavailable(run):
        why = _llm_unavailable(run)
        run.trace({"kind": "llm_failure", "task": "recommend", "error": why})
        draft = _generic_draft(run, why)
    else:
        guide = run.playbooks.remediation_guidance(_domain(run))
        cfg = run.cfg.get("recommend", {})
        ctx = {"mode": mode, "domain": _domain(run), "cited": _cited_ids(run), "all_evidence": [e.id for e in run.evidence],
               "root_cause": {"summary": run.verify_res.root_cause.summary, "component": run.verify_res.root_cause.component},
               "guide": guide, "affected": list(run.verify_res.affected_components)}
        try:
            out = ask(run, "recommend", TEMPLATE, RecommendOut,
                      {"max_steps": cfg.get("max_steps", 5), "max_risks": cfg.get("max_risks", 6), "domain": _domain(run),
                       "guide": _j(guide, 1600), "mode": "remediation allowed (verdict real_incident, confidence above threshold); "
                       "abstain with investigate_further if the evidence does not give an exact target",
                       "diagnosis": _diagnosis_block(run), "lineage": _j({k: v[:10] for k, v in (run.lineage or {}).items()}, 500),
                       "alert_block": run.alert_block(), "evidence_block": run.evidence_block(n=380, prefer_digest=True, unlinked_n=200)},
                      ctx, system_template="system_recommend.v1.txt")
            model = getattr(run.llm, "last_model", None) or run.llm.model_for(run.cfg["llm"]["task_roles"]["recommend"])
            draft = _convert(run, out, mode, model)
        except Exception as e:      # LLMError, or any provider/parse failure: the run must never crash here
            run.trace({"kind": "llm_failure", "task": "recommend", "error": str(e)[:300]})
            draft = _generic_draft(run, "the recommendation model was unavailable or returned invalid output")
    draft = Recommendation.model_validate(run.masker.mask(draft.model_dump()))
    run.rec_draft = draft
    run.event("node_finished", "recommend", {"node": "recommend", "kind": draft.kind, "steps": len(draft.steps), "abstained": draft.abstained})
