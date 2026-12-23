# Incident report eval_sql_typo_column

- **Alert:** `alr_0003`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `low`
- **Confidence:** 0.47

## Root cause

The mart_delivery_sla task failed because the source table "s" did not contain the expected column "service_level", likely due to a recent schema change that dropped or renamed the column.

Component: `table s`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.167
- timeline_fit: 1.0
- llm_self_assessment: 0.4
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['state']
- supporting_evidence: ['ev_001', 'ev_006']
- scoring_evidence: ['ev_006']
- unresolved_contradictions: []

## Causal chain

1. Schema change removed/renamed column "service_level" in table "s" causing it to be missing at runtime  
   evidence: ev_006
2. During execution mart_delivery_sla referenced "service_levl", triggering a BinderException  
   evidence: ev_001
3. The task mart_delivery_sla failed with BinderException  
   evidence: ev_006
4. Monitoring system emitted a task_failure alert for mart_delivery_sla  
   evidence: ev_001

## Timeline

- `2026-12-23T00:02:32.110Z` mart_delivery_sla pipeline run run_0005 failed with BinderException (missing column) (ev_006)
- `2026-12-23T00:03:23.330Z` Alert alr_0003 fired for task_failure on mart_delivery_sla (ev_001)

## Blast radius

- Affected: mart_delivery_sla task, table s
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.00 | A recent code commit introduced a defect in the mart_delivery_sla task that references a misspelled column name "service_levl" instead of "service_level", causing a BinderException. | ev_001, ev_004, ev_005 |
| h2 | open | 0.00 | The task failed due to a dependency change: a library or runtime update altered the SQL parser behavior, making the misspelled column name trigger an error that previously was ignored. | ev_006 |
| h3 | open | 0.00 | The task was scheduled to run during a planned maintenance window, and the maintenance caused the underlying table "s" to be temporarily unavailable or schema‑changed, leading to the column error. | ev_003 |
| h4 | open | 0.00 | The task failed because an upstream task that populates table "s" did not run or produced a schema without the "service_level" column, causing the downstream task to error. | ev_004, ev_006 |
| h5 | open | 0.00 | The failure is a false alarm: the task failure metric is within normal range and the alert was triggered by a transient, non‑critical error that does not affect downstream data quality. | ev_002 |
| h6 | confirmed | 0.47 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h7 | open | 0.00 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0003: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h5 |  | task_failure: window peak 0 vs baseline mean 0.5 (sd 0.5), z=-1.0; within_normal_range; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl | h3 |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl | h1,h4 |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_005 | git_log | git:repos/code |  | h1 | 0 commits in code:  |
| ev_006 | get_pipeline_runs | state/orchestrator.db | h2,h4 |  | task_runs states {'failed': 1}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…) |
| ev_007 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 4}; non-success: none |
| ev_008 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_009 | get_lineage | lineage.json |  |  | table s: upstream=[] downstream=[] |

## Missing evidence

- DDL change log for table s around 2026-12-22
- Schema snapshot of table s before and after the failure
- Audit of any upstream tasks that populate table s
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h7']
- investigation budget was exhausted before all checks completed

## Security notes

- none

## Verifier rejected claims

- Baseline check shows task_failure metric within normal range: timestamp 2026-12-23T00:04:00.000Z not found in cited evidence
- Planned maintenance ticket TCK-1009 logged (unrelated): timestamp 2026-12-10T00:00:00Z not found in cited evidence

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 18421 in / 4289 out; LLM calls 7; tool calls 9; writes blocked 0
