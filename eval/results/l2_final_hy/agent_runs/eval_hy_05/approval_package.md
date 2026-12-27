# Approval package pkg_eval_hy_05_1

## Decision needed

Approve 1 proposed step(s): Restore the missing bigquery.tables.updateData permission that was removed from the role used by sa‑ingest@fedex-sim.iam during the least‑privilege review, allowing ingest_rates to write to BigQuery and clearing the freshness alert.. Incident `eval_hy_05`. Risk tier: **critical**. Required approver role: **platform owner**. Expires at 2026-12-27T09:10:23Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `auth_permissions` / `high`
- Root cause: The bigquery.tables.updateData permission was removed from the service account sa-ingest@fedex-sim.iam during a least‑privilege review, preventing the ingest_rates task from writing to BigQuery and causing downstream freshness alerts.
- Component: `sa-ingest@fedex-sim.iam`
- Confidence: 0.55 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.375, timeline_fit=1.0, cause_timing=1.0, domain_agreement=1.0, llm_self_assessment=0.9, trigger_mechanism_provenance=0.4, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: sa-ingest@fedex-sim.iam, ingest_rates, marts.revenue_daily

Causal chain:

1. Permission bigquery.tables.updateData was revoked from sa-ingest@fedex-sim.iam (ticket SEC-604) (evidence: ev_012)
2. Subsequent BigQuery calls by the service account returned PERMISSION_DENIED (evidence: ev_008)
3. The ingest_rates task was marked UPSTREAM_FAILED due to the permission error (evidence: ev_003, ev_004)
4. Freshness monitor raised an alert that marts.revenue_daily had not refreshed for 60 minutes (evidence: ev_001)

Timeline:

- `2026-12-26T12:26:33Z` IAM PERMISSION_DENIED event for sa-ingest@fedex-sim.iam (bigquery.tables.updateData) (ev_008)
- `2026-12-26T12:35:51.617Z` ingest_rates pipeline run started; later marked upstream_failed (ev_003)
- `2026-12-26T12:35:51.650Z` Orchestrator WARN log marking task as UPSTREAM_FAILED (ev_004)
- `2026-12-26T12:45:15.703Z` DQ tests WARN log marking upstream_failed (ev_004)
- `2026-12-26T12:45:25.574Z` Freshness alert alr_0001 for marts.revenue_daily triggered (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_012 | search_tickets | tickets/tickets.jsonl | 2026-12-26T09:09:43.719Z | 2 tickets: Planned maintenance window; SEC-604: least-privilege review of BigQuery roles | evidence/ev_012.json |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | 2026-12-26T09:09:43.250Z | 995 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jobUser', 'roles/storage.objectViewer', 'roles/partnerapi.rateReader'] do not grant it (granted by no | evidence/ev_008.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-26T09:09:42.766Z | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: ingest_rates); ingest_rates=failed (CloudError: PERMISSION_DENIED: Permission 'bigquery.tables.update | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-26T09:09:42.794Z | 2 log lines matched (levels {'WARN': 2}); 12:35:51 WARN orchestrator/mart_revenue_daily: [2026-12-26T12:35:51.650Z] {taskinstance.py:1946} WARN - Marking task as UPSTREAM_FAILED.…; 12:45:15 WARN orchestrator/dq_tests: [2026-12-26T12:45:15.703Z] {taskinstance.py:1946} WARN - Marking task as UPSTREAM_ | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-26T09:09:42.687Z | alert alr_0001: check=freshness labels={'table': 'marts.revenue_daily'}; 1 related alerts | evidence/ev_001.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Add bigquery.tables.updateData back to the role

- Action class: `restore_permission`
- Target: `role` `roles/bigquery.dataEditor` (existence verified: yes)
- Required role: IAM Admin
- Description: The least‑privilege review (SEC‑604) removed the bulk‑overwrite permission from the role that the ingest service account uses. Restoring the permission will re‑enable BigQuery writes for the ingest_rates pipeline.
- Expected effect: Service account regains the ability to call bigquery.tables.updateData; ingest_rates task can complete successfully; freshness alert clears.
- Addresses causal step: 1
- Evidence: ev_012, ev_008

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
gcloud iam roles update roles/bigquery.dataEditor --add-permissions=bigquery.tables.updateData
```

Preconditions:

- IAM Admin approval obtained
- Change window approved by SRE team
- Notify security owner of the role modification

## Impact and blast radius

- Affected components: sa-ingest@fedex-sim.iam, ingest_rates, marts.revenue_daily
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a
- Blast radius of the change: All members of roles/bigquery.dataEditor will receive the added permission
- User-visible effect: ingest_rates pipeline resumes, marts.revenue_daily refreshes, freshness alert resolves
- Urgency: high
- Cost of inaction: Continued data staleness, downstream reporting gaps, possible SLA breaches
- Computed from: lineage, diagnosis.affected_components, ev_008, ev_012

## Risks

Overall risk tier: **critical**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | The role may be used by other principals; adding the permission could grant broader access than intended. | low | medium | Confirm the role’s membership list; if many principals use it, consider creating a narrow custom role for the service account instead of modifying a shared role. |
| r2 | IAM policy changes can take several minutes to propagate, potentially causing a brief period of continued failures. | medium | low | Schedule the change during a low‑traffic window and monitor for propagation delays. |

## Validation plan

Pre-checks:

- `c1` (manual): Verify the permission is currently missing from the role; success: result set is empty
Post-checks:

- `c2` (log): Confirm no new PERMISSION_DENIED events for the service account after the change; success: no log entries with severity=ERROR and message containing 'PERMISSION_DENIED' for sa-ingest@fedex-sim.iam
Success criteria:

- c1 passed
- c2 passed

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 15 minutes
- Data side effects: Permission removal re‑applies previous denial for all role members

Trigger conditions:

- New PERMISSION_DENIED events appear for sa-ingest@fedex-sim.iam after the change
- Unexpected access granted to other principals

Steps:

1. gcloud iam roles update roles/bigquery.dataEditor --remove-permissions=bigquery.tables.updateData

## Alternatives considered

- Create a dedicated custom role containing only bigquery.tables.updateData and assign it to the service account. Not chosen because: Would require additional role management and does not immediately restore the broken pipeline; higher operational overhead

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued data staleness, downstream reporting gaps, possible SLA breaches. After 2026-12-27T09:10:23Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Exact IAM audit log entry showing the revocation timestamp for bigquery.tables.updateData
- Log entry confirming ingest_rates task attempted a BigQuery write that failed with PERMISSION_DENIED
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause (and it has no timestamp)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_05_1`
- Created: 2026-12-26T09:10:23Z; expires: 2026-12-27T09:10:23Z
- Content SHA-256: `8063a75baeac4c4ef9aca1fcbbaa8b3f06af0086e21fa18aa16494aec474079b`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_05/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
