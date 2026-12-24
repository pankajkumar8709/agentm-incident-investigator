# Incident report eval_schema_rename_column

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `schema_contract` / `high`
- **Confidence:** 0.89

## Root cause

The column event_type in raw.scan_events was renamed to event_kind, so ingest_scans, which still expects event_type, fails with a BinderException.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.8
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.917
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.85
- domain_agreement_notes: ['sweep signature says app_code_defect']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb', 'logs', 'metrics']
- supporting_evidence: ['ev_002', 'ev_004', 'ev_010', 'ev_013', 'ev_014']
- scoring_evidence: ['ev_002', 'ev_004', 'ev_010', 'ev_014']
- unresolved_contradictions: []

## Causal chain

1. Schema change: raw.scan_events column event_type renamed to event_kind (trigger)  
   evidence: ev_010
2. Mechanism: ingest_scans reads raw.scan_events and looks for column event_type, which no longer exists  
   evidence: ev_004
3. Symptom: Task ingest_scans fails with BinderException (missing column)  
   evidence: ev_004, ev_002
4. Alert: Monitoring raised a task_failure alert for ingest_scans  
   evidence: ev_002

## Timeline

- `2026-12-23T12:47:40.825Z` ingest_scans task logged BinderException for missing column event_type (ev_004)
- `2026-12-23T12:48:25.385Z` monitoring alert task_failure for ingest_scans (ev_002)

## Blast radius

- Affected: raw.scan_events, ingest_scans, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status, raw.scan_events

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.89 | The raw.scan_events table had its column renamed from event_type to event_kind, breaking ingest_scans that expects event_type. | ev_004, ev_010, ev_013, ev_014 |
| h2 | refuted | 0.90 | A recent code change in ingest_scans now references event_type instead of event_kind. | ev_004, ev_015, ev_016 |
| h3 | refuted | 0.90 | The source batch for ingest_scans was empty or missing the event_type column, causing the binder error. | ev_003 |
| h4 | refuted | 0.90 | A planned maintenance window caused delayed batches, leading to a timeout and failure. | ev_012 |
| h5 | refuted | 0.90 | This is a false alarm; the error is transient and will resolve automatically. | ev_009 |
| h6 | refuted | 0.80 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_016 |
| h7 | open | 0.30 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h3 | task_runs states {'success': 84, 'failed': 1, 'upstream_failed': 5}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=upstream_failed (up |
| ev_004 | query_logs | logs/*.jsonl | h1,h2 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 12:47:40 ERROR orchestrator/ingest_scans: [2026-12-23T12:47:40.825Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 12:47:46 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 3f3fee7b 2026-12-23T07:02:10 dag: back to 120s timeout [pipeline/dag.py]; 3f02dada 2026-12-20T06:22:10 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3026364c 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: b316a8e5 2026-12-20T07:02:10 README: describe config files []; 6cd7e399 2026-12-13T17:58:25 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff b316a8e5e5 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 977 audit events, statuses {'OK': 30}; 10:27:28 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 10:27:33 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 10:27:33 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  | h5 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T10:11:35.143Z", "message": "", "history": [{"ts": "2026-12-23T10:11:35.143Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | describe_schema | duckdb:information_schema | h1 |  | raw.scan_events(event_id, shipment_id, hub_id, event_kind, event_ts, scan_source, exception_code, _ingested_at, _batch_id) rows=455; staging.scan_events(event_id, shipment_id, hub_id, event_type, even |
| ev_011 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | search_tickets | tickets/tickets.jsonl |  | h4 | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_014 | schema_diff | duckdb:information_schema+git:repos/code | h1 |  | raw.scan_events: all columns referenced by 0 SQL file(s) exist in the real tables they read. |
| ev_015 | git_log | git:repos/code |  | h2 | 0 commits in code:  |
| ev_016 | git_log | git:repos/code |  | h2,h6 | 0 commits in code:  |
| ev_017 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- Explicit record (DDL change log or config repo commit) showing when and by whom the column rename in raw.scan_events was performed

## Security notes

- none

## Verifier rejected claims

- schema of raw.scan_events observed without column event_type (event_kind present): unparseable timestamp '2026-12-23T??:??:??Z'

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13443 in / 4289 out; LLM calls 5; tool calls 17; writes blocked 0
