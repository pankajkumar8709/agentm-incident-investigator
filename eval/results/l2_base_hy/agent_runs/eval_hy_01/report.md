# Incident report eval_hy_01

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.75

## Root cause

A config change in thresholds.yaml re‑based the freshness windows for raw.shipments and raw.scan_events to 0 minutes, making any ingestion lag trigger a failure in the dq_tests freshness checks

Component: `thresholds.yaml`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.4
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.92
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['duckdb', 'git:config', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_004', 'ev_006', 'ev_007', 'ev_010', 'ev_011', 'ev_015']
- scoring_evidence: ['ev_004', 'ev_006', 'ev_007', 'ev_010', 'ev_011', 'ev_015']
- unresolved_contradictions: []

## Causal chain

1. Trigger: config commit e5863fd6 re‑based freshness windows to 0 for raw.shipments and raw.scan_events  
   evidence: ev_006, ev_007, ev_015
2. Mechanism: dq_tests reads the updated thresholds.yaml and applies a 0‑minute freshness window, so any non‑zero lag is considered a violation  
   evidence: ev_010, ev_011, ev_004
3. Symptom: dq_tests task fails with DataTestFailure reporting freshness lag >0 for both tables  
   evidence: ev_004

## Timeline

- `2026-12-25T16:25:33Z` Config commit e5863fd6 applied to thresholds.yaml (ev_006)
- `2026-12-25T16:43:56Z` dq_tests logs error: freshness raw.shipments and raw.scan_events exceed 0‑minute window (ev_004)

## Blast radius

- Affected: dq_tests, raw.shipments, raw.scan_events, thresholds.yaml
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.75 | The recent infra_config commit e5863fd6 re‑based freshness windows to 0 for raw.shipments and raw.scan_events, causing the dq_tests freshness checks to fail. | ev_004, ev_006, ev_007, ev_010, ev_011, ev_015 |
| h2 | open | 0.00 | The scheduled maintenance window on 2026-12-13 caused late ingestion of raw.shipments and raw.scan_events, leading to freshness lag. | ev_013 |
| h3 | open | 0.00 | A data pipeline failure delayed the ingestion of raw.shipments and raw.scan_events, unrelated to config changes. |  |
| h4 | open | 0.00 | The freshness tests were incorrectly defined in schema.yml, causing false positives. |  |
| h5 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 2 test(s) failed: freshness raw.shipments: newes…) |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 10 log lines matched (levels {'ERROR': 10}); 16:43:56 ERROR transform/dq_tests: Data test failed: freshness raw.shipments: newest _ingested_at is 2 min old (> 0); 16:43:56 ERROR transform/dq_tests: Da |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2 |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: e5863fd6 2026-12-25T16:25:33 thresholds: re-base freshness windows for DST change (offset -60 min) [thresholds.yaml]; a890011f 2026-12-22T10:33:35 README: describe config files [] |
| ev_007 | git_diff | git:repos/config | h1 |  | diff e5863fd6be (5 changed lines): +# windows re-based to local time (CDT, UTC-5) after the DST change: previous value minus the 60 min offset / -  raw.shipments: 60 / -  raw.scan_events: 60 / +  raw. |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1150 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-ing |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | profile_column | duckdb:raw.shipments | h1 |  | raw.shipments: 381 rows; freshness _ingested_at max=2026-12-25T16:41:11.983Z lag_s=255.744 |
| ev_011 | profile_column | duckdb:raw.scan_events | h1 |  | raw.scan_events: 500 rows; freshness _ingested_at max=2026-12-25T16:41:26.832Z lag_s=240.895 |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h2 |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_015 | get_config_history | git:repos/config | h1 |  | 1 config commits: e5863fd6 2026-12-25T16:25:33 thresholds: re-base freshness windows for DST change (offset -60 min) |
| ev_016 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {}; non-success: none |
| ev_017 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_018 | get_lineage | lineage.json |  |  | thresholds.yaml: upstream=[] downstream=[] |

## Missing evidence

- Verification that dq_tests loads thresholds.yaml at runtime (e.g., code path or config loading log)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Verifier rejected claims

- Alert: monitoring system emitted alr_0001 for the dq_tests task failure: cited evidence ids not retrieved in this run: ['alr_0001']
- Alert alr_0001 triggered for dq_tests task failure: cited evidence ids not retrieved in this run: ['alr_0001']

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 15316 in / 6071 out; LLM calls 5; tool calls 18; writes blocked 0
