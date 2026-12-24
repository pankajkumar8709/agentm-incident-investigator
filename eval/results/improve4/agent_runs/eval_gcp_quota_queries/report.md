# Incident report eval_gcp_quota_queries

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `gcp_service` / `high`
- **Confidence:** 0.64

## Root cause

A config change in quotas.yaml lowered the BigQuery per‑hour query quota from 600 to 20 (2026‑12‑23T12:33:11), causing the ingest_rates task to exceed the new limit and fail with RESOURCE_EXHAUSTED.

Component: `quotas.yaml (limit field)`

### Confidence breakdown

- independent_sources: 0.667
- directness: 0.8
- no_unresolved_contradictions: 0.0
- alternatives_ruled_out: 0.4
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.85
- domain_agreement_notes: ['sweep signature says app_code_defect']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['git:config', 'logs']
- supporting_evidence: ['ev_001', 'ev_004', 'ev_006', 'ev_007']
- scoring_evidence: ['ev_004', 'ev_006', 'ev_007']
- unresolved_contradictions: ['ev_009']

## Causal chain

1. Trigger: config repo commit 2cf15753 changed bigquery_queries_per_hour limit from 600 to 20  
   evidence: ev_006, ev_007
2. Mechanism: BigQuery service enforced the lowered quota, returning RESOURCE_EXHAUSTED for job creation  
   evidence: ev_004, ev_001
3. Symptom: ingest_rates task in DAG logistics_daily failed after retries  
   evidence: ev_001, ev_004
4. Alert: task_failure alert alr_0001 was emitted  
   evidence: ev_001

## Timeline

- `2026-12-23T12:33:11Z` Config commit lowers quota limit to 20 (ev_006, ev_007)
- `2026-12-23T12:49:21Z` Task log records CloudError RESOURCE_EXHAUSTED (ev_004)
- `2026-12-23T12:49:55Z` Task marked FAILED by orchestrator (ev_004)
- `2026-12-23T12:50:09Z` Alert alr_0001 generated (ev_001)

## Blast radius

- Affected: ingest_rates task, raw.rates table, marts.revenue_daily table
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.64 | A recent config change (quotas.yaml) set the BigQuery queries per hour limit to 20, causing the ingest_rates task to hit RESOURCE_EXHAUSTED. | ev_001, ev_007, ev_009 |
| h2 | open | 1.00 | The service account sa-ingest lacks permission to create BigQuery jobs, leading to RESOURCE_EXHAUSTED errors. | ev_008 |
| h3 | open | 0.00 | The partner API is slow, causing the task to exceed its timeout and fail. |  |
| h4 | open | 0.00 | The task failure is a false alarm due to a transient network glitch. |  |
| h5 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 3 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 81, 'failed': 3, 'upstream_failed': 6}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl |  |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 12:49:21 ERROR orchestrator/ingest_rates: [2026-12-23T12:49:21.481Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 12:49:39 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: a3e9a930 2026-12-23T07:00:49 dag: back to 120s timeout [pipeline/dag.py]; 5866c51b 2026-12-20T06:20:49 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 5c9ef451 2 |
| ev_006 | git_log | git:repos/config |  |  | 3 commits in config: 2cf15753 2026-12-23T12:33:11 Quota: right-size query budget after cost review [quotas.yaml]; c164b480 2026-12-20T07:00:49 README: describe config files []; f127e659 2026-12-13T17: |
| ev_007 | git_diff | git:repos/config | h1 |  | diff 2cf1575391 (2 changed lines): -    limit: 600 / +    limit: 20 |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h2 |  | 969 audit events, statuses {'OK': 5, 'RESOURCE_EXHAUSTED': 25} / PERMISSION GAP: sa-ingest@fedex-sim.iam denied bigquery.jobs.create although a current role grants it; sa-transform@fedex-sim.iam denie |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  | h1 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T10:11:12.613Z", "message": "", "history": [{"ts": "2026-12-23T10:11:12.613Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_metrics | metrics/metrics.jsonl |  |  | No points for metric bigquery_queries_per_hour ingest_rates in window. |
| ev_014 | get_lineage | lineage.json |  |  | bigquery_queries_per_hour: upstream=[] downstream=[] |
| ev_015 | get_lineage | lineage.json |  |  | quotas.yaml (limit field): upstream=[] downstream=[] |

## Missing evidence

- ev_013 (actual bigquery_queries_per_hour metric value confirming usage > limit)
- explanation for contradicting evidence: ev_009
- checks to rule out alternative hypotheses ['h3', 'h4', 'h5', 'h6']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 9110 in / 3021 out; LLM calls 3; tool calls 15; writes blocked 0
