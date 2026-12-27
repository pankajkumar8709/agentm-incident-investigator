# Approval package pkg_eval_hy_05_1

## Decision needed

No change is proposed (kind: investigate_further). The decision is whether to accept this read-only follow-up plan. Incident `eval_hy_05`. Risk tier: **low**. Required approver role: **on-call engineer**. Expires at 2026-12-26T13:40:12Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `auth_permissions` / `high`
- Root cause: The role granting bigquery.tables.updateData was removed from service account sa-ingest@fedex-sim, so the account can no longer write to the raw.rates table.
- Component: `sa-ingest@fedex-sim`
- Confidence: 0.88 (independent_sources=1.0, directness=0.8, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=0.6, cause_timing=1.0, domain_agreement=1.0, llm_self_assessment=0.93, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: ingest_rates, raw.rates, marts.revenue_daily, sa-ingest@fedex-sim

Causal chain:

1. Trigger: least‑privilege review removed bigquery.tables.updateData from sa‑ingest@fedex-sim (ticket SEC‑604) (evidence: ev_011)
2. Mechanism: IAM state shows the service account now lacks the required permission, causing PERMISSION_DENIED on BigQuery calls (evidence: ev_008)
3. Symptom: ingest_rates task logs record CloudError PERMISSION_DENIED when attempting to update raw.rates (evidence: ev_004)
4. Alert: Monitoring emitted task_failure alert for ingest_rates at 2026‑12‑25T16:43:27.586Z (evidence: ev_002, ev_001)

Timeline:

- `2026-12-25T10:33:35Z` Code commit unrelated to permissions (dag timeout change) (ev_005)
- `2026-12-25T14:15:11Z` Last IAM OK event before permission loss (ev_008)
- `2026-12-25T16:41:45Z` First PERMISSION_DENIED error logged by ingest_rates (ev_004)
- `2026-12-25T16:43:27.586Z` Alert generated for ingest_rates failure (ev_002)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_011 | search_tickets | tickets/tickets.jsonl | 2026-12-25T13:39:02.924Z | 2 tickets: Planned maintenance window; SEC-604: least-privilege review of BigQuery roles | evidence/ev_011.json |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | 2026-12-25T13:39:02.642Z | 995 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jobUser', 'roles/storage.objectViewer', 'roles/partnerapi.rateReader'] do not grant it (granted by no | evidence/ev_008.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T13:39:02.312Z | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 16:41:45 ERROR orchestrator/ingest_rates: [2026-12-25T16:41:45.762Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 16:42:07 ERROR orchestrator/ingest_rates: [2026-12-25T16:42:07.677Z] {taskinstance.py:1946} ERROR - Task failed | evidence/ev_004.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-25T13:39:02.242Z | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T13:39:02.218Z | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 0 related alerts | evidence/ev_001.json |
| ev_005 | git_log | git:repos/code | 2026-12-25T13:39:02.404Z | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2026-12-19T11:01:35 schema.yml: hub_id is required, restore not_null [models/schema.yml]; bbd5277c 20 | evidence/ev_005.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

**No change is proposed.** Root cause identified as removal of the permission bigquery.tables.updateData from service account sa-ingest@fedex-sim during a least‑privilege review (SEC‑604). To restore functionality we need the exact IAM change (role or custom role) that originally granted this permission and the audit log entry confirming the revocation timestamp.

Next read-only steps:

- see missing evidence below

Preconditions:

- Run the read-only checks listed under missing_evidence and re-run the investigation.

## Impact and blast radius

- Affected components: ingest_rates, raw.rates, marts.revenue_daily, sa-ingest@fedex-sim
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

- Exact IAM audit log entry with timestamp of the permission revocation event for sa‑ingest@fedex‑sim
- Name of the IAM role or custom role that originally granted bigquery.tables.updateData to sa‑ingest@fedex‑sim
- the model found the evidence insufficient for a fix
- audit event with principal, method, resource, PERMISSION_DENIED
- IAM state showing the missing permission
- first denial time before first task failure

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_05_1`
- Created: 2026-12-25T13:40:12Z; expires: 2026-12-26T13:40:12Z
- Content SHA-256: `b8980510c0c0649f034346ba7d1e055d632f1127f3f2e5dbaded4f1704b316e5`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_05/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
