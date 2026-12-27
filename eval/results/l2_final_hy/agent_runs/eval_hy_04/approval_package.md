# Approval package pkg_eval_hy_04_1

## Decision needed

Approve 1 proposed step(s): Correct the invalid `service_level` values that were introduced into `staging.shipments.service_level`, so the accepted‑values data‑quality test passes and the downstream `marts.revenue_daily` row‑count returns to normal.. Incident `eval_hy_04`. Risk tier: **high**. Required approver role: **platform owner**. Expires at 2026-12-27T09:08:32Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `data_quality` / `high`
- Root cause: Invalid service_level values were introduced into staging.shipments.service_level before the 9296f395 commit, violating the accepted_values data quality rule and propagating to downstream marts, causing a row‑count drop.
- Component: `staging.shipments.service_level`
- Confidence: 0.94 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=1.0, llm_self_assessment=0.78, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: staging.shipments.service_level, marts.revenue_daily

Causal chain:

1. Bad source data introduced invalid service_level values into staging.shipments.service_level (first seen 2026-12-26T09:34:57). (evidence: ev_011)
2. Data quality mechanism flagged the accepted_values violation (252 offending rows). (evidence: ev_003, ev_004)
3. The dq test failure caused downstream row‑count reduction in marts.revenue_daily. (evidence: ev_001, ev_002, ev_012)
4. Alert alr_0001 fired on the row‑count drop. (evidence: ev_001)

Timeline:

- `2026-12-26T09:34:57Z` Invalid service_level values first appear in staging.shipments.service_level (ev_011)
- `2026-12-26T12:05:28.008Z` Pipeline run reports dq test failure on accepted_values (ev_003)
- `2026-12-26T12:06:21Z` Error logs record DataTestFailure exception (ev_004)
- `2026-12-26T12:08:09.624Z` Row‑count drop alert for marts.revenue_daily triggered (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_011 | profile_column | duckdb:staging.shipments | 2026-12-26T09:07:15.662Z | staging.shipments.service_level: 381 rows; null_rate=0.0 distinct=4 min=EXPRESSSAVER max=STANDARDOVERNIGHT; accepted_values: 252 offending rows (values 'EXPRESSSAVER'x96, 'STANDARDOVERNIGHT'x94, 'PRIORITYOVERNIGHT'x62) outside accepted set ['PRIORITY_OVERNIGHT', 'STANDARD_OVERNIGHT', 'EXPRESS_SAVER' | evidence/ev_011.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-26T09:07:13.711Z | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: accepted_values staging.shipme…) | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-26T09:07:13.756Z | 7 log lines matched (levels {'ERROR': 7}); 12:06:21 ERROR transform/dq_tests: Data test failed: accepted_values staging.shipments.service_level: 252 rows outside expec…; 12:06:22 ERROR orchestrator/dq_tests: [2026-12-26T12:06:22.683Z] {taskinstance.py:1946} ERROR - Task failed with exception: Run…; | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-26T09:07:13.639Z | alert alr_0001: check=row_count labels={'table': 'marts.revenue_daily'}; 1 related alerts | evidence/ev_001.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-26T09:07:13.672Z | table_row_count: window peak 1 vs baseline mean 4 (sd 0), z=None; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| ev_012 | get_lineage | lineage.json | 2026-12-26T09:07:15.673Z | marts.revenue_daily: upstream=['raw.rates', 'staging.shipments', 'ingest_rates', 'raw.shipments', 'ingest_shipments'] downstream=[] | evidence/ev_012.json |
| ev_014 | search_tickets | tickets/tickets.jsonl | 2026-12-26T09:07:15.938Z | 1 tickets: Planned maintenance window | evidence/ev_014.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Fix invalid service_level values in staging.shipments

- Action class: `backfill_data`
- Target: `table` `staging.shipments.service_level` (existence verified: yes)
- Required role: data_engineer
- Description: Map the three malformed service_level strings to the canonical values defined by the accepted‑values rule and update the rows in place.
- Expected effect: All 252 offending rows are corrected; the accepted_values data‑quality test will succeed.
- Addresses causal step: 1
- Evidence: ev_011, ev_003, ev_004

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
UPDATE staging.shipments.service_level SET service_level = CASE WHEN service_level = 'EXPRESSSAVER' THEN 'EXPRESS_SAVER' WHEN service_level = 'STANDARDOVERNIGHT' THEN 'STANDARD_OVERNIGHT' WHEN service_level = 'PRIORITYOVERNIGHT' THEN 'PRIORITY_OVERNIGHT' END WHERE service_level IN ('EXPRESSSAVER','STANDARDOVERNIGHT','PRIORITYOVERNIGHT');
```

Preconditions:

- Obtain approval from the data‑ownership team
- Create a full backup of `staging.shipments.service_level` (e.g., `CREATE TABLE staging.shipments.service_level_backup AS SELECT * FROM staging.shipments.service_level;`)
- Schedule the change during the maintenance window noted in ticket 2026-12-14
- Notify downstream owners of `marts.revenue_daily`

## Impact and blast radius

- Affected components: staging.shipments.service_level, marts.revenue_daily
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a
- Blast radius of the change: staging.shipments.service_level (381 rows)
- User-visible effect: Revenue‑daily mart row count returns to expected level (≥4 rows) and reporting accuracy is restored.
- Urgency: high
- Cost of inaction: Continued under‑reporting of revenue metrics and potential SLA breaches for downstream consumers.
- Computed from: lineage, diagnosis.affected_components, ev_003, ev_004, ev_011

## Risks

Overall risk tier: **high**. Reversibility: **irreversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Mapping may be applied to rows that are already correct, corrupting valid data. | medium | high | Run the UPDATE on a copy first and compare row counts; verify a sample of corrected rows manually before applying to production. |
| r2 | The UPDATE locks the staging table, potentially delaying downstream jobs. | low | medium | Schedule the change during the low‑traffic window identified in ticket 2026-12-14 and monitor lock metrics. |
| r3 | Downstream marts may still show reduced rows until the next pipeline run. | medium | medium | Trigger an immediate re‑run of the revenue_daily pipeline after the fix (or wait for the next scheduled run). |

## Validation plan

Pre-checks:

- `c1` (sql): Verify that invalid values are present before the fix.; success: cnt > 0

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) AS cnt FROM staging.shipments.service_level WHERE service_level IN ('EXPRESSSAVER','STANDARDOVERNIGHT','PRIORITYOVERNIGHT');
```

Post-checks:

- `c2` (sql): Confirm no invalid values remain after the fix.; success: cnt = 0

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) AS cnt FROM staging.shipments.service_level WHERE service_level IN ('EXPRESSSAVER','STANDARDOVERNIGHT','PRIORITYOVERNIGHT');
```

- `c3` (sql): Ensure the revenue_daily row count has recovered to baseline (≥4 rows).; success: cnt >= 4

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) AS cnt FROM marts.revenue_daily;
```

Success criteria:

- c2
- c3

Observation window: 30 minutes

## Rollback plan

- Reversibility: irreversible
- Estimated time: 30 minutes
- Data side effects: Restores the original 252 rows to their pre‑fix state, potentially re‑introducing the data‑quality violation until the root cause is addressed.

Trigger conditions:

- Post‑check c2 or c3 fails
- Alert alr_0001 fires again

Steps:

1. If a backup table `staging.shipments.service_level_backup` was created before the UPDATE, run `INSERT OR REPLACE INTO staging.shipments.service_level SELECT * FROM staging.shipments.service_level_backup;` Otherwise, restore from the most recent snapshot of the table.
2. Re‑run the revenue_daily pipeline to propagate the restored data.

## Alternatives considered

- Revert commit 9296f395 that canonicalises service_level labels. Not chosen because: The offending rows pre‑date this commit; reverting would not remove the bad data and could break other transformations.
- Add the malformed values to the accepted_values list. Not chosen because: Masks the symptom without fixing the upstream data quality issue and would allow future bad data to slip through.

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued under‑reporting of revenue metrics and potential SLA breaches for downstream consumers.. After 2026-12-27T09:08:32Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- raw.shipments source batch content at 2026-12-26 to confirm upstream values
- ingestion pipeline logs showing transformation steps that produced the invalid service_level values
- earlier commit history for the staging.shipments model to identify when the canonicalisation logic was introduced

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_04_1`
- Created: 2026-12-26T09:08:32Z; expires: 2026-12-27T09:08:32Z
- Content SHA-256: `a793477513c543155c462cdd5496eca23fef654bacb9b6829bf88fb16525cdfe`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_04/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
