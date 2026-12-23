# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0003`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.75

## Root cause

A config change points the job at a resource or scope its principal is not allowed to use.

Component: `ingest_rates`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.571
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['cloud', 'logs']
- supporting_evidence: ['ev_001', 'ev_005', 'ev_006', 'ev_007']
- scoring_evidence: ['ev_005', 'ev_006', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. get_iam_events: 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:36:43 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22:36:53 [MASKED:EMAIL] bigquery.tables.getData PE  
   evidence: ev_006
2. query_logs: 21 log lines matched (levels {'ERROR': 21}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:55:04.638Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bi  
   evidence: ev_007
3. get_iam_events: 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:36:43 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22:36:53 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DEN  
   evidence: ev_005
4. get_alert_context: alert alr_0003: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 4 related alerts  
   evidence: ev_001

## Timeline

- `2026-12-22T20:29:31.573Z` 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:36:43 [MASKED:EMAIL] bigquery.tables.getData PERMISSIO (ev_006)
- `2026-12-22T20:55:04.667Z` 21 log lines matched (levels {'ERROR': 21}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:55:04.638Z] { (ev_007)
- `2026-12-22T22:36:43.065Z` 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:36:43 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22 (ev_005)
- `2026-12-22T22:38:34.417Z` alert alr_0003: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 4 related alerts (ev_001)

## Blast radius

- Affected: raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.05 | A role/permission previously held by a service account was removed, so its operations are denied. | ev_001, ev_005, ev_006, ev_007, ev_012 |
| h2 | refuted | 0.05 | A credential/token expired or was rotated and the client still uses the old one. | ev_001, ev_005, ev_006, ev_007, ev_012 |
| h3 | confirmed | 0.75 | A config change points the job at a resource or scope its principal is not allowed to use. | ev_001, ev_005, ev_006, ev_007 |
| h4 | refuted | 0.05 | The partner API is returning server errors or timing out, so ingestion tasks fail or retry. | ev_010, ev_011, ev_012 |
| h5 | refuted | 0.05 | Our client is being rate-limited (HTTP 429) by the partner API. | ev_010, ev_011, ev_012 |
| h6 | open | 0.45 | A client-side change (batch size, polling interval, retries) increased request volume and triggered limits. | ev_008, ev_010, ev_011 |
| h7 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_012, ev_013, ev_014 |
| h8 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_012, ev_013 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3 |  | alert alr_0003: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 4 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_005 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 9 audit events, statuses {'PERMISSION_DENIED': 9}; 22:36:43 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22:36:53 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22:37:00 [MASKE |
| ev_006 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 22:36:43 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22:36:53 [MASKED:EMAIL] bigquery.tables.getData PERMISSION_DENIED; 22: |
| ev_007 | query_logs | logs/*.jsonl | h1,h2,h3 |  | 21 log lines matched (levels {'ERROR': 21}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:55:04.638Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 20:55:12 ERROR o |
| ev_008 | get_config_history | git:repos/config | h6 |  | 6 config commits: fe3ae965 2026-12-19T16:53:37 README: describe config files; 7cc5ee06 2026-12-13T03:49:52 Alerting: final thresholds after SRE review; ecf770a6 2026-12-06T16:54:07 Quota: raise querie |
| ev_009 | query_logs | logs/partner_api.jsonl |  |  | 32 log lines matched (levels {'INFO': 32}); 20:33:17 INFO partner_api/None: GET /v1/rates page=1 -> 200; 20:33:21 INFO partner_api/None: GET /v1/rates page=2 -> 200; 20:33:25 INFO partner_api/None: GE |
| ev_010 | get_metrics | metrics/metrics.jsonl | h4,h5,h6 |  | api_error_rate: n=8 min=0.0 max=0.0 mean=0.0 last=0.0 |
| ev_011 | get_metrics | metrics/metrics.jsonl | h4,h5,h6 |  | api_429_count: n=8 min=0.0 max=0.0 mean=0.0 last=0.0 |
| ev_012 | query_logs | logs/ingest.jsonl |  | h1,h2,h4,h5,h7,h8 | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_013 | query_logs | logs/*.jsonl | h7,h8 |  | 35 log lines matched (levels {'ERROR': 35}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 20:55:04 ERROR orch |
| ev_014 | git_log | git:repos/code | h7 |  | 15 commits in code: a3ac9526 2026-12-22T21:12:34 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; c8a0fedf 2026-12-22T20:36:56 refactor: tidy sla mart column alias |
| ev_015 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |

## Missing evidence

- none identified

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 68 sensitive values masked (EMAILx68)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 41037 in / 3150 out; LLM calls 14; tool calls 15; writes blocked 0
