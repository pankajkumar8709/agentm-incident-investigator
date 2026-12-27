"""Level 02 contract: remediation recommendation, approval package and the approval state machine.

Everything here is DATA. Nothing in this module (or any module that uses it) applies a change to a system.
`proposed_change` fields hold text for a human to read (a diff or a command line); no code path executes them.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = "2.0"

ActionClass = Literal[
    "revert_commit", "restore_config", "restore_permission", "rerun_pipeline", "backfill_data", "adjust_quota",
    "fix_query", "fix_schema_mapping", "rotate_credential", "scale_resource", "escalate_vendor", "tune_alert",
    "close_no_action", "investigate_further", "other",
]
TargetKind = Literal["commit", "file", "table", "role", "service", "config", "pipeline", "quota", "alert", "other"]
Level = Literal["low", "medium", "high", "critical"]
Reversibility = Literal["reversible", "partially_reversible", "irreversible"]
RecKind = Literal["remediation", "investigate_further", "close_false_alarm"]
CheckPhase = Literal["pre", "post"]
CheckKind = Literal["sql", "metric", "log", "manual"]
DecisionKind = Literal["approve", "reject", "send_back"]
ApprovalState = Literal["PENDING_APPROVAL", "APPROVED", "REJECTED", "SENT_BACK", "EXPIRED", "SUPERSEDED"]

TERMINAL_STATES = {"APPROVED", "REJECTED", "SENT_BACK", "EXPIRED", "SUPERSEDED"}
# decision -> resulting state. Only a PENDING_APPROVAL package can be decided.
DECISION_TO_STATE: dict[str, str] = {"approve": "APPROVED", "reject": "REJECTED", "send_back": "SENT_BACK"}


class Target(BaseModel):
    kind: TargetKind = "other"
    ref: str = ""                 # e.g. commit sha, file path, schema.table, role/service-account id, task id
    exists_verified: bool = False  # set only by the recommendation verifier after checking the platform read-only


class RemediationStep(BaseModel):
    n: int
    action_class: ActionClass = "other"
    title: str = ""
    description: str = ""
    target: Target = Field(default_factory=Target)
    proposed_change: str = ""      # diff or command text for a human. NEVER executed by AgentM.
    addresses_chain_step: Optional[int] = None   # causal_chain step number this step fixes
    expected_effect: str = ""
    requires_role: str = ""        # e.g. "data-platform-oncall", "iam-admin"
    evidence_ids: list[str] = Field(default_factory=list)


class Risk(BaseModel):
    id: str = ""
    description: str = ""
    likelihood: Level = "medium"
    severity: Level = "medium"
    mitigation: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class Impact(BaseModel):
    affected_components: list[str] = Field(default_factory=list)   # from the diagnosis
    upstream: list[str] = Field(default_factory=list)              # from lineage (deterministic)
    downstream: list[str] = Field(default_factory=list)            # from lineage (deterministic)
    change_blast_radius: str = ""        # what the proposed change itself touches
    user_visible_effect: str = ""
    urgency: Level = "medium"
    cost_of_inaction: str = ""
    computed_from: list[str] = Field(default_factory=list)         # evidence ids and/or "lineage"


class ValidationCheck(BaseModel):
    id: str = ""
    phase: CheckPhase = "post"
    kind: CheckKind = "manual"
    description: str = ""
    query: Optional[str] = None          # read-only SELECT only; must pass agent.safety.guard.SqlGuard
    success_criterion: str = ""
    query_guard_ok: Optional[bool] = None  # set by the verifier


class ValidationPlan(BaseModel):
    pre_checks: list[ValidationCheck] = Field(default_factory=list)
    post_checks: list[ValidationCheck] = Field(default_factory=list)
    observation_window_minutes: int = 30
    success_criteria: list[str] = Field(default_factory=list)      # e.g. "alert metric back within baseline"


class RollbackPlan(BaseModel):
    trigger_conditions: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    estimated_minutes: Optional[int] = None
    reversibility: Reversibility = "reversible"
    data_side_effects: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class Alternative(BaseModel):
    description: str = ""
    why_not: str = ""


class RejectedClaim(BaseModel):
    claim: str
    reason: str


class Recommendation(BaseModel):
    incident_id: str = ""
    kind: RecKind = "investigate_further"
    summary: str = ""
    steps: list[RemediationStep] = Field(default_factory=list)
    risks: list[Risk] = Field(default_factory=list)
    impact: Impact = Field(default_factory=Impact)
    validation: ValidationPlan = Field(default_factory=ValidationPlan)
    rollback: RollbackPlan = Field(default_factory=RollbackPlan)
    alternatives: list[Alternative] = Field(default_factory=list)
    preconditions: list[str] = Field(default_factory=list)
    risk_tier: Level = "medium"             # computed by rules in the verifier, never by the LLM
    reversibility: Reversibility = "reversible"   # computed by rules in the verifier
    confidence: float = 0.0                  # = diagnosis root-cause confidence, capped by the verifier
    abstained: bool = False                  # True when kind != "remediation" because evidence was weak
    missing_evidence: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    verifier_notes: list[str] = Field(default_factory=list)
    rejected_claims: list[RejectedClaim] = Field(default_factory=list)
    generated_by: dict[str, Any] = Field(default_factory=dict)   # model, prompt sha256


class Decision(BaseModel):
    decision: DecisionKind
    reviewer: str
    comment: str = ""
    ts: str = ""


class ApprovalPackage(BaseModel):
    schema_version: str = SCHEMA_VERSION
    package_id: str = ""
    incident_id: str = ""
    created_at: str = ""
    expires_at: str = ""
    state: ApprovalState = "PENDING_APPROVAL"
    agent_stopped_at: Literal["human_approval_gate"] = "human_approval_gate"
    applied_changes: Literal[0] = 0            # always 0: AgentM never applies anything
    required_approver_role: str = "on-call engineer"
    diagnosis_summary: dict[str, Any] = Field(default_factory=dict)   # verdict, domain, severity, root cause, confidence, chain, timeline
    recommendation: Recommendation = Field(default_factory=Recommendation)
    evidence_index: list[dict[str, Any]] = Field(default_factory=list)  # every evidence item cited anywhere in the package
    decisions: list[Decision] = Field(default_factory=list)
    supersedes: Optional[str] = None
    content_sha256: str = ""


# ---------------------------------------------------------------- helpers (pure functions)
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def default_expiry(created: Optional[datetime] = None, hours: int = 24) -> str:
    return iso((created or _utcnow()) + timedelta(hours=hours))


def content_hash(pkg: ApprovalPackage) -> str:
    """SHA-256 over the immutable content (everything except state, decisions and the hash itself)."""
    d = pkg.model_dump(exclude={"state", "decisions", "content_sha256"})
    return hashlib.sha256(json.dumps(d, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()


class InvalidTransition(Exception):
    pass


def effective_state(pkg: ApprovalPackage, now: Optional[datetime] = None) -> str:
    """A PENDING package past its expiry is EXPIRED (fail closed)."""
    if pkg.state == "PENDING_APPROVAL" and pkg.expires_at:
        try:
            exp = datetime.strptime(pkg.expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if (now or _utcnow()) >= exp:
                return "EXPIRED"
        except ValueError:
            return "EXPIRED"      # unparseable expiry fails closed
    return pkg.state


def apply_decision(pkg: ApprovalPackage, decision: Decision, now: Optional[datetime] = None) -> ApprovalPackage:
    """Record a human decision. Returns a new package; raises InvalidTransition otherwise.

    This only changes the approval record. It never executes the proposed change."""
    st = effective_state(pkg, now)
    if st != "PENDING_APPROVAL":
        raise InvalidTransition(f"package is {st}; only PENDING_APPROVAL packages can be decided")
    if decision.decision not in DECISION_TO_STATE:
        raise InvalidTransition(f"unknown decision {decision.decision!r}")
    if not decision.reviewer.strip():
        raise InvalidTransition("reviewer identity is required")
    if decision.decision in ("reject", "send_back") and not decision.comment.strip():
        raise InvalidTransition(f"a comment is required to {decision.decision}")
    if content_hash(pkg) != pkg.content_sha256:
        raise InvalidTransition("package content hash mismatch (tampered or stale)")
    d = decision.model_copy(update={"ts": decision.ts or iso(now or _utcnow())})
    return pkg.model_copy(update={"state": DECISION_TO_STATE[decision.decision], "decisions": [*pkg.decisions, d]})
