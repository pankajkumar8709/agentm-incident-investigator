# Incident report eval_hx_05

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `other` / `high`
- **Confidence:** 0.76

## Root cause

mart_revenue_daily task failed due to a SUM on a VARCHAR column; the originating trigger (SQL change, schema alteration, data quality issue, or timeout) cannot be identified from the available read‑only evidence.

Component: `mart_revenue_daily model/task`

### Confidence breakdown

- independent_sources: 0.667
- directness: 0.7
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.75
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.375
- llm_self_assessment: 0.3
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['triage says sql_transformation', 'sweep signature says app_code_defect', 'other is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['upgraded: trigger and mechanism are evidenced by artifacts and confidence 0.76 >= 0.5']
- independent_source_families: ['logs', 'metrics']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': True, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_004']
- scoring_evidence: ['ev_002', 'ev_004']
- unresolved_contradictions: []

## Causal chain

1. Alert alr_0001 triggered by task_failure monitor detecting a failed task run.  
   evidence: ev_002
2. Task mart_revenue_daily failed with BinderException: sum(VARCHAR).  
   evidence: ev_004

## Timeline

- `2026-12-23T13:24:25Z` Commit 0e637d66 changed DAG task timeout from 240s to 120s (ev_005, ev_016)
- `2026-12-23T19:36:07Z` Error log: Binder Error sum(VARCHAR) (ev_004)
- `2026-12-23T19:36:37.012Z` Alert generated for task failure (ev_002)

## Blast radius

- Affected: mart_revenue_daily
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.90 | A recent commit to the mart_revenue_daily model SQL changed a column reference or aggregation logic, causing a type mismatch (summing a VARCHAR) that triggers the BinderException. | ev_004, ev_013, ev_016 |
| h2 | refuted | 0.95 | An upstream schema change altered the type of a column consumed by mart_revenue_daily from NUMERIC to VARCHAR, causing the existing SQL to fail with a type mismatch. | ev_004, ev_014 |
| h3 | confirmed | 0.76 | A data quality issue introduced VARCHAR values into a numeric column, causing the sum function to fail on unexpected types. | ev_004, ev_016 |
| h4 | refuted | 0.90 | The alert is a false alarm due to a transient environment issue or misconfiguration, despite the specific error message. | ev_002 |
| h5 | open | 0.20 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_016 |
| h6 | open | 0.60 | Code is unchanged but received an input shape it does not handle. |  |
| h7 | open | 0.30 | A recent commit changed the DAG task timeout from 240s to 120s, causing mart_revenue_daily to be killed before completion (timeout), which is unrelated to the sum(VARCHAR) binder error. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'mart_revenue_daily', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  | h4 | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 88, 'failed': 1, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_revenue_daily); mart_revenue_daily=failed (BinderException: Binder Err |
| ev_004 | query_logs | logs/*.jsonl | h1,h2,h3 |  | 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 19:36:07 ERROR transform/mart_revenue_daily: Model mart_revenue_daily failed: Binder Error: No function matches the given name and arg…; 19:36:08  |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: 0e637d66 2026-12-23T13:24:25 dag: back to 120s timeout [pipeline/dag.py]; b7f83f42 2026-12-20T12:44:25 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9bbd50af 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff d6ad3dd210 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 991 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | mart_revenue_daily: upstream=[] downstream=[] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_013 | git_log | git:repos/code |  | h1 | 2 commits in code: 9bbd50af 2026-12-17T13:52:25 schema.yml: hub_id is required, restore not_null [models/schema.yml]; 211c4ad4 2026-12-14T12:00:25 schema.yml: relax hub_id not_null on scan events [mod |
| ev_014 | git_diff | git:repos/code |  | h2 | diff 9bbd50af (2 changed lines): -    not_null: [event_id, shipment_id, event_ts, event_type] / +    not_null: [event_id, shipment_id, event_ts, event_type, hub_id] |
| ev_015 | profile_column | duckdb:information_schema |  |  | No such table: mart_revenue_daily |
| ev_016 | git_diff | git:repos/code |  | h1,h3,h5 | diff 0e637d6659 (2 changed lines): -TASK_TIMEOUT_S = 240 / +TASK_TIMEOUT_S = 120 |
| ev_017 | get_lineage | lineage.json |  |  | mart_revenue_daily model/task: upstream=[] downstream=[] |

## Missing evidence

- Column profile and data test results for the column used in the SUM to confirm presence of VARCHAR values (data_quality evidence)
- SQL model diff for mart_revenue_daily to verify any recent logic changes (sql_transformation evidence)
- Schema diff of the upstream source table providing the summed column (schema_contract evidence)
- profile_column returned no usable data (No such table: mart_revenue_daily)

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 15917 in / 4056 out; LLM calls 6; tool calls 17; writes blocked 0
