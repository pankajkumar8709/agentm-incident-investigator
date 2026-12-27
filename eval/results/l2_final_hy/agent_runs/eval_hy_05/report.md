# Incident report eval_hy_05

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.55

## Root cause

The bigquery.tables.updateData permission was removed from the service account sa-ingest@fedex-sim.iam during a least‑privilege review, preventing the ingest_rates task from writing to BigQuery and causing downstream freshness alerts.

Component: `sa-ingest@fedex-sim.iam`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.375
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.9
- trigger_mechanism_provenance: 0.4
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75', 'trigger_unproven<=0.55']
- independent_source_families: ['cloud', 'logs', 'state', 'tickets']
- provenance: {'trigger_level': 0, 'mechanism_level': 2, 'trigger_only_context': True, 'trigger_has_timestamp': False, 'trigger_names_change': True, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_008', 'ev_012']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_008', 'ev_012']
- unresolved_contradictions: []

## Causal chain

1. Permission bigquery.tables.updateData was revoked from sa-ingest@fedex-sim.iam (ticket SEC-604)  
   evidence: ev_012
2. Subsequent BigQuery calls by the service account returned PERMISSION_DENIED  
   evidence: ev_008
3. The ingest_rates task was marked UPSTREAM_FAILED due to the permission error  
   evidence: ev_003, ev_004
4. Freshness monitor raised an alert that marts.revenue_daily had not refreshed for 60 minutes  
   evidence: ev_001

## Timeline

- `2026-12-26T12:26:33Z` IAM PERMISSION_DENIED event for sa-ingest@fedex-sim.iam (bigquery.tables.updateData) (ev_008)
- `2026-12-26T12:35:51.617Z` ingest_rates pipeline run started; later marked upstream_failed (ev_003)
- `2026-12-26T12:35:51.650Z` Orchestrator WARN log marking task as UPSTREAM_FAILED (ev_004)
- `2026-12-26T12:45:15.703Z` DQ tests WARN log marking upstream_failed (ev_004)
- `2026-12-26T12:45:25.574Z` Freshness alert alr_0001 for marts.revenue_daily triggered (ev_001)

## Blast radius

- Affected: sa-ingest@fedex-sim.iam, ingest_rates, marts.revenue_daily
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.55 | The ingestion task failed because the service account sa-ingest lost the bigquery.tables.updateData permission during a least‑privilege review, causing upstream failures for marts.revenue_daily. | ev_008, ev_012 |
| h2 | open | 0.20 | The ingestion task failed due to a missing or corrupted source batch for ingest_rates, causing downstream freshness alerts. | ev_003, ev_004 |
| h3 | open | 0.10 | A recent infra_config change (thresholds.yaml) triggered the alert by tightening freshness limits, but the underlying data was still fresh. |  |
| h4 | open | 0.05 | A schema_contract change dropped a required column in raw.rates, breaking the downstream model. |  |
| h5 | open | 0.05 | The alert is a false alarm caused by a scheduled maintenance window that delayed source scans. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=freshness labels={'table': 'marts.revenue_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=0, baseline n=7); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h2 |  | task_runs states {'success': 87, 'failed': 1, 'upstream_failed': 2}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=upstream_failed (upstream failed: i |
| ev_004 | query_logs | logs/*.jsonl | h2 |  | 2 log lines matched (levels {'WARN': 2}); 12:35:51 WARN orchestrator/mart_revenue_daily: [2026-12-26T12:35:51.650Z] {taskinstance.py:1946} WARN - Marking task as UPSTREAM_FAILED.…; 12:45:15 WARN orche |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag.py]; d3cdfda6 2026-12-23T05:23:34 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; a324d29a 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 1d25ce03c1 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 995 audit events, statuses {'OK': 27, 'PERMISSION_DENIED': 3} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.updateData: current roles ['roles/bigquery.dataEditor', 'roles/bigquery.jo |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | marts.revenue_daily: upstream=['raw.rates', 'staging.shipments', 'ingest_rates', 'raw.shipments', 'ingest_shipments'] downstream=[] |
| ev_011 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_012 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; SEC-604: least-privilege review of BigQuery roles |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Revenue mart returns zero rows; Freshness threshold too tight; Late source batches caused freshness alert |
| ev_014 | get_lineage | lineage.json |  |  | sa-ingest@fedex-sim.iam: upstream=[] downstream=[] |

## Missing evidence

- Exact IAM audit log entry showing the revocation timestamp for bigquery.tables.updateData
- Log entry confirming ingest_rates task attempted a BigQuery write that failed with PERMISSION_DENIED
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause (and it has no timestamp)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11569 in / 4209 out; LLM calls 3; tool calls 14; writes blocked 0
