# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.92

## Root cause

The service account sa‑ingest@fedex‑sim.iam lost the BigQuery Data Editor role, so it cannot perform update/insert/getData on BigQuery tables such as warehouse/raw.rates, causing PERMISSION_DENIED errors in ingestion tasks.

Component: `sa-ingest@fedex-sim.iam`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- llm_self_assessment: 0.93
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'logs', 'state']
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_009']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_009']
- unresolved_contradictions: []

## Causal chain

1. Permission role (bigquery.dataEditor) was revoked from sa‑ingest@fedex‑sim.iam  
   evidence: ev_009
2. Ingestion tasks (ingest_rates, ingest_shipments, ingest_scans) attempted BigQuery table operations and received PERMISSION_DENIED errors  
   evidence: ev_001, ev_003, ev_004
3. ingest_rates task failed, marking the pipeline run as failed  
   evidence: ev_001
4. Monitoring raised a task_failure alert for ingest_rates  
   evidence: ev_001

## Timeline

- `2026-12-22T05:56:44.326Z` IAM audit window start – role missing observed (ev_009)
- `2026-12-23T05:56:44.326Z` Alert window start for ingest_rates failure (ev_001)
- `2026-12-23T06:24:48.515Z` ingest_shipments task started and hit PERMISSION_DENIED (ev_003)
- `2026-12-23T06:25:10.534Z` ingest_scans task started and hit PERMISSION_DENIED (ev_003)
- `2026-12-23T06:26:44.326Z` ingest_rates task failed with PERMISSION_DENIED and alert emitted (ev_001)

## Blast radius

- Affected: ingest_rates, ingest_shipments, ingest_scans, warehouse/raw.rates
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.92 | The service account sa-ingest@fedex-sim.iam lost the bigquery.dataEditor role, causing PERMISSION_DENIED on bigquery.tables.updateData for warehouse/raw.rates. | ev_001, ev_003, ev_009 |
| h2 | open | 0.00 | A recent config change pointed ingest_rates to a non-existent BigQuery table, leading to permission errors. |  |
| h3 | open | 0.00 | A code commit introduced a bug in ingest_rates that caused it to attempt an unauthorized BigQuery operation. |  |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=0); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 10, 'failed': 3, 'upstream_failed': 7}; non-success: ingest_shipments=failed (CloudError: PERMISSION_DENIED: Permission 'bigquery.tables.getData' denied on r…); ingest_sca |
| ev_004 | query_logs | logs/*.jsonl |  |  | 18 log lines matched (levels {'ERROR': 12, 'WARN': 6}); 06:24:57 ERROR orchestrator/ingest_shipments: [2026-12-23T06:24:57.168Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 06:25: |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: ca966418 2026-12-23T02:31:46 dag: back to 120s timeout [pipeline/dag.py]; f8f2e3cd 2026-12-20T01:51:46 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 62a1261a 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 45b77277 2026-12-20T02:31:46 README: describe config files []; 2b0e804d 2026-12-13T13:28:01 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 45dab118d5 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config |  |  | diff 45b7727752 (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 156 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'roles/storage.objectVie |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T05:48:50.892Z", "message": "", "history": [{"ts": "2026-12-23T05:48:50.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_012 | get_lineage | lineage.json |  |  | ingest_shipments: upstream=[] downstream=['raw.hubs', 'raw.shipments', 'staging.hub_status', 'staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_015 | get_lineage | lineage.json |  |  | sa-ingest@fedex-sim.iam: upstream=[] downstream=[] |

## Missing evidence

- Exact IAM policy change event (timestamp and actor) that removed bigquery.dataEditor from sa‑ingest@fedex‑sim.iam

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7268 in / 2071 out; LLM calls 2; tool calls 15; writes blocked 0
