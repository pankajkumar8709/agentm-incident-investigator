# Incident report eval_hy_09

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `medium`
- **Confidence:** 0.75

## Root cause

Raw source table raw.scan_events began emitting null values for scan_source, which were ingested unchanged into staging.scan_events causing a null‑rate breach.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.417
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.9
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['duckdb', 'logs', 'metrics', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_004', 'ev_010', 'ev_012', 'ev_017', 'ev_019', 'ev_021']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_010', 'ev_017', 'ev_019', 'ev_021']
- unresolved_contradictions: []

## Causal chain

1. Source batches scans_run_0006 and scans_run_0007 of raw.scan_events contain null scan_source values (21 rows total).  
   evidence: ev_010, ev_021
2. Ingestion pipeline ingest_scans loads raw.scan_events into staging.scan_events, propagating the null values downstream.  
   evidence: ev_010, ev_012
3. Data quality test not_null on staging.scan_events.scan_source fails (null rate 0.042 > 0.01).  
   evidence: ev_003, ev_004
4. DQ null‑rate alert alr_0001 is raised for staging.scan_events.scan_source.  
   evidence: ev_001

## Timeline

- `2026-12-26T11:25:47Z` Null values first observed in raw.scan_events batch scans_run_0006 (ev_010)
- `2026-12-26T11:43:51Z` Additional null values observed in raw.scan_events batch scans_run_0007 (ev_010)
- `2026-12-26T12:05:21.325Z` Data test failure recorded for not_null on staging.scan_events.scan_source (ev_003)
- `2026-12-26T12:06:23Z` Error log entry for dq test failure (ev_004)
- `2026-12-26T12:08:31.942Z` Alert alr_0001 emitted (high null rate) (ev_001)

## Blast radius

- Affected: raw.scan_events, staging.scan_events, ingest_scans
- Upstream: raw.scan_events, ingest_scans
- Downstream: marts.delivery_sla, marts.hub_throughput, staging.hub_status, staging.scan_events

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.75 | Upstream source raw.scan_events is emitting null scan_source values due to a change in the source data format or upstream producer. | ev_001, ev_002, ev_003, ev_004, ev_010, ev_016, ev_017, ev_019, ev_020, ev_021 |
| h2 | open | 0.20 | The alert threshold for null rate was recently lowered in thresholds.yaml, causing a previously acceptable null rate to trigger an alert. | ev_001, ev_002 |
| h3 | open | 0.10 | A recent code commit introduced a defect in the ingestion pipeline that incorrectly sets scan_source to null. |  |
| h4 | open | 0.10 | The schema contract for staging.scan_events.scan_source was altered (e.g., column type changed to allow nulls) without updating downstream consumers. |  |
| h5 | open | 0.10 | The alert is a false alarm due to a temporary spike in nulls that will resolve itself without intervention. |  |
| h6 | open | 0.10 | A role/permission previously held by a service account was removed, so its operations are denied. |  |
| h7 | open | 0.10 | A credential/token expired or was rotated and the client still uses the old one. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2 |  | alert alr_0001: check=dq_null_rate labels={'table': 'staging.scan_events', 'column': 'scan_source'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1,h2 |  | dq_null_rate: window peak 0.04217 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: not_null staging.scan_events.s…) |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 7 log lines matched (levels {'ERROR': 7}); 12:06:23 ERROR transform/dq_tests: Data test failed: not_null staging.scan_events.scan_source: null rate 0.042 > 0.01 (21/49…; 12:06:24 ERROR orchestrator/dq |
| ev_005 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 1d25ce03c1 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1156 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-ing |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:staging.scan_events | h1 |  | staging.scan_events.scan_source: 498 rows; null_rate=0.0422 distinct=3 min=HANDHELD max=VEHICLE; not_null: 21 offending rows (values Nonex21); offending rows span 2026-12-26 11:25:47..2026-12-26 11:43 |
| ev_011 | query_logs | logs/*.jsonl |  |  | 27 log lines matched (levels {'INFO': 27}); 09:36:00 INFO orchestrator/ingest_scans: [2026-12-26T09:36:00.312Z] {taskinstance.py:1946} INFO - Starting attempt 1 of 3. dag_id=…; 09:37:11 INFO ingest/in |
| ev_012 | get_lineage | lineage.json |  |  | staging.scan_events: upstream=['raw.scan_events', 'ingest_scans'] downstream=['marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_013 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Timestamp parsing bug in staging; Duplicate scan events; Invalid event_type values |
| ev_016 | get_pipeline_runs | state/orchestrator.db |  | h1 | task_runs states {}; non-success: none |
| ev_017 | query_logs | logs/ingest.jsonl | h1 |  | 9 log lines matched (levels {'INFO': 9}); 09:37:11 INFO ingest/ingest_scans: Loaded 283 rows into raw.scan_events from 1 batch file(s); 09:55:33 INFO ingest/ingest_scans: Loaded 31 rows into raw.scan_ |
| ev_018 | describe_schema | duckdb:information_schema |  |  | staging.scan_events(event_id, shipment_id, hub_id, event_type, event_ts, scan_source, exception_code, _ingested_at) rows=498 |
| ev_019 | get_metrics | metrics/metrics.jsonl | h1 |  | dq_null_rate: n=58 min=0.0 max=0.[MASKED:CARD_NUMBER] mean=0.0022 last=0.[MASKED:CARD_NUMBER] |
| ev_020 | get_pipeline_runs | state/orchestrator.db |  | h1 | task_runs states {}; non-success: none |
| ev_021 | run_sql_select | duckdb:raw.scan_events | h1 |  | 1 rows, columns ['n_null']; [[21]] |
| ev_022 | get_lineage | lineage.json |  |  | staging.scan_events.scan_source: upstream=[] downstream=[] |
| ev_023 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- Change logs or audit records from the upstream source system that produced raw.scan_events batches to explain why null scan_source values began appearing

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 3 sensitive values masked (CARD_NUMBERx2, HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 28583 in / 7578 out; LLM calls 9; tool calls 23; writes blocked 0
