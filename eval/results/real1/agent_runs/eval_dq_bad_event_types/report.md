# Incident report eval_dq_bad_event_types

- **Alert:** `alr_0004`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `data_quality` / `low`
- **Confidence:** 0.00

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A source batch loaded into staging.scan_events contained 70 rows with event_type values outside the accepted set, causing the dq_tests data‑quality task to fail.

Component: `staging.scan_events`

### Confidence breakdown

- independent_sources: 0.0
- directness: 0.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 1.0
- llm_self_assessment: 0.45
- gating_factor: 0.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['abstained: confidence 0.0 < 0.35']
- independent_source_families: []
- supporting_evidence: ['ev_001']
- scoring_evidence: []
- unresolved_contradictions: []

## Causal chain

1. Trigger: source batch for staging.scan_events arrived with rows having unexpected event_type values  
   evidence: ev_001
2. Mechanism: the batch was loaded into staging.scan_events and the dq_tests task evaluated the accepted_values test  
   evidence: ev_001
3. Symptom: dq_tests reported a DataTestFailure with 70 rows outside the expected set  
   evidence: ev_001
4. Alert: monitoring system emitted alr_0004 indicating task_failure for dq_tests  
   evidence: ev_001

## Timeline

- `2026-12-22T22:59:58.984Z` Alert alr_0004 generated for dq_tests failure (ev_001)

## Blast radius

- Affected: staging.scan_events, dq_tests
- Upstream: raw.scan_events, ingest_scans
- Downstream: marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.00 | A source batch for staging.scan_events arrived with 70 rows containing event_type values outside the accepted set, causing the dq_tests task to fail. | ev_001 |
| h2 | open | 0.00 | An upstream producer started emitting new event_type values that are not in the accepted set, leading to the dq_tests failure. | ev_001 |
| h3 | open | 0.00 | Duplicate or late-arriving records in staging.scan_events caused the dq_tests to detect unexpected values. | ev_001 |
| h4 | open | 0.00 | The dq_tests task failed due to a transient runtime error unrelated to data quality, such as a temporary library crash. |  |
| h5 | refuted | 0.00 | The alert is a false alarm triggered by a scheduled maintenance window that temporarily disabled dq_tests, causing a false failure report. | ev_002, ev_003 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3 |  | alert alr_0004: check=task_failure labels={'task': 'dq_tests', 'dag': 'logistics_daily'}; 3 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  | h5 | task_failure: window peak 0 vs baseline mean 0.5 (sd 0.5), z=-1.0; within_normal_range; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl | h5 |  | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  |  | No similar past incidents. |
| ev_005 | git_log | git:repos/code |  |  | 0 commits in code:  |
| ev_006 | get_config_history | git:repos/config |  |  | 0 config commits:  |
| ev_007 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_008 | get_lineage | lineage.json |  |  | staging.scan_events: upstream=['raw.scan_events', 'ingest_scans'] downstream=['marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- Query result showing the 70 offending rows in staging.scan_events
- Source batch ingestion logs confirming the presence of unexpected event_type values
- Upstream producer change logs that might have introduced new event_type values
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5']
- playbook key evidence not confirmed: data-level evidence (query result) showing the anomaly
- playbook key evidence not confirmed: onset aligned with a batch/load run
- playbook key evidence not confirmed: no code or config change in the window

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13543 in / 3494 out; LLM calls 6; tool calls 8; writes blocked 0
