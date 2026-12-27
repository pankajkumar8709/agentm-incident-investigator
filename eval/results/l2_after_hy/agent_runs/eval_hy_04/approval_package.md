# Approval package pkg_eval_hy_04_1

## Decision needed

Approve 2 proposed step(s): Revert the faulty service_level canonicalisation introduced in commit 0313fb15 and re‑materialise the stg_shipments model so that service_level values conform to the accepted set, thereby fixing the accepted_values test failure and the downstream row‑count drop.. Incident `eval_hy_04`. Risk tier: **high**. Required approver role: **platform owner**. Expires at 2026-12-26T15:29:20Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `data_quality` / `high`
- Root cause: A SQL transformation in models/staging/stg_shipments.sql (commit 0313fb15) stripped non‑alphabetic characters from service_level, creating values like 'EXPRESSSAVER' that violate the accepted_values test, propagating to a row‑count drop in marts.revenue_daily.
- Component: `models/staging/stg_shipments.sql (stg_shipments model)`
- Confidence: 0.70 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=0.0, alternatives_ruled_out=0.583, timeline_fit=0.6, cause_timing=1.0, domain_agreement=0.667, llm_self_assessment=0.8, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: staging.shipments.service_level, marts.revenue_daily

Causal chain:

1. Trigger: code commit 0313fb15 applied on 2026-12-25T18:19:03 modifying stg_shipments model to canonicalise service_level by stripping non‑alphabetic characters (evidence: ev_005, ev_007)
2. Mechanism: The transformation rewrites service_level values, producing strings without underscores (e.g., 'EXPRESSSAVER'), which are not in the accepted set (evidence: ev_007, ev_011)
3. Symptom: Data‑quality test accepted_values failed for staging.shipments.service_level (252 offending rows) (evidence: ev_003, ev_004, ev_011)
4. Alert: Row‑count drop alert for marts.revenue_daily (1 row vs baseline 4) (evidence: ev_001, ev_002)

Timeline:

- `2026-12-25T15:59:58Z` First offending service_level value observed in staging.shipments.service_level (ev_011)
- `2026-12-25T18:19:03Z` Commit 0313fb15 applied to stg_shipments model (ev_005, ev_007)
- `2026-12-25T18:38:53Z` Data‑quality test failure reported (accepted_values) (ev_003)
- `2026-12-25T18:40:19Z` Error logs from dq_tests task (ev_004)
- `2026-12-25T18:42:51Z` Row‑count drop alert for marts.revenue_daily (ev_001, ev_002)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_005 | git_log | git:repos/code | 2026-12-25T15:28:13.238Z | 1 commits in code: 0313fb15 2026-12-25T18:19:03 stg_shipments: canonicalise service_level labels (strip non-alphabeti… [models/staging/stg_shipments.sql] | evidence/ev_005.json |
| ev_007 | git_diff | git:repos/code | 2026-12-25T15:28:13.887Z | diff 0313fb15b6 (2 changed lines): -    service_level, / +    upper(regexp_replace(service_level, '[^A-Za-z]', '', 'g')) AS service_level, | evidence/ev_007.json |
| ev_011 | profile_column | duckdb:staging.shipments | 2026-12-25T15:28:18.544Z | staging.shipments.service_level: 381 rows; null_rate=0.0 distinct=4 min=EXPRESSSAVER max=STANDARDOVERNIGHT; accepted_values: 252 offending rows (values 'EXPRESSSAVER'x96, 'STANDARDOVERNIGHT'x94, 'PRIORITYOVERNIGHT'x62) outside accepted set ['PRIORITY_OVERNIGHT', 'STANDARD_OVERNIGHT', 'EXPRESS_SAVER' | evidence/ev_011.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-25T15:28:12.706Z | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: accepted_values staging.shipme…) | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T15:28:12.820Z | 7 log lines matched (levels {'ERROR': 7}); 18:40:19 ERROR transform/dq_tests: Data test failed: accepted_values staging.shipments.service_level: 252 rows outside expec…; 18:40:21 ERROR orchestrator/dq_tests: [2026-12-25T18:40:21.180Z] {taskinstance.py:1946} ERROR - Task failed with exception: Run…; | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T15:28:12.483Z | alert alr_0001: check=row_count labels={'table': 'marts.revenue_daily'}; 1 related alerts | evidence/ev_001.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-25T15:28:12.577Z | table_row_count: window peak 1 vs baseline mean 4 (sd 0), z=None; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| ev_016 | run_sql_select | duckdb:raw.shipments | 2026-12-25T15:28:24.712Z | 4 rows, columns ['service_level', 'count_star()']; [["STANDARD_OVERNIGHT", 94], ["EXPRESS_SAVER", 96], ["GROUND", 129]] | evidence/ev_016.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert commit 0313fb15

- Action class: `revert_commit`
- Target: `commit` `0313fb15` (existence verified: yes)
- Required role: code_owner
- Description: Remove the change that strips non‑alphabetic characters from service_level in models/staging/stg_shipments.sql, restoring the original transformation logic.
- Expected effect: The stg_shipments model will no longer produce malformed service_level values (e.g., 'EXPRESSSAVER').
- Addresses causal step: 1
- Evidence: ev_005, ev_007

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert 0313fb15
```

### Step 2: Re‑run stg_shipments model

- Action class: `backfill_data`
- Target: `pipeline` `stg_shipments` (existence verified: yes)
- Required role: data_engineer
- Description: Materialise the stg_shipments model after the revert so that all rows are recomputed with the corrected service_level logic.
- Expected effect: All rows in staging.shipments will have service_level values that belong to the accepted set, clearing the data‑test failure.
- Addresses causal step: 2
- Evidence: ev_003, ev_011

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
dbt run -m stg_shipments
```

Preconditions:

- Code owner approval
- Change window approved by SRE team
- Notify downstream data consumers

## Impact and blast radius

- Affected components: staging.shipments.service_level, marts.revenue_daily
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a
- Blast radius of the change: models/staging/stg_shipments.sql and downstream marts.revenue_daily
- User-visible effect: Data‑quality test accepted_values passes; row count for marts.revenue_daily returns to expected baseline; downstream reports see correct shipment data.
- Urgency: high
- Cost of inaction: Continued data‑quality failures and missing revenue data could mislead business reporting and trigger alert fatigue.
- Computed from: lineage, diagnosis.affected_components, ev_003, ev_005, ev_007, ev_011

## Risks

Overall risk tier: **high**. Reversibility: **irreversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Reverting the commit may also remove other intended changes in the same commit (if any). | low | medium | Review the full diff of commit 0313fb15 before revert; ensure no unrelated logic is lost; if other changes exist, cherry‑pick only the service_level line. |
| r2 | Re‑materialising the model will increase compute load and could temporarily delay downstream pipelines. | medium | low | Schedule the dbt run during a low‑traffic window and monitor cluster utilization. |

## Validation plan

Pre-checks:

- `c1` (manual): Confirm commit 0313fb15 is present in the repository history and that its diff only affects service_level logic.; success: Commit found and diff reviewed
Post-checks:

- `c2` (sql): Verify no service_level values violate the accepted set after backfill.; success: offending = 0

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) AS offending FROM staging.shipments WHERE service_level NOT IN ('PRIORITY_OVERNIGHT','STANDARD_OVERNIGHT','EXPRESS_SAVER','GROUND')
```

- `c3` (sql): Confirm marts.revenue_daily row count meets baseline (>=4).; success: row_cnt >= 4

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) AS row_cnt FROM marts.revenue_daily
```

Success criteria:

- c2
- c3

Observation window: 30 minutes

## Rollback plan

- Reversibility: irreversible
- Estimated time: 30 minutes
- Data side effects: Re‑applies the faulty transformation, re‑introducing malformed service_level values and test failures.

Trigger conditions:

- Post‑check c2 fails (offending rows remain) or c3 fails (row count still low)

Steps:

1. git revert <revert_sha_of_0313fb15> # re‑apply the original change
2. dbt run -m stg_shipments # re‑materialise with original logic

## Alternatives considered

- Edit the transformation to keep underscores (e.g., replace regexp_replace with a pattern that preserves underscores).. Not chosen because: Requires a new code change, additional testing, and a separate deployment; reverting the existing change is faster and has a smaller blast radius.

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued data‑quality failures and missing revenue data could mislead business reporting and trigger alert fatigue.. After 2026-12-26T15:29:20Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Deployment logs showing when the stg_shipments model change was materialised in the data warehouse
- Earlier git history or CI/CD records for stg_shipments.sql prior to 2026-12-25
- Raw shipments ingestion timestamps to confirm source values at the time of offending rows

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_04_1`
- Created: 2026-12-25T15:29:20Z; expires: 2026-12-26T15:29:20Z
- Content SHA-256: `0ffcb1b8cb887194c39427fa572b28479616a53d3d9f7c01039df063cfb81a46`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_04/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
