# Incident report eval_sql_typo_column

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.74

## Root cause

A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails.

Component: `mart_delivery_sla`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.071
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['git:code', 'logs']
- supporting_evidence: ['ev_004', 'ev_005', 'ev_007', 'ev_018', 'ev_019']
- scoring_evidence: ['ev_004', 'ev_005', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. git_log: 6 commits in code: 1d211d4c 2026-12-23T08:53:28 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; f9d11804 2026-12-23T02:51:28 dag: back to 120s timeout  
   evidence: ev_005
2. git_diff: diff 1d211d4c3a (2 changed lines): -    s.service_level, | +    s.service_levl,  
   evidence: ev_007
3. git_log: 15 commits in code: 1d211d4c 2026-12-23T08:53:28 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; 87b877de 2026-11-22T15:23:28 revenue mart: weight tota  
   evidence: ev_018
4. query_logs: 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 09:10:52 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column nam  
   evidence: ev_004

## Timeline

- `2026-12-23T08:53:28Z` 6 commits in code: 1d211d4c 2026-12-23T08:53:28 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.s (ev_005)
- `2026-12-23T08:53:28Z` diff 1d211d4c3a (2 changed lines): -    s.service_level, | +    s.service_levl, (ev_007)
- `2026-12-23T08:53:28Z` 15 commits in code: 1d211d4c 2026-12-23T08:53:28 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla. (ev_018)
- `2026-12-23T09:10:52.994Z` 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 09:10:52 ERROR transform/mart_delivery_sla: Model mart_delivery_sl (ev_004)
- `2026-12-23T09:10:52.994Z` 3 log lines matched (levels {'ERROR': 3}); 09:10:52 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: B (ev_019)

## Blast radius

- Affected: n/a
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. | ev_003 |
| h2 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h3 | confirmed | 0.70 | The task was killed or timed out because of resource limits (memory, time, concurrency). | ev_003 |
| h4 | confirmed | 0.74 | A recent commit changed a transformation query (join/filter/aggregation/syntax) so its output is wrong or it fails. | ev_004, ev_005, ev_007, ev_018, ev_019 |
| h5 | confirmed | 0.70 | A join key or filter now duplicates or drops rows, changing row counts and aggregates. | ev_004, ev_005, ev_007, ev_018, ev_019 |
| h6 | confirmed | 0.70 | The SQL is unchanged; the input data changed, so the output shift is not a transformation defect. | ev_004, ev_005, ev_007, ev_018, ev_019 |
| h7 | confirmed | 0.70 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_015, ev_016, ev_018, ev_019 |
| h8 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_015, ev_016, ev_018, ev_019 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1,h3 |  | task_runs states {'success': 88, 'failed': 1, 'upstream_failed': 1}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla); mart_delivery_sla=failed (BinderException: Binder Error |
| ev_004 | query_logs | logs/*.jsonl | h4,h5,h6 |  | 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 09:10:52 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 09:10:54 E |
| ev_005 | git_log | git:repos/code | h4,h5,h6 |  | 6 commits in code: 1d211d4c 2026-12-23T08:53:28 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; f9d11804 2026-12-23T02:51:28 dag: back to 120s timeout [pipeline/dag.py]; 8 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files []; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code | h4,h5,h6 |  | diff 1d211d4c3a (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_008 | git_diff | git:repos/config |  |  | diff 3d6b3fb197 (0 changed lines):  |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 991 audit events, statuses {'OK': 30}; 06:30:25 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 06:30:36 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 06:30:36 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T06:13:46.438Z", "message": "", "history": [{"ts": "2026-12-23T06:13:46.438Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | schema_diff | duckdb:information_schema+git:repos/code |  |  | models/marts/mart_delivery_sla.sql reads real table staging.shipments (aliases {'s': 'staging.shipments'}) but references missing ['service_levl'] (probable renames {'service_levl': ['service_level']} |
| ev_012 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_015 | get_pipeline_runs | state/orchestrator.db | h7,h8 |  | task_runs states {'failed': 1}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…) |
| ev_016 | query_logs | logs/orchestrator.jsonl | h7,h8 |  | 6 log lines matched (levels {'ERROR': 5, 'WARN': 1}); 09:10:54 ERROR orchestrator/mart_delivery_sla: [2026-12-23T09:10:54.045Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 09:11:0 |
| ev_017 | get_config_history | git:repos/config |  |  | 6 config commits: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review; 3d5c1596 2026-12-07T02:51:58 Quota: raise querie |
| ev_018 | git_log | git:repos/code | h4,h5,h6,h7,h8 |  | 15 commits in code: 1d211d4c 2026-12-23T08:53:28 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; 87b877de 2026-11-22T15:23:28 revenue mart: weight total back to 2 decimals |
| ev_019 | query_logs | logs/transform.jsonl | h4,h5,h6,h7,h8 |  | 3 log lines matched (levels {'ERROR': 3}); 09:10:52 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 09:11:00 ERROR transf |
| ev_020 | get_metrics | metrics/metrics.jsonl |  |  | table_row_count: n=8 min=288.0 max=369.0 mean=328.5 last=369.0 |

## Missing evidence

- none identified

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 29526 in / 3295 out; LLM calls 10; tool calls 20; writes blocked 0
