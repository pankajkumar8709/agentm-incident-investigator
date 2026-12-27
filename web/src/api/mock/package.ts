import type { ApprovalPackage, Decision, DecisionRequest, Recommendation } from '../../types/contracts';
import { DECISION_TO_STATE, effectiveState, validateDecisionInput } from '../../lib/approval';
import type { ScenarioKind } from './scenarios';

/** Thrown by the mock decision rules. `status` follows the backend: 409 invalid transition, 422 bad body. */
export class MockHttpError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'MockHttpError';
    this.status = status;
  }
}

const iso = (ms: number) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z');

function baseRec(incidentId: string): Recommendation {
  return {
    incident_id: incidentId,
    kind: 'investigate_further',
    summary: '',
    steps: [],
    risks: [],
    impact: {
      affected_components: [], upstream: [], downstream: [], change_blast_radius: '', user_visible_effect: '',
      urgency: 'medium', cost_of_inaction: '', computed_from: [],
    },
    validation: { pre_checks: [], post_checks: [], observation_window_minutes: 30, success_criteria: [] },
    rollback: { trigger_conditions: [], steps: [], estimated_minutes: null, reversibility: 'reversible', data_side_effects: '', evidence_ids: [] },
    alternatives: [],
    preconditions: [],
    risk_tier: 'low',
    reversibility: 'reversible',
    confidence: 0,
    abstained: false,
    missing_evidence: [],
    evidence_ids: [],
    verifier_notes: [],
    rejected_claims: [],
    generated_by: { model: 'mock', prompt_sha256: 'mock' },
  };
}

function remediation(incidentId: string, ev: string[]): Recommendation {
  const e = (i: number) => ev[Math.min(i, ev.length - 1)] ?? 'ev_001';
  return {
    ...baseRec(incidentId),
    kind: 'remediation',
    summary: 'Update stg_scan_events to select scanned_at instead of scan_ts, then rerun logistics_daily from stg_scan_events.',
    steps: [
      {
        n: 1, action_class: 'fix_schema_mapping', title: 'Map the renamed column in the staging model',
        description: 'raw.scan_events.scan_ts was renamed to scanned_at. The staging model still selects the old name.',
        target: { kind: 'file', ref: 'transform/stg_scan_events.sql', exists_verified: true },
        proposed_change: '--- a/transform/stg_scan_events.sql\n+++ b/transform/stg_scan_events.sql\n@@ -3,3 +3,3 @@\n-  SELECT scan_id, hub_id, scan_ts AS scanned_at\n+  SELECT scan_id, hub_id, scanned_at\n   FROM raw.scan_events',
        addresses_chain_step: 1, expected_effect: 'stg_scan_events binds again and the task succeeds.',
        requires_role: 'data-platform-oncall', evidence_ids: [e(2), e(3)],
      },
      {
        n: 2, action_class: 'rerun_pipeline', title: 'Rerun logistics_daily from stg_scan_events',
        description: 'Refresh the downstream marts that skipped as upstream_failed.',
        target: { kind: 'pipeline', ref: 'logistics_daily.stg_scan_events', exists_verified: true },
        proposed_change: 'airflow tasks clear logistics_daily -t stg_scan_events -d -y',
        addresses_chain_step: 2, expected_effect: 'marts.delivery_sla and marts.hub_throughput refresh.',
        requires_role: 'data-platform-oncall', evidence_ids: [e(1)],
      },
    ],
    risks: [
      { id: 'r1', description: 'Another consumer still reads scan_ts from raw.scan_events.', likelihood: 'low', severity: 'medium', mitigation: 'Search lineage for other readers before merging.', evidence_ids: [e(5)] },
      { id: 'r2', description: 'Rerun processes a backlog and delays the next scheduled run.', likelihood: 'medium', severity: 'low', mitigation: 'Run outside the peak scan window.', evidence_ids: [e(1)] },
    ],
    impact: {
      affected_components: ['stg_scan_events', 'mart_delivery_sla'],
      upstream: ['raw.scan_events', 'ingest_scans'],
      downstream: ['staging.hub_status', 'marts.delivery_sla', 'marts.hub_throughput'],
      change_blast_radius: 'One SQL model (stg_scan_events) and one task rerun. No data is deleted.',
      user_visible_effect: 'Delivery SLA and hub throughput dashboards are stale until the rerun completes.',
      urgency: 'high',
      cost_of_inaction: 'Marts stay stale and the SLA dashboard keeps showing yesterday\'s numbers.',
      computed_from: ['lineage', e(5)],
    },
    validation: {
      pre_checks: [
        { id: 'pre1', phase: 'pre', kind: 'sql', description: 'Confirm the new column exists in raw.scan_events', query: "SELECT column_name FROM information_schema.columns WHERE table_name = 'scan_events' AND column_name = 'scanned_at'", success_criterion: 'One row returned', query_guard_ok: true },
      ],
      post_checks: [
        { id: 'post1', phase: 'post', kind: 'sql', description: 'Staging table has fresh rows', query: 'SELECT max(scanned_at) FROM staging.scan_events', success_criterion: 'Max timestamp within 15 minutes of now', query_guard_ok: true },
        { id: 'post2', phase: 'post', kind: 'metric', description: 'Task stg_scan_events succeeds', query: null, success_criterion: 'Three consecutive green runs', query_guard_ok: null },
      ],
      observation_window_minutes: 45,
      success_criteria: ['Freshness alert clears', 'Downstream marts refreshed'],
    },
    rollback: {
      trigger_conditions: ['stg_scan_events fails after the change', 'Row count drops more than 20% against the previous day'],
      steps: ['Revert the model change in git', 'Clear the stg_scan_events task again'],
      estimated_minutes: 15, reversibility: 'reversible', data_side_effects: 'None. Staging tables are rebuilt on every run.',
      evidence_ids: [e(2)],
    },
    alternatives: [
      { description: 'Revert commit 7be41a2 in the ingest normalizer', why_not: 'Other consumers already adopted scanned_at; reverting would break them.' },
      { description: 'Add a compatibility view exposing scan_ts', why_not: 'Adds a second name for the same field and defers the cleanup.' },
    ],
    preconditions: ['Change window agreed with the data platform on-call', 'Reviewer has write access to the transform repo'],
    risk_tier: 'low',
    reversibility: 'reversible',
    confidence: 0.86,
    evidence_ids: ev.slice(0, 6),
    verifier_notes: ['Target file and task verified read-only against the platform.', 'All validation queries passed the SQL guard.'],
    rejected_claims: [{ claim: 'Partner API outage caused the failure', reason: 'Contradicted by ev_005 (error rate flat at 0.2%).' }],
  };
}

function investigate(incidentId: string, ev: string[]): Recommendation {
  return {
    ...baseRec(incidentId),
    kind: 'investigate_further',
    abstained: true,
    summary: 'Evidence is insufficient to name a root cause. No change is proposed. Collect the missing evidence below and re-run the investigation.',
    steps: [],
    missing_evidence: [
      'Orchestrator task logs older than the 24h retention window',
      'Warehouse job history for the revenue mart load',
      'Deploy history for the last 48 hours',
    ],
    impact: {
      ...baseRec(incidentId).impact,
      affected_components: ['marts.revenue'],
      urgency: 'medium',
      cost_of_inaction: 'The freshness breach stays unexplained and may recur.',
      computed_from: ev.slice(0, 1),
    },
    risk_tier: 'low',
    confidence: 0.32,
    evidence_ids: ev.slice(0, 2),
    alternatives: [{ description: 'Guess a rerun of the revenue mart load', why_not: 'Would mask the cause and could double-load data.' }],
    verifier_notes: ['Abstained: root-cause confidence below the recommendation threshold.'],
  };
}

function falseAlarm(incidentId: string, ev: string[]): Recommendation {
  return {
    ...baseRec(incidentId),
    kind: 'close_false_alarm',
    summary: 'Throughput is inside the seasonal baseline. Close the alert and raise its static threshold. No platform change is proposed.',
    steps: [
      {
        n: 1, action_class: 'tune_alert', title: 'Replace the static threshold with a seasonal baseline',
        description: 'The fixed threshold fires every peak day.',
        target: { kind: 'alert', ref: 'hub_throughput_low', exists_verified: true },
        proposed_change: '- threshold: 1200 rows/min\n+ threshold: seasonal_baseline(7d) * 0.6',
        addresses_chain_step: null, expected_effect: 'Alert stops firing on normal peaks.',
        requires_role: 'monitoring-owner', evidence_ids: ev.slice(0, 2),
      },
    ],
    risks: [{ id: 'r1', description: 'A lower threshold could hide a real slowdown.', likelihood: 'low', severity: 'low', mitigation: 'Review the alert after two weeks.', evidence_ids: ev.slice(0, 1) }],
    impact: { ...baseRec(incidentId).impact, affected_components: ['alert:hub_throughput_low'], urgency: 'low', change_blast_radius: 'One alert rule.', cost_of_inaction: 'On-call keeps getting paged for normal peaks.', computed_from: ev.slice(0, 1) },
    validation: { pre_checks: [], post_checks: [{ id: 'post1', phase: 'post', kind: 'manual', description: 'Alert stays quiet over the next peak', query: null, success_criterion: 'No page during the next peak window', query_guard_ok: null }], observation_window_minutes: 1440, success_criteria: ['No false pages for 7 days'] },
    rollback: { trigger_conditions: ['A real slowdown goes unalerted'], steps: ['Restore the previous static threshold'], estimated_minutes: 5, reversibility: 'reversible', data_side_effects: 'None.', evidence_ids: [] },
    alternatives: [{ description: 'Leave the alert as is', why_not: 'Keeps paging on-call for non-incidents.' }],
    risk_tier: 'low',
    confidence: 0.91,
    evidence_ids: ev.slice(0, 3),
  };
}

const RECS: Record<ScenarioKind, (id: string, ev: string[]) => Recommendation> = {
  schema_change: remediation,
  false_alarm: falseAlarm,
  insufficient: investigate,
  injection: investigate,
};

/** Builds a PENDING package that expires 24h after `now`. `evidenceIds` come from the scenario diagnosis so citations are clickable. */
export function buildMockPackage(kind: ScenarioKind, incidentId: string, evidenceIds: string[], now: number = Date.now()): ApprovalPackage {
  const rec = RECS[kind](incidentId, evidenceIds);
  return {
    schema_version: '2.0',
    package_id: `pkg_${incidentId}`,
    incident_id: incidentId,
    created_at: iso(now),
    expires_at: iso(now + 24 * 3600 * 1000),
    state: 'PENDING_APPROVAL',
    agent_stopped_at: 'human_approval_gate',
    applied_changes: 0,
    required_approver_role: rec.kind === 'remediation' ? 'data-platform-oncall' : 'on-call engineer',
    diagnosis_summary: {
      verdict: kind === 'false_alarm' ? 'false_alarm' : kind === 'schema_change' ? 'real_incident' : 'insufficient_evidence',
      domain: kind === 'schema_change' ? 'schema_contract' : 'other',
      severity: kind === 'schema_change' ? 'high' : 'low',
      root_cause: {
        summary: rec.kind === 'remediation' ? 'Rename of raw.scan_events.scan_ts to scanned_at broke stg_scan_events.' : rec.kind === 'close_false_alarm' ? 'No fault: normal seasonal peak.' : 'Not established.',
        component: kind === 'schema_change' ? 'raw.scan_events' : '',
        confidence: rec.confidence,
      },
    },
    recommendation: rec,
    evidence_index: evidenceIds.slice(0, 6).map((id) => ({ id })),
    decisions: [],
    supersedes: null,
    content_sha256: `mock-${incidentId}`,
  };
}

/** Same rules as agent/rec_schemas.apply_decision. Returns a new package; throws MockHttpError otherwise. Never executes anything. */
export function applyMockDecision(pkg: ApprovalPackage, req: DecisionRequest, now: number = Date.now()): ApprovalPackage {
  if (!(req.decision in DECISION_TO_STATE)) throw new MockHttpError(`unknown decision '${String(req.decision)}'`, 422);
  const st = effectiveState(pkg, now);
  if (st !== 'PENDING_APPROVAL') throw new MockHttpError(`package is ${st}; only PENDING_APPROVAL packages can be decided`, 409);
  const bad = validateDecisionInput(req);
  if (bad) throw new MockHttpError(bad, 422);
  const d: Decision = { decision: req.decision, reviewer: req.reviewer.trim(), comment: req.comment.trim(), ts: iso(now) };
  return { ...pkg, state: DECISION_TO_STATE[req.decision], decisions: [...pkg.decisions, d] };
}

/** Human-readable report for the mock `package.md` endpoint. */
export function renderMockPackageMd(pkg: ApprovalPackage): string {
  const r = pkg.recommendation;
  const lines = [
    `# Approval package ${pkg.package_id}`,
    '',
    `Incident: ${pkg.incident_id}  `,
    `State: ${effectiveState(pkg)}  `,
    `Expires: ${pkg.expires_at}  `,
    `Required approver: ${pkg.required_approver_role}`,
    '',
    '> Agent stopped at the human approval gate. Changes applied: 0.',
    '',
    `## Recommendation (${r.kind})`,
    r.summary,
    '',
    `Risk tier: ${r.risk_tier}. Reversibility: ${r.reversibility}. Confidence: ${Math.round(r.confidence * 100)}%.`,
  ];
  if (r.steps.length) {
    lines.push('', '## Steps (NOT EXECUTED, for a human to run)');
    for (const s of r.steps) lines.push('', `${s.n}. **${s.title}** (${s.target.kind}: ${s.target.ref})`, '', '```', s.proposed_change, '```');
  }
  if (r.missing_evidence.length) lines.push('', '## Missing evidence', ...r.missing_evidence.map((m) => `- ${m}`));
  if (pkg.decisions.length) lines.push('', '## Decisions', ...pkg.decisions.map((d) => `- ${d.ts} ${d.reviewer}: ${d.decision}${d.comment ? ` (${d.comment})` : ''}`));
  return lines.join('\n') + '\n';
}
