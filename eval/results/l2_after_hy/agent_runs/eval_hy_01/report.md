# Incident report eval_hy_01

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.70

## Root cause

Config commit ef508ae4 changed the freshness windows for raw.shipments and raw.scan_events to 0 minutes in thresholds.yaml, so the dq_tests freshness checks now fail because data arrives a few minutes late

Component: `thresholds.yaml`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.93
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 0.667
- domain_agreement_notes: ['sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['hint_disagreement<=0.7']
- independent_source_families: ['duckdb', 'git:config', 'logs', 'metrics', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': True}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_006', 'ev_007', 'ev_010', 'ev_011']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_006', 'ev_007', 'ev_010', 'ev_011']
- unresolved_contradictions: []

## Causal chain

1. Config commit ef508ae4 applied at 2026-12-25T18:18:26 updated thresholds.yaml, setting freshness windows for raw.shipments and raw.scan_events from 60 min to 0 min  
   evidence: ev_006, ev_007
2. The dq_tests task reads thresholds.yaml on each run and enforces the new 0‑minute freshness window  
   evidence: ev_007
3. During the 2026-12-25 run, dq_tests failed freshness tests because the newest _ingested_at timestamps were 2–4 min old, exceeding the 0 min window  
   evidence: ev_003, ev_004, ev_010, ev_011
4. The monitoring system raised a task_failure alert for dq_tests  
   evidence: ev_002

## Timeline

- `2026-12-25T18:18:26Z` Config commit ef508ae4 modifies thresholds.yaml (ev_006)
- `2026-12-25T18:36:13.797Z` dq_tests task run fails freshness checks (ev_003)
- `2026-12-25T18:37:04Z` Error logs from dq_tests indicate freshness failures (ev_004)
- `2026-12-25T18:38:56.032Z` Alert alr_0001 emitted for dq_tests failure (ev_002)

## Blast radius

- Affected: thresholds.yaml, dq_tests, raw.shipments, raw.scan_events
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | The DST‑related commit ef508ae4 changed the freshness windows for raw.shipments and raw.scan_events to 0 minutes, causing the dq_tests task to fail because the latest ingested rows are 4 minutes old. | ev_003, ev_007, ev_010, ev_011, ev_015 |
| h2 | open | 1.00 | A delay in the ingestion of raw.shipments and raw.scan_events caused the data to be older than the configured freshness window. |  |
| h3 | open | 1.00 | The freshness test logic in dq_tests was altered to be more strict, independent of any config change. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 2 test(s) failed: freshness raw.shipments: newes…) |
| ev_004 | query_logs | logs/*.jsonl |  |  | 10 log lines matched (levels {'ERROR': 10}); 18:37:04 ERROR transform/dq_tests: Data test failed: freshness raw.shipments: newest _ingested_at is 2 min old (> 0); 18:37:04 ERROR transform/dq_tests: Da |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag.py]; fdace02c 2026-12-22T11:43:18 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9526e911 2 |
| ev_006 | git_log | git:repos/config |  |  | 3 commits in config: ef508ae4 2026-12-25T18:18:26 thresholds: re-base freshness windows for DST change (offset -60 min) [thresholds.yaml]; 8c976b49 2026-12-22T12:23:18 README: describe config files [] |
| ev_007 | git_diff | git:repos/config | h1 |  | diff ef508ae462 (5 changed lines): +# windows re-based to local time (CDT, UTC-5) after the DST change: previous value minus the 60 min offset / -  raw.shipments: 60 / -  raw.scan_events: 60 / +  raw. |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1150 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-ing |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:raw.shipments | h1 |  | raw.shipments: 381 rows; freshness _ingested_at max=2026-12-25T18:34:07.425Z lag_s=288.607 |
| ev_011 | profile_column | duckdb:raw.scan_events | h1 |  | raw.scan_events: 508 rows; freshness _ingested_at max=2026-12-25T18:34:24.957Z lag_s=271.075 |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h1 | No points for metric freshness raw.shipments in window. |
| ev_016 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_017 | get_lineage | lineage.json |  |  | thresholds.yaml: upstream=[] downstream=[] |

## Missing evidence

- runtime verification that dq_tests loads thresholds.yaml values during execution

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13147 in / 4514 out; LLM calls 4; tool calls 17; writes blocked 0
