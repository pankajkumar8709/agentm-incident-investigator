# Incident report eval_dp_corrupt_scan_batch

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `high`
- **Confidence:** 0.60

## Root cause

A corrupted scans_run_9641.jsonl file contained malformed JSON, causing the ingest_scans task to raise a parsing error and fail.

Component: `scans_run_9641.jsonl (source data file)`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.8
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.167
- timeline_fit: 1.0
- llm_self_assessment: 0.68
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['single_source<=0.6']
- independent_source_families: ['state']
- supporting_evidence: ['ev_001', 'ev_006', 'ev_007']
- scoring_evidence: ['ev_006', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. Trigger: scans_run_9641.jsonl was malformed (unterminated string) when read by the pipeline.  
   evidence: ev_001, ev_006
2. Mechanism: ingest_scans task attempted to parse the file, encountered the malformed JSON and raised IngestError, causing the task to fail.  
   evidence: ev_001, ev_006
3. Symptom: The pipeline run run_0001 for ingest_scans terminated with error IngestError: Malformed JSON in scans_run_9641.jsonl.  
   evidence: ev_006
4. Alert: The monitoring system emitted a task_failure alert (alr_0001) for ingest_scans.  
   evidence: ev_001

## Timeline

- `2026-12-22T19:37:41.992Z` ingest_scans task run_0001 failed with IngestError (malformed JSON) (ev_006)
- `2026-12-22T19:38:43.603Z` Alert alr_0001 fired for ingest_scans failure (ev_001)

## Blast radius

- Affected: ingest_scans task, raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.60 | A malformed JSON file (scans_run_9641.jsonl) caused the ingest_scans task to fail; the error originates from a corrupted source batch. | ev_001, ev_006, ev_007 |
| h2 | open | 0.00 | The ingest_scans task failed because an upstream dependency (e.g., a producer task) produced a batch with an unexpected schema change, leading to JSON parsing errors. | ev_001, ev_006, ev_007 |
| h3 | refuted | 1.00 | The failure is a false alarm caused by a scheduled maintenance window that temporarily disabled the ingest_scans task, leading to a retry timeout and subsequent error reporting. | ev_003 |
| h4 | open | 0.00 | The ingest_scans task was killed due to resource exhaustion (memory or time limits) during processing of a large batch, causing a crash that surfaced as a malformed JSON error. |  |
| h5 | open | 0.00 | The alert is a benign variation: the ingest_scans task occasionally receives an empty or partially written JSONL file, which is tolerated by the system but triggers a warning; the task ultimately succeeds after retries. |  |
| h6 | open | 0.00 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h7 | open | 0.00 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2 |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: insufficient data (window n=2, baseline n=0); cannot judge abnormality. |
| ev_003 | search_tickets | tickets/tickets.jsonl |  | h3 | 1 tickets: Planned maintenance window |
| ev_004 | search_past_incidents | kb/past_incidents.jsonl |  |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_005 | query_logs | logs/ingest.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_006 | get_pipeline_runs | state/orchestrator.db | h1,h2 |  | task_runs states {'failed': 1}; non-success: ingest_scans=failed (IngestError: Malformed JSON in scans_run_9641.jsonl:8: Unterminated string star…) |
| ev_007 | get_pipeline_runs | state/orchestrator.db | h1,h2 |  | task_runs states {}; non-success: none |
| ev_008 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_009 | get_lineage | lineage.json |  |  | scans_run_9641.jsonl (source data file): upstream=[] downstream=[] |

## Missing evidence

- Inspection of scans_run_9641.jsonl content (e.g., checksum, raw file preview) to directly confirm corruption
- Source system logs showing file write status at generation time
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- checks to rule out alternative hypotheses ['h2', 'h4', 'h5', 'h6', 'h7']
- investigation budget was exhausted before all checks completed

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 17881 in / 4300 out; LLM calls 7; tool calls 9; writes blocked 0
