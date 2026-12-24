# Incident report eval_dq_null_service_level

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `medium`
- **Confidence:** 0.90

## Root cause

A source batch (shipments_run_9759) loaded null values into raw.shipments.service_level, which propagated to staging.shipments.service_level and triggered the null‑rate breach

Component: `raw.shipments`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.75
- timeline_fit: 0.667
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.93
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['causal_order_violation-0.033']
- independent_source_families: ['duckdb', 'logs', 'metrics']
- supporting_evidence: ['ev_001', 'ev_002', 'ev_004', 'ev_011', 'ev_012']
- scoring_evidence: ['ev_002', 'ev_004', 'ev_011', 'ev_012']
- unresolved_contradictions: []

## Causal chain

1. Trigger: source batch shipments_run_9759 contained nulls in service_level and was loaded into raw.shipments  
   evidence: ev_011
2. Mechanism: ingest_shipments pipeline ingested the batch, propagating the nulls to staging.shipments  
   evidence: ev_011, ev_012
3. Symptom: Data quality test not_null on staging.shipments.service_level failed (null rate 19.1%)  
   evidence: ev_004, ev_011
4. Alert: dq_null_rate monitor raised alert alr_0001 for staging.shipments.service_level  
   evidence: ev_001, ev_002

## Timeline

- `2026-12-23T12:47:26Z` Null values first seen in raw.shipments (batch shipments_run_9759) (ev_011)
- `2026-12-23T12:49:51Z` Data test failure logged for staging.shipments.service_level not_null constraint (ev_004)
- `2026-12-23T12:51:03Z` dq_null_rate alert alr_0001 generated (ev_001)

## Blast radius

- Affected: staging.shipments, raw.shipments, marts.delivery_sla, marts.revenue_daily
- Upstream: raw.shipments, ingest_shipments
- Downstream: marts.delivery_sla, marts.revenue_daily, staging.shipments

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.90 | The high null rate in staging.shipments.service_level is caused by upstream source data containing nulls in raw.shipments for batch shipments_run_9759. | ev_011, ev_012 |
| h2 | open | 0.10 | A recent schema change made service_level nullable, causing the null rate alert. |  |
| h3 | refuted | 0.05 | A code commit introduced a defect in the ingestion pipeline that incorrectly sets service_level to null. | ev_003, ev_005 |
| h4 | refuted | 0.02 | An IAM permission was revoked, preventing ingestion of non-null values. | ev_006 |
| h5 | open | 0.03 | The alert is a false alarm due to a temporary spike in nulls that will resolve automatically. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=dq_null_rate labels={'table': 'staging.shipments', 'column': 'service_level'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | dq_null_rate: window peak 0.1911 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h3 | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: not_null staging.shipments.ser…) |
| ev_004 | query_logs | logs/*.jsonl |  |  | 6 log lines matched (levels {'ERROR': 6}); 12:49:51 ERROR transform/dq_tests: Data test failed: not_null staging.shipments.service_level: null rate 0.191 > 0.01 (90/47…; 12:49:52 ERROR orchestrator/dq |
| ev_005 | git_log | git:repos/code |  | h3 | 5 commits in code: 3f3fee7b 2026-12-23T07:02:10 dag: back to 120s timeout [pipeline/dag.py]; 3f02dada 2026-12-20T06:22:10 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3026364c 2 |
| ev_006 | git_log | git:repos/config |  | h4 | 2 commits in config: b316a8e5 2026-12-20T07:02:10 README: describe config files []; 6cd7e399 2026-12-13T17:58:25 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 6b4fa9f50d (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config |  |  | diff 6cd7e39942 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1150 audit events, statuses {'OK': 30}; 10:27:28 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 10:27:33 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 10:27:33 sa-ing |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T10:11:35.143Z", "message": "", "history": [{"ts": "2026-12-23T10:11:35.143Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | profile_column | duckdb:staging.shipments | h1 |  | staging.shipments.service_level: 471 rows; null_rate=0.1911 distinct=4 min=EXPRESS_SAVER max=STANDARD_OVERNIGHT; not_null: 90 offending rows (values Nonex90); offending rows span 2026-12-23 12:47:26.. |
| ev_012 | query_logs | logs/*.jsonl | h1 |  | 27 log lines matched (levels {'INFO': 27}); 10:27:27 INFO orchestrator/ingest_shipments: [2026-12-23T10:27:27.586Z] {taskinstance.py:1946} INFO - Starting attempt 1 of 3. dag_id=…; 10:28:11 INFO inges |
| ev_013 | get_lineage | lineage.json |  |  | staging.shipments: upstream=['raw.shipments', 'ingest_shipments'] downstream=['marts.delivery_sla', 'marts.revenue_daily'] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Null customer_id spike; New nullable column broke strict INSERT; Timestamp parsing bug in staging |
| ev_016 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |

## Missing evidence

- direct inspection of the source file that produced batch shipments_run_9759 to confirm nulls originated upstream

## Security notes

- none

## Verifier rejected claims

- causal chain ordering: 1 step pair(s) have effect timestamps before their cause

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7513 in / 2614 out; LLM calls 2; tool calls 16; writes blocked 0
