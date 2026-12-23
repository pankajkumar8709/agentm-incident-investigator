# Incident report eval_schema_rename_column

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `schema_contract` / `high`
- **Confidence:** 0.75

## Root cause

The column event_type was removed from the raw.scan_events table, breaking the ingest_scans task which expects that column and causing a BinderException.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.8
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.417
- timeline_fit: 0.6
- llm_self_assessment: 0.95
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['duckdb', 'logs', 'metrics', 'state']
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_010', 'ev_011', 'ev_013', 'ev_014']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_010', 'ev_014']
- unresolved_contradictions: []

## Causal chain

1. Schema change: column event_type dropped from raw.scan_events (schema contract change) before 2026-12-23T06:21:37Z  
   evidence: ev_010
2. Ingest_scans task reads raw.scan_events and attempts to reference event_type, triggering a BinderException  
   evidence: ev_003, ev_004
3. Task failure generates alert alr_0001  
   evidence: ev_001

## Timeline

- `2026-12-23T06:21:37.793Z` ingest_scans task failed with BinderException (missing column event_type) (ev_003)
- `2026-12-23T06:23:18.626Z` monitoring alert alr_0001 raised for ingest_scans failure (ev_001)

## Blast radius

- Affected: ingest_scans, raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status, raw.scan_events

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.75 | The ingest_scans task failed because the source table raw.scan_events no longer contains the column event_type that the task expects, a schema/contract change that predates the failure. | ev_003, ev_010, ev_011, ev_013, ev_014 |
| h2 | open | 0.00 | A recent code commit modified the ingest_scans DAG to reference event_type, causing the failure. |  |
| h3 | open | 0.00 | An IAM permission was revoked, preventing access to the scan_events table and causing a BinderException. |  |
| h4 | open | 0.00 | The task failed due to a transient cloud service outage affecting BigQuery read operations. |  |
| h5 | open | 0.00 | The alert is a false alarm triggered by a planned maintenance window that caused a temporary schema mismatch. | ev_012 |
| h6 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=0); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 14, 'failed': 1, 'upstream_failed': 5}; non-success: ingest_scans=failed (BinderException: Binder Error: Table "scan_events" does not have a column with …); stg_scan_event |
| ev_004 | query_logs | logs/*.jsonl |  |  | 9 log lines matched (levels {'ERROR': 4, 'WARN': 5}); 06:21:49 ERROR orchestrator/ingest_scans: [2026-12-23T06:21:49.903Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 06:21:57 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: e72dbc59 2026-12-23T02:17:37 dag: back to 120s timeout [pipeline/dag.py]; 5b1cf200 2026-12-20T01:37:37 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 4d54dc6b 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 5a506d8e 2026-12-20T02:17:37 README: describe config files []; 29d15922 2026-12-13T13:13:52 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 5a506d8e4e (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 144 audit events, statuses {'OK': 30}; 06:00:00 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 06:00:10 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 06:00:10 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T05:42:59.504Z", "message": "", "history": [{"ts": "2026-12-23T05:42:59.504Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | describe_schema | duckdb:information_schema | h1 |  | raw.scan_events(event_id, shipment_id, hub_id, event_kind, event_ts, scan_source, exception_code, _ingested_at, _batch_id) rows=283; staging.scan_events(event_id, shipment_id, hub_id, event_type, even |
| ev_011 | get_lineage | lineage.json | h1 |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | search_tickets | tickets/tickets.jsonl | h5 |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_014 | get_metrics | metrics/metrics.jsonl | h1 |  | task_failure: n=2 min=0.0 max=1.0 mean=0.5 last=1.0 |
| ev_015 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_016 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- DDL audit log showing when column event_type was dropped from raw.scan_events

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 2 sensitive values masked (HIGH_ENTROPYx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 10624 in / 2655 out; LLM calls 3; tool calls 16; writes blocked 0
