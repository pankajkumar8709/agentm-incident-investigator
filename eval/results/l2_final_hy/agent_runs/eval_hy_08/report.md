# Incident report eval_hy_08

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `api_dependency` / `high`
- **Confidence:** 0.60

## Root cause

Partner API returned an internal 500 error, causing ingest_rates to fail

Component: `partnerapi`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.167
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.82
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 0.667
- domain_agreement_notes: []
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['single_source<=0.6']
- independent_source_families: ['logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': False}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_001', 'ev_004']
- scoring_evidence: ['ev_004']
- unresolved_contradictions: []

## Causal chain

1. Partner API emitted an internal 500 error ("upstream rating engine unavailable")  
   evidence: ev_004
2. Ingest_rates task received the 500 response and raised IngestError, causing the task to crash  
   evidence: ev_004
3. Airflow alert alr_0001 reported the task_failure for ingest_rates  
   evidence: ev_001

## Timeline

- `2026-12-26T12:02:52.606Z` IngestError logged from partner API 500 response (ev_004)
- `2026-12-26T12:04:11.108Z` Task failure alert generated (alr_0001) (ev_001)

## Blast radius

- Affected: ingest_rates, raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.60 | Partner API is currently unavailable, causing 500 errors for ingest_rates. | ev_004 |
| h2 | refuted | 0.00 | Partner API is rate‑limited or over quota, leading to 500 errors. | ev_004, ev_009, ev_015 |
| h3 | open | 0.00 | Partner API contract changed (e.g., payload field renamed), breaking ingest_rates. |  |
| h4 | open | 0.00 | A recent code change introduced a bug in ingest_rates' API call. |  |
| h5 | open | 0.00 | The failure is a false alarm due to a scheduled maintenance window. |  |
| h6 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1,h2 |  | 3 log lines matched (levels {'ERROR': 1, 'WARN': 2}); 12:02:52 ERROR orchestrator/ingest_rates: [2026-12-26T12:02:52.606Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 12:03:42 WAR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag.py]; d3cdfda6 2026-12-23T05:23:34 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; a324d29a 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 63fa90c0e7 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 980 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl | h2 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_012 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_014 | get_metrics | metrics/metrics.jsonl |  |  | No points for metric api_error_rate partnerapi in window. |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h2 | No points for metric api_429_count partnerapi in window. |
| ev_016 | get_metrics | metrics/metrics.jsonl |  |  | No points for metric api_error_rate partnerapi in window. |
| ev_017 | git_diff | git:repos/code |  |  | git error: fatal: ambiguous argument 'previous': unknown revision or path not in the working tree. Use '--' to separate paths from revisions, like this: 'git <command> [<revision>...] -- [<file>...]' |
| ev_018 | get_lineage | lineage.json |  |  | partnerapi: upstream=[] downstream=[] |

## Missing evidence

- External partner API status page or incident report for the 2026-12-26 window would confirm the outage
- git_diff returned no usable data (git error: fatal: ambiguous argument 'previous': unknown revision or path not in the worki)
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- telemetry gap: metric queries returned no points for the window (gap in metric history)
- checks to rule out alternative hypotheses ['h3', 'h4', 'h5', 'h6', 'h7']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 20360 in / 5042 out; LLM calls 7; tool calls 18; writes blocked 0
