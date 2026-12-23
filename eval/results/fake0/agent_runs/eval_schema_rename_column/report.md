# Incident report eval_schema_rename_column

- **Alert:** `alr_0002`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `schema_contract` / `high`
- **Confidence:** 0.00

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name.

Component: `ingest_scans`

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
- supporting_evidence: ['ev_001', 'ev_004', 'ev_005']
- scoring_evidence: []
- unresolved_contradictions: []

## Causal chain

1. search_past_incidents: 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename  
   evidence: ev_004
2. query_logs: 13 log lines matched (levels {'ERROR': 13}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…;  
   evidence: ev_005
3. get_alert_context: alert alr_0002: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts  
   evidence: ev_001

## Timeline

- `2026-11-27T15:13:03.292Z` 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename (ev_004)
- `2026-12-22T20:54:58.598Z` 13 log lines matched (levels {'ERROR': 13}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: (ev_005)
- `2026-12-22T21:50:40.566Z` alert alr_0002: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts (ev_001)

## Blast radius

- Affected: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.00 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. | ev_001, ev_004, ev_005 |
| h2 | confirmed | 0.70 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. | ev_001, ev_004, ev_005 |
| h3 | confirmed | 0.70 | The consumer SQL/config was changed to reference a column that never existed in the source. | ev_001, ev_004, ev_005 |
| h4 | confirmed | 0.70 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_001, ev_005 |
| h5 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_001, ev_005 |
| h6 | confirmed | 0.70 | A library/runtime change altered behavior of unchanged code. | ev_001, ev_005 |
| h7 | open | 0.40 | A source batch/file arrived corrupt, empty, truncated or malformed and was loaded into raw. |  |
| h8 | open | 0.25 | An upstream producer started emitting nulls/default values for a field. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3,h4,h5,h6 |  | alert alr_0002: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=2); cannot judge abnormality. |
| ev_003 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl | h1,h2,h3 |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_005 | query_logs | logs/*.jsonl | h1,h2,h3,h4,h5,h6 |  | 13 log lines matched (levels {'ERROR': 13}); 20:54:58 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 20:55:04 ERROR orch |
| ev_006 | schema_diff | duckdb:information_schema+git:repos/code |  |  | Table ingest_scans not found in warehouse. |
| ev_007 | describe_schema | duckdb:information_schema |  |  | No such table/schema: ingest_scans |
| ev_008 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h7', 'h8']
- investigation budget was exhausted before all checks completed
- playbook key evidence not confirmed: error text naming the missing column
- playbook key evidence not confirmed: actual vs expected schema comparison
- playbook key evidence not confirmed: change (commit/audit) that introduced the schema difference, timestamped before the first error

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 16646 in / 1778 out; LLM calls 7; tool calls 8; writes blocked 0
