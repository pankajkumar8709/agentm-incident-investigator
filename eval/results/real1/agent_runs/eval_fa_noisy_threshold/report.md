# Incident report eval_fa_noisy_threshold

- **Alert:** `alr_0008`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `data_pipeline` / `low`
- **Confidence:** 0.29

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: The alert was a false alarm; raw.scan_events freshness lag of 57 minutes falls within normal variation and no underlying pipeline failure occurred.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.12
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.167
- timeline_fit: 1.0
- llm_self_assessment: 0.95
- gating_factor: 0.453
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['abstained: confidence 0.29 < 0.35']
- independent_source_families: ['metrics']
- supporting_evidence: ['ev_001', 'ev_002']
- scoring_evidence: ['ev_002']
- unresolved_contradictions: []

## Causal chain

1. Normal variation in raw.scan_events freshness kept lag at 57 minutes, well within baseline (ev_002)  
   evidence: ev_002
2. The freshness monitor evaluated the metric and found it below the alert threshold (ev_001)  
   evidence: ev_001
3. The monitor generated an alert for stale data despite the lag being acceptable (ev_001)  
   evidence: ev_001
4. Alert alr_0008 was emitted (ev_001)  
   evidence: ev_001

## Timeline

- `2026-12-23T06:17:46.086Z` Alert alr_0008 fired for raw.scan_events freshness lag (ev_001)

## Blast radius

- Affected: raw.scan_events
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.29 | The alert is a false alarm due to normal variation in data freshness for raw.scan_events, with no underlying failure. | ev_001, ev_002 |
| h2 | refuted | 1.00 | A planned maintenance window for raw.scan_events caused a temporary delay in data ingestion, leading to the observed freshness lag. | ev_002, ev_003 |
| h3 | open | 0.00 | An upstream task failure (e.g., column rename or load failure) caused raw.scan_events to miss its scheduled load, resulting in stale data. | ev_004 |
| h4 | open | 0.00 | A resource exhaustion event (e.g., memory or quota limit) caused the raw.scan_events load to be killed or delayed, leading to staleness. | ev_004 |
| h5 | open | 0.00 | A misconfiguration in the schedule or dependency order caused raw.scan_events to run late or not at all. | ev_004 |
| h6 | open | 0.00 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h7 | open | 0.00 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0008: check=freshness labels={'table': 'raw.scan_events'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1 | h2 | freshness_seconds: window peak 192.2 vs baseline mean 533.1 (sd 517), z=-0.66; within_normal_range; similar to 24h earlier: False |
| ev_003 | search_tickets | tickets/tickets.jsonl |  | h2 | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  | h3,h4,h5 | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_005 | get_config_history | git:repos/config |  |  | 6 config commits: 3dfcbf7f 2026-12-19T15:41:08 README: describe config files; 9c27bced 2026-12-13T02:37:23 Alerting: final thresholds after SRE review; dc270046 2026-12-06T15:41:38 Quota: raise querie |
| ev_006 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |

## Missing evidence

- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- checks to rule out alternative hypotheses ['h3', 'h4', 'h5', 'h6', 'h7']
- playbook key evidence not confirmed: earliest failed task run with error text
- playbook key evidence not confirmed: timeline showing the first failure precedes the alert

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11430 in / 2513 out; LLM calls 5; tool calls 6; writes blocked 0
