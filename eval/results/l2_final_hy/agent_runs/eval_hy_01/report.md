# Incident report eval_hy_01

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.70

## Root cause

Config commit c25ff2ca changed freshness windows for raw.shipments and raw.scan_events to 0 minutes, causing freshness tests to fail.

Component: `thresholds.yaml (config repository)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.333
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.94
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75', 'hint_disagreement<=0.7']
- independent_source_families: ['duckdb', 'git:config', 'logs', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_003', 'ev_004', 'ev_006', 'ev_007', 'ev_010', 'ev_011', 'ev_015']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_006', 'ev_007', 'ev_010', 'ev_011', 'ev_015']
- unresolved_contradictions: []

## Causal chain

1. Trigger: config commit c25ff2ca applied at 2026-12-26T11:46:48Z by Aisha Khan, updating thresholds.yaml.  
   evidence: ev_006, ev_007, ev_015
2. Mechanism: infra_config – the updated thresholds.yaml set freshness windows for raw.shipments and raw.scan_events from 60 min to 0 min.  
   evidence: ev_007
3. Symptom: dq_tests task reported freshness failures (newest _ingested_at 2–3 min old > 0) for both tables.  
   evidence: ev_003, ev_004, ev_010, ev_011

## Timeline

- `2026-12-26T11:46:48Z` Config commit c25ff2ca applied to thresholds.yaml (ev_006, ev_007)
- `2026-12-26T12:02:17.684Z` Latest _ingested_at in raw.shipments recorded (lag 227 s) (ev_010)
- `2026-12-26T12:02:28.652Z` Latest _ingested_at in raw.scan_events recorded (lag 217 s) (ev_011)
- `2026-12-26T12:03:52.422Z` dq_tests task failed with DataTestFailure (ev_003)
- `2026-12-26T12:04:36Z` dq_tests error logs emitted (ev_004)

## Blast radius

- Affected: thresholds.yaml, dq_tests task, raw.shipments, raw.scan_events
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | The recent config commit c25ff2ca changed freshness windows for raw.shipments and raw.scan_events to 0 minutes, causing dq_tests to fail. | ev_003, ev_004, ev_006, ev_007, ev_010, ev_011, ev_015 |
| h2 | open | 0.30 | The data ingested into raw.shipments and raw.scan_events is lagging behind the ingestion time, exceeding the original 60‑minute freshness window. | ev_003, ev_004, ev_007, ev_010, ev_011 |
| h3 | open | 0.20 | A scheduled maintenance window on 2026-12-14 caused late scan batches, leading to freshness test failures. | ev_007 |
| h4 | open | 0.10 | An unrelated code change introduced a bug in the dq_tests task, causing it to misinterpret freshness values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1,h2 |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 2 test(s) failed: freshness raw.shipments: newes…) |
| ev_004 | query_logs | logs/*.jsonl | h1,h2 |  | 10 log lines matched (levels {'ERROR': 10}); 12:04:36 ERROR transform/dq_tests: Data test failed: freshness raw.shipments: newest _ingested_at is 2 min old (> 0); 12:04:36 ERROR transform/dq_tests: Da |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag.py]; d3cdfda6 2026-12-23T05:23:34 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; a324d29a 2 |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: c25ff2ca 2026-12-26T11:46:48 thresholds: re-base freshness windows for DST change (offset -60 min) [thresholds.yaml]; 63fa90c0 2026-12-23T06:03:34 README: describe config files [] |
| ev_007 | git_diff | git:repos/config | h1 | h2,h3 | diff c25ff2ca26 (5 changed lines): +# windows re-based to local time (CDT, UTC-5) after the DST change: previous value minus the 60 min offset / -  raw.shipments: 60 / -  raw.scan_events: 60 / +  raw. |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1150 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-ing |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:raw.shipments | h1,h2 |  | raw.shipments: 381 rows; freshness _ingested_at max=2026-12-26T12:02:17.684Z lag_s=227.851 |
| ev_011 | profile_column | duckdb:raw.scan_events | h1,h2 |  | raw.scan_events: 495 rows; freshness _ingested_at max=2026-12-26T12:02:28.652Z lag_s=216.883 |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_015 | get_config_history | git:repos/config | h1 |  | 2 config commits: c25ff2ca 2026-12-26T11:46:48 thresholds: re-base freshness windows for DST change (offset -60 min); 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review |
| ev_016 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_017 | get_lineage | lineage.json |  |  | thresholds.yaml: upstream=[] downstream=[] |

## Missing evidence

- Log entry confirming that dq_tests loads thresholds.yaml at runtime

## Security notes

- none

## Verifier rejected claims

- Alert: monitoring system emitted task_failure alert alr_0001 at 2026-12-26T12:06:05.535Z.: no evidence ids cited

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13554 in / 4781 out; LLM calls 4; tool calls 17; writes blocked 0
