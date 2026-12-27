# Incident report eval_hy_05

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.94

## Root cause

bigquery.tables.updateData permission was revoked from the service account sa-ingest@fedex-sim.iam, preventing it from updating the raw.rates table

Component: `sa-ingest@fedex-sim.iam`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.9
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'logs', 'metrics', 'state', 'tickets']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_008', 'ev_013', 'ev_015']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_008', 'ev_013', 'ev_015']
- unresolved_contradictions: []

## Causal chain

1. Permission bigquery.tables.updateData was removed from sa-ingest@fedex-sim.iam (least‑privilege review)  
   evidence: ev_013, ev_015
2. Subsequent BigQuery updateData calls return PERMISSION_DENIED for that principal  
   evidence: ev_008, ev_015
3. ingest_rates task fails with CloudError PERMISSION_DENIED while trying to write to warehouse/raw.rates  
   evidence: ev_004, ev_002, ev_003
4. Monitoring raised a task_failure alert for ingest_rates  
   evidence: ev_002

## Timeline

- `2026-12-25T18:35:27Z` IAM audit shows PERMISSION_DENIED for bigquery.tables.updateData on sa-ingest@fedex-sim.iam (ev_015)
- `2026-12-25T18:35:29Z` Orchestrator log records CloudError PERMISSION_DENIED in ingest_rates task (ev_004)
- `2026-12-25T18:38:05.696Z` Pipeline run marked failed due to ingest_rates failure (ev_003)

## Blast radius

- Affected: ingest_rates, warehouse/raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.94 | The BigQuery updateData permission was revoked from the service account sa-ingest@fedex-sim.iam, causing the ingest_rates task to fail with PERMISSION_DENIED. | ev_004, ev_008, ev_013, ev_015 |
| h2 | open | 0.00 | A recent config change pointed the ingest_rates task to a BigQuery table that the service account does not have access to, leading to a permission error. |  |
| h3 | open | 0.00 | The ingest_rates task failed due to a transient network issue in the underlying GCP infrastructure, unrelated to permissions. |  |
| h4 | open | 0.00 | The task failure was caused by a data pipeline issue such as a missing source batch, not by permissions. |  |
| h5 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 6 log lines matched (levels {'ERROR': 4, 'WARN': 2}); 18:35:29 ERROR orchestrator/ingest_rates: [2026-12-25T18:35:29.874Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 18:36:07 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag.py]; fdace02c 2026-12-22T11:43:18 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9526e911 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 8c976b49d7 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 995 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jo |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:information_schema |  |  | No such table: bigquery.tables |
| ev_011 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; SEC-604: least-privilege review of BigQuery roles |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_015 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 3 audit events, statuses {'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jobUser', 'rol |
| ev_016 | get_lineage | lineage.json |  |  | bigquery.tables: upstream=[] downstream=[] |
| ev_017 | get_lineage | lineage.json |  |  | sa-ingest@fedex-sim.iam: upstream=[] downstream=[] |

## Missing evidence

- IAM policy change audit log entry confirming exact revocation time and author
- profile_column returned no usable data (No such table: bigquery.tables)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14015 in / 3617 out; LLM calls 4; tool calls 17; writes blocked 0
