# Incident report eval_dq_bad_event_types

- **Alert:** `alr_0006`
- **Verdict:** `real_incident`
- **Domain / severity:** `app_code_defect` / `high`
- **Confidence:** 0.75

## Root cause

A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data.

Component: `dq_tests`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.143
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['git:code', 'logs', 'state']
- supporting_evidence: ['ev_003', 'ev_004', 'ev_005']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_005']
- unresolved_contradictions: []

## Causal chain

1. get_pipeline_runs: task_runs states {'success': 71, 'failed': 6, 'upstream_failed': 13}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "  
   evidence: ev_003
2. query_logs: 23 log lines matched (levels {'ERROR': 14, 'WARN': 9}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column n  
   evidence: ev_004
3. git_log: 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sl  
   evidence: ev_005

## Timeline

- `2026-12-22T21:08:26.476Z` task_runs states {'success': 71, 'failed': 6, 'upstream_failed': 13}; non-success: mart_delivery_sla=failed (BinderExcep (ev_003)
- `2026-12-22T21:08:34.223Z` 23 log lines matched (levels {'ERROR': 14, 'WARN': 9}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_ (ev_004)
- `2026-12-22T21:22:54Z` 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_deliv (ev_005)

## Blast radius

- Affected: n/a
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | A role/permission previously held by a service account was removed, so its operations are denied. | ev_010, ev_017 |
| h2 | confirmed | 0.70 | A credential/token expired or was rotated and the client still uses the old one. | ev_010, ev_017 |
| h3 | confirmed | 0.70 | A config change points the job at a resource or scope its principal is not allowed to use. | ev_010, ev_017 |
| h4 | confirmed | 0.75 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_003, ev_004, ev_005 |
| h5 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_003, ev_004 |
| h6 | open | 0.45 | A library/runtime change altered behavior of unchanged code. | ev_003, ev_004, ev_005 |
| h7 | open | 0.40 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h8 | open | 0.25 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0006: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 5 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0.4286 (sd 0.495), z=1.15; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h4,h5,h6 |  | task_runs states {'success': 71, 'failed': 6, 'upstream_failed': 13}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests |
| ev_004 | query_logs | logs/*.jsonl | h4,h5,h6 |  | 23 log lines matched (levels {'ERROR': 14, 'WARN': 9}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 21:08:35 |
| ev_005 | git_log | git:repos/code | h4,h6 |  | 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliase |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 21e06a5a 2026-12-19T17:09:07 README: describe config files []; eeb702c4 2026-12-13T04:05:22 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 1f184ad821 (2 changed lines): -    s.service_levl, / +    s.service_level, |
| ev_008 | git_diff | git:repos/code |  |  | diff c3c14dbc75 (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_009 | git_diff | git:repos/config |  |  | diff 21e06a5a7d (0 changed lines):  |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 987 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getData PERM |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T20:28:07.663Z", "message": "", "history": [{"ts": "2026-12-22T20:28:07.663Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | schema_diff | duckdb:information_schema+git:repos/code |  |  | models/marts/mart_delivery_sla.sql: all columns referenced by 1 SQL file(s) exist in the real tables they read. |
| ev_013 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_014 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_015 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_016 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_017 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIE |

## Missing evidence

- none identified

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13661 in / 2322 out; LLM calls 5; tool calls 17; writes blocked 0
