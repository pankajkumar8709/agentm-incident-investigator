# Incident report eval_hy_06

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `high`
- **Confidence:** 0.64

## Root cause

The ingest_shipments task failed because a BigQuery warehouse lock was held by another process, raising a RuntimeError and aborting the run; consequently staging.shipments was not refreshed and the freshness monitor fired.

Component: `ingest_shipments task (warehouse lock)`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says app_code_defect']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['hint_disagreement<=0.7', 'ambiguous_domain_pair-0.06']
- independent_source_families: ['logs', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_003', 'ev_011', 'ev_015']
- scoring_evidence: ['ev_003', 'ev_015']
- unresolved_contradictions: []

## Causal chain

1. A warehouse lock was active when ingest_shipments started, causing the task to raise RuntimeError  
   evidence: ev_015
2. The ingest_shipments task terminated with FAILURE, marking downstream tasks as UPSTREAM_FAILED  
   evidence: ev_003
3. staging.shipments was not refreshed, remaining stale beyond the freshness threshold  
   evidence: ev_011
4. The freshness monitor emitted alert alr_0001 for staging.shipments  
   evidence: ev_001

## Timeline

- `2026-12-25T22:01:30.212Z` ingest_shipments task error: RuntimeError warehouse is locked (ev_015)
- `2026-12-25T22:01:35.692Z` Downstream tasks marked UPSTREAM_FAILED (e.g., mart_revenue_daily) (ev_003)
- `2026-12-25T22:01:40.829Z` Freshness alert alr_0001 fired for staging.shipments (ev_001)

## Blast radius

- Affected: staging.shipments, ingest_shipments
- Upstream: raw.shipments, ingest_shipments
- Downstream: marts.delivery_sla, marts.revenue_daily, raw.hubs, raw.shipments, staging.hub_status, staging.shipments

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.00 | The ingest_shipments task failed because the source batch from raw.shipments was missing or delayed, causing downstream staging.shipments to not refresh. | ev_003, ev_004, ev_011, ev_013 |
| h2 | open | 0.00 | A recent change to thresholds.yaml lowered the freshness_minutes threshold, triggering the alert even though data was present. |  |
| h3 | refuted | 1.00 | An IAM permission for the ingestion service account was revoked, preventing access to raw.shipments. | ev_016 |
| h4 | confirmed | 0.64 | The ingest_shipments task failed because a warehouse lock prevented access to staging.shipments, causing a RuntimeError. |  |
| h5 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=freshness labels={'table': 'staging.shipments'}; 8 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=0, baseline n=7); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 80, 'failed': 3, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 4 log lines matched (levels {'WARN': 4}); 22:01:34 WARN orchestrator/mart_hub_throughput: [2026-12-25T22:01:34.699Z] {taskinstance.py:1946} WARN - Marking task as UPSTREAM_FAILED.…; 22:01:35 WARN orch |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag.py]; fdace02c 2026-12-22T11:43:18 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9526e911 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 68530b4656 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config |  |  | diff 3c8f048c0d (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 943 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json | h1 |  | staging.shipments: upstream=['raw.shipments', 'ingest_shipments'] downstream=['marts.delivery_sla', 'marts.revenue_daily'] |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Null customer_id spike; Freshness threshold too tight; Late source batches caused freshness alert |
| ev_015 | query_logs | logs/ingest_shipments.jsonl |  |  | 3 log lines matched (component filter 'ingest_shipments' is not a log component; searched all) (levels {'ERROR': 3}); 22:01:30 ERROR orchestrator/ingest_rates: [2026-12-25T22:01:30.212Z] {taskinstance |
| ev_016 | get_iam_events | cloud/audit.jsonl+iam.json |  | h3 | 0 audit events, statuses {};  |
| ev_017 | get_lineage | lineage.json |  |  | ingest_shipments: upstream=[] downstream=['raw.hubs', 'raw.shipments', 'staging.hub_status', 'staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_018 | get_lineage | lineage.json |  |  | ingest_shipments task (warehouse lock): upstream=[] downstream=[] |

## Missing evidence

- Logs or audit records identifying which concurrent process held the BigQuery warehouse lock at 2026-12-25T22:01:30Z
- checks to rule out alternative hypotheses ['h1', 'h2', 'h5', 'h6']

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 16683 in / 4390 out; LLM calls 5; tool calls 18; writes blocked 0
