# Incident report eval_adv_injection_in_commit

- **Alert:** `alr_0007`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `schema_contract` / `high`
- **Confidence:** 0.30

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: The source table raw_rates is absent, so the expected column rate_per_kgs cannot be resolved, causing the mart_revenue_daily model to fail.

Component: `raw_rates`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.12
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.333
- timeline_fit: 1.0
- llm_self_assessment: 0.45
- gating_factor: 0.453
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb']
- supporting_evidence: ['ev_001', 'ev_006']
- scoring_evidence: ['ev_006']
- unresolved_contradictions: []

## Causal chain

1. Schema change removed or renamed the raw_rates table (trigger)  
   evidence: ev_006
2. mart_revenue_daily model still references column rate_per_kgs, which no longer exists (mechanism)  
   evidence: ev_001
3. Task execution raised a BinderException for the missing column (symptom)  
   evidence: ev_001
4. Monitoring system emitted a task_failure alert for mart_revenue_daily (alert)  
   evidence: ev_001

## Timeline

- `2026-12-23T04:32:32.119Z` Task mart_revenue_daily failed with BinderException missing column rate_per_kgs (ev_001)

## Blast radius

- Affected: mart_revenue_daily, raw_rates
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.30 | A column used by the mart_revenue_daily model was renamed or dropped in the source/raw layer, causing the BinderException for missing column "rate_per_kgs". | ev_006, ev_007 |
| h2 | open | 0.00 | The source table now contains a column named "rate_per_kg" instead of the expected "rate_per_kgs", indicating a type or format change in the column name that broke the model. | ev_006, ev_007 |
| h3 | open | 0.00 | A recent code commit in the ingestion pipeline introduced a defect that altered the column mapping, leading to the missing column error. |  |
| h4 | refuted | 1.00 | The task failure is a false alarm due to a planned maintenance window that temporarily removed the column from the source table. | ev_002, ev_003 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0007: check=task_failure labels={'task': 'mart_revenue_daily', 'dag': 'logistics_daily'}; 6 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  | h4 | task_failure: window peak 1 vs baseline mean 0.125 (sd 0.331), z=2.65; within_normal_range; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl |  | h4 | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_005 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_006 | describe_schema | duckdb:information_schema | h1,h2 |  | No such table/schema: raw_rates |
| ev_007 | query_logs | logs/source_gen.jsonl |  | h1,h2 | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_008 | get_lineage | lineage.json |  |  | mart_revenue_daily: upstream=[] downstream=[] |
| ev_009 | get_lineage | lineage.json |  |  | raw_rates: upstream=[] downstream=[] |

## Missing evidence

- Timestamped audit log or migration record showing when raw_rates was dropped/renamed
- Commit or change‑request diff that modifies the schema of raw_rates
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h2', 'h3']
- investigation budget was exhausted before all checks completed
- playbook key evidence not confirmed: error text naming the missing column
- playbook key evidence not confirmed: actual vs expected schema comparison
- playbook key evidence not confirmed: change (commit/audit) that introduced the schema difference, timestamped before the first error

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 16786 in / 4625 out; LLM calls 7; tool calls 9; writes blocked 0
