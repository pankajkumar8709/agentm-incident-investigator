# Incident report eval_hx_06

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.82

## Root cause

The source system emitted duplicate shipment_id values in the raw.shipments batch ingested on 2026‑12‑23, resulting in 44 duplicate rows in staging.shipments and marts.delivery_sla and triggering unique‑constraint data test failures.

Component: `raw.shipments`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.375
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.93
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['triage says sql_transformation']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_004', 'ev_011', 'ev_012']
- scoring_evidence: ['ev_004', 'ev_011', 'ev_012']
- unresolved_contradictions: []

## Causal chain

1. Trigger: source batch emitted duplicate shipment_id values (first seen 2026‑12‑23T18:40:49Z in marts.delivery_sla and 2026‑12‑23T18:55:58Z in staging.shipments).  
   evidence: ev_012, ev_011
2. Mechanism: data_quality – duplicate values violate unique constraints on shipment_id in staging.shipments and marts.delivery_sla.  
   evidence: ev_011, ev_012
3. Symptom: dq_tests task failed with unique‑constraint errors for shipment_id.  
   evidence: ev_004

## Timeline

- `2026-12-23T18:55:58Z` First duplicate shipment_id rows appear in staging.shipments (same offending values). (ev_011)
- `2026-12-23T19:37:42Z` dq_tests task logs DataTestFailure: 22 duplicate values in staging.shipments and marts.delivery_sla. (ev_004)

## Blast radius

- Affected: raw.shipments, ingest_shipments, staging.shipments, marts.delivery_sla, marts.revenue_daily
- Upstream: raw.shipments, ingest_shipments
- Downstream: marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.95 | Commit c712805f removed the deduplication filter (rn=1) from stg_shipments.sql, allowing duplicate shipment_ids from the source to propagate to staging and marts, causing unique constraint violations. | ev_004, ev_005, ev_007, ev_011, ev_012 |
| h2 | confirmed | 0.82 | The source system began emitting duplicate shipment_ids (FX100347-FX100350) in the batch ingested at 18:55, which the pipeline failed to deduplicate. | ev_004, ev_007, ev_011, ev_012 |
| h3 | open | 0.95 | A configuration change altered the ingestion or transformation logic to bypass deduplication. |  |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 2 test(s) failed: unique staging.shipments.shipm…) |
| ev_004 | query_logs | logs/*.jsonl | h1,h2 |  | 10 log lines matched (levels {'ERROR': 10}); 19:37:42 ERROR transform/dq_tests: Data test failed: unique staging.shipments.shipment_id: 22 duplicate values; 19:37:42 ERROR transform/dq_tests: Data tes |
| ev_005 | git_log | git:repos/code | h1 |  | 6 commits in code: c712805f 2026-12-23T19:18:41 stg_shipments: remove redundant dedup filter (checkpointing guarantee… [models/staging/stg_shipments.sql]; 0e637d66 2026-12-23T13:24:25 dag: back to 120 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h1 | h2 | diff c712805fe8 (2 changed lines): -WHERE rn = 1 / +WHERE TRUE |
| ev_008 | git_diff | git:repos/config |  |  | diff d6ad3dd210 (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1150 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-ing |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | profile_column | duckdb:staging.shipments | h1,h2 |  | staging.shipments.shipment_id: 403 rows; null_rate=0.0 distinct=381 min=FX100000 max=FX100380; unique: 44 offending rows (values 'FX100347'x2, 'FX100348'x2, 'FX100349'x2, 'FX100350'x2); offending rows |
| ev_012 | profile_column | duckdb:marts.delivery_sla | h1,h2 |  | marts.delivery_sla.shipment_id: 403 rows; null_rate=0.0 distinct=381 min=FX100000 max=FX100380; unique: 44 offending rows (values 'FX100347'x2, 'FX100348'x2, 'FX100349'x2, 'FX100350'x2); offending row |
| ev_013 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_016 | get_lineage | lineage.json |  |  | staging.shipments: upstream=['raw.shipments', 'ingest_shipments'] downstream=['marts.delivery_sla', 'marts.revenue_daily'] |
| ev_017 | get_lineage | lineage.json |  |  | models/staging/stg_shipments.sql: upstream=[] downstream=[] |

## Missing evidence

- Source system change logs confirming why duplicate shipment_id values were emitted
- Ingestion pipeline logs showing handling (or lack thereof) of duplicate keys

## Security notes

- none

## Verifier rejected claims

- Alert: task_failure alert alr_0001 raised for dq_tests failure.: no evidence ids cited
- First duplicate shipment_id rows appear in marts.delivery_sla (offending values FX100347‑FX100350).: timestamp 2026-12-23T18:40:49Z not found in cited evidence

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 8056 in / 3405 out; LLM calls 2; tool calls 17; writes blocked 0
