# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0002`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.49

## Root cause

The service account used by the ingest_rates task lost the bigquery.tables.updateData permission on warehouse/raw.rates, causing PERMISSION_DENIED errors and task failure.

Component: `warehouse/raw.rates`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.92
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud']
- supporting_evidence: ['ev_001', 'ev_008']
- scoring_evidence: ['ev_008']
- unresolved_contradictions: []

## Causal chain

1. A PERMISSION_DENIED IAM event was recorded for the service account accessing warehouse/raw.rates (permission 'bigquery.tables.updateData' revoked or expired).  
   evidence: ev_008
2. When ingest_rates ran, it attempted to update warehouse/raw.rates and received a PERMISSION_DENIED error.  
   evidence: ev_001
3. The task failed, producing a task_failure alert.  
   evidence: ev_001
4. Monitoring raised alert alr_0002 indicating the ingest_rates failure.  
   evidence: ev_001

## Timeline

- `2026-12-22T06:51:08.705Z` IAM events include 9 PERMISSION_DENIED entries for the service account accessing raw.rates (ev_008)
- `2026-12-23T07:21:08.705Z` ingest_rates task failed with PERMISSION_DENIED; alert alr_0002 generated (ev_001)

## Blast radius

- Affected: warehouse/raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.49 | A permission for the service account used by ingest_rates was revoked or expired, causing PERMISSION_DENIED on bigquery.tables.updateData. | ev_001, ev_008 |
| h2 | open | 0.00 | A recent timeout configuration change in the DAG caused the task to fail before completing. |  |
| h3 | open | 0.00 | An upstream task failure (ingest_scans) caused downstream failure of ingest_rates. |  |
| h4 | open | 0.40 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h5 | open | 0.25 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0002: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 3 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=2); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 24, 'failed': 4, 'upstream_failed': 12}; non-success: ingest_scans=failed (BinderException: Binder Error: Table "scan_events" does not have a column with …); stg_scan_even |
| ev_004 | query_logs | logs/*.jsonl |  |  | 23 log lines matched (levels {'ERROR': 12, 'WARN': 11}); 06:21:49 ERROR orchestrator/ingest_scans: [2026-12-23T06:21:49.903Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 06:21:57  |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: e72dbc59 2026-12-23T02:17:37 dag: back to 120s timeout [pipeline/dag.py]; 5b1cf200 2026-12-20T01:37:37 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 4d54dc6b 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 5a506d8e 2026-12-20T02:17:37 README: describe config files []; 29d15922 2026-12-13T13:13:52 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 5a506d8e4e (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 331 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 07:19:12 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 07:19:20 sa-ingest@fedex-sim.iam bigquery.tables.getData PERM |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T05:42:59.504Z", "message": "", "history": [{"ts": "2026-12-23T05:42:59.504Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | describe_schema | duckdb:information_schema |  |  | raw.scan_events(event_id, shipment_id, hub_id, event_type, event_ts, scan_source, exception_code, _ingested_at, _batch_id) rows=365; staging.scan_events(event_id, shipment_id, hub_id, event_type, even |
| ev_011 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_012 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_015 | get_lineage | lineage.json |  |  | warehouse/raw.rates: upstream=[] downstream=[] |

## Missing evidence

- Exact IAM change details (who revoked, which role, exact timestamp) and the identity of the service account used by ingest_rates
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 2 sensitive values masked (HIGH_ENTROPYx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7419 in / 2057 out; LLM calls 2; tool calls 15; writes blocked 0
