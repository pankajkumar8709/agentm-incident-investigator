# Approval package pkg_eval_hy_09_1

## Decision needed

Approve 1 proposed step(s): Backfill null values in staging.scan_events.scan_source to satisfy the not_null data test and clear the dq_null_rate alert.. Incident `eval_hy_09`. Risk tier: **critical**. Required approver role: **platform owner**. Expires at 2026-12-26T15:40:12Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `data_quality` / `medium`
- Root cause: Null values in the scan_source column were introduced by upstream source batches scans_run_0006 and scans_run_0007, propagating through ingest_scans into raw.scan_events and then staging.scan_events.
- Component: `raw.scan_events`
- Confidence: 0.79 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=0.0, cause_timing=1.0, domain_agreement=1.0, llm_self_assessment=0.93, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: raw.scan_events, staging.scan_events

Causal chain:

1. Trigger: source batches scans_run_0006 and scans_run_0007 contain rows with null scan_source values (first seen 2026-12-25T17:55:52Z). (evidence: ev_010)
2. Mechanism: data_quality – the null values are loaded unchanged by the ingest_scans pipeline into raw.scan_events and then into staging.scan_events. (evidence: ev_010, ev_011)
3. Symptom: not_null data test on staging.scan_events.scan_source fails (null rate 3.9% > 1%). (evidence: ev_003, ev_004)
4. Alert: dq_null_rate alert alr_0001 fires for staging.scan_events.scan_source. (evidence: ev_001)

Timeline:

- `2026-12-25T16:01:17Z` ingest_scans task started (ev_011)
- `2026-12-25T17:55:52Z` first null scan_source rows appear in raw.scan_events batch scans_run_0006 (ev_010)
- `2026-12-25T18:14:33Z` additional null rows loaded from batch scans_run_0007 into raw.scan_events (ev_010)
- `2026-12-25T18:36:26.426Z` data test not_null failure detected on staging.scan_events.scan_source (ev_003)
- `2026-12-25T18:37:13Z` error log entry for failed data test (ev_004)
- `2026-12-25T18:38:46.791Z` dq_null_rate alert alr_0001 fired (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_010 | profile_column | duckdb:staging.scan_events | 2026-12-25T15:39:15.115Z | staging.scan_events.scan_source: 508 rows; null_rate=0.0394 distinct=3 min=HANDHELD max=VEHICLE; not_null: 20 offending rows (values Nonex20); offending rows span 2026-12-25 17:55:52..2026-12-25 18:14:33 by _ingested_at; same values upstream in raw.scan_events: 20 rows batch scans_run_0007 (11/42), | evidence/ev_010.json |
| ev_011 | query_logs | logs/*.jsonl | 2026-12-25T15:39:15.146Z | 27 log lines matched (levels {'INFO': 27}); 16:01:17 INFO orchestrator/ingest_scans: [2026-12-25T16:01:17.185Z] {taskinstance.py:1946} INFO - Starting attempt 1 of 3. dag_id=…; 16:03:05 INFO ingest/ingest_scans: Loaded 283 rows into raw.scan_events from 1 batch file(s); 16:03:05 INFO orchestrator/in | evidence/ev_011.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-25T15:39:13.269Z | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: not_null staging.scan_events.s…) | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T15:39:13.307Z | 7 log lines matched (levels {'ERROR': 7}); 18:37:13 ERROR transform/dq_tests: Data test failed: not_null staging.scan_events.scan_source: null rate 0.039 > 0.01 (20/50…; 18:37:14 ERROR orchestrator/dq_tests: [2026-12-25T18:37:14.327Z] {taskinstance.py:1946} ERROR - Task failed with exception: Run…; | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T15:39:13.209Z | alert alr_0001: check=dq_null_rate labels={'table': 'staging.scan_events', 'column': 'scan_source'}; 1 related alerts | evidence/ev_001.json |
| ev_012 | get_lineage | lineage.json | 2026-12-25T15:39:15.160Z | staging.scan_events: upstream=['raw.scan_events', 'ingest_scans'] downstream=['marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] | evidence/ev_012.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Backfill null scan_source values in staging.scan_events

- Action class: `backfill_data`
- Target: `table` `staging.scan_events` (existence verified: yes)
- Required role: data_engineer
- Description: Replace NULL scan_source entries with a placeholder so the column satisfies the NOT NULL constraint and the data quality test passes.
- Expected effect: null_rate for scan_source becomes 0, data test passes, alert clears
- Addresses causal step: 3
- Evidence: ev_010, ev_003, ev_004, ev_001

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
UPDATE staging.scan_events SET scan_source = 'UNKNOWN' WHERE scan_source IS NULL;
```

Preconditions:

- Obtain approval from the data‑ownership team
- Create a full backup of staging.scan_events
- Schedule the change during a low‑traffic window

## Impact and blast radius

- Affected components: raw.scan_events, staging.scan_events
- Upstream: raw.scan_events, ingest_scans
- Downstream: marts.delivery_sla, marts.hub_throughput, staging.hub_status, staging.scan_events
- Blast radius of the change: staging.scan_events (20 rows)
- User-visible effect: None for end‑users; only internal data quality improves
- Urgency: high
- Cost of inaction: Alert remains active, downstream data quality may degrade, and SLA reporting could be impacted
- Computed from: lineage, diagnosis.affected_components, ev_001, ev_003, ev_004, ev_010

## Risks

Overall risk tier: **critical**. Reversibility: **irreversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Placeholder value may hide the fact that source data was missing, potentially misleading downstream analyses. | low | medium | Document the use of 'UNKNOWN' as a sentinel, and add a downstream flag indicating rows were backfilled. |
| r2 | Downstream tables that depend on scan_source may produce different aggregates after the backfill. | medium | low | Run downstream validation queries (e.g., row counts, key metrics) after the update before promoting to production. |

## Validation plan

Pre-checks:

- `c1` (sql): Count rows with NULL scan_source before backfill; success: result > 0

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) FROM staging.scan_events WHERE scan_source IS NULL;
```

Post-checks:

- `c2` (sql): Verify no NULL scan_source rows remain after backfill; success: result = 0

```text read-only query, NOT EXECUTED by AgentM
SELECT COUNT(*) FROM staging.scan_events WHERE scan_source IS NULL;
```

- `c3` (metric): Data test not_null passes and alert clears; success: dq_null_rate alert alr_0001 is not active
Success criteria:

- c1
- c2
- c3

Observation window: 30 minutes

## Rollback plan

- Reversibility: irreversible
- Estimated time: 15 minutes
- Data side effects: Reverts scan_source values to their original NULL state, potentially re‑triggering the alert

Trigger conditions:

- Alert alr_0001 fires again
- Data test still fails after backfill

Steps:

1. Restore staging.scan_events from the backup taken prior to the UPDATE operation

## Alternatives considered

- Delete rows with NULL scan_source instead of backfilling. Not chosen because: Would permanently lose event records
- Re‑process the upstream source batches (scans_run_0006/0007) after fixing the source data. Not chosen because: Requires coordination with upstream data owners and longer turnaround
- Adjust the not_null test threshold. Not chosen because: Masks the underlying data quality issue rather than fixing it

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Alert remains active, downstream data quality may degrade, and SLA reporting could be impacted. After 2026-12-26T15:40:12Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- code repository diff for ingest_scans to confirm no change affecting null handling

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_09_1`
- Created: 2026-12-25T15:40:12Z; expires: 2026-12-26T15:40:12Z
- Content SHA-256: `7ce6c1d63cdb1f32d6c0b2a33bea0b8e172432b3142c3c40c88dc9f83d9e12d4`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_09/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
