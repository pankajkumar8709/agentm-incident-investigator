# Approval package pkg_eval_hy_04_1

## Decision needed

Approve 1 proposed step(s): Correct the invalid `service_level` values that were introduced into `staging.shipments` so that the data‑quality test passes and `marts.revenue_daily` regains its expected row count.. Incident `eval_hy_04`. Risk tier: **critical**. Required approver role: **platform owner**. Expires at 2026-12-26T13:38:48Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `data_quality` / `high`
- Root cause: Invalid service_level values were introduced into staging.shipments (first seen 2026-12-25T14:11:22), causing downstream revenue_daily aggregation to filter out those rows and leave only one valid row
- Component: `staging.shipments.service_level`
- Confidence: 0.94 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=1.0, llm_self_assessment=0.92, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: marts.revenue_daily, staging.shipments

Causal chain:

1. Invalid service_level values appeared in staging.shipments.service_level (data quality issue) (evidence: ev_012)
2. The data quality issue propagated through the pipeline; revenue_daily model excluded rows with invalid service_level, reducing its row count (evidence: ev_013, ev_016, ev_005)
3. marts.revenue_daily row count dropped from 4 to 1 rows (evidence: ev_001, ev_002)
4. Alert alr_0001 was emitted for the row count drop (evidence: ev_001)

Timeline:

- `2026-12-25T14:11:22Z` first invalid service_level values observed in staging.shipments (ev_012)
- `2026-12-25T16:43:23Z` data quality test failed for staging.shipments.service_level (ev_005)
- `2026-12-25T16:44:28.973Z` row count metric abnormal; alert generated (ev_001, ev_002)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_012 | profile_column | duckdb:staging.shipments | 2026-12-25T13:37:54.117Z | staging.shipments.service_level: 381 rows; null_rate=0.0 distinct=4 min=EXPRESSSAVER max=STANDARDOVERNIGHT; accepted_values: 252 offending rows (values 'EXPRESSSAVER'x96, 'STANDARDOVERNIGHT'x94, 'PRIORITYOVERNIGHT'x62) outside accepted set ['PRIORITY_OVERNIGHT', 'STANDARD_OVERNIGHT', 'EXPRESS_SAVER' | evidence/ev_012.json |
| ev_013 | get_lineage | lineage.json | 2026-12-25T13:37:54.128Z | marts.revenue_daily: upstream=['raw.rates', 'staging.shipments', 'ingest_rates', 'raw.shipments', 'ingest_shipments'] downstream=[] | evidence/ev_013.json |
| ev_016 | run_sql_select | duckdb:marts.revenue_daily | 2026-12-25T13:37:57.652Z | 1 rows, columns ['ship_date', 'service_level', 'shipments', 'total_weight_kg', 'est_revenue_usd']; [["2026-12-25", "GROUND", 129, 2650.32, 13545.77]] | evidence/ev_016.json |
| ev_005 | query_logs | logs/*.jsonl | 2026-12-25T13:37:52.535Z | 9 log lines matched (levels {'ERROR': 8, 'WARN': 1}); 15:45:31 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 16:43:23 ERROR transform/dq_tests: Data test failed: accepted_values staging.shipments.service_level: 252 rows outside expec…; 16:43:23 ERROR orchestrator | evidence/ev_005.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T13:37:52.414Z | alert alr_0001: check=row_count labels={'table': 'marts.revenue_daily'}; 1 related alerts | evidence/ev_001.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-25T13:37:52.442Z | table_row_count: window peak 1 vs baseline mean 4 (sd 0), z=None; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Normalize invalid service_level values in staging.shipments

- Action class: `backfill_data`
- Target: `table` `staging.shipments` (existence verified: yes)
- Required role: data_engineer
- Description: Update rows whose `service_level` is not in the accepted set to the correct canonical values (e.g. 'EXPRESSSAVER' → 'EXPRESS_SAVER', 'STANDARDOVERNIGHT' → 'STANDARD_OVERNIGHT', 'PRIORITYOVERNIGHT' → 'PRIORITY_OVERNIGHT').
- Expected effect: All rows in `staging.shipments.service_level` conform to the accepted value list; the data‑quality test will pass.
- Addresses causal step: 1
- Evidence: ev_012, ev_005

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
[NOT EXECUTABLE: flagged by verifier] UPDATE 'staging.shipments'
SET service_level = CASE service_level
  WHEN 'EXPRESSSAVER' THEN 'EXPRESS_SAVER'
  WHEN 'STANDARDOVERNIGHT' THEN 'STANDARD_OVERNIGHT'
  WHEN 'PRIORITYOVERNIGHT' THEN 'PRIORITY_OVERNIGHT'
  ELSE service_level END
WHERE service_level NOT IN ('PRIORITY_OVERNIGHT','STANDARD_OVERNIGHT','EXPRESS_SAVER','GROUND')[;]
```

Preconditions:

- Obtain sign‑off from the Data Quality Owner
- Schedule the change during the next low‑traffic maintenance window
- Create a full backup of `staging.shipments` (e.g., copy to `backup_staging_shipments`)

## Impact and blast radius

- Affected components: marts.revenue_daily, staging.shipments
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a
- Blast radius of the change: 252 rows in `staging.shipments` table
- User-visible effect: Revenue daily aggregates return to expected volume; financial reporting accuracy restored.
- Urgency: high
- Cost of inaction: Continued under‑reporting of revenue, potential financial loss and loss of trust in reporting.
- Computed from: lineage, diagnosis.affected_components, ev_005, ev_012

## Risks

Overall risk tier: **critical**. Reversibility: **irreversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Mapping logic could be wrong, causing legitimate values to be altered incorrectly. | medium | high | Run the UPDATE on a small sample first and verify the result; compare row counts before/after; keep a backup of the affected rows. |
| r2 | Downstream tables (e.g., `marts.revenue_daily`) will still show reduced row counts until they are refreshed. | medium | medium | After the UPDATE, trigger a re‑run of the `marts.revenue_daily` model (e.g., `dbt run -m marts.revenue_daily`) during the same maintenance window. |
| r3 | Other pipelines that consume `staging.shipments` may be impacted by the bulk UPDATE. | low | medium | Notify owners of downstream pipelines before the change and verify that no active jobs are running on the table. |

## Validation plan

Pre-checks:

- `c1` (manual): Count rows with invalid service_level values before the fix; success: invalid_cnt = 252
Post-checks:

- `c2` (manual): Verify no invalid service_level values remain after the fix; success: invalid_cnt = 0
- `c3` (log): Data‑quality test for `staging.shipments.service_level` passes; success: No ERROR entries for accepted_values test in logs after update
Success criteria:

- c2
- c3

Observation window: 30 minutes

## Rollback plan

- Reversibility: irreversible
- Estimated time: 30 minutes
- Data side effects: Re‑introduction of the original invalid values if rollback is executed.

Trigger conditions:

- Post‑check c2 shows >0 invalid rows
- `marts.revenue_daily` row count remains < baseline after refresh

Steps:

1. Restore the original `service_level` values from the backup snapshot taken before the UPDATE (e.g., `INSERT INTO staging.shipments SELECT * FROM backup_staging_shipments WHERE ...`), or revert the UPDATE using the saved row‑id list.

## Alternatives considered

- Delete the offending rows instead of correcting them. Not chosen because: Would permanently lose shipment records and downstream revenue data
- Re‑process the entire pipeline from raw data. Not chosen because: More time‑consuming and disruptive; the issue is isolated to a small set of rows in `staging.shipments`

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued under‑reporting of revenue, potential financial loss and loss of trust in reporting.. After 2026-12-26T13:38:48Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- SQL definition of marts.revenue_daily showing filter/exclusion of invalid service_level values
- raw.shipments data confirming absence of the offending service_level values
- SQL definition of `marts.revenue_daily` showing the filter/exclusion of invalid `service_level` values
- Exact pipeline command or job identifier to refresh `marts.revenue_daily`
- Raw `shipments` source data confirming the absence of the offending `service_level` values

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_04_1`
- Created: 2026-12-25T13:38:48Z; expires: 2026-12-26T13:38:48Z
- Content SHA-256: `1ff5ed2c225cb906f98bde4af855db643d33bd013500f75935030ade707b8387`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_04/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
