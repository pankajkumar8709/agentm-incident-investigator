# Incident report eval_schema_rename_column

- **Alert:** `alr_0002`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `high`
- **Confidence:** 0.50

## Root cause

The ingest_scans task failed because the source table raw.scan_events no longer contains the column event_type that the pipeline expects, likely due to a schema change (column drop/rename).

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.95
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb']
- supporting_evidence: ['ev_001', 'ev_004', 'ev_005']
- scoring_evidence: ['ev_005']
- unresolved_contradictions: []

## Causal chain

1. Trigger: The schema of raw.scan_events was changed – the column event_type was removed or renamed.  
   evidence: ev_005
2. Mechanism: ingest_scans reads raw.scan_events and attempts to bind to column event_type, which now does not exist, causing a BinderException.  
   evidence: ev_001
3. Symptom: The task ingest_scans fails with error "Binder Error: Table \"scan_events\" does not have a column with name \"event_type\"".  
   evidence: ev_001
4. Alert: Monitoring system emitted task_failure alert alr_0002 for ingest_scans.  
   evidence: ev_001

## Timeline

- `2026-12-22T15:41:08Z` Code commit adjusting DAG timeout (unrelated to failure) (ev_006)
- `2026-12-22T21:44:02.103Z` Task ingest_scans failed with BinderException; alert alr_0002 generated (ev_001)

## Blast radius

- Affected: raw.scan_events, ingest_scans, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status, raw.scan_events

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.50 | A column used by ingest_scans was renamed or dropped in the source/raw layer, causing the BinderException. | ev_001, ev_004, ev_005 |
| h2 | open | 0.00 | The ingest_scans task was configured to reference a column that never existed in the source, due to a recent code change in the ingestion logic. | ev_001 |
| h3 | open | 0.00 | The task failed because the upstream source table scan_events was empty, leading to a crash during binding. |  |
| h4 | open | 0.00 | A recent schedule or dependency misconfiguration caused ingest_scans to run with incorrect parameters, leading to the BinderException. |  |
| h5 | open | 0.00 | The task was killed or timed out due to resource exhaustion, and the BinderException is a side effect of the crash. |  |
| h6 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2 |  | alert alr_0002: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=2); cannot judge abnormality. |
| ev_003 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_005 | schema_diff | duckdb:information_schema+git:repos/code | h1 |  | raw.scan_events: all columns referenced by 6 SQL file(s) touching it exist in their source tables. |
| ev_006 | git_log | git:repos/code |  |  | 1 commits in code: 3cd07cdb 2026-12-22T15:41:08 dag: back to 120s timeout [pipeline/dag.py] |
| ev_007 | git_diff | git:repos/code |  |  | diff 3cd07cdb1e (2 changed lines): -TASK_TIMEOUT_S = 240 / +TASK_TIMEOUT_S = 120 |
| ev_008 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_009 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_010 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- Schema change audit log showing when and why event_type column was removed/renamed
- Deployment or change‑request record linking the schema change to a specific change ticket
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6', 'h7']
- investigation budget was exhausted before all checks completed

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 17298 in / 4002 out; LLM calls 7; tool calls 10; writes blocked 0
