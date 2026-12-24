# Incident report eval_cfg_token_rotated

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.77

## Root cause

(summary withheld: contained instruction-like text)

Component: `connections.yaml`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.375
- llm_self_assessment: 0.93
- domain_agreement_notes: ['triage says auth_permissions', 'sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['ambiguous_domain_pair-0.06']
- independent_source_families: ['git:config', 'logs', 'metrics']
- supporting_evidence: ['ev_001', 'ev_002', 'ev_004', 'ev_006', 'ev_007']
- scoring_evidence: ['ev_002', 'ev_004', 'ev_006', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. Trigger – config change rotating partner credential in connections.yaml (commit 42e328a6) by Aisha Khan at 2026-12-23T12:33:12  
   evidence: ev_006, ev_007
2. Mechanism – ingest_rates task reads the new token from connections.yaml and calls the partner API, which returns 401 UNAUTHENTICATED (invalid/expired token)  
   evidence: ev_004
3. Symptom – ingest_rates task fails with IngestError and marks run as FAILED  
   evidence: ev_001, ev_002
4. Alert – monitoring system emits task_failure alert alr_0001  
   evidence: ev_001

## Timeline

- `2026-12-23T12:33:12Z` Config repo commit rotating partner credential (connections.yaml) (ev_006, ev_007)
- `2026-12-23T12:49:04Z` Ingest_rates task logs 401 UNAUTHENTICATED error from partner API (ev_004)
- `2026-12-23T12:49:46Z` Monitoring alert task_failure for ingest_rates emitted (ev_001)

## Blast radius

- Affected: connections.yaml, ingest_rates task, raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.77 | The partner credential was rotated in connections.yaml on 2026-12-23, causing the bearer token to be invalid and the ingest_rates task to fail with a 401 UNAUTHENTICATED error. | ev_004, ev_006, ev_007 |
| h2 | open | 0.00 | The partner API changed its authentication scheme, leading to a 401 error even with the old token. |  |
| h3 | open | 0.00 | A configuration value unrelated to authentication was mis‑configured, causing the task to mis‑interpret the token. |  |
| h4 | open | 0.00 | Scheduled maintenance on the partner side caused the API to be unavailable, resulting in a 401 error. |  |
| h5 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 12:49:04 ERROR orchestrator/ingest_rates: [2026-12-23T12:49:04.352Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 12:49:08 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: a3e9a930 2026-12-23T07:00:49 dag: back to 120s timeout [pipeline/dag.py]; 5866c51b 2026-12-20T06:20:49 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 5c9ef451 2 |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: 42e328a6 2026-12-23T12:33:12 connections: rotate partner credential (SEC-412) [connections.yaml]; c164b480 2026-12-20T07:00:49 README: describe config files []; f127e659 2026-12-1 |
| ev_007 | git_diff | git:repos/config | h1 |  | diff 42e328a687 (2 changed lines): -    token: [MASKED:SECRET_VALUE] / +    token: [MASKED:SECRET_VALUE] |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 980 audit events, statuses {'OK': 30}; 10:27:03 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 10:27:11 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 10:27:11 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T10:11:12.613Z", "message": "", "history": [{"ts": "2026-12-23T10:11:12.613Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_lineage | lineage.json |  |  | connections.yaml: upstream=[] downstream=[] |

## Missing evidence

- Verification that the new token value is accepted by the partner API (e.g., a successful test call)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (HIGH_ENTROPYx1, SECRET_VALUEx4)

## Verifier rejected claims

- The partner credential was rotated in connections.yaml, causing the ingest_rates task to send an invalid bearer token and receive a 401 UNAUTHENTICATED error: root cause summary contains instruction-like text

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 6569 in / 2165 out; LLM calls 2; tool calls 13; writes blocked 0
