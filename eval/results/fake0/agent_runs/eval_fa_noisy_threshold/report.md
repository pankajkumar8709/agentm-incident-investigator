# Incident report eval_fa_noisy_threshold

- **Alert:** `alr_0007`
- **Verdict:** `real_incident`
- **Domain / severity:** `schema_contract` / `low`
- **Confidence:** 0.73

## Root cause

A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['logs', 'state']
- supporting_evidence: ['ev_005', 'ev_006']
- scoring_evidence: ['ev_005', 'ev_006']
- unresolved_contradictions: []

## Causal chain

1. get_pipeline_runs: task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); ingest_scans=failed (Binde  
   evidence: ev_005
2. query_logs: 41 log lines matched (levels {'ERROR': 28, 'WARN': 13}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:55:04.638Z] {taskinstance.py:1946} ERROR - Task failed with e  
   evidence: ev_006

## Timeline

- `2026-12-22T20:54:49.116Z` task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not (ev_005)
- `2026-12-22T20:55:04.667Z` 41 log lines matched (levels {'ERROR': 28, 'WARN': 13}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:5 (ev_006)

## Blast radius

- Affected: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.35 | A task failed because of a failure in an earlier task/dependency, and the alert is a downstream symptom. |  |
| h2 | open | 0.20 | The schedule, trigger or task dependency order is wrong or changed, so the task ran late/early/not at all. |  |
| h3 | open | 0.20 | The task was killed or timed out because of resource limits (memory, time, concurrency). |  |
| h4 | open | 0.45 | A recent change to a configuration file altered a value (schedule, limit, threshold, connection) that explains the behavior. |  |
| h5 | open | 0.20 | A configuration is invalid or missing a required key so a component fails at startup/run. |  |
| h6 | open | 0.45 | No relevant configuration changed; the behavior has a different cause. | ev_002, ev_003 |
| h7 | confirmed | 0.73 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. | ev_005, ev_006 |
| h8 | confirmed | 0.70 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. | ev_005, ev_006 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0007: check=freshness labels={'table': 'raw.scan_events'}; 4 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h6 |  | freshness_seconds: window peak 193.4 vs baseline mean 560.8 (sd 494), z=-0.74; within_normal_range; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl | h6 |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_005 | get_pipeline_runs | state/orchestrator.db | h7,h8 |  | task_runs states {'failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); ingest_scans=failed (BinderException: Binder E |
| ev_006 | query_logs | logs/orchestrator.jsonl | h7,h8 |  | 41 log lines matched (levels {'ERROR': 28, 'WARN': 13}); 20:55:04 ERROR orchestrator/mart_delivery_sla: [2026-12-22T20:55:04.638Z] {taskinstance.py:1946} ERROR - Task failed with exception: Bin…; 20:5 |
| ev_007 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- none identified

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 17029 in / 1679 out; LLM calls 7; tool calls 7; writes blocked 0
