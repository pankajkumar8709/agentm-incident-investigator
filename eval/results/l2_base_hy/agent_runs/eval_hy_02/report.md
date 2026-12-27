# Incident report eval_hy_02

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.68

## Root cause

Commit 83b8635b renamed the staging model stg_scan_events to stg_scan_events_v2 without updating dependent models, so mart_delivery_sla still referenced the now‑missing stg_scan_events and failed.

Component: `models/staging/stg_scan_events.sql (renamed to stg_scan_events_v2.sql)`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.0
- llm_self_assessment: 0.96
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['triage says app_code_defect', 'sweep signature says app_code_defect', 'domain was changed by reconciliation']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['ambiguous_domain_pair-0.06']
- independent_source_families: ['git:code', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_004', 'ev_005', 'ev_007', 'ev_014']
- scoring_evidence: ['ev_004', 'ev_005', 'ev_007', 'ev_014']
- unresolved_contradictions: []

## Causal chain

1. Trigger: code commit 83b8635b by Lena Hoffmann at 2026-12-25T16:25:39 renamed stg_scan_events model  
   evidence: ev_005, ev_007
2. Mechanism: mart_delivery_sla model still references the old model name, leading to a TransformError for unknown model  
   evidence: ev_004, ev_014
3. Symptom: task mart_delivery_sla failed during DAG run  
   evidence: ev_001, ev_004
4. Alert: task_failure alert alr_0001 raised for mart_delivery_sla  
   evidence: ev_001

## Timeline

- `2026-12-25T16:25:39Z` Code commit 83b8635b renamed stg_scan_events to stg_scan_events_v2 (ev_005, ev_007)
- `2026-12-25T16:44:14Z` TransformError logged: mart_delivery_sla depends on unknown model 'stg_scan_events' (ev_004, ev_014)
- `2026-12-25T16:45:25Z` Alert alr_0001 fired: task_failure for mart_delivery_sla (ev_001)

## Blast radius

- Affected: mart_delivery_sla, stg_scan_events (renamed)
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.68 | Commit 83b8635b renamed model stg_scan_events to stg_scan_events_v2 without updating dependent models, causing mart_delivery_sla to fail due to unknown dependency. | ev_004, ev_005, ev_007, ev_014 |
| h2 | open | 0.00 | The failure is due to a missing source batch for stg_scan_events, not a code change. |  |
| h3 | open | 0.00 | An external partner API outage caused the source data to be unavailable, leading to the error. |  |
| h4 | open | 0.00 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. |  |
| h5 | open | 0.00 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 86, 'failed': 3, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=failed (TransformEr |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 16:44:14 ERROR orchestrator/mart_delivery_sla: [2026-12-25T16:44:14.814Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 16:44:2 |
| ev_005 | git_log | git:repos/code | h1 |  | 6 commits in code: 83b8635b 2026-12-25T16:25:39 staging: version scan events model (stg_scan_events -> stg_scan_event… [00	models/staging/stg_scan_events.sql	models/staging/stg_scan_events_v2.sql]; 7a |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h1 |  | diff 83b8635b5d (0 changed lines):  |
| ev_008 | git_diff | git:repos/config |  |  | diff a890011f8a (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 985 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_012 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl |  |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_014 | query_logs | logs/orchestrator.jsonl | h1 |  | 3 log lines matched (levels {'ERROR': 3}); 16:44:14 ERROR orchestrator/mart_delivery_sla: [2026-12-25T16:44:14.814Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 16:44:23 ERROR orc |
| ev_015 | get_lineage | lineage.json |  |  | stg_scan_events: upstream=[] downstream=[] |
| ev_016 | get_lineage | lineage.json |  |  | models/staging/stg_scan_events.sql (renamed to stg_scan_events_v2.sql): upstream=[] downstream=[] |

## Missing evidence

- Exact content of mart_delivery_sla SQL showing reference to stg_scan_events
- Lineage data confirming mart_delivery_sla upstream dependency on stg_scan_events
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 12764 in / 3884 out; LLM calls 4; tool calls 16; writes blocked 0
