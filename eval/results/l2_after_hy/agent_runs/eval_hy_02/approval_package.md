# Approval package pkg_eval_hy_02_1

## Decision needed

No change is proposed (kind: investigate_further). The decision is whether to accept this read-only follow-up plan. Incident `eval_hy_02`. Risk tier: **low**. Required approver role: **on-call engineer**. Expires at 2026-12-26T15:25:41Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `sql_transformation` / `high`
- Root cause: Commit ccb846f2 renamed the staging model stg_scan_events to stg_scan_events_v2 without updating downstream references, causing downstream models to reference a non‑existent model
- Component: `models/staging/stg_scan_events.sql (renamed to stg_scan_events_v2.sql)`
- Confidence: 0.49 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.0, llm_self_assessment=0.93, trigger_mechanism_provenance=0.4, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: models/staging/stg_scan_events.sql, models/staging/stg_scan_events_v2.sql, models/marts/mart_delivery_sla.sql, models/staging/stg_hub_status.sql, models/marts/mart_hub_throughput.sql

Causal chain:

1. Trigger: commit ccb846f2 (2026-12-25T18:18:21) renamed stg_scan_events to stg_scan_events_v2 (evidence: ev_005, ev_007)
2. Mechanism: the rename broke the model contract; downstream models still reference the old name, producing a TransformError (app_code_defect) (evidence: ev_003)
3. Symptom: TransformError "Model '... depends on unknown model 'stg_scan_events'" caused task failures for mart_delivery_sla, stg_hub_status, mart_hub_throughput (evidence: ev_003, ev_004)
4. Alert: task_failure alert alr_0001 raised for mart_delivery_sla (evidence: ev_001)

Timeline:

- `2026-12-25T18:18:21Z` Commit ccb846f2 renamed stg_scan_events to stg_scan_events_v2 (ev_005)
- `2026-12-25T18:35:22Z` Task instance logs show TransformError for mart_delivery_sla (ev_004)
- `2026-12-25T18:35:33Z` Pipeline run reports failures for stg_hub_status and mart_hub_throughput due to unknown model (ev_003)
- `2026-12-25T18:36:30.413Z` Alert alr_0001 fired (task_failure) (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_005 | git_log | git:repos/code | 2026-12-25T15:25:09.465Z | 6 commits in code: ccb846f2 2026-12-25T18:18:21 staging: version scan events model (stg_scan_events -> stg_scan_event… [00	models/staging/stg_scan_events.sql	models/staging/stg_scan_events_v2.sql]; 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag.py]; fdace02c 2026-12-22T11:43:18 | evidence/ev_005.json |
| ev_007 | git_diff | git:repos/code | 2026-12-25T15:25:09.663Z | diff ccb846f2b2 (0 changed lines): | evidence/ev_007.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-25T15:25:09.279Z | task_runs states {'success': 86, 'failed': 3, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=failed (TransformError: Model 'stg_hub_status' depends on unknown model 'stg_scan_event…); mart_hub_throughput=failed ( | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T15:25:09.359Z | 13 log lines matched (levels {'ERROR': 12, 'WARN': 1}); 18:35:22 ERROR orchestrator/mart_delivery_sla: [2026-12-25T18:35:22.678Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 18:35:28 ERROR orchestrator/mart_delivery_sla: [2026-12-25T18:35:28.003Z] {taskinstance.py:1946} ERROR - | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T15:25:09.211Z | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts | evidence/ev_001.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

**No change is proposed.** Evidence does not support a remediation yet (root-cause confidence 0.49 is below the recommendation threshold 0.55). Gather the missing evidence below with read-only checks first.

Next read-only steps:

- see missing evidence below

Preconditions:

- Run the read-only checks listed under missing_evidence and re-run the investigation.

## Impact and blast radius

- Affected components: models/staging/stg_scan_events.sql, models/staging/stg_scan_events_v2.sql, models/marts/mart_delivery_sla.sql, models/staging/stg_hub_status.sql, models/marts/mart_hub_throughput.sql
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

- Verification that downstream model files still contain references to the old model name (e.g., git grep for 'stg_scan_events' in downstream SQL files)
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']
- root-cause confidence 0.49 is below the recommendation threshold 0.55
- diff of the changed model
- output metric shift beginning at the first run after the commit
- inputs unchanged (rules out data shift)

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_02_1`
- Created: 2026-12-25T15:25:41Z; expires: 2026-12-26T15:25:41Z
- Content SHA-256: `9d90d8294357bb694af3b28c86a9416bde242ad949d26523bb7a0fe55f4671c4`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_02/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
