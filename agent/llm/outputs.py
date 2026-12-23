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
