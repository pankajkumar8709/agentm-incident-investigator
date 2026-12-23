# Incident report eval_dq_null_service_level

- **Alert:** `alr_0002`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `data_quality` / `medium`
- **Confidence:** 0.00

## Root cause

_none established_

Component: `unknown`

### Confidence breakdown

- independent_sources: 0.0
- directness: 0.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.0
- gating_factor: 0.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_004']
- scoring_evidence: []
- unresolved_contradictions: []

## Causal chain

1. Metric dq_null_rate for staging.shipments.service_level breached its 1.0% threshold (21.8%).  
   evidence: ev_001, ev_002
2. Alert alr_0002 was generated for the breach.  
   evidence: ev_001

## Timeline

- `2026-12-22T20:00:00Z` Checked ingest component logs (20:00‑22:00 UTC); no ERROR entries found (ev_005)
- `2026-12-22T20:00:00Z` Checked code repository for ingest changes (20:00‑22:00 UTC); no commits found (ev_006)
- `2026-12-22T20:40:48.927Z` Monitoring window start for null‑rate check (ev_001)
- `2026-12-22T21:10:48.927Z` Alert alr_0002 fired due to high null rate (ev_001)

## Blast radius

- Affected: staging.shipments
- Upstream: raw.shipments, ingest_shipments
- Downstream: marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.00 | A source batch for staging.shipments arrived with a high proportion of nulls in the service_level column, causing the dq_null_rate metric to spike. | ev_001, ev_002, ev_004 |
| h2 | open | 0.00 | An upstream producer began emitting nulls for the service_level field, leading to a sustained increase in null rate. | ev_001, ev_002, ev_004 |
| h3 | open | 0.00 | Duplicate or late-arriving records with null service_level values distorted the null rate metric. | ev_001, ev_002, ev_004 |
| h4 | open | 0.00 | A recent code commit introduced a defect in the ingestion pipeline that mis-parsed the service_level field, resulting in nulls. | ev_001, ev_002 |
| h5 | open | 0.00 | The alert is a false positive caused by noisy thresholding during a planned maintenance window, not an actual data quality issue. | ev_003 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3,h4 |  | alert alr_0002: check=dq_null_rate labels={'table': 'staging.shipments', 'column': 'service_level'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1,h2,h3,h4 |  | dq_null_rate: window peak 0.2179 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl | h5 |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl | h1,h2,h3 |  | 4 similar past incidents: Null customer_id spike; New nullable column broke strict INSERT; Timestamp parsing bug in staging |
| ev_005 | query_logs | logs/ingest.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_006 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_007 | get_lineage | lineage.json |  |  | staging.shipments: upstream=['raw.shipments', 'ingest_shipments'] downstream=['marts.delivery_sla', 'marts.revenue_daily'] |
| ev_008 | get_lineage | lineage.json |  |  | staging.shipments.service_level: upstream=[] downstream=[] |

## Missing evidence

- Query raw.shipments.service_level null rate during the alert window to confirm source‑data issue
- Upstream producer logs for null values during the same period
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']
- playbook key evidence not confirmed: data-level evidence (query result) showing the anomaly
- playbook key evidence not confirmed: onset aligned with a batch/load run
- playbook key evidence not confirmed: no code or config change in the window

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (CARD_NUMBERx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14296 in / 3909 out; LLM calls 6; tool calls 8; writes blocked 0
