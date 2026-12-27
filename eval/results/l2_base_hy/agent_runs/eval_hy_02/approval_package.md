# Approval package pkg_eval_hy_02_1

## Decision needed

Approve 1 proposed step(s): Revert the commit that renamed the staging model `stg_scan_events` to `stg_scan_events_v2` so that dependent models (e.g., `mart_delivery_sla`) can resolve the original model name.. Incident `eval_hy_02`. Risk tier: **high**. Required approver role: **platform owner**. Expires at 2026-12-26T13:36:44Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `sql_transformation` / `high`
- Root cause: Commit 83b8635b renamed the staging model stg_scan_events to stg_scan_events_v2 without updating dependent models, so mart_delivery_sla still referenced the now‑missing stg_scan_events and failed.
- Component: `models/staging/stg_scan_events.sql (renamed to stg_scan_events_v2.sql)`
- Confidence: 0.68 (independent_sources=0.667, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.0, llm_self_assessment=0.96, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: mart_delivery_sla, stg_scan_events (renamed)

Causal chain:

1. Trigger: code commit 83b8635b by Lena Hoffmann at 2026-12-25T16:25:39 renamed stg_scan_events model (evidence: ev_005, ev_007)
2. Mechanism: mart_delivery_sla model still references the old model name, leading to a TransformError for unknown model (evidence: ev_004, ev_014)
3. Symptom: task mart_delivery_sla failed during DAG run (evidence: ev_001, ev_004)
4. Alert: task_failure alert alr_0001 raised for mart_delivery_sla (evidence: ev_001)

Timeline:

- `2026-12-25T16:25:39Z` Code commit 83b8635b renamed stg_scan_events to stg_scan_events_v2 (ev_005, ev_007)
- `2026-12-25T16:44:14Z` TransformError logged: mart_delivery_sla depends on unknown model 'stg_scan_events' (ev_004, ev_014)
- `2026-12-25T16:45:25Z` Alert alr_0001 fired: task_failure for mart_delivery_sla (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_005 | git_log | git:repos/code | 2026-12-25T13:35:46.845Z | 6 commits in code: 83b8635b 2026-12-25T16:25:39 staging: version scan events model (stg_scan_events -> stg_scan_event… [00	models/staging/stg_scan_events.sql	models/staging/stg_scan_events_v2.sql]; 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 | evidence/ev_005.json |
| ev_007 | git_diff | git:repos/code | 2026-12-25T13:35:46.982Z | diff 83b8635b5d (0 changed lines): | evidence/ev_007.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T13:35:46.769Z | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 16:44:14 ERROR orchestrator/mart_delivery_sla: [2026-12-25T16:44:14.814Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 16:44:23 ERROR orchestrator/mart_delivery_sla: [2026-12-25T16:44:23.102Z] {taskinstance.py:1946} ERROR - Ta | evidence/ev_004.json |
| ev_014 | query_logs | logs/orchestrator.jsonl | 2026-12-25T13:35:49.892Z | 3 log lines matched (levels {'ERROR': 3}); 16:44:14 ERROR orchestrator/mart_delivery_sla: [2026-12-25T16:44:14.814Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 16:44:23 ERROR orchestrator/mart_delivery_sla: [2026-12-25T16:44:23.102Z] {taskinstance.py:1946} ERROR - Task failed w | evidence/ev_014.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T13:35:46.704Z | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts | evidence/ev_001.json |
| ev_011 | get_lineage | lineage.json | 2026-12-25T13:35:47.089Z | mart_delivery_sla: upstream=[] downstream=[] | evidence/ev_011.json |
| ev_015 | get_lineage | lineage.json | 2026-12-25T13:35:50.800Z | stg_scan_events: upstream=[] downstream=[] | evidence/ev_015.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert rename commit 83b8635b

- Action class: `revert_commit`
- Target: `commit` `83b8635b` (existence verified: yes)
- Required role: data_engineer
- Description: Undo the staging model rename introduced in commit 83b8635b. This restores the original file name `models/staging/stg_scan_events.sql` and eliminates the missing‑model reference causing the TransformError in `mart_delivery_sla`.
- Expected effect: `mart_delivery_sla` will find the `stg_scan_events` model again; the task will complete without TransformError.
- Addresses causal step: 1
- Evidence: ev_005, ev_007

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert 83b8635b -m 1
```

Preconditions:

- Obtain approval from the Data Engineering Lead
- Ensure no active deployments are in progress
- Schedule the revert during the next maintenance window

## Impact and blast radius

- Affected components: mart_delivery_sla, stg_scan_events (renamed)
- Upstream: n/a
- Downstream: n/a
- Blast radius of the change: Restores the original staging model file; affects any downstream models that reference `stg_scan_events`.
- User-visible effect: Task `mart_delivery_sla` will run successfully; no data loss or schema changes for end‑users.
- Urgency: high
- Cost of inaction: Continued task failures block downstream DAG runs, causing data freshness delays and potential SLA breaches.
- Computed from: lineage, diagnosis.affected_components, ev_005, ev_007

## Risks

Overall risk tier: **high**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Reverting may re‑introduce any bugs that were fixed in the renamed model version (e.g., schema changes, performance tweaks). | low | medium | Run the existing unit tests and data quality checks on the restored model before redeploying; review the diff to ensure no unintended changes are re‑applied. |
| r2 | Other downstream models might have been updated to reference the new name `stg_scan_events_v2`; reverting could break them. | medium | high | Query the lineage service for downstream dependencies of `stg_scan_events` before revert; if any exist, coordinate additional fixes. |

## Validation plan

Pre-checks:

- `c1` (log): Confirm that commit 83b8635b exists in the repository history.; success: git log --format=%H | grep -q '^83b8635b$'
Post-checks:

- `c2` (log): Verify that no TransformError for unknown model appears after the revert.; success: grep -i 'TransformError' orchestrator_logs/* | wc -l == 0
Success criteria:

- c1 passes
- c2 passes

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 20 minutes
- Data side effects: None – only code changes are reverted; no data rows are modified.

Trigger conditions:

- New TransformError appears in any task after revert
- Unexpected test failures in downstream models

Steps:

1. git revert HEAD # undo the revert commit
2. git cherry-pick 83b8635b # re‑apply the rename if needed

## Alternatives considered

- Edit `mart_delivery_sla.sql` to reference `stg_scan_events_v2` instead of `stg_scan_events`.. Not chosen because: Would require a code change to a production model, increasing review overhead and risk of missing other references; also leaves the renamed model in an inconsistent state.

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued task failures block downstream DAG runs, causing data freshness delays and potential SLA breaches.. After 2026-12-26T13:36:44Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Exact content of mart_delivery_sla SQL showing reference to stg_scan_events
- Lineage data confirming mart_delivery_sla upstream dependency on stg_scan_events
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']
- Complete downstream lineage for `stg_scan_events` to confirm no other models depend on the renamed name

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_02_1`
- Created: 2026-12-25T13:36:44Z; expires: 2026-12-26T13:36:44Z
- Content SHA-256: `7a181b88bbfe0de7d2e3396efff557d53000b5a148ff03eaedd9175a270a913d`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_02/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
