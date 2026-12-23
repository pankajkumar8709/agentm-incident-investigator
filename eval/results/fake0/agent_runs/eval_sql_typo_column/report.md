# Incident report eval_sql_typo_column

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `schema_contract` / `high`
- **Confidence:** 0.00

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name.

Component: `mart_delivery_sla`

### Confidence breakdown

- independent_sources: 0.0
- directness: 0.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 0.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['abstained: confidence 0.0 < 0.35']
- independent_source_families: []
- supporting_evidence: ['ev_001', 'ev_004', 'ev_005', 'ev_006']
- scoring_evidence: []
- unresolved_contradictions: []

## Causal chain

1. search_past_incidents: 1 similar past incidents: Mart build failing after model refactor  
   evidence: ev_004
2. git_log: 15 commits in code: c8a0fedf 2026-12-22T20:36:56 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; b1ddd0d7 2026-12-22T16:53:37 dag: back to 120s timeout  
   evidence: ev_006
3. query_logs: 8 log lines matched (levels {'ERROR': 8}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 2  
   evidence: ev_005
4. get_alert_context: alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 0 related alerts  
   evidence: ev_001

## Timeline

- `2026-06-30T09:13:03.292Z` 1 similar past incidents: Mart build failing after model refactor (ev_004)
- `2026-12-22T20:36:56Z` 15 commits in code: c8a0fedf 2026-12-22T20:36:56 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla. (ev_006)
- `2026-12-22T20:54:58.598Z` 8 log lines matched (levels {'ERROR': 8}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: B (ev_005)
- `2026-12-22T20:55:54.716Z` alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 0 related alerts (ev_001)

## Blast radius

- Affected: n/a
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_001, ev_005, ev_006 |
| h2 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_001, ev_005 |
| h3 | open | 0.45 | A library/runtime change altered behavior of unchanged code. | ev_001, ev_005, ev_006 |
| h4 | open | 0.00 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. | ev_001, ev_004, ev_005, ev_006 |
| h5 | confirmed | 0.70 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. | ev_001, ev_004, ev_005 |
| h6 | open | 0.45 | The consumer SQL/config was changed to reference a column that never existed in the source. | ev_001, ev_004, ev_005, ev_006 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3,h4,h5,h6 |  | alert alr_0001: check=task_failure labels={'task': 'mart_delivery_sla', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=0); cannot judge abnormality. |
| ev_003 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl | h4,h5,h6 |  | 1 similar past incidents: Mart build failing after model refactor |
| ev_005 | query_logs | logs/*.jsonl | h1,h2,h3,h4,h5,h6 |  | 8 log lines matched (levels {'ERROR': 8}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 20:55:04 ERROR orches |
| ev_006 | git_log | git:repos/code | h1,h3,h4,h6 |  | 15 commits in code: c8a0fedf 2026-12-22T20:36:56 refactor: tidy sla mart column aliases [models/marts/mart_delivery_sla.sql]; b1ddd0d7 2026-12-22T16:53:37 dag: back to 120s timeout [pipeline/dag.py];  |
| ev_007 | git_diff | git:repos/code |  |  | diff c8a0fedf20 (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_008 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |

## Missing evidence

- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h1', 'h3', 'h6']
- investigation budget was exhausted before all checks completed
- playbook key evidence not confirmed: exception text with location
- playbook key evidence not confirmed: commit diff touching that location
- playbook key evidence not confirmed: last successful run before the commit

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 16741 in / 1931 out; LLM calls 7; tool calls 8; writes blocked 0
