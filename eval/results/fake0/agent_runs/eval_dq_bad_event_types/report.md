# Incident report eval_dq_bad_event_types

- **Alert:** `alr_0006`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.43

## Root cause

A source batch/file arrived corrupt, empty, truncated or malformed and was loaded into raw.

Component: `dq_tests`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 0.6
- llm_self_assessment: 0.6
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['state']
- supporting_evidence: ['ev_005']
- scoring_evidence: ['ev_005']
- unresolved_contradictions: []

## Causal chain

1. get_pipeline_runs: task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); ingest_scans=failed (Binde  
   evidence: ev_005

## Timeline

- `2026-12-22T20:54:49.116Z` task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not (ev_005)

## Blast radius

- Affected: n/a
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.35 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. |  |
| h2 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h3 | open | 0.20 | The task was killed or timed out because of resource limits (memory, time, concurrency). |  |
| h4 | confirmed | 0.43 | A source batch/file arrived corrupt, empty, truncated or malformed and was loaded into raw. | ev_005 |
| h5 | open | 0.25 | An upstream producer started emitting nulls/default values for a field. |  |
| h6 | confirmed | 0.70 | Duplicate or late-arriving records distort counts or freshness. | ev_005 |
| h7 | confirmed | 0.70 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_006 |
| h8 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_006 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0006: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 5 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 0 vs baseline mean 0.5 (sd 0.5), z=-1.0; within_normal_range; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_005 | get_pipeline_runs | state/orchestrator.db | h4,h6 |  | task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); ingest_scans=failed (BinderException: Binder E |
| ev_006 | query_logs | logs/orchestrator.jsonl | h7,h8 |  | 41 log lines matched (levels {'ERROR': 28, 'WARN': 13}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:55:04.638Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 20:5 |
| ev_007 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |

## Missing evidence

- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- timestamps proving the cause precedes the effect
- checks to rule out alternative hypotheses ['h1', 'h2', 'h3', 'h5']
- investigation budget was exhausted before all checks completed

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 16360 in / 1421 out; LLM calls 7; tool calls 7; writes blocked 0
