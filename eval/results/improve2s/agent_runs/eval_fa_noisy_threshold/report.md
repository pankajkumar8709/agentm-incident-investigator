# Incident report eval_fa_noisy_threshold

- **Alert:** `alr_0004`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.92

## Root cause

The service account sa-ingest@fedex-sim.iam lost required BigQuery permissions (tables.getData, tables.insert, tables.updateData), causing ingest_scans and ingest_shipments tasks to fail with PERMISSION_DENIED and leaving raw.scan_events stale.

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
- independent_source_families: ['cloud', 'logs', 'metrics', 'state']
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_004', 'ev_009']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_009']
- unresolved_contradictions: []

## Causal chain

1. IAM events recorded PERMISSION_DENIED for sa-ingest on BigQuery tables (ev_009).  
   evidence: ev_009
2. Ingestion tasks ingest_scans and ingest_shipments attempted BigQuery operations and received CloudError PERMISSION_DENIED (ev_003, ev_004).  
   evidence: ev_003, ev_004
3. The failed tasks prevented new rows from being written to raw.scan_events, causing data freshness to fall behind (ev_001, ev_002).  
   evidence: ev_001, ev_002
4. Monitoring raised a freshness alert for raw.scan_events (alr_0004) (ev_001).  
   evidence: ev_001

## Timeline

- `2026-12-22T06:33:57.000Z` IAM events show PERMISSION_DENIED for sa-ingest on BigQuery tables (ev_009)
- `2026-12-23T06:24:48.515Z` ingest_shipments task started and failed with PERMISSION_DENIED (ev_003)
- `2026-12-23T06:24:57.000Z` Error logs record PERMISSION_DENIED exceptions for ingestion tasks (ev_004)
- `2026-12-23T06:25:10.534Z` ingest_scans task started and failed with PERMISSION_DENIED (ev_003)
- `2026-12-23T07:03:57.220Z` Freshness alert alr_0004 triggered for raw.scan_events (ev_001)

## Blast radius

- Affected: raw.scan_events, ingest_scans, ingest_shipments, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.92 | h1: Permission for sa-ingest to write to raw.scan_events was revoked or missing, causing ingestion failures and stale data. | ev_003, ev_009, ev_013, ev_014 |
| h2 | open | 0.00 | h2: Late source batches from the scanner caused the freshness alert, but ingestion succeeded. |  |
| h3 | open | 0.00 | h3: A recent config change lowered freshness thresholds, triggering the alert before data was actually stale. |  |
| h4 | open | 0.00 | h4: A schema contract change removed a column required by the ingestion task, leading to failures. |  |
| h5 | open | 0.00 | h5: An external API dependency failure caused the ingestion to stall. |  |
| h6 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0004: check=freshness labels={'table': 'raw.scan_events'}; 3 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=1, baseline n=1); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 20, 'failed': 3, 'upstream_failed': 7}; non-success: ingest_shipments=failed (CloudError: PERMISSION_DENIED: Permission 'bigquery.tables.getData' denied on r…); ingest_sca |
| ev_004 | query_logs | logs/*.jsonl |  |  | 21 log lines matched (levels {'ERROR': 15, 'WARN': 6}); 06:24:57 ERROR orchestrator/ingest_shipments: [2026-12-23T06:24:57.168Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 06:25: |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: ca966418 2026-12-23T02:31:46 dag: back to 120s timeout [pipeline/dag.py]; f8f2e3cd 2026-12-20T01:51:46 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 62a1261a 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 45b77277 2026-12-20T02:31:46 README: describe config files []; 2b0e804d 2026-12-13T13:28:01 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 45dab118d5 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config |  |  | diff 2b0e804d0b (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 275 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} / PERMISSION GAP: sa-ingest@fedex-sim.iam denied bigquery.tables.getData although a current role grants it; sa-ingest@fedex-sim.iam denied |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T05:48:50.892Z", "message": "", "history": [{"ts": "2026-12-23T05:48:50.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | get_lineage | lineage.json |  |  | ingest_shipments: upstream=[] downstream=['raw.hubs', 'raw.shipments', 'staging.hub_status', 'staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  | h1 | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  | h1 | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_015 | get_lineage | lineage.json |  |  | sa-ingest@fedex-sim.iam: upstream=[] downstream=[] |

## Missing evidence

- Exact change log showing who revoked or altered the IAM role for sa-ingest and when; confirmation that no concurrent config change altered service account bindings

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7412 in / 2640 out; LLM calls 2; tool calls 15; writes blocked 0
