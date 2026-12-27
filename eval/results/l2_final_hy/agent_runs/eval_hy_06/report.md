# Incident report eval_hy_06

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `high`
- **Confidence:** 0.96

## Root cause

The ingest_shipments task failed with a RuntimeError because the warehouse was locked by another process, preventing the staging.shipments table from being refreshed.

Component: `ingest_shipments task`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.667
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.87
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['logs', 'state', 'tickets']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_011', 'ev_013', 'ev_015', 'ev_016']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_013', 'ev_015', 'ev_016']
- unresolved_contradictions: []

## Causal chain

1. Trigger: Warehouse lock caused a RuntimeError in ingest_shipments  
   evidence: ev_016
2. Mechanism: The task crashed, marking ingest_shipments as failed and upstream_failed for downstream tasks  
   evidence: ev_003
3. Symptom: staging.shipments was not refreshed, leading to upstream_failed status for dependent marts  
   evidence: ev_003, ev_004
4. Alert: Freshness monitor fired a stale-data alert for staging.shipments  
   evidence: ev_001

## Timeline

- `2026-12-26T12:03:32.021Z` ingest_shipments task failed with RuntimeError (warehouse locked) (ev_016)
- `2026-12-26T15:15:32.645Z` Pipeline run reported upstream_failed for ingest_shipments and downstream marts (ev_003)
- `2026-12-26T15:15:37.718Z` Freshness alert fired for staging.shipments (stale 211 minutes) (ev_001)

## Blast radius

- Affected: staging.shipments, ingest_shipments, marts.delivery_sla, marts.revenue_daily
- Upstream: raw.shipments, ingest_shipments
- Downstream: marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.96 | The source batch for staging.shipments was not ingested because a scheduled maintenance window on the source scanner prevented new batches from arriving, causing upstream ingestion and scan tasks to fail and the table to become stale. | ev_003, ev_004, ev_011, ev_013, ev_015 |
| h2 | refuted | 1.00 | A recent increase in the DAG timeout caused the ingest_shipments task to time out and fail, leading to downstream failures and stale data. | ev_015, ev_016 |
| h3 | open | 0.20 | A change to the alert thresholds made the freshness check too sensitive, triggering a stale alert even though data was up to date. |  |
| h4 | open | 0.20 | A schema change removed a required column, causing ingestion to drop rows and the table to appear stale. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=freshness labels={'table': 'staging.shipments'}; 8 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=0, baseline n=7); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 80, 'failed': 3, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 4 log lines matched (levels {'WARN': 4}); 15:15:29 WARN orchestrator/mart_hub_throughput: [2026-12-26T15:15:29.066Z] {taskinstance.py:1946} WARN - Marking task as UPSTREAM_FAILED.…; 15:15:30 WARN orch |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag.py]; d3cdfda6 2026-12-23T05:23:34 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; a324d29a 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 2d8c20dbd4 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config |  |  | diff 1d25ce03c1 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 943 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json | h1 |  | staging.shipments: upstream=['raw.shipments', 'ingest_shipments'] downstream=['marts.delivery_sla', 'marts.revenue_daily'] |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Null customer_id spike; Freshness threshold too tight; Late source batches caused freshness alert |
| ev_015 | query_logs | logs/ingest.jsonl | h1 | h2 | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_016 | get_pipeline_runs | state/orchestrator.db |  | h2 | task_runs states {'failed': 1}; non-success: ingest_shipments=failed (RuntimeError: warehouse is locked by another process) |
| ev_017 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {}; non-success: none |
| ev_018 | get_lineage | lineage.json |  |  | ingest_shipments task: upstream=[] downstream=[] |

## Missing evidence

- Logs identifying which process held the warehouse lock at 2026-12-26T12:03:32Z would confirm the root cause definitively.

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 18549 in / 5191 out; LLM calls 6; tool calls 18; writes blocked 0
