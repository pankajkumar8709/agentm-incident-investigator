# Incident report eval_hy_02

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.49

## Root cause

Commit ccb846f2 renamed the staging model stg_scan_events to stg_scan_events_v2 without updating downstream references, causing downstream models to reference a non‑existent model

Component: `models/staging/stg_scan_events.sql (renamed to stg_scan_events_v2.sql)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.0
- llm_self_assessment: 0.93
- trigger_mechanism_provenance: 0.4
- telemetry_coverage: 1.0
- domain_agreement_notes: ['triage says app_code_defect', 'sweep signature says app_code_defect', 'domain was changed by reconciliation']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['trigger_unproven<=0.55', 'ambiguous_domain_pair-0.06']
- independent_source_families: ['git:code', 'logs', 'state']
- provenance: {'trigger_level': 0, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_005', 'ev_007']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_005', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. Trigger: commit ccb846f2 (2026-12-25T18:18:21) renamed stg_scan_events to stg_scan_events_v2  
   evidence: ev_005, ev_007
2. Mechanism: the rename broke the model contract; downstream models still reference the old name, producing a TransformError (app_code_defect)  
   evidence: ev_003
3. Symptom: TransformError "Model '... depends on unknown model 'stg_scan_events'" caused task failures for mart_delivery_sla, stg_hub_status, mart_hub_throughput  
   evidence: ev_003, ev_004
4. Alert: task_failure alert alr_0001 raised for mart_delivery_sla  
   evidence: ev_001

## Timeline

- `2026-12-25T18:18:21Z` Commit ccb846f2 renamed stg_scan_events to stg_scan_events_v2 (ev_005)
- `2026-12-25T18:35:22Z` Task instance logs show TransformError for mart_delivery_sla (ev_004)
- `2026-12-25T18:35:33Z` Pipeline run reports failures for stg_hub_status and mart_hub_throughput due to unknown model (ev_003)
- `2026-12-25T18:36:30.413Z` Alert alr_0001 fired (task_failure) (ev_001)

## Blast radius

- Affected: models/staging/stg_scan_events.sql, models/staging/stg_scan_events_v2.sql, models/marts/mart_delivery_sla.sql, models/staging/stg_hub_status.sql, models/marts/mart_hub_throughput.sql
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.49 | Commit ccb846f2 renamed the model stg_scan_events to stg_scan_events_v2, breaking downstream models that reference the old name. | ev_003, ev_005, ev_007 |
| h2 | open | 0.00 | The failure is due to a missing source batch for stg_scan_events, not a code change. |  |
| h3 | open | 0.00 | An IAM permission was revoked for the BigQuery dataset containing stg_scan_events. |  |
| h4 | open | 0.40 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. |  |
| h5 | open | 0.25 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 86, 'failed': 3, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=failed (TransformEr |
| ev_004 | query_logs | logs/*.jsonl |  |  | 13 log lines matched (levels {'ERROR': 12, 'WARN': 1}); 18:35:22 ERROR orchestrator/mart_delivery_sla: [2026-12-25T18:35:22.678Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 18:35 |
| ev_005 | git_log | git:repos/code | h1 |  | 6 commits in code: ccb846f2 2026-12-25T18:18:21 staging: version scan events model (stg_scan_events -> stg_scan_event… [00	models/staging/stg_scan_events.sql	models/staging/stg_scan_events_v2.sql]; 03 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h1 |  | diff ccb846f2b2 (0 changed lines):  |
| ev_008 | git_diff | git:repos/config |  |  | diff 8c976b49d7 (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 985 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_012 | get_lineage | lineage.json |  |  | stg_hub_status: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_015 | get_lineage | lineage.json |  |  | stg_scan_events: upstream=[] downstream=[] |
| ev_016 | get_lineage | lineage.json |  |  | models/staging/stg_scan_events.sql (renamed to stg_scan_events_v2.sql): upstream=[] downstream=[] |

## Missing evidence

- Verification that downstream model files still contain references to the old model name (e.g., git grep for 'stg_scan_events' in downstream SQL files)
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7012 in / 1980 out; LLM calls 2; tool calls 16; writes blocked 0
