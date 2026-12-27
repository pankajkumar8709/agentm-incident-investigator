# Incident report eval_hy_08

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `api_dependency` / `high`
- **Confidence:** 0.93

## Root cause

Partner API returned an INTERNAL 500 error on page 1, causing ingest_rates to raise IngestError and fail.

Component: `partnerapi (external service)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.625
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.78
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 0.667
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'logs', 'state', 'tickets']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': False}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_001', 'ev_004', 'ev_009', 'ev_012', 'ev_018']
- scoring_evidence: ['ev_004', 'ev_009', 'ev_012', 'ev_018']
- unresolved_contradictions: []

## Causal chain

1. Partner API returned INTERNAL 500 error at 2026-12-25T18:34:28  
   evidence: ev_004
2. ingest_rates task received the error and raised IngestError, leading to task failure  
   evidence: ev_018
3. Task failure triggered alert alr_0001  
   evidence: ev_001

## Timeline

- `2026-12-25T18:34:17.555` ingest_rates task started and later failed with IngestError (ev_018)
- `2026-12-25T18:34:28` Partner API returned INTERNAL 500 error (captured in orchestrator log) (ev_004)
- `2026-12-25T18:35:19.898` Alert alr_0001 generated for task_failure (ev_001)

## Blast radius

- Affected: raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.93 | Partner API is experiencing an internal server error causing ingest_rates to fail. | ev_004, ev_009, ev_012, ev_014, ev_016, ev_018 |
| h2 | refuted | 1.00 | Partner API is rate limiting requests, leading to intermittent failures. | ev_009, ev_015 |
| h3 | open | 0.00 | A recent timeout configuration change caused the task to abort before receiving a response. |  |
| h4 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 3 log lines matched (levels {'ERROR': 1, 'WARN': 2}); 18:34:28 ERROR orchestrator/ingest_rates: [2026-12-25T18:34:28.490Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 18:35:09 WAR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag.py]; fdace02c 2026-12-22T11:43:18 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9526e911 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 8c976b49d7 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 980 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl | h1,h2 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_012 | search_tickets | tickets/tickets.jsonl | h1 |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_014 | get_metrics | metrics/metrics.jsonl |  | h1 | No points for metric api_error_rate partnerapi in window. |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h2 | No points for metric api_429_count partnerapi in window. |
| ev_016 | query_logs | logs/partner_api.jsonl |  | h1 | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_017 | query_logs | logs/ingest.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_018 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'failed': 1}; non-success: ingest_rates=failed (IngestError: Partner API error 500 on page 1: {"error":{"code":"INTERNAL","mess…) |
| ev_019 | get_metrics | metrics/metrics.jsonl |  |  | No points for metric api_error_rate partnerapi in window. |
| ev_020 | get_lineage | lineage.json |  |  | partnerapi (external service): upstream=[] downstream=[] |

## Missing evidence

- Direct logs from the partner API service indicating the internal error
- Metric series api_error_rate for the failure window

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 24801 in / 7202 out; LLM calls 9; tool calls 20; writes blocked 0
