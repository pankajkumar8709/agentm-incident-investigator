# Incident report eval_schema_rename_column

- **Alert:** `alr_0002`
- **Verdict:** `real_incident`
- **Domain / severity:** `app_code_defect` / `high`
- **Confidence:** 0.64

## Root cause

A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data.

Component: `ingest_scans`

### Confidence breakdown

- independent_sources: 0.667
- directness: 0.62
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.071
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['git:code', 'logs']
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_005', 'ev_016', 'ev_017']
- scoring_evidence: ['ev_004', 'ev_005']
- unresolved_contradictions: []

## Causal chain

1. search_past_incidents: 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename  
   evidence: ev_016
2. get_pipeline_runs: task_runs states {'success': 32, 'failed': 2, 'upstream_failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "s  
   evidence: ev_003
3. query_logs: 15 log lines matched (levels {'ERROR': 11, 'WARN': 4}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column n  
   evidence: ev_004
4. query_logs: 13 log lines matched (levels {'ERROR': 13}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…;  
   evidence: ev_017

## Timeline

- `2026-11-27T15:28:33.609Z` 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename (ev_016)
- `2026-12-22T20:44:51.842Z` task_runs states {'success': 32, 'failed': 2, 'upstream_failed': 6}; non-success: mart_delivery_sla=failed (BinderExcept (ev_003)
- `2026-12-22T21:08:34.223Z` 15 log lines matched (levels {'ERROR': 11, 'WARN': 4}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_ (ev_004)
- `2026-12-22T21:08:34.223Z` 13 log lines matched (levels {'ERROR': 13}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: (ev_017)
- `2026-12-22T21:22:54Z` 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_deliv (ev_005)
- `2026-12-22T21:59:16.178Z` alert alr_0002: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts (ev_001)

## Blast radius

- Affected: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.64 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_001, ev_003, ev_004, ev_005, ev_016, ev_017 |
| h2 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_001, ev_003, ev_004, ev_016, ev_017 |
| h3 | confirmed | 0.70 | A library/runtime change altered behavior of unchanged code. | ev_001, ev_003, ev_004, ev_005, ev_016, ev_017 |
| h4 | confirmed | 0.70 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. | ev_003 |
| h5 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h6 | confirmed | 0.70 | The task was killed or timed out because of resource limits (memory, time, concurrency). | ev_003 |
| h7 | confirmed | 0.70 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. | ev_017 |
| h8 | confirmed | 0.70 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. | ev_017 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3 |  | alert alr_0002: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=2); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1,h2,h3,h4,h6 |  | task_runs states {'success': 32, 'failed': 2, 'upstream_failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests= |
| ev_004 | query_logs | logs/*.jsonl | h1,h2,h3 |  | 15 log lines matched (levels {'ERROR': 11, 'WARN': 4}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 21:08:35 |
| ev_005 | git_log | git:repos/code | h1,h3 |  | 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliase |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 21e06a5a 2026-12-19T17:09:07 README: describe config files []; eeb702c4 2026-12-13T04:05:22 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 1f184ad821 (2 changed lines): -    s.service_levl, / +    s.service_level, |
| ev_008 | git_diff | git:repos/code |  |  | diff c3c14dbc75 (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_009 | git_diff | git:repos/config |  |  | diff 21e06a5a7d (0 changed lines):  |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 333 audit events, statuses {'OK': 30}; 20:44:57 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 20:45:06 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 20:45:06 sa-inge |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T20:28:07.663Z", "message": "", "history": [{"ts": "2026-12-22T20:28:07.663Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | schema_diff | duckdb:information_schema+git:repos/code |  |  | models/marts/mart_delivery_sla.sql: all columns referenced by 1 SQL file(s) exist in the real tables they read. |
| ev_013 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_014 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_015 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_016 | search_past_incidents | kb/past_incidents.jsonl | h1,h2,h3 |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_017 | query_logs | logs/*.jsonl | h1,h2,h3,h7,h8 |  | 13 log lines matched (levels {'ERROR': 13}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 21:08:35 ERROR orch |

## Missing evidence

- checks to rule out alternative hypotheses ['h5']
- investigation budget was exhausted before all checks completed

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13862 in / 2626 out; LLM calls 5; tool calls 17; writes blocked 0
