# Incident report eval_fa_noisy_threshold

- **Alert:** `alr_0007`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `low`
- **Confidence:** 0.82

## Root cause

A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.071
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb', 'git:code', 'logs']
- supporting_evidence: ['ev_004', 'ev_005', 'ev_007', 'ev_008', 'ev_012']
- scoring_evidence: ['ev_004', 'ev_005', 'ev_007', 'ev_008', 'ev_012']
- unresolved_contradictions: []

## Causal chain

1. git_diff: diff c3c14dbc75 (2 changed lines): -    s.service_level, | +    s.service_levl,  
   evidence: ev_008
2. query_logs: 36 log lines matched (levels {'ERROR': 25, 'WARN': 11}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column  
   evidence: ev_004
3. git_log: 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sl  
   evidence: ev_005
4. git_diff: diff 1f184ad821 (2 changed lines): -    s.service_levl, | +    s.service_level,  
   evidence: ev_007

## Timeline

- `2026-12-22T20:51:23Z` diff c3c14dbc75 (2 changed lines): -    s.service_level, | +    s.service_levl, (ev_008)
- `2026-12-22T21:08:34.223Z` 36 log lines matched (levels {'ERROR': 25, 'WARN': 11}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery (ev_004)
- `2026-12-22T21:22:54Z` 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_deliv (ev_005)
- `2026-12-22T21:22:54Z` diff 1f184ad821 (2 changed lines): -    s.service_levl, | +    s.service_level, (ev_007)

## Blast radius

- Affected: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. | ev_003 |
| h2 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h3 | confirmed | 0.70 | The task was killed or timed out because of resource limits (memory, time, concurrency). | ev_003 |
| h4 | confirmed | 0.82 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. | ev_004, ev_005, ev_007, ev_008, ev_012 |
| h5 | confirmed | 0.70 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. | ev_004, ev_005, ev_007, ev_008, ev_012 |
| h6 | confirmed | 0.70 | The SQL is unchanged; the input data changed, so the output shift is not a transformation defect. | ev_004, ev_005, ev_007, ev_008, ev_012 |
| h7 | confirmed | 0.70 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_018 |
| h8 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_018 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0007: check=freshness labels={'table': 'raw.scan_events'}; 4 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: window peak 178 vs baseline mean 482.2 (sd 492), z=-0.62; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1,h3 |  | task_runs states {'success': 81, 'failed': 6, 'upstream_failed': 13}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests |
| ev_004 | query_logs | logs/*.jsonl | h4,h5,h6 |  | 36 log lines matched (levels {'ERROR': 25, 'WARN': 11}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 21:08:3 |
| ev_005 | git_log | git:repos/code | h4,h5,h6 |  | 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliase |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 21e06a5a 2026-12-19T17:09:07 README: describe config files []; eeb702c4 2026-12-13T04:05:22 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h4,h5,h6 |  | diff 1f184ad821 (2 changed lines): -    s.service_levl, / +    s.service_level, |
| ev_008 | git_diff | git:repos/code | h4,h5,h6 |  | diff c3c14dbc75 (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_009 | git_diff | git:repos/config |  |  | diff eeb702c43d (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1106 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getData PER |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T20:28:07.663Z", "message": "", "history": [{"ts": "2026-12-22T20:28:07.663Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | schema_diff | duckdb:information_schema+git:repos/code | h4,h5,h6 |  | models/marts/mart_delivery_sla.sql: all columns referenced by 1 SQL file(s) exist in the real tables they read. |
| ev_013 | describe_schema | duckdb:information_schema |  |  | raw.scan_events(event_id, shipment_id, hub_id, event_type, event_ts, scan_source, exception_code, _ingested_at, _batch_id) rows=588; staging.scan_events(event_id, shipment_id, hub_id, event_type, even |
| ev_014 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_015 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_016 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_017 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_018 | get_pipeline_runs | state/orchestrator.db | h7,h8 |  | task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); ingest_scans=failed (BinderException: Binder E |

## Missing evidence

- none identified

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14813 in / 2601 out; LLM calls 5; tool calls 18; writes blocked 0
