# Incident report eval_iam_revoke_rates

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.77

## Root cause

The IAM role 'roles/partnerapi.rateReader' was removed from the service account 'sa-ingest@fedex-sim.iam', causing the 'ingest_rates' task to fail with PERMISSION_DENIED when attempting to read 'partner/v1/rates'.

Component: `sa-ingest@fedex-sim.iam`

### Confidence breakdown

- independent_sources: 0.667
- directness: 0.62
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.8
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.95
- domain_agreement_notes: ['sweep signature says app_code_defect']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'metrics']
- supporting_evidence: ['ev_002', 'ev_004', 'ev_008']
- scoring_evidence: ['ev_002', 'ev_008']
- unresolved_contradictions: []

## Causal chain

1. The service account 'sa-ingest@fedex-sim.iam' lost the 'roles/partnerapi.rateReader' role, which is the only role granting 'partnerapi.rates.read'.  
   evidence: ev_008
2. The 'ingest_rates' task executed a request to 'partner/v1/rates' using the service account, resulting in a PERMISSION_DENIED error because the required permission was no longer granted.  
   evidence: ev_004, ev_008
3. The task failed after retries, triggering a task_failure alert.  
   evidence: ev_002, ev_004

## Timeline

- `2026-12-23T10:29:35Z` Last successful (OK) IAM event for the principal before the failure window. (ev_008)
- `2026-12-23T12:48:00Z` ingest_rates task failed with CloudError: PERMISSION_DENIED. (ev_004)
- `2026-12-23T12:48:33Z` Alert alr_0001 raised for task_failure of ingest_rates. (ev_001)

## Blast radius

- Affected: ingest_rates, raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.77 | The IAM role 'roles/partnerapi.rateReader' was removed from the service account 'sa-ingest@fedex-sim.iam', causing the 'partnerapi.rates.read' permission to be denied. | ev_004, ev_008 |
| h2 | refuted | 0.90 | A configuration change altered the connection string or resource scope to point to a resource the principal is not authorized to access. | ev_004, ev_006, ev_007 |
| h3 | refuted | 0.95 | The partner API service itself is degraded or returning 403 errors due to an external issue. | ev_004, ev_008, ev_009 |
| h4 | refuted | 0.90 | A code change in the ingestion logic introduced a bug that triggers a permission check incorrectly. | ev_004, ev_005 |
| h5 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1,h2,h3,h4 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 12:48:00 ERROR orchestrator/ingest_rates: [2026-12-23T12:48:00.444Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 12:48:01 ERR |
| ev_005 | git_log | git:repos/code |  | h4 | 5 commits in code: 3f3fee7b 2026-12-23T07:02:10 dag: back to 120s timeout [pipeline/dag.py]; 3f02dada 2026-12-20T06:22:10 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3026364c 2 |
| ev_006 | git_log | git:repos/config |  | h2 | 2 commits in config: b316a8e5 2026-12-20T07:02:10 README: describe config files []; 6cd7e399 2026-12-13T17:58:25 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  | h2 | diff b316a8e5e5 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1 | h3 | 980 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks partnerapi.rates.read: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jobUser |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  | h3 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T10:11:35.143Z", "message": "", "history": [{"ts": "2026-12-23T10:11:35.143Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_lineage | lineage.json |  |  | sa-ingest@fedex-sim.iam: upstream=[] downstream=[] |

## Missing evidence

- The exact timestamp and author of the IAM role removal are not present in the evidence log; ev_008 shows the current state and last OK event but not the specific change event.

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 6875 in / 2803 out; LLM calls 2; tool calls 13; writes blocked 0
