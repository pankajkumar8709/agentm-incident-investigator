# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0003`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.60

## Root cause

A role/permission previously held by a service account was removed, so its operations are denied.

Component: `ingest_rates`

### Confidence breakdown

- independent_sources: 0.333
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['single_source<=0.6']
- independent_source_families: ['cloud']
- supporting_evidence: ['ev_001', 'ev_004', 'ev_009', 'ev_014', 'ev_015', 'ev_016']
- scoring_evidence: ['ev_009', 'ev_014', 'ev_015']
- unresolved_contradictions: []

## Causal chain

1. get_iam_events: 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery  
   evidence: ev_009
2. get_iam_events: 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery  
   evidence: ev_015
3. query_logs: 21 log lines matched (levels {'ERROR': 21}); 21:08:35 ERROR orchestrator/mart_delivery_sla: [2026-12-22T21:08:35.316Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bi  
   evidence: ev_016
4. get_iam_events: 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getD  
   evidence: ev_014

## Timeline

- `2026-12-22T20:44:57.307Z` 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData (ev_009)
- `2026-12-22T20:44:57.307Z` 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData (ev_015)
- `2026-12-22T21:08:35.338Z` 21 log lines matched (levels {'ERROR': 21}); 21:08:35 ERROR orchestrator/mart_delivery_sla: [2026-12-22T21:08:35.316Z] { (ev_016)
- `2026-12-22T22:43:51.479Z` 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_D (ev_014)
- `2026-12-22T22:44:35.403Z` 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 22:44:35 ERROR orchestrator/ingest_rates: [2026-12-22T22:44:35.375 (ev_004)
- `2026-12-22T22:45:29.625Z` alert alr_0003: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 4 related alerts (ev_001)

## Blast radius

- Affected: raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.60 | A role/permission previously held by a service account was removed, so its operations are denied. | ev_001, ev_004, ev_009, ev_014, ev_015, ev_016 |
| h2 | confirmed | 0.70 | A credential/token expired or was rotated and the client still uses the old one. | ev_001, ev_004, ev_009, ev_014, ev_015, ev_016 |
| h3 | confirmed | 0.70 | A config change points the job at a resource or scope its principal is not allowed to use. | ev_001, ev_004, ev_009, ev_014, ev_015, ev_016 |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_003, ev_004, ev_005, ev_016, ev_018, ev_019 |
| h5 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_003, ev_004, ev_016, ev_018 |
| h6 | open | 0.45 | A library/runtime change altered behavior of unchanged code. | ev_003, ev_004, ev_005, ev_016, ev_018, ev_019 |
| h7 | open | 0.45 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. | ev_018, ev_019 |
| h8 | open | 0.45 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. | ev_018, ev_019 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3 |  | alert alr_0003: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 4 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h4,h5,h6 |  | task_runs states {'success': 42, 'failed': 5, 'upstream_failed': 13}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests |
| ev_004 | query_logs | logs/*.jsonl | h1,h2,h3,h4,h5,h6 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 22:44:35 ERROR orchestrator/ingest_rates: [2026-12-22T22:44:35.375Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 22:44:58 ERR |
| ev_005 | git_log | git:repos/code | h4,h6 |  | 7 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column aliase |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 21e06a5a 2026-12-19T17:09:07 README: describe config files []; eeb702c4 2026-12-13T04:05:22 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 1f184ad821 (2 changed lines): -    s.service_levl, / +    s.service_level, |
| ev_008 | git_diff | git:repos/config |  |  | diff 21e06a5a7d (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getData PERM |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T20:28:07.663Z", "message": "", "history": [{"ts": "2026-12-22T20:28:07.663Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_012 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_014 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIE |
| ev_015 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:43:51 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 22:43:57 sa-ingest@fedex-sim.iam bigquery.tables.getData PERM |
| ev_016 | query_logs | logs/*.jsonl | h1,h2,h3,h4,h5,h6 |  | 21 log lines matched (levels {'ERROR': 21}); 21:08:35 ERROR orchestrator/mart_delivery_sla: [2026-12-22T21:08:35.316Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 21:08:40 ERROR o |
| ev_017 | get_config_history | git:repos/config |  |  | 6 config commits: 21e06a5a 2026-12-19T17:09:07 README: describe config files; eeb702c4 2026-12-13T04:05:22 Alerting: final thresholds after SRE review; a545cd54 2026-12-06T17:09:37 Quota: raise querie |
| ev_018 | query_logs | logs/*.jsonl | h4,h5,h6,h7,h8 |  | 35 log lines matched (levels {'ERROR': 35}); 21:08:34 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 21:08:35 ERROR orch |
| ev_019 | git_log | git:repos/code | h4,h6,h7,h8 |  | 15 commits in code: 1f184ad8 2026-12-22T21:22:54 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c3c14dbc 2026-12-22T20:51:23 refactor: tidy sla mart column alias |

## Missing evidence

- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- checks to rule out alternative hypotheses ['h4', 'h6', 'h7', 'h8']
- investigation budget was exhausted before all checks completed

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 27885 in / 3456 out; LLM calls 10; tool calls 19; writes blocked 0
