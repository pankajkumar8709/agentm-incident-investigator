"""LangGraph definition:
ingest_and_mask -> triage -> hypothesize -> investigate -> diagnose -> verify -> (investigate | report)

Heavy mutable state (evidence, hypotheses, budgets) lives in the Run object closed over by the nodes, so graph
state only carries control flow. The verifier may send the investigation back once (max_verify_retries)."""
from __future__ import annotations

from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph

from . import nodes
from .report import build_diagnosis, write_outputs
from .run import Run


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

    def n_report(s: GState) -> GState:
        run.event("node_started", "report", {"node": "report"})
        res = run.verify_res
        diag = build_diagnosis(run, res)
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
    g.add_node("report", n_report)
    g.set_entry_point("ingest_and_mask")
    g.add_edge("ingest_and_mask", "triage")
    g.add_edge("triage", "hypothesize")
    g.add_edge("hypothesize", "investigate")
    g.add_edge("investigate", "diagnose")
    g.add_edge("diagnose", "verify")
    g.add_conditional_edges("verify", lambda s: s.get("route", "report"), {"investigate": "investigate", "report": "report"})
    g.add_edge("report", END)
    return g.compile()
