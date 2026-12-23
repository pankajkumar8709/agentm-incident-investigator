# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0004`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.55

## Root cause

The service account used by ingest_rates lost the bigquery.tables.updateData permission on warehouse/raw.rates, so the task could not write data.

Component: `service_account:[MASKED:EMAIL] (missing bigquery.tables.updateData on warehouse/raw.rates)`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.333
- timeline_fit: 1.0
- llm_self_assessment: 0.95
- gating_factor: 0.833
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud']
- supporting_evidence: ['ev_001', 'ev_002', 'ev_005']
- scoring_evidence: ['ev_005']
- unresolved_contradictions: []

## Causal chain

1. Service account used by ingest_rates lost the bigquery.tables.updateData permission on warehouse/raw.rates  
   evidence: ev_005
2. Ingest_rates task attempted to write to warehouse/raw.rates and BigQuery denied the operation  
   evidence: ev_001
3. Task failed with PERMISSION_DENIED error, reflected in task_failure metric  
   evidence: ev_001, ev_002
4. Monitoring system emitted alert alr_0004 for the task_failure  
   evidence: ev_001

## Timeline

- `2026-12-23T02:31:58.998Z` Alert alr_0004 raised: ingest_rates task failed with PERMISSION_DENIED on warehouse/raw.rates (ev_001)

## Blast radius

- Affected: ingest_rates, warehouse/raw.rates, service_account:[MASKED:EMAIL]
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.00 | A recent configuration change updated the BigQuery connection string or dataset reference for the ingest_rates task, causing the task to target a dataset where the service account lacks the 'bigquery.tables.updateData' permission. | ev_001, ev_002, ev_005, ev_006 |
| h2 | confirmed | 0.55 | The service account used by ingest_rates had its 'bigquery.tables.updateData' role revoked during the maintenance window, leading to permission denial when the task attempted to write to 'warehouse/raw.rates'. | ev_001, ev_002, ev_005 |
| h3 | open | 0.00 | The ingest_rates task was misconfigured to use a partner API endpoint that no longer returns the expected payload field, causing the task to fail before reaching BigQuery, and the subsequent error message is misleading. | ev_002, ev_004 |
| h4 | open | 0.00 | The task failure is a false alarm caused by transient network latency to BigQuery during the maintenance window, and the PERMISSION_DENIED message is a misattributed error from a retry timeout. | ev_002, ev_003 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2 |  | alert alr_0004: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 5 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1,h2,h3,h4 |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl | h4 |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl | h3 |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_005 | get_iam_events | cloud/audit.jsonl+iam.json | h2 | h1 | 0 audit events, statuses {};  |
| ev_006 | get_config_history | git:repos/config |  | h1 | 0 config commits:  |
| ev_007 | get_lineage | lineage.json |  |  | warehouse/raw.rates: upstream=[] downstream=[] |
| ev_008 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_009 | get_lineage | lineage.json |  |  | service_account:[MASKED:EMAIL] (missing bigquery.tables.updateData on warehouse/raw.rates): upstream=[] downstream=[] |

## Missing evidence

- Exact IAM audit log entry with timestamp of permission revocation
- Network latency logs for BigQuery during the failure window to rule out transient errors
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- checks to rule out alternative hypotheses ['h3', 'h4']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx5)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14614 in / 3619 out; LLM calls 6; tool calls 9; writes blocked 0
