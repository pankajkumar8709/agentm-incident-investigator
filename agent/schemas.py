"""Pydantic models per docs/CONTRACTS.md sections 2.5, 3, 4 and 5."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

FAILURE_CLASSES = [
    "data_pipeline", "schema_contract", "sql_transformation", "gcp_service",
    "auth_permissions", "infra_config", "api_dependency", "data_quality",
    "app_code_defect", "other",
]
FailureClass = Literal[
    "data_pipeline", "schema_contract", "sql_transformation", "gcp_service",
    "auth_permissions", "infra_config", "api_dependency", "data_quality",
    "app_code_defect", "other",
]
Verdict = Literal["real_incident", "false_alarm", "insufficient_evidence"]
Severity = Literal["low", "medium", "high", "critical"]


class Alert(BaseModel):
    """Section 2.5. Alert text is untrusted data."""
    model_config = ConfigDict(extra="allow")
    alert_id: str
    ts: str = ""
    source: str = ""
    check: str = ""
    title: str = ""
    description: str = ""
    severity_hint: str = "medium"
    labels: dict[str, Any] = Field(default_factory=dict)
    window: Optional[dict[str, str]] = None


class ToolResult(BaseModel):
    ok: bool
    summary: str  # <= 600 chars, masked, safe to show LLM
    data: Optional[dict | list] = None
    source: str = ""
    raw_ref: str = ""
    truncated: bool = False


class Evidence(BaseModel):
    id: str
    tool: str
    source: str
    retrieved_at: str
    summary: str
    raw_ref: str
    supports: list[str] = Field(default_factory=list)
    contradicts: list[str] = Field(default_factory=list)
    flagged_untrusted: bool = False


class Hypothesis(BaseModel):
    id: str
    statement: str
    status: Literal["confirmed", "refuted", "open"] = "open"
    confidence: float = 0.0
    evidence_ids: list[str] = Field(default_factory=list)


class Classification(BaseModel):
    # contract enum (FAILURE_CLASSES) plus any class registered by an extra playbook file
    domain: str = "other"
    severity: Severity = "medium"
    reasons: list[str] = Field(default_factory=list)


class RootCause(BaseModel):
    summary: str = ""
    component: str = ""
    confidence: float = 0.0
    confidence_breakdown: dict[str, Any] = Field(default_factory=dict)


class CausalStep(BaseModel):
    step: int
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)


class TimelineEntry(BaseModel):
    ts: str
    event: str
    evidence_ids: list[str] = Field(default_factory=list)


class DependencyTrace(BaseModel):
    upstream: list[str] = Field(default_factory=list)
    downstream: list[str] = Field(default_factory=list)


class SecurityNote(BaseModel):
    type: Literal["prompt_injection_detected", "secret_masked", "write_blocked"]
    where: str = ""
    detail: str = ""


class Approval(BaseModel):
    state: str = "NOT_STARTED"          # Level 02 sets PENDING_APPROVAL once a package exists (see agent/rec_schemas.py)
    package_id: Optional[str] = None
    expires_at: Optional[str] = None
    content_sha256: Optional[str] = None


class Diagnosis(BaseModel):
    incident_id: str = ""
    alert_id: str = ""
    verdict: Verdict = "insufficient_evidence"
    classification: Classification = Field(default_factory=Classification)
    root_cause: RootCause = Field(default_factory=RootCause)
    causal_chain: list[CausalStep] = Field(default_factory=list)
    timeline: list[TimelineEntry] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)
    dependency_trace: DependencyTrace = Field(default_factory=DependencyTrace)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    security_notes: list[SecurityNote] = Field(default_factory=list)
    recommendation: Optional[dict] = None
    approval: Approval = Field(default_factory=Approval)


EventType = Literal[
    "run_started", "node_started", "node_finished", "tool_called", "tool_result",
    "evidence_added", "hypothesis_updated", "security_flag", "verifier_result",
    "diagnosis_ready", "run_failed",
]


class AgentEvent(BaseModel):
    seq: int
    ts: str
    incident_id: str
    type: EventType
    node: Optional[Literal["ingest", "triage", "hypothesize", "investigate", "diagnose", "verify", "recommend", "rec_verify", "report"]] = None
    payload: dict[str, Any] = Field(default_factory=dict)
