# Incident report eval_hy_09

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `medium`
- **Confidence:** 0.79

## Root cause

Null values in the scan_source column were introduced by upstream source batches scans_run_0006 and scans_run_0007, propagating through ingest_scans into raw.scan_events and then staging.scan_events.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 0.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.93
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['causal_order_violation-0.1']
- independent_source_families: ['duckdb', 'logs', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_010', 'ev_011']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_010', 'ev_011']
- unresolved_contradictions: []

## Causal chain

1. Trigger: source batches scans_run_0006 and scans_run_0007 contain rows with null scan_source values (first seen 2026-12-25T17:55:52Z).  
   evidence: ev_010
2. Mechanism: data_quality – the null values are loaded unchanged by the ingest_scans pipeline into raw.scan_events and then into staging.scan_events.  
   evidence: ev_010, ev_011
3. Symptom: not_null data test on staging.scan_events.scan_source fails (null rate 3.9% > 1%).  
   evidence: ev_003, ev_004
4. Alert: dq_null_rate alert alr_0001 fires for staging.scan_events.scan_source.  
   evidence: ev_001

## Timeline

- `2026-12-25T16:01:17Z` ingest_scans task started (ev_011)
- `2026-12-25T17:55:52Z` first null scan_source rows appear in raw.scan_events batch scans_run_0006 (ev_010)
- `2026-12-25T18:14:33Z` additional null rows loaded from batch scans_run_0007 into raw.scan_events (ev_010)
- `2026-12-25T18:36:26.426Z` data test not_null failure detected on staging.scan_events.scan_source (ev_003)
- `2026-12-25T18:37:13Z` error log entry for failed data test (ev_004)
- `2026-12-25T18:38:46.791Z` dq_null_rate alert alr_0001 fired (ev_001)

## Blast radius

- Affected: raw.scan_events, staging.scan_events
- Upstream: raw.scan_events, ingest_scans
- Downstream: marts.delivery_sla, marts.hub_throughput, staging.hub_status, staging.scan_events

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.79 | An upstream batch (scans_run_0006/0007) produced rows with null scan_source values, causing the high null rate in staging.scan_events. | ev_010, ev_011 |
| h2 | open | 0.10 | The alert threshold for dq_null_rate was lowered from 0.02 to 0.01 in thresholds.yaml, making a previously acceptable null rate trigger an alert. |  |
| h3 | open | 0.00 | A recent code commit introduced a defect in the ingestion pipeline that allows null scan_source values to pass through. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=dq_null_rate labels={'table': 'staging.scan_events', 'column': 'scan_source'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | dq_null_rate: window peak 0.03937 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: not_null staging.scan_events.s…) |
| ev_004 | query_logs | logs/*.jsonl |  |  | 7 log lines matched (levels {'ERROR': 7}); 18:37:13 ERROR transform/dq_tests: Data test failed: not_null staging.scan_events.scan_source: null rate 0.039 > 0.01 (20/50…; 18:37:14 ERROR orchestrator/dq |
| ev_005 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 3c8f048c0d (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1156 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-ing |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:staging.scan_events | h1 |  | staging.scan_events.scan_source: 508 rows; null_rate=0.0394 distinct=3 min=HANDHELD max=VEHICLE; not_null: 20 offending rows (values Nonex20); offending rows span 2026-12-25 17:55:52..2026-12-25 18:14 |
| ev_011 | query_logs | logs/*.jsonl | h1 |  | 27 log lines matched (levels {'INFO': 27}); 16:01:17 INFO orchestrator/ingest_scans: [2026-12-25T16:01:17.185Z] {taskinstance.py:1946} INFO - Starting attempt 1 of 3. dag_id=…; 16:03:05 INFO ingest/in |
| ev_012 | get_lineage | lineage.json |  |  | staging.scan_events: upstream=['raw.scan_events', 'ingest_scans'] downstream=['marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_013 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Timestamp parsing bug in staging; Duplicate scan events; Invalid event_type values |
| ev_016 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- code repository diff for ingest_scans to confirm no change affecting null handling

## Security notes

- none

## Verifier rejected claims

- causal chain ordering: 1 step pair(s) have effect timestamps before their cause

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11991 in / 4858 out; LLM calls 3; tool calls 16; writes blocked 0
