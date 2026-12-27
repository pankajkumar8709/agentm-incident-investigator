# Incident report eval_hy_09

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `medium`
- **Confidence:** 0.72

## Root cause

Null values appeared in raw.scan_events.scan_source in source batches scans_run_0005 and scans_run_0007 and were loaded unchanged into staging.scan_events.scan_source, causing a null‑rate breach

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 0.667
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.9
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75', 'causal_order_violation-0.033']
- independent_source_families: ['duckdb', 'git:config', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_004', 'ev_006', 'ev_010', 'ev_011', 'ev_015']
- scoring_evidence: ['ev_004', 'ev_006', 'ev_010', 'ev_011', 'ev_015']
- unresolved_contradictions: []

## Causal chain

1. Source batches scans_run_0005 and scans_run_0007 contained NULLs in scan_source and were loaded into raw.scan_events.scan_source  
   evidence: ev_015, ev_010
2. Ingestion pipeline (ingest_scans) propagated the NULL values from raw.scan_events to staging.scan_events without transformation  
   evidence: ev_011, ev_010
3. Data test 'not_null' on staging.scan_events.scan_source failed (28 null rows)  
   evidence: ev_004, ev_010
4. dq_null_rate alert alr_0001 was raised for staging.scan_events.scan_source  
   evidence: ev_001

## Timeline

- `2026-12-25T14:12:39.000Z` ingest_scans task started (ev_011)
- `2026-12-25T14:14:13.000Z` ingest_scans loaded rows into raw.scan_events (ev_011)
- `2026-12-25T15:45:45.510Z` NULL row ingested into raw.scan_events (batch scans_run_0005) (ev_015)
- `2026-12-25T16:43:52.000Z` Data test failure logged (not_null) (ev_004)
- `2026-12-25T16:44:57.082Z` dq_null_rate alert generated (alr_0001) (ev_001)

## Blast radius

- Affected: staging.scan_events, raw.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: raw.scan_events, ingest_scans
- Downstream: marts.delivery_sla, marts.hub_throughput, staging.hub_status, staging.scan_events

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.72 | Nulls in raw.scan_events.scan_source are propagating to staging due to upstream data quality issue. | ev_006, ev_007, ev_010, ev_011, ev_015 |
| h2 | refuted | 0.00 | The alert threshold for null rate was lowered in thresholds.yaml, causing a false positive alert. | ev_006, ev_007 |
| h3 | open | 0.00 | Scheduled maintenance caused late scan batches, leading to incomplete data and apparent nulls. | ev_013 |
| h4 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=dq_null_rate labels={'table': 'staging.scan_events', 'column': 'scan_source'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | dq_null_rate: window peak 0.056 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: not_null staging.scan_events.s…) |
| ev_004 | query_logs | logs/*.jsonl |  |  | 6 log lines matched (levels {'ERROR': 6}); 16:43:52 ERROR transform/dq_tests: Data test failed: not_null staging.scan_events.scan_source: null rate 0.056 > 0.01 (28/50…; 16:43:52 ERROR orchestrator/dq |
| ev_005 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_006 | git_log | git:repos/config | h1 | h2 | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config | h2 | h1 | diff 6350410405 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1156 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-ing |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:staging.scan_events | h1 |  | staging.scan_events.scan_source: 500 rows; null_rate=0.056 distinct=3 min=HANDHELD max=VEHICLE; not_null: 28 offending rows (values Nonex28); offending rows span 2026-12-25 15:45:45..2026-12-25 16:22: |
| ev_011 | query_logs | logs/*.jsonl | h1 |  | 27 log lines matched (levels {'INFO': 27}); 14:12:39 INFO orchestrator/ingest_scans: [2026-12-25T14:12:39.922Z] {taskinstance.py:1946} INFO - Starting attempt 1 of 3. dag_id=…; 14:14:13 INFO ingest/in |
| ev_012 | get_lineage | lineage.json |  |  | staging.scan_events: upstream=['raw.scan_events', 'ingest_scans'] downstream=['marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h3 |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Timestamp parsing bug in staging; Duplicate scan events; Invalid event_type values |
| ev_015 | run_sql_select | duckdb:raw.scan_events | h1 |  | 10 rows, columns ['event_id', 'shipment_id', 'hub_id', 'event_type', 'event_ts', 'scan_source', 'exception_code', '_ingested_at', '_batch_id']; [["FX100125-00", "FX100125", "EWR", "PICKED_UP", "2026-1 |
| ev_016 | get_lineage | lineage.json |  |  | staging.scan_events.scan_source: upstream=[] downstream=[] |
| ev_017 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- source system logs that explain why the scanner devices emitted NULL scan_source values
- audit of any ingestion‑pipeline config changes beyond the code repo (e.g., Airflow variables)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Verifier rejected claims

- causal chain ordering: 1 step pair(s) have effect timestamps before their cause

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14588 in / 5561 out; LLM calls 4; tool calls 17; writes blocked 0
