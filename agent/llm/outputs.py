"""Pydantic models for LLM JSON outputs (lenient: defaults + coercion; strict checks happen in the verifier)."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from ..schemas import FAILURE_CLASSES


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return default


class HypItem(BaseModel):
    statement: str
    playbook_id: Optional[str] = None
    prior: float = 0.2
    rationale: str = ""

    @field_validator("prior", mode="before")
    @classmethod
    def _p(cls, v: Any) -> float:
        return _f(v, 0.2)


class HypothesizeOut(BaseModel):
    hypotheses: list[HypItem] = Field(default_factory=list)


class Assessment(BaseModel):
    evidence_id: str = ""
    summary: str = ""
    supports: list[str] = Field(default_factory=list)
    contradicts: list[str] = Field(default_factory=list)
    strength: str = "circumstantial"      # direct | circumstantial | weak
    event_ts: Optional[str] = None


class HypUpdate(BaseModel):
    id: str
    status: str = "open"
    confidence: float = 0.0

    @field_validator("status")
    @classmethod
    def _s(cls, v: str) -> str:
        return v if v in ("confirmed", "refuted", "open") else "open"

    @field_validator("confidence", mode="before")
    @classmethod
    def _c(cls, v: Any) -> float:
        return _f(v)


class NextCall(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    tests: list[str] = Field(default_factory=list)
    rationale: str = ""


class StepOut(BaseModel):
    assessments: list[Assessment] = Field(default_factory=list)
    hypothesis_updates: list[HypUpdate] = Field(default_factory=list)
    new_hypotheses: list[HypItem] = Field(default_factory=list)
    decision: str = "continue"           # continue | stop
    stop_reason: str = ""
    next_call: Optional[NextCall] = None


class TriageOut(BaseModel):
    verdict: str = "real_incident"
    domain: str = "other"
    severity: str = "medium"
    confidence: float = 0.5
    reasons: list[str] = Field(default_factory=list)
    entity: str = ""            # most relevant component/table/task for the signal
    hypotheses: list[HypItem] = Field(default_factory=list)   # optional: lets triage and hypothesize share one LLM call
    # optional first investigation step in the same call (assess the sweep evidence, pick the next call); hypothesis ids are h1..hN
    # in the order of `hypotheses`
    assessments: list[Assessment] = Field(default_factory=list)
    hypothesis_updates: list[HypUpdate] = Field(default_factory=list)
    decision: str = "continue"
    stop_reason: str = ""
    next_call: Optional[NextCall] = None

    @field_validator("verdict")
    @classmethod
    def _v(cls, v: str) -> str:
        return v if v in ("real_incident", "false_alarm", "insufficient_evidence") else "real_incident"

    @field_validator("severity")
    @classmethod
    def _s(cls, v: str) -> str:
        return v if v in ("low", "medium", "high", "critical") else "medium"

    @field_validator("confidence", mode="before")
    @classmethod
    def _c(cls, v: Any) -> float:
        return _f(v, 0.5)


class RC(BaseModel):
    summary: str = ""
    component: str = ""
    hypothesis_id: str = ""
    self_confidence: float = 0.5

    @field_validator("self_confidence", mode="before")
    @classmethod
    def _c(cls, v: Any) -> float:
        return _f(v, 0.5)


class ChainItem(BaseModel):
    step: int = 0
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)


class TimelineItem(BaseModel):
    ts: str = ""
    event: str
    evidence_ids: list[str] = Field(default_factory=list)


class Contra(BaseModel):
    evidence_id: str
    resolution: str = ""


class HypStatus(BaseModel):
    id: str
    status: str = "open"
    evidence_ids: list[str] = Field(default_factory=list)


class DiagnoseOut(BaseModel):
    verdict: str = "real_incident"
    domain: str = "other"
    severity: str = "medium"
    severity_reasons: list[str] = Field(default_factory=list)
    root_cause: RC = Field(default_factory=RC)
    causal_chain: list[ChainItem] = Field(default_factory=list)
    timeline: list[TimelineItem] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)
    contradictions_addressed: list[Contra] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    hypothesis_status: list[HypStatus] = Field(default_factory=list)


# ---------------------------------------------------------------- Level 02: recommendation drafting
def _enum(allowed: tuple[str, ...], default: str):
    def check(v: Any) -> str:
        return v if v in allowed else default
    return check


_LEVELS = ("low", "medium", "high", "critical")


class RecTarget(BaseModel):
    kind: str = "other"
    ref: str = ""            # taken from evidence only; existence is verified by code, never claimed here

    @field_validator("kind", mode="before")
    @classmethod
    def _k(cls, v: Any) -> str:
        return _enum(("commit", "file", "table", "role", "service", "config", "pipeline", "quota", "alert", "other"), "other")(v)


class RecStep(BaseModel):
    n: int = 0
    action_class: str = "other"
    title: str = ""
    description: str = ""
    target: RecTarget = Field(default_factory=RecTarget)
    proposed_change: str = ""      # text a human would run later; never applied by the agent
    addresses_chain_step: Optional[int] = None
    expected_effect: str = ""
    requires_role: str = ""
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("action_class", mode="before")
    @classmethod
    def _a(cls, v: Any) -> str:
        return _enum(("revert_commit", "restore_config", "restore_permission", "rerun_pipeline", "backfill_data", "adjust_quota",
                      "fix_query", "fix_schema_mapping", "rotate_credential", "scale_resource", "escalate_vendor", "tune_alert",
                      "close_no_action", "investigate_further", "other"), "other")(v)

    @field_validator("addresses_chain_step", mode="before")
    @classmethod
    def _c(cls, v: Any) -> Optional[int]:
        try:
            return int(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None


class RecRisk(BaseModel):
    id: str = ""
    description: str = ""
    likelihood: str = "medium"
    severity: str = "medium"
    mitigation: str = ""
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("likelihood", "severity", mode="before")
    @classmethod
    def _l(cls, v: Any) -> str:
        return _enum(_LEVELS, "medium")(v)


class RecImpact(BaseModel):
    change_blast_radius: str = ""
    user_visible_effect: str = ""
    urgency: str = "medium"
    cost_of_inaction: str = ""

    @field_validator("urgency", mode="before")
    @classmethod
    def _u(cls, v: Any) -> str:
        return _enum(_LEVELS, "medium")(v)


class RecCheck(BaseModel):
    id: str = ""
    kind: str = "manual"
    description: str = ""
    query: Optional[str] = None      # read-only SELECT only; code re-checks it with SqlGuard
    success_criterion: str = ""

    @field_validator("kind", mode="before")
    @classmethod
    def _k(cls, v: Any) -> str:
        return _enum(("sql", "metric", "log", "manual"), "manual")(v)


class RecValidation(BaseModel):
    pre_checks: list[RecCheck] = Field(default_factory=list)
    post_checks: list[RecCheck] = Field(default_factory=list)
    observation_window_minutes: int = 30
    success_criteria: list[str] = Field(default_factory=list)

    @field_validator("observation_window_minutes", mode="before")
    @classmethod
    def _w(cls, v: Any) -> int:
        try:
            return max(1, min(int(v), 10080))
        except (TypeError, ValueError):
            return 30


class RecRollback(BaseModel):
    trigger_conditions: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    estimated_minutes: Optional[int] = None
    data_side_effects: str = ""
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("estimated_minutes", mode="before")
    @classmethod
    def _e(cls, v: Any) -> Optional[int]:
        try:
            return max(0, int(v)) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None


class RecAlternative(BaseModel):
    description: str = ""
    why_not: str = ""


class RecommendOut(BaseModel):
    """LLM-authored wording of a Recommendation.

    Deliberately has NO risk_tier, reversibility, confidence, Target.exists_verified or ValidationCheck.query_guard_ok:
    those are computed by code (agent/rec_verifier.py)."""
    kind: str = "investigate_further"
    summary: str = ""
    steps: list[RecStep] = Field(default_factory=list)
    risks: list[RecRisk] = Field(default_factory=list)
    impact: RecImpact = Field(default_factory=RecImpact)
    validation: RecValidation = Field(default_factory=RecValidation)
    rollback: RecRollback = Field(default_factory=RecRollback)
    alternatives: list[RecAlternative] = Field(default_factory=list)
    preconditions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("kind", mode="before")
    @classmethod
    def _k(cls, v: Any) -> str:
        return _enum(("remediation", "investigate_further", "close_false_alarm"), "investigate_further")(v)
