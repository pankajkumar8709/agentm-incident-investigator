"""Shared hand-built Diagnosis/Recommendation for package tests (no LLM)."""
from __future__ import annotations

from agent.rec_schemas import (Alternative, Impact, Recommendation, RemediationStep, Risk, RollbackPlan, Target,
                               ValidationCheck, ValidationPlan)
from agent.schemas import (CausalStep, Classification, Diagnosis, Evidence, Hypothesis, RootCause, TimelineEntry)

SECRET = "sk_live_ABCDEF1234567890abcdef"


def make_diag(incident_id="inc_0001", verdict="real_incident", confidence=0.9) -> Diagnosis:
    ev = [Evidence(id=f"ev_00{i}", tool="query_logs", source=f"logs/{i}.jsonl", retrieved_at="2026-01-01T00:00:00Z",
                   summary=f"summary {i} token={SECRET}" if i == 1 else f"summary {i}", raw_ref=f"evidence/ev_00{i}.json")
          for i in (1, 2, 3, 4)]
    return Diagnosis(
        incident_id=incident_id, alert_id="alert_1", verdict=verdict,
        classification=Classification(domain="schema_contract", severity="high"),
        root_cause=RootCause(summary="Column renamed upstream", component="ingest.orders", confidence=confidence,
                             confidence_breakdown={"evidence": 0.8, "weights": {"a": 1}}),
        causal_chain=[CausalStep(step=1, statement="commit renamed col", evidence_ids=["ev_001"])],
        timeline=[TimelineEntry(ts="2026-01-01T00:00:00Z", event="deploy", evidence_ids=["ev_002"])],
        affected_components=["ingest.orders"], hypotheses=[Hypothesis(id="h1", statement="s", evidence_ids=["ev_003"])],
        evidence=ev, missing_evidence=["deploy log"])


def make_rec(kind="remediation", risk_tier="medium", incident_id="inc_0001") -> Recommendation:
    if kind != "remediation":
        return Recommendation(incident_id=incident_id, kind=kind, summary="not enough evidence", abstained=True,
                              missing_evidence=["warehouse audit log"],
                              steps=[RemediationStep(n=1, action_class="investigate_further", title="Read audit log",
                                                     description="Query the audit log read-only")] if kind == "investigate_further" else [])
    return Recommendation(
        incident_id=incident_id, kind="remediation", summary="Revert the rename", risk_tier=risk_tier, confidence=0.9,
        steps=[RemediationStep(n=1, action_class="revert_commit", title="Revert commit", description="revert it",
                               target=Target(kind="commit", ref="abc1234", exists_verified=True),
                               proposed_change="git revert abc1234\n```\nnested fence\n```", requires_role="data-platform-oncall",
                               evidence_ids=["ev_001"])],
        risks=[Risk(id="r1", description="breaks | consumers", mitigation="canary", evidence_ids=["ev_004"])],
        impact=Impact(affected_components=["ingest.orders"], downstream=["mart.sales"], change_blast_radius="one table",
                      cost_of_inaction="stale dashboards", computed_from=["lineage", "ev_002"]),
        validation=ValidationPlan(pre_checks=[ValidationCheck(id="c1", phase="pre", kind="sql", description="count",
                                                              query="SELECT 1", success_criterion="1 row")],
                                  post_checks=[ValidationCheck(id="c2", phase="post", description="alert clears")],
                                  success_criteria=["alert clears"], observation_window_minutes=45),
        rollback=RollbackPlan(trigger_conditions=["errors rise"], steps=["re-apply commit"], estimated_minutes=10),
        alternatives=[Alternative(description="hotfix mapping", why_not="riskier")], evidence_ids=["ev_001"])
