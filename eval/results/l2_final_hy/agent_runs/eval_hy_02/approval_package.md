# Approval package pkg_eval_hy_02_1

## Decision needed

No change is proposed (kind: investigate_further). The decision is whether to accept this read-only follow-up plan. Incident `eval_hy_02`. Risk tier: **low**. Required approver role: **on-call engineer**. Expires at 2026-12-27T09:06:24Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `sql_transformation` / `high`
- Root cause: Commit 68ac9e13 renamed the staging model file stg_scan_events.sql to stg_scan_events_v2.sql, so downstream models that still reference the original name (stg_scan_events) could not resolve the dependency and crashed.
- Component: `models/staging/stg_scan_events.sql`
- Confidence: 0.49 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.0, llm_self_assessment=0.95, trigger_mechanism_provenance=0.4, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: mart_delivery_sla, stg_hub_status, mart_hub_throughput

Causal chain:

1. Trigger: code commit 68ac9e13 (2026-12-26T11:46:46) renamed stg_scan_events model to stg_scan_events_v2. (evidence: ev_005, ev_007)
2. Mechanism: app_code_defect – downstream models (mart_delivery_sla, stg_hub_status, mart_hub_throughput) still reference the old model name, leading to TransformError "unknown model 'stg_scan_events'". (evidence: ev_003, ev_004)
3. Symptom: task failures for mart_delivery_sla (and upstream models) during the logistics_daily DAG run. (evidence: ev_001, ev_003)
4. Alert: alr_0001 – task_failure alert for mart_delivery_sla. (evidence: ev_001)

Timeline:

- `2026-12-26T11:46:46Z` Commit 68ac9e13 renamed stg_scan_events model (ev_005, ev_007)
- `2026-12-26T12:03:42Z` Orchestrator logs show TransformError for mart_delivery_sla (ev_004)
- `2026-12-26T12:04:12Z` Pipeline run errors for stg_hub_status and mart_hub_throughput (unknown model) (ev_003)
- `2026-12-26T12:04:41Z` Alert alr_0001 fired (task_failure) (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_005 | git_log | git:repos/code | 2026-12-26T09:06:18.630Z | 6 commits in code: 68ac9e13 2026-12-26T11:46:46 staging: version scan events model (stg_scan_events -> stg_scan_event… [00	models/staging/stg_scan_events.sql	models/staging/stg_scan_events_v2.sql]; 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag.py]; d3cdfda6 2026-12-23T05:23:34 | evidence/ev_005.json |
| ev_007 | git_diff | git:repos/code | 2026-12-26T09:06:18.876Z | diff 68ac9e130e (0 changed lines): | evidence/ev_007.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-26T09:06:18.393Z | task_runs states {'success': 86, 'failed': 3, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=failed (TransformError: Model 'stg_hub_status' depends on unknown model 'stg_scan_event…); mart_hub_throughput=failed ( | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-26T09:06:18.462Z | 13 log lines matched (levels {'ERROR': 12, 'WARN': 1}); 12:03:42 ERROR orchestrator/mart_delivery_sla: [2026-12-26T12:03:42.534Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 12:03:46 ERROR orchestrator/mart_delivery_sla: [2026-12-26T12:03:46.660Z] {taskinstance.py:1946} ERROR - | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-26T09:06:18.324Z | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts | evidence/ev_001.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

**No change is proposed.** Evidence does not support a remediation yet (root-cause confidence 0.49 is below the recommendation threshold 0.55). Gather the missing evidence below with read-only checks first.

Next read-only steps:

- see missing evidence below

Preconditions:

- Run the read-only checks listed under missing_evidence and re-run the investigation.

## Impact and blast radius

- Affected components: mart_delivery_sla, stg_hub_status, mart_hub_throughput
- Upstream: n/a
- Downstream: n/a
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

- Diffs of downstream model files (mart_delivery_sla.sql, stg_hub_status.sql, mart_hub_throughput.sql) to explicitly show they still import 'stg_scan_events'
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6', 'h7']
- root-cause confidence 0.49 is below the recommendation threshold 0.55
- diff of the changed model
- output metric shift beginning at the first run after the commit
- inputs unchanged (rules out data shift)

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_02_1`
- Created: 2026-12-26T09:06:24Z; expires: 2026-12-27T09:06:24Z
- Content SHA-256: `71fef2e7e240e8ba3bfdf4edccfc2f84be7fc87648d86e6bc280faed2a229590`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_02/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
