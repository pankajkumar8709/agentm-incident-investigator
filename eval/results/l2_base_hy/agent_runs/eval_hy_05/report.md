# Incident report eval_hy_05

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.88

## Root cause

The role granting bigquery.tables.updateData was removed from service account sa-ingest@fedex-sim, so the account can no longer write to the raw.rates table.

Component: `sa-ingest@fedex-sim`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.8
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 0.6
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.93
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'logs', 'metrics', 'tickets']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': True, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_004', 'ev_008', 'ev_011']
- scoring_evidence: ['ev_002', 'ev_004', 'ev_008', 'ev_011']
- unresolved_contradictions: []

## Causal chain

1. Trigger: least‑privilege review removed bigquery.tables.updateData from sa‑ingest@fedex-sim (ticket SEC‑604)  
   evidence: ev_011
2. Mechanism: IAM state shows the service account now lacks the required permission, causing PERMISSION_DENIED on BigQuery calls  
   evidence: ev_008
3. Symptom: ingest_rates task logs record CloudError PERMISSION_DENIED when attempting to update raw.rates  
   evidence: ev_004
4. Alert: Monitoring emitted task_failure alert for ingest_rates at 2026‑12‑25T16:43:27.586Z  
   evidence: ev_002, ev_001

## Timeline

- `2026-12-25T10:33:35Z` Code commit unrelated to permissions (dag timeout change) (ev_005)
- `2026-12-25T14:15:11Z` Last IAM OK event before permission loss (ev_008)
- `2026-12-25T16:41:45Z` First PERMISSION_DENIED error logged by ingest_rates (ev_004)
- `2026-12-25T16:43:27.586Z` Alert generated for ingest_rates failure (ev_002)

## Blast radius

- Affected: ingest_rates, raw.rates, marts.revenue_daily, sa-ingest@fedex-sim
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.88 | The BigQuery role bigquery.tables.updateData was revoked from the service account sa-ingest@fedex-sim, causing the ingest_rates task to fail with PERMISSION_DENIED. | ev_008, ev_011 |
| h2 | open | 0.00 | A recent infra_config change misconfigured the BigQuery connection string, leading to permission errors. |  |
| h3 | open | 0.00 | An upstream partner API failure caused the task to abort before reaching BigQuery. |  |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl |  |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 16:41:45 ERROR orchestrator/ingest_rates: [2026-12-25T16:41:45.762Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 16:42:07 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff a890011f8a (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 995 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jo |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; SEC-604: least-privilege review of BigQuery roles |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_lineage | lineage.json |  |  | sa-ingest@fedex-sim: upstream=[] downstream=[] |

## Missing evidence

- Exact IAM audit log entry with timestamp of the permission revocation event for sa‑ingest@fedex‑sim

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 10412 in / 2749 out; LLM calls 3; tool calls 13; writes blocked 0
