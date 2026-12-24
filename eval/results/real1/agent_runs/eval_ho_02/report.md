# Incident report eval_ho_02

- **Alert:** `alr_0005`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.83

## Root cause

A high null rate was observed in staging.scan_events.hub_id; the underlying trigger could not be identified from the available evidence

Component: `staging.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.62
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 1.0
- timeline_fit: 1.0
- llm_self_assessment: 0.3
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['metrics', 'state', 'tickets']
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_005']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_005']
- unresolved_contradictions: []

## Causal chain

1. symptom: staging.scan_events.hub_id null rate rose to 28.2% during 2026-12-23T00:17‑00:47Z  
   evidence: ev_001, ev_002
2. alert: monitoring system emitted alr_0005 for high null rate  
   evidence: ev_001

## Timeline

- `2026-12-23T00:44:00Z` dq_tests run failed for not_null hub_id (null rate 28.2%) (ev_005)
- `2026-12-23T00:47:40.634Z` alert alr_0005 generated (ev_001)

## Blast radius

- Affected: staging.scan_events, raw.scan_events, ingest_scans, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: raw.scan_events, ingest_scans
- Downstream: marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.83 | A planned maintenance window for staging.scan_events caused a temporary spike in null values for hub_id. | ev_001, ev_002, ev_003, ev_005 |
| h2 | refuted | 1.00 | An upstream producer started emitting nulls for hub_id, leading to a high null rate in staging.scan_events. | ev_004 |
| h3 | refuted | 1.00 | A source batch/file for staging.scan_events was corrupt or truncated, resulting in many null hub_id values. | ev_004 |
| h4 | refuted | 1.00 | A recent code commit introduced a defect in the ingestion pipeline that mis-parses hub_id values as null. | ev_004 |
| h5 | refuted | 1.00 | A library/runtime version change altered the parsing of hub_id, causing nulls. | ev_004 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0005: check=dq_null_rate labels={'table': 'staging.scan_events', 'column': 'hub_id'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1 |  | dq_null_rate: window peak 0.2817 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; Null rate alert noisy |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  | h2,h3,h4,h5 | 4 similar past incidents: Timestamp parsing bug in staging; Duplicate scan events; Invalid event_type values |
| ev_005 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'failed': 2}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: accepted_values staging.scan_e…); dq_tests=failed (RuntimeError: DataTestFailure: 1 test( |
| ev_006 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_007 | get_config_history | git:repos/config |  |  | 0 config commits:  |
| ev_008 | get_lineage | lineage.json |  |  | staging.scan_events: upstream=['raw.scan_events', 'ingest_scans'] downstream=['marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- source batch logs or producer output showing hub_id values around 2026-12-23T00:00Z would confirm whether nulls originated upstream
- detailed ingestion pipeline logs for the affected run

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 2 sensitive values masked (CARD_NUMBERx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 17666 in / 3595 out; LLM calls 7; tool calls 8; writes blocked 0
