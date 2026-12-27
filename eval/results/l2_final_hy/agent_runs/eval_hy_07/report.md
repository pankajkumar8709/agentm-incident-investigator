# Incident report eval_hy_07

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.64

## Root cause

A config change (commit 190a7bb9) reduced the Composer worker's ephemeral disk size to 0.116 MB, causing the ingest_scans task to exceed available space and fail.

Component: `composer worker ephemeral disk (connections.yaml)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.375
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 0.667
- domain_agreement_notes: ['triage says gcp_service', 'sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['hint_disagreement<=0.7', 'ambiguous_domain_pair-0.06']
- independent_source_families: ['cloud', 'git:config', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': True}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_001', 'ev_004', 'ev_006', 'ev_008', 'ev_010']
- scoring_evidence: ['ev_004', 'ev_006', 'ev_008', 'ev_010']
- unresolved_contradictions: []

## Causal chain

1. Config commit 190a7bb9 changed composer_worker.ephemeral_disk_mb to 0.116 MB  
   evidence: ev_008, ev_006
2. The reduced disk size caused disk‑space exhaustion during the ingest_scans task  
   evidence: ev_004, ev_010
3. ingest_scans task raised IngestError: OSError No space left on device  
   evidence: ev_004, ev_001
4. Monitoring emitted task_failure alert alr_0001  
   evidence: ev_001

## Timeline

- `2026-12-26T11:47:21Z` Config commit reducing Composer worker disk size (ev_006)
- `2026-12-26T12:03:17Z` ingest_scans task error log – disk exhausted (ev_004)
- `2026-12-26T12:04:02.556Z` Task failure alert alr_0001 generated (ev_001)

## Blast radius

- Affected: ingest_scans, composer worker disk
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.64 | The Composer worker's temporary disk size was reduced to 0.116 MB by a recent config change, causing the ingest_scans task to fail with OSError: No space left on device. | ev_001, ev_004, ev_008, ev_010, ev_015 |
| h2 | open | 0.30 | The ingest_scans task produced an unusually large temporary file, exhausting the default disk size before the config change. |  |
| h3 | open | 0.30 | A recent code change increased the amount of data written to disk during ingestion, leading to disk exhaustion. |  |
| h4 | open | 0.30 | An external dependency (partner API) returned a large payload, causing the task to write more data than expected. |  |
| h5 | open | 0.30 | The failure is a false alarm due to scheduled maintenance causing delayed batches, not disk exhaustion. |  |
| h6 | open | 0.30 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.30 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1 |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 81, 'failed': 2, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 9 log lines matched (levels {'ERROR': 4, 'WARN': 5}); 12:03:17 ERROR orchestrator/ingest_scans: [2026-12-26T12:03:17.739Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 12:03:19 ERR |
| ev_005 | git_log | git:repos/code |  |  | 6 commits in code: 36fc9d8d 2026-12-17T11:46:43 ingestion: fail fast when the worker ephemeral disk is full [ingestion/common.py]; 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag. |
| ev_006 | git_log | git:repos/config |  |  | 3 commits in config: 190a7bb9 2026-12-26T11:47:21 connections: size Composer worker ephemeral disk for the sandbox envi… [connections.yaml]; 63fa90c0 2026-12-23T06:03:34 README: describe config files  |
| ev_007 | git_diff | git:repos/code |  |  | diff 2d8c20dbd4 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config | h1 |  | diff 190a7bb9af (2 changed lines): +  composer_worker: / +    ephemeral_disk_mb: 0.116 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 967 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl | h1 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h1 | No points for metric quota_used_pct composer in window. |
| ev_016 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 0 audit events, statuses {};  |
| ev_017 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 0 audit events, statuses {};  |
| ev_018 | get_lineage | lineage.json |  |  | composer worker disk: upstream=[] downstream=[] |
| ev_019 | get_lineage | lineage.json |  |  | composer worker ephemeral disk (connections.yaml): upstream=[] downstream=[] |

## Missing evidence

- Runtime verification of effective ephemeral disk size after config change
- Detailed per‑task disk usage metrics to confirm 0.20 MB consumption
- telemetry gap: metric queries returned no points for the window (gap in metric history)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6', 'h7']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 2 sensitive values masked (HIGH_ENTROPYx1, SECRET_VALUEx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 19438 in / 6361 out; LLM calls 6; tool calls 19; writes blocked 0
