# Incident report eval_api_rate_limited

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.30

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: Evidence was collected but not synthesised into a root cause. Best-effort classification (unverified): infra_config (basis: triage; top sweep signature: api_dependency). Strongest collected findings: failing task run: states={'success': 87, 'failed': 1, 'upstream_failed': 2}; no failing task_runs | log error: 14 lines {'WARN': 10, 'ERROR': 4}; 2026-12-23T12:48:07 WARN ingest/ingest_rates: Partner API returned 429 (pa

Component: `ingest_rates`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.8
- timeline_fit: 0.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.0
- domain_agreement_notes: ['sweep signature says api_dependency', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['ambiguous_domain_pair-0.06', 'causal_order_violation-0.1', 'deterministic_fallback<=0.3']
- independent_source_families: ['git:config', 'logs', 'state']
- supporting_evidence: ['ev_003', 'ev_004', 'ev_006', 'ev_007']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_006', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. failing task run: states={'success': 87, 'failed': 1, 'upstream_failed': 2}; no failing task_runs  
   evidence: ev_003
2. log error: 14 lines {'WARN': 10, 'ERROR': 4}; 2026-12-23T12:48:07 WARN ingest/ingest_rates: Partner API returned 429 (page 3, attempt 1/3); retrying in 1s headers={'Authorization': 'Bearer [MASKED:BEARER_TOKEN]'} | 2026-12-23T12:49:10 WARN i  
   evidence: ev_004
3. recent change: commit 4a26d89b partner_api: align sandbox throttling with contract limits files=['partner_api.yaml']; changed: -mode: normal # normal | rate_limited | server_error | slow | auth_failure | schema_drift | flaky || +mode: rate_limit  
   evidence: ev_007

## Timeline

_no verified timeline_

## Blast radius

- Affected: n/a
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.62 | A recent config change to partner_api.yaml set mode to 'rate_limited', altering runtime behavior to trigger 429 errors. | ev_004, ev_006, ev_007 |
| h2 | refuted | 0.05 | The partner API is genuinely rate-limiting due to external load or quota exhaustion. | ev_004, ev_007, ev_009 |
| h3 | refuted | 0.05 | A code change in pipeline/dag.py altered timeout or retry logic causing the failure. | ev_005, ev_007 |
| h4 | refuted | 0.05 | The alert is a false alarm or noise unrelated to the config change. | ev_002, ev_011 |
| h5 | open | 0.35 | The partner API is returning server errors or timing out, so ingestion tasks fail or retry. |  |
| h6 | open | 0.30 | Our client is being rate-limited (HTTP 429) by the partner API. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  | h4 | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1,h2 |  | 14 log lines matched (levels {'WARN': 10, 'ERROR': 4}); 12:48:07 WARN ingest/ingest_rates: Partner API returned 429 (page 3, attempt 1/3); retrying in 1s headers={'Authorization': …; 12:49:10 WARN ing |
| ev_005 | git_log | git:repos/code | h3 |  | 5 commits in code: 3f3fee7b 2026-12-23T07:02:10 dag: back to 120s timeout [pipeline/dag.py]; 3f02dada 2026-12-20T06:22:10 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3026364c 2 |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: 4a26d89b 2026-12-23T12:32:09 partner_api: align sandbox throttling with contract limits [partner_api.yaml]; b316a8e5 2026-12-20T07:02:10 README: describe config files []; 6cd7e399 |
| ev_007 | git_diff | git:repos/config | h1 | h2,h3 | diff 4a26d89b7e (2 changed lines): -mode: normal            # normal / rate_limited / server_error / slow / auth_failure / schema_drift / flaky / +mode: rate_limited            # normal / rate_limited |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 988 audit events, statuses {'OK': 30}; 10:27:28 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 10:27:33 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 10:27:33 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl | h2 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T10:11:35.143Z", "message": "", "history": [{"ts": "2026-12-23T10:11:35.143Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  | h4 | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_lineage | lineage.json |  |  | partner_api.yaml: upstream=[] downstream=[] |

## Missing evidence

- LLM budget cut: quota exhausted on openai/gpt-oss-20b, openai/gpt-oss-120b, qwen/qwen3.8-27b; analysis finished deterministically from collected evidence
- domain 'infra_config' is a best-effort classification from sweep evidence (triage; top sweep signature: api_dependency), not verified by LLM reasoning
- LLM synthesis of the collected evidence (rerun when quota/time is available)
- checks to rule out alternative hypotheses ['h5', 'h6']
- investigation budget was exhausted before all checks completed
- playbook key evidence not confirmed: config diff
- playbook key evidence not confirmed: symptom onset after the commit time
- playbook key evidence not confirmed: log/metric showing the new value in effect

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 10 sensitive values masked (BEARER_TOKENx9, HIGH_ENTROPYx1)

## Verifier rejected claims

- causal chain ordering: 1 step pair(s) have effect timestamps before their cause

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 3261 in / 1521 out; LLM calls 1; tool calls 13; writes blocked 0
