# Incident report eval_hy_02

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.49

## Root cause

Commit 68ac9e13 renamed the staging model file stg_scan_events.sql to stg_scan_events_v2.sql, so downstream models that still reference the original name (stg_scan_events) could not resolve the dependency and crashed.

Component: `models/staging/stg_scan_events.sql`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.0
- llm_self_assessment: 0.95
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

1. Trigger: code commit 68ac9e13 (2026-12-26T11:46:46) renamed stg_scan_events model to stg_scan_events_v2.  
   evidence: ev_005, ev_007
2. Mechanism: app_code_defect – downstream models (mart_delivery_sla, stg_hub_status, mart_hub_throughput) still reference the old model name, leading to TransformError "unknown model 'stg_scan_events'".  
   evidence: ev_003, ev_004
3. Symptom: task failures for mart_delivery_sla (and upstream models) during the logistics_daily DAG run.  
   evidence: ev_001, ev_003
4. Alert: alr_0001 – task_failure alert for mart_delivery_sla.  
   evidence: ev_001

## Timeline

- `2026-12-26T11:46:46Z` Commit 68ac9e13 renamed stg_scan_events model (ev_005, ev_007)
- `2026-12-26T12:03:42Z` Orchestrator logs show TransformError for mart_delivery_sla (ev_004)
- `2026-12-26T12:04:12Z` Pipeline run errors for stg_hub_status and mart_hub_throughput (unknown model) (ev_003)
- `2026-12-26T12:04:41Z` Alert alr_0001 fired (task_failure) (ev_001)

## Blast radius

- Affected: mart_delivery_sla, stg_hub_status, mart_hub_throughput
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.49 | Commit 68ac9e13 renamed model stg_scan_events to stg_scan_events_v2, breaking downstream models that still reference the old name. | ev_003, ev_005, ev_007 |
| h2 | open | 0.00 | Missing source batch caused downstream models to fail due to lack of data. |  |
| h3 | open | 0.00 | A partner API outage caused downstream models to fail. |  |
| h4 | open | 0.00 | An IAM permission was revoked, preventing access to the staging model. |  |
| h5 | open | 0.00 | A schema contract change dropped a column used by downstream models. |  |
| h6 | open | 0.40 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. |  |
| h7 | open | 0.25 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 86, 'failed': 3, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput); stg_hub_status=failed (TransformEr |
| ev_004 | query_logs | logs/*.jsonl |  |  | 13 log lines matched (levels {'ERROR': 12, 'WARN': 1}); 12:03:42 ERROR orchestrator/mart_delivery_sla: [2026-12-26T12:03:42.534Z] {taskinstance.py:1946} ERROR - Task failed with exception: Tra…; 12:03 |
| ev_005 | git_log | git:repos/code | h1 |  | 6 commits in code: 68ac9e13 2026-12-26T11:46:46 staging: version scan events model (stg_scan_events -> stg_scan_event… [00	models/staging/stg_scan_events.sql	models/staging/stg_scan_events_v2.sql]; 7c |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h1 |  | diff 68ac9e130e (0 changed lines):  |
| ev_008 | git_diff | git:repos/config |  |  | diff 63fa90c0e7 (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 985 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_012 | get_lineage | lineage.json |  |  | stg_hub_status: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_015 | get_lineage | lineage.json |  |  | stg_scan_events: upstream=[] downstream=[] |
| ev_016 | get_lineage | lineage.json |  |  | models/staging/stg_scan_events.sql: upstream=[] downstream=[] |

## Missing evidence

- Diffs of downstream model files (mart_delivery_sla.sql, stg_hub_status.sql, mart_hub_throughput.sql) to explicitly show they still import 'stg_scan_events'
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6', 'h7']

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7076 in / 1991 out; LLM calls 2; tool calls 16; writes blocked 0
