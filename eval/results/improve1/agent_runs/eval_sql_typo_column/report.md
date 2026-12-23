# Incident report eval_sql_typo_column

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.92

## Root cause

A typo introduced in the SQL model mart_delivery_sla (changed column alias from service_level to service_levl) broke the query binding, causing the task to fail.

Component: `models/marts/mart_delivery_sla.sql`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- llm_self_assessment: 0.99
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb', 'git:code', 'logs', 'state']
- supporting_evidence: ['ev_001', 'ev_003', 'ev_004', 'ev_005', 'ev_007', 'ev_011']
- scoring_evidence: ['ev_003', 'ev_004', 'ev_005', 'ev_007', 'ev_011']
- unresolved_contradictions: []

## Causal chain

1. Trigger: Commit 159f5f5e by Lena Hoffmann at 2026-12-23T00:23:17 modified mart_delivery_sla.sql, renaming s.service_level to s.service_levl.  
   evidence: ev_005, ev_007
2. Mechanism: The next execution of mart_delivery_sla used the updated SQL, but the source table staging.shipments does not have column service_levl, leading to a BinderException.  
   evidence: ev_011, ev_003, ev_004
3. Symptom: The task mart_delivery_sla failed with BinderException error.  
   evidence: ev_003, ev_004
4. Alert: Monitoring system raised alr_0001 task_failure alert for mart_delivery_sla.  
   evidence: ev_001

## Timeline

- `2026-12-23T00:23:17Z` Commit 159f5f5e modifies mart_delivery_sla.sql (ev_005, ev_007)
- `2026-12-23T00:52:00.615Z` Pipeline run mart_delivery_sla started and failed with BinderException (ev_003)
- `2026-12-23T00:53:42Z` Error logged: Binder Error column service_levl missing (ev_004)
- `2026-12-23T00:53:54Z` Orchestrator logs task failure (ev_004)
- `2026-12-23T00:58:18.965Z` Alert alr_0001 generated for task failure (ev_001)

## Blast radius

- Affected: models/marts/mart_delivery_sla.sql, task mart_delivery_sla, dag logistics_daily
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.92 | Commit 159f5f5e introduced a typo in the SQL model, changing column alias from service_level to service_levl, causing the task to fail. | ev_001, ev_003, ev_004, ev_005, ev_007, ev_011 |
| h2 | open | 0.00 | The failure is due to a data quality issue in the source table staging.shipments, where the column service_level is missing or renamed, unrelated to the model change. |  |
| h3 | open | 0.00 | An IAM permission was revoked for the BigQuery dataset, leading to a BinderException. |  |
| h4 | open | 0.00 | The task failed because of a planned maintenance window that caused source data to be incomplete. |  |
| h5 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=1, baseline n=1); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 18, 'failed': 1, 'upstream_failed': 1}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests= |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 00:53:42 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 00:53:54 E |
| ev_005 | git_log | git:repos/code | h1 |  | 6 commits in code: 159f5f5e 2026-12-23T00:23:17 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; d8a93de6 2026-12-22T19:56:21 dag: back to 120s timeout [pipeline/dag.py]; d |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: b328d92b 2026-12-19T19:56:21 README: describe config files []; 5524ff11 2026-12-13T06:52:36 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h1 |  | diff 159f5f5e1b (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_008 | git_diff | git:repos/config |  |  | diff b328d92b4a (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 158 audit events, statuses {'OK': 30}; 23:57:04 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 23:58:16 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 23:58:17 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T23:28:28.254Z", "message": "", "history": [{"ts": "2026-12-22T23:28:28.254Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | schema_diff | duckdb:information_schema+git:repos/code | h1 |  | models/marts/mart_delivery_sla.sql reads real table staging.shipments (aliases {'s': 'staging.shipments'}) but references missing ['service_levl'] (probable renames {'service_levl': ['service_level']} |
| ev_012 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_015 | get_lineage | lineage.json |  |  | models/marts/mart_delivery_sla.sql: upstream=[] downstream=[] |

## Missing evidence

- Table schema of staging.shipments to confirm presence of column service_level
- Verification that no other config or permission changes occurred around the time

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 6520 in / 3135 out; LLM calls 2; tool calls 15; writes blocked 0
