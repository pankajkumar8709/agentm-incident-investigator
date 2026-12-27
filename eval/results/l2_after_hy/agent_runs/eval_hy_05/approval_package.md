# Approval package pkg_eval_hy_05_1

## Decision needed

No change is proposed (kind: investigate_further). The decision is whether to accept this read-only follow-up plan. Incident `eval_hy_05`. Risk tier: **low**. Required approver role: **on-call engineer**. Expires at 2026-12-26T15:30:49Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `auth_permissions` / `high`
- Root cause: bigquery.tables.updateData permission was revoked from the service account sa-ingest@fedex-sim.iam, preventing it from updating the raw.rates table
- Component: `sa-ingest@fedex-sim.iam`
- Confidence: 0.94 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=1.0, llm_self_assessment=0.9, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: ingest_rates, warehouse/raw.rates, marts.revenue_daily

Causal chain:

1. Permission bigquery.tables.updateData was removed from sa-ingest@fedex-sim.iam (least‑privilege review) (evidence: ev_013, ev_015)
2. Subsequent BigQuery updateData calls return PERMISSION_DENIED for that principal (evidence: ev_008, ev_015)
3. ingest_rates task fails with CloudError PERMISSION_DENIED while trying to write to warehouse/raw.rates (evidence: ev_004, ev_002, ev_003)
4. Monitoring raised a task_failure alert for ingest_rates (evidence: ev_002)

Timeline:

- `2026-12-25T18:35:27Z` IAM audit shows PERMISSION_DENIED for bigquery.tables.updateData on sa-ingest@fedex-sim.iam (ev_015)
- `2026-12-25T18:35:29Z` Orchestrator log records CloudError PERMISSION_DENIED in ingest_rates task (ev_004)
- `2026-12-25T18:38:05.696Z` Pipeline run marked failed due to ingest_rates failure (ev_003)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_013 | search_tickets | tickets/tickets.jsonl | 2026-12-25T15:29:48.459Z | 2 tickets: Planned maintenance window; SEC-604: least-privilege review of BigQuery roles | evidence/ev_013.json |
| ev_015 | get_iam_events | cloud/audit.jsonl+iam.json | 2026-12-25T15:29:51.936Z | 3 audit events, statuses {'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jobUser', 'roles/storage.objectViewer', 'roles/partnerapi.rateReader'] do not grant it (granted by no listed role) | evidence/ev_015.json |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | 2026-12-25T15:29:47.647Z | 995 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jobUser', 'roles/storage.objectViewer', 'roles/partnerapi.rateReader'] do not grant it (granted by no | evidence/ev_008.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T15:29:47.114Z | 6 log lines matched (levels {'ERROR': 4, 'WARN': 2}); 18:35:29 ERROR orchestrator/ingest_rates: [2026-12-25T18:35:29.874Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 18:36:07 ERROR orchestrator/ingest_rates: [2026-12-25T18:36:07.441Z] {taskinstance.py:1946} ERROR - Task failed | evidence/ev_004.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-25T15:29:46.979Z | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-25T15:29:47.041Z | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: ingest_rates); ingest_rates=failed (CloudError: PERMISSION_DENIED: Permission 'bigquery.tables.update | evidence/ev_003.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

**No change is proposed.** Permission bigquery.tables.updateData was revoked from service account sa-ingest@fedex-sim.iam, causing ingest_rates failures. Exact IAM object (role or policy binding) that was modified is not identified in the evidence, preventing a precise restore action.

Next read-only steps:

- see missing evidence below

Preconditions:

- Run the read-only checks listed under missing_evidence and re-run the investigation.

## Impact and blast radius

- Affected components: ingest_rates, warehouse/raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily
- Blast radius of the change: n/a
- User-visible effect: n/a
- Urgency: medium
- Cost of inaction: n/a
- Computed from: lineage, diagnosis.affected_components

## Risks

Overall risk tier: **low**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| _none listed_ | | | | |

## Validation plan

Pre-checks:

- none

Post-checks:

- none

Success criteria:

- none

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: unknown minutes
- Data side effects: none stated

Trigger conditions:

- none

Steps:

- none

## Alternatives considered

- Propose a fix from the leading hypothesis. Not chosen because: The hypothesis is not confirmed by retrieved artifacts; a guessed fix could mask the true cause.

## What happens if declined or ignored

Nothing changes. The incident stays as diagnosed and the open questions below remain unanswered.

## Missing evidence

- IAM policy change audit log entry confirming exact revocation time and author
- profile_column returned no usable data (No such table: bigquery.tables)
- Exact IAM policy binding identifier or custom role name that had bigquery.tables.updateData removed
- Audit log entry confirming the revocation time, author, and change details
- the model found the evidence insufficient for a fix
- audit event with principal, method, resource, PERMISSION_DENIED
- IAM state showing the missing permission
- first denial time before first task failure

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_05_1`
- Created: 2026-12-25T15:30:49Z; expires: 2026-12-26T15:30:49Z
- Content SHA-256: `b109c05d86ede95bd1c41861d068c4294e1a6835b9a0adce910e05830f9db111`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_05/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
