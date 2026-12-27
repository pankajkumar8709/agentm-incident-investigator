# Incident report eval_hy_06

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `high`
- **Confidence:** 0.69

## Root cause

The ingest_shipments task crashed with a RuntimeError because the warehouse was locked, so staging.shipments was not refreshed and the freshness alert fired.

Component: `orchestrator/ingest_shipments`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.8
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.417
- timeline_fit: 0.6
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.78
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75', 'ambiguous_domain_pair-0.06']
- independent_source_families: ['logs', 'metrics', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_003', 'ev_005', 'ev_016']
- scoring_evidence: ['ev_003', 'ev_005', 'ev_016']
- unresolved_contradictions: []

## Causal chain

1. Trigger – at 2026-12-25T17:02:58 the ingest_shipments task logged a RuntimeError: warehouse is locked by another process (ev_005).  
   evidence: ev_005
2. Mechanism – the task crash prevented the load into staging.shipments, resulting in upstream_failed counts and no successful run for that batch (ev_003, ev_016).  
   evidence: ev_003, ev_016
3. Symptom – staging.shipments freshness_seconds metric rose to 11683 s (~195 min), indicating the table had not been refreshed (ev_016).  
   evidence: ev_016
4. Alert – the freshness monitor emitted alr_0001 reporting stale data for staging.shipments (ev_001).  
   evidence: ev_001

## Timeline

- `2026-12-25T17:02:58.751Z` ingest_shipments task failed with warehouse lock error (ev_005)
- `2026-12-25T19:38:13.863Z` freshness alert fired for staging.shipments (ev_001)

## Blast radius

- Affected: staging.shipments, ingest_shipments
- Upstream: raw.shipments, ingest_shipments
- Downstream: marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.00 | Late source batches due to scheduled maintenance caused the staging.shipments table to not refresh, triggering the freshness alert. | ev_013, ev_014, ev_016 |
| h2 | confirmed | 0.69 | The ingest_shipments task failed because the warehouse was locked, preventing data load and causing staleness. | ev_003, ev_015 |
| h3 | open | 0.00 | The freshness threshold was set too tight, causing an alert even though data was refreshed on time. |  |
| h4 | open | 0.00 | A recent schema change removed a required column, breaking downstream consumers and leading to stale data. |  |
| h5 | open | 0.00 | An external partner API returned errors, delaying data ingestion and causing staleness. |  |
| h6 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=freshness labels={'table': 'staging.shipments'}; 8 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=0, baseline n=7); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h2 |  | task_runs states {'success': 80, 'failed': 3, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl |  |  | 22 log lines matched (levels {'ERROR': 13, 'WARN': 9}); 15:45:31 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 17:02:58 ERROR orchestrator/ingest_shipments: [2026- |
| ev_006 | git_log | git:repos/code |  |  | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  |  | diff 5bd477dc66 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_009 | git_diff | git:repos/config |  |  | diff 6350410405 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 943 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-inge |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | staging.shipments: upstream=['raw.shipments', 'ingest_shipments'] downstream=['marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 4 similar past incidents: Null customer_id spike; Freshness threshold too tight; Late source batches caused freshness alert |
| ev_015 | get_pipeline_runs | state/orchestrator.db |  | h2 | task_runs states {}; non-success: none |
| ev_016 | get_metrics | metrics/metrics.jsonl | h1 |  | freshness_seconds: n=8 min=76.193687 max=11683.441678 mean=1535.5795 last=11683.441678 |
| ev_017 | get_config_history | git:repos/config |  |  | 1 config commits: 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review |
| ev_018 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {}; non-success: none |
| ev_019 | get_lineage | lineage.json |  |  | orchestrator/ingest_shipments: upstream=[] downstream=[] |

## Missing evidence

- explicit pipeline run status for ingest_shipments at 2026-12-25T17:02:58 to confirm failure state
- source batch timestamps to rule out upstream data delay
- timestamps proving the cause precedes the effect
- checks to rule out alternative hypotheses ['h1', 'h3', 'h4', 'h5', 'h6', 'h7']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 4 sensitive values masked (EMAILx2, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 20785 in / 5556 out; LLM calls 7; tool calls 19; writes blocked 0
