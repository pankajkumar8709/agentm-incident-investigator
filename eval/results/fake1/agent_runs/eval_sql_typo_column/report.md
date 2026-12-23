# Incident report eval_sql_typo_column

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.82

## Root cause

A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails.

Component: `mart_delivery_sla`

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
- supporting_evidence: ['ev_004', 'ev_005', 'ev_007', 'ev_011']
- scoring_evidence: ['ev_004', 'ev_005', 'ev_007', 'ev_011']
- unresolved_contradictions: []

## Causal chain

1. git_log: 6 commits in code: c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; 77d66cc5 2026-12-22T17:09:07 dag: back to 120s timeout  
   evidence: ev_005
2. git_diff: diff c3c14dbc75 (2 changed lines): -    s.service_level, | +    s.service_levl,  
   evidence: ev_007
3. query_logs: 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column nam  
   evidence: ev_004
4. schema_diff: models/marts/mart_delivery_sla.sql: all columns referenced by 1 SQL file(s) exist in the real tables they read.  
   evidence: ev_011

## Timeline

- `2026-12-22T20:51:23Z` 6 commits in code: c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.s (ev_005)
- `2026-12-22T20:51:23Z` diff c3c14dbc75 (2 changed lines): -    s.service_level, | +    s.service_levl, (ev_007)
- `2026-12-22T21:08:34.223Z` 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sl (ev_004)

## Blast radius

- Affected: n/a
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. | ev_003 |
| h2 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h3 | confirmed | 0.70 | The task was killed or timed out because of resource limits (memory, time, concurrency). | ev_003 |
| h4 | confirmed | 0.82 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. | ev_004, ev_005, ev_007, ev_011 |
| h5 | confirmed | 0.70 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. | ev_004, ev_005, ev_007, ev_011 |
| h6 | confirmed | 0.70 | The SQL is unchanged; the input data changed, so the output shift is not a transformation defect. | ev_004, ev_005, ev_007, ev_011 |
| h7 | confirmed | 0.70 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_015 |
| h8 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_015 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=0); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1,h3 |  | task_runs states {'success': 18, 'failed': 1, 'upstream_failed': 1}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests= |
| ev_004 | query_logs | logs/*.jsonl | h4,h5,h6 |  | 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 21:08:35 E |
| ev_005 | git_log | git:repos/code | h4,h5,h6 |  | 6 commits in code: c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; 77d66cc5 2026-12-22T17:09:07 dag: back to 120s timeout [pipeline/dag.py]; a |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 21e06a5a 2026-12-19T17:09:07 README: describe config files []; eeb702c4 2026-12-13T04:05:22 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h4,h5,h6 |  | diff c3c14dbc75 (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_008 | git_diff | git:repos/config |  |  | diff 21e06a5a7d (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 158 audit events, statuses {'OK': 30}; 20:44:57 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 20:45:06 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 20:45:06 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T20:28:07.663Z", "message": "", "history": [{"ts": "2026-12-22T20:28:07.663Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | schema_diff | duckdb:information_schema+git:repos/code | h4,h5,h6 |  | models/marts/mart_delivery_sla.sql: all columns referenced by 1 SQL file(s) exist in the real tables they read. |
| ev_012 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_015 | get_pipeline_runs | state/orchestrator.db | h7,h8 |  | task_runs states {'failed': 1}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…) |

## Missing evidence

- none identified

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13184 in / 2241 out; LLM calls 5; tool calls 15; writes blocked 0
