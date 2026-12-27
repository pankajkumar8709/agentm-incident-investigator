"""LangGraph definition:
ingest_and_mask -> triage -> hypothesize -> investigate -> diagnose -> verify -> (investigate | recommend -> rec_verify -> report)

Level 02: after the diagnosis is verified, `recommend` drafts a remediation proposal (text only, LLM) and `rec_verify` checks it
deterministically. `report` then writes the approval package and the agent STOPS at the human approval gate: nothing is applied.

Heavy mutable state (evidence, hypotheses, budgets) lives in the Run object closed over by the nodes, so graph
state only carries control flow. The verifier may send the investigation back once (max_verify_retries)."""
from __future__ import annotations

from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph

from . import nodes
from .package import build_package, save_package
from .recommend import recommend as recommend_draft
from .rec_verifier import verify_recommendation
from .report import build_diagnosis, write_outputs
from .run import Run
from .schemas import Approval


class GState(TypedDict, total=False):
    route: str


def build_graph(run: Run):
    def n_ingest(s: GState) -> GState:
        nodes.ingest_and_mask(run); return {}

    def n_triage(s: GState) -> GState:
        nodes.triage(run); return {}

    def n_hyp(s: GState) -> GState:
        nodes.hypothesize(run); return {}

    def n_inv(s: GState) -> GState:
        nodes.investigate(run); return {}

    def n_diag(s: GState) -> GState:
        nodes.diagnose(run); return {}

    def n_verify(s: GState) -> GState:
        out = nodes.verify(run)
        run.verify_res = out["res"]
        return {"route": "investigate" if out["res"].needs_more else "report"}

    def n_recommend(s: GState) -> GState:
        if run.cfg.get("recommend", {}).get("enabled", True):
            recommend_draft(run)
        return {}

    def n_rec_verify(s: GState) -> GState:
        draft = run.rec_draft
        if draft is None:
            return {}
        run.event("node_started", "rec_verify", {"node": "rec_verify"})
        run.recommendation = verify_recommendation(draft, run)
        r = run.recommendation
        run.trace({"kind": "rec_verifier", "rec_kind": r.kind, "steps": len(r.steps), "risk_tier": r.risk_tier,
                   "reversibility": r.reversibility, "confidence": r.confidence, "abstained": r.abstained,
                   "rejected_claims": [c.model_dump() for c in r.rejected_claims], "notes": r.verifier_notes})
        run.event("node_finished", "rec_verify", {"node": "rec_verify", "kind": r.kind, "steps": len(r.steps),
                                                  "risk_tier": r.risk_tier, "abstained": r.abstained})
        return {}

    def n_report(s: GState) -> GState:
        run.event("node_started", "report", {"node": "report"})
        res = run.verify_res
        diag = build_diagnosis(run, res)
        rec = run.recommendation
        if rec is not None:
            # Approval gate: the package is data for a human. The agent stops here; no code path applies a change.
            pkg = save_package(build_package(diag, rec, run.run_dir, run.cfg), run.run_dir, run.masker)
            diag.recommendation = rec.model_dump()
            diag.approval = Approval(state=pkg.state, package_id=pkg.package_id, expires_at=pkg.expires_at,
                                     content_sha256=pkg.content_sha256)
            run.trace({"kind": "approval_gate", "package_id": pkg.package_id, "state": pkg.state, "applied_changes": 0,
                       "content_sha256": pkg.content_sha256})
        run.diagnosis = diag
        usage = write_outputs(run, diag, res)
        run.event("node_finished", "report", {"node": "report"})
        run.event("diagnosis_ready", "report", diag.model_dump())
        run.trace({"kind": "usage", **usage})
        return {}

    g = StateGraph(GState)
    g.add_node("ingest_and_mask", n_ingest)
    g.add_node("triage", n_triage)
    g.add_node("hypothesize", n_hyp)
    g.add_node("investigate", n_inv)
    g.add_node("diagnose", n_diag)
    g.add_node("verify", n_verify)
    g.add_node("recommend", n_recommend)
    g.add_node("rec_verify", n_rec_verify)
    g.add_node("report", n_report)
    g.set_entry_point("ingest_and_mask")
    g.add_edge("ingest_and_mask", "triage")
    g.add_edge("triage", "hypothesize")
    g.add_edge("hypothesize", "investigate")
    g.add_edge("investigate", "diagnose")
    g.add_edge("diagnose", "verify")
    g.add_conditional_edges("verify", lambda s: s.get("route", "report"), {"investigate": "investigate", "report": "recommend"})
    g.add_edge("recommend", "rec_verify")
    g.add_edge("rec_verify", "report")
    g.add_edge("report", END)
    return g.compile()
