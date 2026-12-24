"""Graph node implementations: investigate, diagnose, verify (front half lives in nodes_front.py)."""
from __future__ import annotations

import json
from typing import Optional

from .fallback import budget_reason, deterministic_draft
from .llm.base import LLMError
from .llm.outputs import DiagnoseOut, NextCall, StepOut
from .origin import reconcile_domain
from .nodes_front import _j, ask, guidance as _guidance, hypothesize, ingest_and_mask, triage  # noqa: F401  (re-exported for graph.py)
from .run import Run
from .schemas import FAILURE_CLASSES
from .verifier import verify as verify_claims


# ===================================================================== investigate
def _apply_step(run: Run, out: StepOut, pending: list[str]) -> bool:
    """Apply LLM assessments/updates deterministically. Returns True if any hypothesis-relevant information was added."""
    progress = False
    by_id = run.evidence_by_id()
    for a in out.assessments:
        e = by_id.get(a.evidence_id)
        if not e:
            continue
        run.ev_meta[e.id]["assessed"] = True
        sup = [h for h in a.supports if h in run.hyps]
        con = [h for h in a.contradicts if h in run.hyps and h not in sup]
        e.supports, e.contradicts = sup, con
        run.ev_meta[e.id]["note"] = run.masker.mask_text(a.summary)[:300]
        run.ev_meta[e.id]["strength"] = a.strength if a.strength in ("direct", "circumstantial", "weak") else "circumstantial"
        run.set_event_ts(e.id, a.event_ts)
        if sup or con:
            progress = True
    for u in out.hypothesis_updates:
        h = run.hyps.get(u.id)
        if not h:
            continue
        sup_n = sum(1 for e in run.evidence if h.id in e.supports)
        con_n = sum(1 for e in run.evidence if h.id in e.contradicts)
        status = u.status
        if status == "confirmed" and sup_n == 0:
            status = "open"
        if status == "refuted" and con_n == 0:
            status = "open"
        if (status, round(u.confidence, 2)) != (h.status, h.confidence):
            h.status, h.confidence = status, round(u.confidence, 2)
            run.refresh_hyp_evidence()
            run.event("hypothesis_updated", "investigate", h.model_dump())
    for nh in out.new_hypotheses[:2]:
        if len(run.hyps) < 8 and nh.statement.strip():
            run.add_hypothesis(nh.statement, None, nh.prior, node="investigate")
            progress = True
    run.refresh_hyp_evidence()
    return progress


def _activate_new_classes(run: Run, evidence_ids: list[str]) -> None:
    """Adaptive playbook activation: strong evidence signatures of a class not yet in play bring its playbook in."""
    for i in evidence_ids:
        e = next((x for x in run.evidence if x.id == i), None)
        if e is None:
            continue
        text = e.summary + " " + json.dumps(run.ev_data.get(i), default=str)[:3000]
        for cls, score in run.playbooks.score_text(text, keywords=False).items():
            if cls == "other" or score < 2 or cls in run.domain_classes or len(run.domain_classes) >= 4:
                continue
            run.domain_classes.insert(len(run.domain_classes) - 1, cls)
            for t in run.playbooks.get(cls).hypotheses[:2]:
                h = run.add_hypothesis(t.statement, t.id, t.prior, node="investigate")
                run.hyp_meta[h.id]["failure_class"] = cls
            run.trace({"kind": "playbook_activated", "failure_class": cls, "score": score, "evidence": i})


def _sufficient(run: Run) -> bool:
    for h in run.hyps.values():
        if h.status != "confirmed":
            continue
        non_ev = set(run.cfg["verifier"].get("non_evidence_tools", []))
        sup = [e for e in run.evidence if h.id in e.supports and not e.flagged_untrusted and e.tool not in non_ev
               and len(e.supports) <= max(1, len(run.hyps) // 2)]
        direct = [e for e in sup if run.ev_meta[e.id].get("strength") == "direct"]
        dfams = {run.ev_meta[e.id]["family"] for e in direct}
        others_ok = all(o.status == "refuted" or o.confidence < 0.3 for o in run.hyps.values() if o.id != h.id)
        if len(sup) >= 2 and len(dfams) >= 2 and others_ok:
            return True
    return False


def _change_checked(run: Run) -> bool:
    ct = set(run.cfg["investigation"]["change_tools"])
    return any(c["tool"] in ct for c in run.calls_made)


def _fallback_call(run: Run, only_tools: Optional[set] = None) -> Optional[dict]:
    """Deterministic next check from playbooks if the planner LLM failed."""
    from .llm.fake import fill_args
    kn = run.known()
    done = {c["key"] for c in run.calls_made}
    for g in _guidance(run, run.domain_classes):
        for ch in g["checks"]:
            if only_tools and ch["tool"] not in only_tools:
                continue
            args = fill_args(ch["args"], kn)
            if args is not None and ch["tool"] + json.dumps(args, sort_keys=True, default=str) not in done:
                return {"tool": ch["tool"], "args": args, "tests": ch["tests"], "rationale": "playbook default (planner unavailable)"}
    return None


def investigate(run: Run) -> None:
    run.event("node_started", "investigate", {"node": "investigate"})
    from .llm.fake import fill_args
    dcfg = run.cfg["budgets"]
    pending = [e.id for e in run.evidence if not run.ev_meta[e.id]["assessed"]]
    no_progress = 0
    if run.verify_retries:
        run.steps = max(0, run.steps - 2)  # grant a couple of extra steps for the send-back round
    while True:
        why = run.budget_exhausted()
        exhausted = bool(why)
        kn = run.known()
        gd = _guidance(run, run.domain_classes)
        checks = [ch for g in gd for ch in g["checks"]]
        pend_ctx = []
        for i in pending:
            e = next(x for x in run.evidence if x.id == i)
            pend_ctx.append({"id": i, "tool": e.tool, "text": e.summary, "ok": run.ev_meta[i]["ok"],
                             "data_text": json.dumps(run.ev_data.get(i), default=str)[:3000],
                             "sig_classes": run.playbooks.score_text(e.summary + " " + json.dumps(run.ev_data.get(i), default=str)[:3000],
                                                                     keywords=False)})
        hyp_ctx = [{"id": h.id, "statement": h.statement, "status": h.status, "playbook_id": run.hyp_meta[h.id].get("playbook_id"),
                    "failure_class": run.hyp_meta[h.id].get("failure_class"),
                    "tested_by_tools": [ch["tool"] for ch in checks if h.id in ch["tests"]]} for h in run.hyps.values()]
        ctx = {"pending": pend_ctx, "hypotheses": hyp_ctx, "playbook_checks": checks, "known": kn, "budget_exhausted": exhausted,
               "calls_made_keys": [], "n_evidence": len(run.evidence), "direct_tools": run.cfg["verifier"]["direct_tools"]}
        ctx["calls_made_keys"] = [[c["key"]] for c in run.calls_made]
        feedback = ""
        if run.feedback:
            feedback = "VERIFIER FEEDBACK (trusted): " + run.feedback
        if run.rejected_calls:
            feedback += "\nREJECTED/IGNORED CALLS: " + "; ".join(run.rejected_calls[-4:])
            run.rejected_calls = []
        down = why in ("wall-clock deadline", "LLM quota exhausted")   # no LLM call possible: assess nothing, stop cleanly
        try:
            if run.first_step is not None and not exhausted and not run.feedback:
                out, run.first_step = run.first_step, None   # already produced by the triage call
            elif down:
                raise LLMError("LLM unavailable: " + why)
            else:
              done_keys = {c["key"] for c in run.calls_made}
              todo = []
              for c in checks:
                  fa = fill_args(c["args"], kn)
                  if fa is not None and c["tool"] + json.dumps(fa, sort_keys=True, default=str) not in done_keys:
                      todo.append(f"{c['tool']}{json.dumps(fa, default=str, separators=(',', ':'))[:90]}")
              out = ask(run, "investigate_step", "investigate_step.v2.txt", StepOut,
                      {"triage": _j({k: run.triage.get(k) for k in ("verdict", "domain", "entity")}, 300),
                       "hypotheses": _j([{"id": x["id"], "statement": x["statement"][:110], "status": x["status"]} for x in hyp_ctx], 1200),
                       "guidance": _j(todo[:3], 400),
                       "known": _j({k: v for k, v in kn.items() if k in ("table", "column", "task", "component", "metric", "commit")}, 300),
                       "tools": _j(run.registry.compact_catalogue(), 1300),
                       "budget": ("EXHAUSTED (" + why + "): assess only and stop; next_call must be null" if exhausted else _j(run.budget_state(), 200)),
                       "feedback": feedback, "evidence_block": run.evidence_block(exclude=set(pending), n=200, collapse_unlinked=True),
                       "latest_block": run.latest_block(pending)}, ctx)
        except LLMError as e:
            run.trace({"kind": "llm_failure", "task": "investigate_step", "error": str(e)[:300]})
            out = StepOut(decision="stop" if down else "continue", next_call=None)
            fb = None if (exhausted or down) else _fallback_call(run)
            if fb:
                out.next_call = NextCall(**fb)
        progress = _apply_step(run, out, pending)
        _activate_new_classes(run, pending)
        pending = []
        run.feedback = ""
        no_progress = 0 if progress else no_progress + 1
        if exhausted:
            run.budget_exhausted_reason = why
            run.stop_reason = f"budget exhausted ({why})"
            break
        change_ok = _change_checked(run)
        if (out.decision == "stop" or _sufficient(run)) and not change_ok and not run.stop_override_used:
            # a diagnosis needs the "why": look for the triggering change before stopping (once)
            run.stop_override_used = True
            fb = _fallback_call(run, only_tools=set(run.cfg["investigation"]["change_tools"])) or \
                {"tool": "git_log", "args": {"repo": "code"}, "tests": [], "rationale": "stop gate: check for a triggering change"}
            out.decision, out.next_call = "continue", NextCall(**fb)
        if out.decision == "stop":
            run.stop_reason = out.stop_reason or "planner decided evidence is sufficient"
            break
        if _sufficient(run):
            run.stop_reason = "deterministic sufficiency: confirmed hypothesis with direct, multi-source evidence; alternatives ruled out"
            break
        if no_progress >= dcfg["diminishing_returns_steps"] and run.steps > 0:
            run.stop_reason = f"diminishing returns: {no_progress} consecutive steps without new support/contradiction"
            break
        nc = out.next_call
        if not nc:
            run.stop_reason = "planner proposed no further call"
            break
        run.steps += 1
        ev = run.call_tool(nc.tool, nc.args, [h for h in nc.tests if h in run.hyps], "investigate", nc.rationale)
        if ev is not None:
            pending = [ev.id]
        else:
            no_progress += 1
    run.refresh_hyp_evidence()
    run.event("node_finished", "investigate", {"node": "investigate", "steps": run.steps, "evidence": len(run.evidence),
                                               "stop_reason": run.stop_reason})


# ===================================================================== diagnose
def _lineage_trace(run: Run) -> dict:
    kn = run.known()
    nodes = [n for n in dict.fromkeys([kn.get("table"), kn.get("task"), run.triage.get("entity"),
                                        getattr(run.draft, "root_cause", None) and run.draft.root_cause.component]) if n]
    up: list[str] = []
    down: list[str] = []
    for n in nodes[:3]:
        if any(c["tool"] == "get_lineage" and c["args"].get("node") == n for c in run.calls_made):
            ev = next(e for e in run.evidence if e.id == next(c["ev"] for c in run.calls_made if c["tool"] == "get_lineage" and c["args"].get("node") == n))
        else:
            ev = run.call_tool("get_lineage", {"node": str(n)}, [], "diagnose", "dependency trace for blast radius")
        d = run.ev_data.get(ev.id) if ev else None
        if isinstance(d, dict):
            up += [x for x in d.get("upstream", []) if x not in up]
            down += [x for x in d.get("downstream", []) if x not in down]
    return {"upstream": up[:30], "downstream": down[:30]}


_CONFUSABLE = ({"schema_contract", "sql_transformation", "app_code_defect"}, {"data_quality", "data_pipeline"},
               {"auth_permissions", "gcp_service", "api_dependency"}, {"infra_config", "other"})


def _guide_focus(run: Run) -> set:
    """Classes whose disambiguation text is shown in the diagnose prompt: those in play plus the look-alikes of each."""
    live = set(run.domain_classes) | {m.get("failure_class") for m in run.hyp_meta.values() if m.get("failure_class")}
    live.add(run.triage.get("domain", "other"))
    return live.union(*[g for g in _CONFUSABLE if g & live])


def diagnose(run: Run) -> None:
    run.event("node_started", "diagnose", {"node": "diagnose"})
    run.lineage = _lineage_trace(run)
    by_h: dict[str, list[dict]] = {}
    for e in run.evidence:
        for h in e.supports:
            by_h.setdefault(h, []).append({"id": e.id, "tool": e.tool, "text": (run.ev_meta[e.id]["note"] or e.summary)[:240],
                                           "event_ts": run.ev_meta[e.id].get("event_ts")})
    hyp_ctx = [{"id": h.id, "statement": h.statement, "status": h.status, "confidence": h.confidence,
                "playbook_id": run.hyp_meta[h.id].get("playbook_id"), "failure_class": run.hyp_meta[h.id].get("failure_class"),
                "supports": by_h.get(h.id, []), "contradicted_by": [e.id for e in run.evidence if h.id in e.contradicts]}
               for h in run.hyps.values()]
    pb = [{"class": g["failure_class"], "chain": g["typical_chain"]} for g in _guidance(run, run.domain_classes[:1] or ["other"])]
    ctx = {"hypotheses": hyp_ctx, "domain": run.triage.get("domain", "other"), "severity": run.triage.get("severity", "medium"),
           "known": run.known(), "affected": run.lineage.get("downstream", [])[:6]}
    feedback = ("VERIFIER FEEDBACK (trusted): " + run.feedback) if run.feedback else ""
    try:
        if run.llm_exhausted or run.time_left() <= 0:
            raise LLMError(budget_reason(run))
        draft = ask(run, "diagnose", "diagnose.v2.txt", DiagnoseOut,
                    {"guide": run.playbooks.domain_guide(focus=_guide_focus(run)),
                     "triage": _j({k: run.triage.get(k) for k in ("verdict", "domain", "severity", "entity")}, 300),
                     "hypotheses": _j([{"id": h["id"], "statement": h["statement"][:(140 if (h["supports"] or h["status"] != "refuted") else 60)], "status": h["status"], "supports": [s["id"] for s in h["supports"]],
                                        "contradicted_by": h["contradicted_by"]} for h in hyp_ctx], 1800),
                     "guidance": _j(pb, 700), "lineage": _j({k: v[:10] for k, v in run.lineage.items()}, 500), "feedback": feedback,
                     "alert_block": run.alert_block(), "evidence_block": run.evidence_block(n=380, prefer_digest=True, unlinked_n=200)}, ctx)
    except LLMError as e:
        run.trace({"kind": "llm_failure", "task": "diagnose", "error": str(e)[:300]})
        draft = deterministic_draft(run, budget_reason(run) if (run.llm_exhausted or run.time_left() <= 0) else "")
        run.deterministic_fallback = True
    if not run.deterministic_fallback and draft.verdict == "real_incident":
        cited = [(e.tool, run.ev_data.get(e.id)) for e in run.evidence
                 if e.id in {i for c in draft.causal_chain for i in c.evidence_ids}]
        new_dom, why = reconcile_domain(draft.domain, cited, run.hints, [(e.tool, run.ev_data.get(e.id)) for e in run.evidence])
        if why and new_dom != draft.domain and new_dom in run.playbooks.classes():
            run.trace({"kind": "domain_reclassified", "from": draft.domain, "to": new_dom, "reason": why})
            draft.domain = new_dom
            run.domain_reclassified = why
    run.draft = draft
    if draft.root_cause.component:
        run.lineage = _lineage_trace(run)  # also trace the claimed origin (cached calls are not repeated)
    run.feedback = ""
    run.event("node_finished", "diagnose", {"node": "diagnose", "claimed_verdict": draft.verdict})


# ===================================================================== verify
def _domain_signals(run: Run) -> dict:
    """Independent classification signals for the verifier: triage class and the top sweep-signature class."""
    text = " ".join(run.ev_meta[e.id].get("digest") or e.summary for e in run.evidence
                    if run.ev_meta[e.id]["ok"] and e.tool not in ("get_alert_context", "get_lineage", "search_past_incidents"))
    scores = {c: s for c, s in run.playbooks.score_text(text, keywords=False).items() if c != "other" and s >= 1.0}
    ranked = list(scores.items())
    hint = ranked[0][0] if ranked and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= 0.5) else None   # a tie is no signal
    return {"triage_domain": run.triage.get("domain"), "hint_domain": hint,
            "reclassified": bool(getattr(run, "domain_reclassified", ""))}


def verify(run: Run) -> dict:
    run.event("node_started", "verify", {"node": "verify"})
    key_ev = []
    for c in run.domain_classes[:1]:
        key_ev = run.playbooks.get(c).key_evidence
    can_retry = run.verify_retries < run.cfg["budgets"]["max_verify_retries"] and not run.budget_exhausted()
    res = verify_claims(run.draft, run.evidence, run.ev_meta, run.hyps, run.cfg, run.run_dir, run.alert.ts, run.triage,
                        bool(run.budget_exhausted() or run.budget_exhausted_reason), can_retry, key_ev, set(run.playbooks.classes()),
                        signals=_domain_signals(run))
    if run.deterministic_fallback:
        res.verdict = "insufficient_evidence"   # an unsynthesised answer is never upgraded by the artifact checks
        if budget_reason(run) not in res.missing_evidence:
            res.missing_evidence.insert(0, budget_reason(run))
        cap = run.cfg["verifier"].get("fallback_max_confidence", 0.3)   # an unsynthesised answer is never confident
        if res.confidence > cap:
            res.confidence = cap
            res.root_cause.confidence = cap
            res.breakdown["caps_applied"] = list(res.breakdown.get("caps_applied", [])) + [f"deterministic_fallback<={cap}"]
    run.event("verifier_result", "verify", {"passed": res.passed, "rejected_claims": res.rejected_claims, "confidence": res.confidence,
                                            "confidence_breakdown": res.breakdown, "verdict": res.verdict, "needs_more_evidence": res.needs_more})
    run.event("node_finished", "verify", {"node": "verify"})
    if res.needs_more:
        run.verify_retries += 1
        run.feedback = ("The previous diagnosis lacked verifiable support: " + "; ".join(r["reason"] for r in res.rejected_claims[:4])
                        + ". Gather direct evidence (error text, diff, audit event) that supports or refutes the leading hypothesis.")
    return {"res": res}
