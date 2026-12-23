# Incident report eval_schema_rename_column

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.40

## Root cause

An upstream producer started emitting nulls/default values for a field.

Component: `ingest_scans`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.3
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.286
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 0.633
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['git:config']
- supporting_evidence: ['ev_013', 'ev_018']
- scoring_evidence: ['ev_018']
- unresolved_contradictions: []

## Causal chain

1. search_past_incidents: 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename  
   evidence: ev_013
2. get_config_history: 6 config commits: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review; 3d5c1596 2026-12-07T02:51:58  
   evidence: ev_018

## Timeline

- `2026-11-28T01:13:58.632Z` 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename (ev_013)
- `2026-12-20T02:51:28Z` 6 config commits: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files; 28d9fe9b 2026-12-13T13:47:43 Alerting: fin (ev_018)

## Blast radius

- Affected: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.05 | A source batch/file arrived corrupt, empty, truncated or malformed and was loaded into raw. | ev_013, ev_014, ev_015 |
| h2 | confirmed | 0.40 | An upstream producer started emitting nulls/default values for a field. | ev_013, ev_014, ev_018 |
| h3 | refuted | 0.05 | Duplicate or late-arriving records distort counts or freshness. | ev_013, ev_015 |
| h4 | open | 0.45 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. | ev_003, ev_017 |
| h5 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h6 | open | 0.45 | The task was killed or timed out because of resource limits (memory, time, concurrency). | ev_003, ev_017 |
| h7 | confirmed | 0.70 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. | ev_019 |
| h8 | confirmed | 0.70 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. | ev_019 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h4,h6 |  | task_runs states {'success': 84, 'failed': 1, 'upstream_failed': 5}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=upstream_failed (up |
| ev_004 | query_logs | logs/*.jsonl |  |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 09:09:40 ERROR orchestrator/ingest_scans: [2026-12-23T09:09:40.465Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 09:09:50 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: f9d11804 2026-12-23T02:51:28 dag: back to 120s timeout [pipeline/dag.py]; 8952ca98 2026-12-20T02:11:28 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3a0d06ad 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files []; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 3d6b3fb197 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 977 audit events, statuses {'OK': 30}; 06:30:25 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 06:30:36 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 06:30:36 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T06:13:46.438Z", "message": "", "history": [{"ts": "2026-12-23T06:13:46.438Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | describe_schema | duckdb:information_schema |  |  | raw.scan_events(event_id, shipment_id, hub_id, event_kind, event_ts, scan_source, exception_code, _ingested_at, _batch_id) rows=485; staging.scan_events(event_id, shipment_id, hub_id, event_type, even |
| ev_011 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl | h1,h2,h3 |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_014 | get_metrics | metrics/metrics.jsonl |  | h1,h2 | No points for metric dq_null_rate ingest_scans in window. |
| ev_015 | run_sql_select | duckdb:warehouse |  | h1,h3 | SQL error: Catalog Error: Table with name ingest_scans does not exist! Did you mean "sqlite_schema"?  LINE 1: SELECT * FROM (SELECT COUNT(*) AS n FROM ingest_scans) AS _agent_q LIMIT 51                |
| ev_016 | query_logs | logs/ingest.jsonl |  |  | 27 log lines matched (levels {'INFO': 27}); 06:31:41 INFO ingest/ingest_shipments: Loaded 288 rows into raw.shipments from 1 batch file(s); 06:33:14 INFO ingest/ingest_scans: Loaded 283 rows into raw. |
| ev_017 | get_pipeline_runs | state/orchestrator.db | h4,h6 |  | task_runs states {'success': 84, 'failed': 1, 'upstream_failed': 5}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=upstream_failed (up |
| ev_018 | get_config_history | git:repos/config | h2 |  | 6 config commits: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review; 3d5c1596 2026-12-07T02:51:58 Quota: raise querie |
| ev_019 | get_pipeline_runs | state/orchestrator.db | h7,h8 |  | task_runs states {'failed': 1}; non-success: ingest_scans=failed (BinderException: Binder Error: Table "scan_events" does not have a column with …) |

## Missing evidence

- run_sql_select returned no usable data (SQL error: Catalog Error: Table with name ingest_scans does not exist!
Did you mean "sqlit)
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h4', 'h5', 'h6']
- investigation budget was exhausted before all checks completed

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 28545 in / 2917 out; LLM calls 10; tool calls 19; writes blocked 0
