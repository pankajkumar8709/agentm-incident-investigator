# Incident report eval_hy_08

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `api_dependency` / `high`
- **Confidence:** 0.56

## Root cause

Partner API returned an HTTP 500 internal server error, causing the ingest_rates task to raise IngestError and fail.

Component: `partnerapi`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 0.0
- alternatives_ruled_out: 0.167
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.78
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 0.667
- domain_agreement_notes: []
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_001', 'ev_004']
- scoring_evidence: ['ev_004']
- unresolved_contradictions: ['ev_013']

## Causal chain

1. Partner API returned HTTP 500 internal error on request for rates page 1  
   evidence: ev_004
2. ingest_rates task raised IngestError and aborted after retries  
   evidence: ev_004
3. Task ingest_rates failed in DAG logistics_daily run_0008  
   evidence: ev_001
4. Monitoring generated alert alr_0001 for the task failure  
   evidence: ev_001

## Timeline

- `2026-12-25T16:41:39.565Z` Partner API returned 500 internal error (ev_004)
- `2026-12-25T16:42:23.828Z` Alert alr_0001 generated for task failure (ev_001)

## Blast radius

- Affected: partnerapi, ingest_rates
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.56 | Partner API is experiencing an internal server error causing ingest_rates to fail. | ev_004, ev_013 |
| h2 | refuted | 0.00 | Partner API is rate limiting or throttling requests, leading to intermittent failures. | ev_009, ev_014 |
| h3 | open | 0.00 | Partner API contract changed (e.g., payload field renamed), breaking ingest logic. |  |
| h4 | open | 0.00 | A recent code change to the DAG timeout caused the task to abort before receiving a response. |  |
| h5 | open | 0.00 | No relevant change; the failure is a false alarm due to transient network glitch. |  |
| h6 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 2 log lines matched (levels {'ERROR': 1, 'WARN': 1}); 16:41:39 ERROR orchestrator/ingest_rates: [2026-12-25T16:41:39.565Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 16:42:13 WAR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff a890011f8a (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 980 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl | h2 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_metrics | metrics/metrics.jsonl |  | h1 | No points for metric api_error_rate partnerapi in window. |
| ev_014 | get_metrics | metrics/metrics.jsonl |  | h2 | No points for metric api_429_count partnerapi in window. |
| ev_015 | get_lineage | lineage.json |  |  | partnerapi: upstream=[] downstream=[] |

## Missing evidence

- External partner API health/status page confirming outage
- Metric series api_error_rate for the failure window
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- explanation for contradicting evidence: ev_013
- telemetry gap: metric queries returned no points for the window (gap in metric history)
- checks to rule out alternative hypotheses ['h3', 'h4', 'h5', 'h6', 'h7']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14566 in / 6395 out; LLM calls 5; tool calls 15; writes blocked 0
