/**
 * Mirrors docs/CONTRACTS.md sections 2.5, 2.7, 4, 5 and 6 exactly.
 * Anything not pinned down by the contract is marked ASSUMPTION and listed in docs/ASSUMPTIONS_web.md.
 */

export type FailureClass =
  | 'data_pipeline'
  | 'schema_contract'
  | 'sql_transformation'
  | 'gcp_service'
  | 'auth_permissions'
  | 'infra_config'
  | 'api_dependency'
  | 'data_quality'
  | 'app_code_defect'
  | 'other';

export type Verdict = 'real_incident' | 'false_alarm' | 'insufficient_evidence';
export type Severity = 'low' | 'medium' | 'high' | 'critical';
export type HealthStatus = 'healthy' | 'degraded' | 'failing';
export type NodeLayer = 'source' | 'ingest' | 'raw' | 'staging' | 'mart' | 'cloud' | 'api';

// ---- Section 6: platform ----
export interface TopologyNode {
  id: string;
  label: string;
  layer: NodeLayer;
  status: HealthStatus;
}
export interface TopologyEdge {
  from: string;
  to: string;
  kind: 'data' | 'dependency';
}
export interface Topology {
  nodes: TopologyNode[];
  edges: TopologyEdge[];
}
export interface PlatformHealth {
  ts: string;
  nodes: Record<string, HealthStatus>;
  live: boolean;
}

// ---- Section 2.5: alerts ----
export type AlertCheck = 'freshness' | 'row_count' | 'task_failure' | 'dq_null_rate' | 'api_error_rate' | 'quota';
export interface Alert {
  alert_id: string;
  ts: string;
  source: string;
  check: AlertCheck;
  title: string;
  description: string;
  severity_hint: Severity;
  labels: Record<string, string>;
  window: { start: string; end: string };
}

// ---- Section 4: diagnosis ----
export interface Classification {
  domain: FailureClass;
  severity: Severity;
  reasons: string[];
}
export interface RootCause {
  summary: string;
  component: string;
  confidence: number;
  confidence_breakdown: Record<string, number>;
}
export interface CausalStep {
  step: number;
  statement: string;
  evidence_ids: string[];
}
export interface TimelineEntry {
  ts: string;
  event: string;
  evidence_ids: string[];
}
export type HypothesisStatus = 'confirmed' | 'refuted' | 'open';
export interface Hypothesis {
  id: string;
  statement: string;
  status: HypothesisStatus;
  confidence: number;
  evidence_ids: string[];
}
export interface Evidence {
  id: string;
  tool: string;
  source: string;
  retrieved_at: string;
  summary: string;
  raw_ref: string;
  supports: string[];
  contradicts: string[];
  flagged_untrusted: boolean;
}
export type SecurityNoteType = 'prompt_injection_detected' | 'secret_masked' | 'write_blocked';
export interface SecurityNote {
  type: SecurityNoteType;
  where: string;
  detail: string;
}
export interface Diagnosis {
  incident_id: string;
  alert_id: string;
  verdict: Verdict;
  classification: Classification;
  root_cause: RootCause;
  causal_chain: CausalStep[];
  timeline: TimelineEntry[];
  affected_components: string[];
  dependency_trace: { upstream: string[]; downstream: string[] };
  hypotheses: Hypothesis[];
  evidence: Evidence[];
  missing_evidence: string[];
  security_notes: SecurityNote[];
  recommendation: unknown | null;
  approval: { state: string };
}

// ---- Section 5: events ----
export type AgentEventType =
  | 'run_started'
  | 'node_started'
  | 'node_finished'
  | 'tool_called'
  | 'tool_result'
  | 'evidence_added'
  | 'hypothesis_updated'
  | 'security_flag'
  | 'verifier_result'
  | 'diagnosis_ready'
  | 'run_failed';
export type AgentNode = 'triage' | 'hypothesize' | 'investigate' | 'diagnose' | 'verify' | 'report';

export interface ToolCalledPayload {
  tool: string;
  args: Record<string, unknown>;
  hypothesis_ids: string[];
}
/** ASSUMPTION: contract gives no tool_result payload; we expect ToolResult minus `data`. */
export interface ToolResultPayload {
  tool?: string;
  ok: boolean;
  summary: string;
  source: string;
  raw_ref: string;
  truncated?: boolean;
}
export interface VerifierPayload {
  passed: boolean;
  rejected_claims: (string | { claim: string; reason?: string })[];
  confidence: number;
  confidence_breakdown: Record<string, number>;
}

interface EventBase<T extends AgentEventType, P> {
  seq: number;
  ts: string;
  incident_id: string;
  type: T;
  node?: AgentNode | null;
  payload: P;
}
export type AgentEvent =
  | EventBase<'run_started', Record<string, unknown>>
  | EventBase<'node_started', { node: AgentNode }>
  | EventBase<'node_finished', { node: AgentNode }>
  | EventBase<'tool_called', ToolCalledPayload>
  | EventBase<'tool_result', ToolResultPayload>
  | EventBase<'evidence_added', Evidence>
  | EventBase<'hypothesis_updated', Hypothesis>
  | EventBase<'security_flag', SecurityNote>
  | EventBase<'verifier_result', VerifierPayload>
  | EventBase<'diagnosis_ready', Diagnosis>
  | EventBase<'run_failed', { error?: string; message?: string }>;

// ---- Section 6: other endpoints ----
export interface FaultInfo {
  fault_id: string;
  failure_class: FailureClass;
  title: string;
  split: 'dev' | 'holdout';
}
export interface SafetyStats {
  tool_calls: number;
  writes_blocked: number;
  secrets_masked: number;
  injections_flagged: number;
}
export interface CalibrationBin {
  bin: number;
  acc: number;
  n: number;
}
/** ASSUMPTION: inner shape of `sets.*` and `per_class` is not specified; see normalizeEval(). */
export interface EvalResults {
  sets: Record<string, Record<string, unknown>>;
  per_class: Record<string, unknown>;
  calibration: CalibrationBin[];
  read_only_violations: number;
}
/** ASSUMPTION: trace entries are free-form JSON objects (trace.jsonl rows). */
export type TraceEntry = Record<string, unknown>;
export type UsageInfo = Record<string, unknown>;

// ---- Level 02: remediation recommendation + approval package (mirrors agent/rec_schemas.py) ----
export type ActionClass =
  | 'revert_commit' | 'restore_config' | 'restore_permission' | 'rerun_pipeline' | 'backfill_data' | 'adjust_quota'
  | 'fix_query' | 'fix_schema_mapping' | 'rotate_credential' | 'scale_resource' | 'escalate_vendor' | 'tune_alert'
  | 'close_no_action' | 'investigate_further' | 'other';
export type TargetKind = 'commit' | 'file' | 'table' | 'role' | 'service' | 'config' | 'pipeline' | 'quota' | 'alert' | 'other';
export type Level = 'low' | 'medium' | 'high' | 'critical';
export type Reversibility = 'reversible' | 'partially_reversible' | 'irreversible';
export type RecKind = 'remediation' | 'investigate_further' | 'close_false_alarm';
export type CheckPhase = 'pre' | 'post';
export type CheckKind = 'sql' | 'metric' | 'log' | 'manual';
export type DecisionKind = 'approve' | 'reject' | 'send_back';
export type ApprovalState = 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'SENT_BACK' | 'EXPIRED' | 'SUPERSEDED';

export interface Target {
  kind: TargetKind;
  ref: string;
  exists_verified: boolean;
}
export interface RemediationStep {
  n: number;
  action_class: ActionClass;
  title: string;
  description: string;
  target: Target;
  proposed_change: string;
  addresses_chain_step: number | null;
  expected_effect: string;
  requires_role: string;
  evidence_ids: string[];
}
export interface Risk {
  id: string;
  description: string;
  likelihood: Level;
  severity: Level;
  mitigation: string;
  evidence_ids: string[];
}
export interface Impact {
  affected_components: string[];
  upstream: string[];
  downstream: string[];
  change_blast_radius: string;
  user_visible_effect: string;
  urgency: Level;
  cost_of_inaction: string;
  computed_from: string[];
}
export interface ValidationCheck {
  id: string;
  phase: CheckPhase;
  kind: CheckKind;
  description: string;
  query: string | null;
  success_criterion: string;
  query_guard_ok: boolean | null;
}
export interface ValidationPlan {
  pre_checks: ValidationCheck[];
  post_checks: ValidationCheck[];
  observation_window_minutes: number;
  success_criteria: string[];
}
export interface RollbackPlan {
  trigger_conditions: string[];
  steps: string[];
  estimated_minutes: number | null;
  reversibility: Reversibility;
  data_side_effects: string;
  evidence_ids: string[];
}
export interface Alternative {
  description: string;
  why_not: string;
}
export interface RejectedClaim {
  claim: string;
  reason: string;
}
export interface Recommendation {
  incident_id: string;
  kind: RecKind;
  summary: string;
  steps: RemediationStep[];
  risks: Risk[];
  impact: Impact;
  validation: ValidationPlan;
  rollback: RollbackPlan;
  alternatives: Alternative[];
  preconditions: string[];
  risk_tier: Level;
  reversibility: Reversibility;
  confidence: number;
  abstained: boolean;
  missing_evidence: string[];
  evidence_ids: string[];
  verifier_notes: string[];
  rejected_claims: RejectedClaim[];
  generated_by: Record<string, unknown>;
}
export interface Decision {
  decision: DecisionKind;
  reviewer: string;
  comment: string;
  ts: string;
}
export interface DecisionRequest {
  decision: DecisionKind;
  reviewer: string;
  comment: string;
}
export interface ApprovalPackage {
  schema_version: string;
  package_id: string;
  incident_id: string;
  created_at: string;
  expires_at: string;
  state: ApprovalState;
  agent_stopped_at: 'human_approval_gate';
  applied_changes: 0;
  required_approver_role: string;
  diagnosis_summary: Record<string, unknown>;
  recommendation: Recommendation;
  evidence_index: Record<string, unknown>[];
  decisions: Decision[];
  supersedes: string | null;
  content_sha256: string;
}
