# Incident report eval_hx_02

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.76

## Root cause

Incoming source batch rows contain timestamps in DD/MM/YYYY format, which the unchanged stg_scan_events SQL model cannot cast to TIMESTAMP, causing a conversion error.

Component: `source_scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.7
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.7
- timeline_fit: 0.333
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says app_code_defect']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['causal_order_violation-0.067']
- independent_source_families: ['git:code', 'logs', 'metrics']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_004', 'ev_005']
- scoring_evidence: ['ev_002', 'ev_004', 'ev_005']
- unresolved_contradictions: []

## Causal chain

1. Source batch rows have timestamp strings like "23/12/2026 19:08:55" (DD/MM/YYYY) instead of the expected YYYY-MM-DD format.  
   evidence: ev_004
2. During the CAST operation in the stg_scan_events model, the malformed timestamps trigger a ConversionException.  
   evidence: ev_004
3. The task stg_scan_events fails, recorded as a task_failure metric anomaly.  
   evidence: ev_002, ev_004
4. Monitoring raises a task_failure alert for stg_scan_events.  
   evidence: ev_002

## Timeline

- `2026-12-23T19:35:09Z` Error log entry showing malformed timestamp and ConversionException (ev_004)
- `2026-12-23T19:35:10Z` Task instance logs record task failure due to the exception (ev_004)
- `2026-12-23T19:35:54Z` Alert generated for task_failure on stg_scan_events (ev_002)

## Blast radius

- Affected: stg_scan_events, downstream marts consuming its output
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.76 | Incoming source batch contains timestamps in DD/MM/YYYY format instead of expected YYYY-MM-DD, causing conversion failure in unchanged SQL. | ev_004, ev_005 |
| h2 | refuted | 0.95 | A recent code commit modified the SQL transformation logic or timestamp parsing, introducing the conversion error. | ev_005 |
| h3 | open | 0.20 | A schema contract change altered the expected format of the event_ts column, causing the consumer to fail on valid data. |  |
| h4 | refuted | 0.90 | The task failure is a false alarm or transient noise, as the baseline shows low variance and no other tasks are failing. | ev_002 |
| h5 | open | 0.15 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.50 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'stg_scan_events', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  | h4 | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 85, 'failed': 1, 'upstream_failed': 4}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=upstream_failed (up |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 10 log lines matched (levels {'ERROR': 7, 'WARN': 3}); 19:35:09 ERROR transform/stg_scan_events: Model stg_scan_events failed: Conversion Error: invalid timestamp field format: "23/12/20…; 19:35:10 ER |
| ev_005 | git_log | git:repos/code | h1 | h2 | 5 commits in code: 0e637d66 2026-12-23T13:24:25 dag: back to 120s timeout [pipeline/dag.py]; b7f83f42 2026-12-20T12:44:25 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9bbd50af 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff d6ad3dd210 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 982 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | stg_scan_events: upstream=[] downstream=[] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_013 | run_sql_select | duckdb:warehouse |  |  | SQL error: Catalog Error: Table with name source_scan_events does not exist! Did you mean "pg_constraint"?  LINE 1: SELECT * FROM (SELECT event_ts FROM source_scan_events WHERE event_ts LIKE '%/%' LIM |
| ev_014 | describe_schema | duckdb:information_schema |  |  | No such table/schema: stg_scan_events |
| ev_015 | get_lineage | lineage.json |  |  | source_scan_events: upstream=[] downstream=[] |

## Missing evidence

- Raw source file sample showing the DD/MM/YYYY timestamps
- Schema description of source_scan_events to confirm no recent contract change
- Data quality test results for the source batch
- run_sql_select returned no usable data (SQL error: Catalog Error: Table with name source_scan_events does not exist!
Did you mean )

## Security notes

- none

## Verifier rejected claims

- causal chain ordering: 4 step pair(s) have effect timestamps before their cause

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11032 in / 3023 out; LLM calls 4; tool calls 15; writes blocked 0
