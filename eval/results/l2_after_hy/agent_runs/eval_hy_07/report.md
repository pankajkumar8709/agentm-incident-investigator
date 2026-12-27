# Incident report eval_hy_07

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.70

## Root cause

A config change reduced the Composer worker's ephemeral disk size to 0.116 MB, causing the ingest_scans task to exhaust disk space and fail

Component: `connections.yaml composer_worker.ephemeral_disk_mb`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.95
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['hint_disagreement<=0.7']
- independent_source_families: ['git:config', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_004', 'ev_006', 'ev_008']
- scoring_evidence: ['ev_004', 'ev_006', 'ev_008']
- unresolved_contradictions: []

## Causal chain

1. trigger: config commit 66785f46 (2026-12-25T18:18:45) changed composer_worker.ephemeral_disk_mb to 0.116 MB  
   evidence: ev_008
2. mechanism: the Composer worker reads the updated connections.yaml on the next DAG run, applying the smaller disk quota  
   evidence: ev_006
3. symptom: ingest_scans task raised IngestError: OSError [Errno 28] No space left on device  
   evidence: ev_004
4. alert: monitoring emitted task_failure alert alr_0001 for ingest_scans  
   evidence: ev_001

## Timeline

- `2026-12-25T18:18:45Z` config commit reduced ephemeral_disk_mb to 0.116 MB (ev_008)
- `2026-12-25T18:34:30Z` ingest_scans task failed with No space left on device (ev_004)
- `2026-12-25T18:35:08Z` task_failure alert alr_0001 generated (ev_001)

## Blast radius

- Affected: connections.yaml, ingest_scans
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.70 | A recent config change reduced the Composer worker's temporary disk size to 0.116 MB, causing the ingest_scans task to fail with a no‑space error. | ev_004, ev_006, ev_008 |
| h2 | open | 0.00 | The ingest_scans task failed because an upstream dependency (stg_scan_events) failed, leading to a downstream error. |  |
| h3 | open | 0.00 | The failure was caused by a partner API rate limit, resulting in a timeout and subsequent task failure. |  |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 81, 'failed': 2, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 9 log lines matched (levels {'ERROR': 4, 'WARN': 5}); 18:34:30 ERROR orchestrator/ingest_scans: [2026-12-25T18:34:30.588Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 18:34:31 ERR |
| ev_005 | git_log | git:repos/code |  |  | 6 commits in code: 266b715c 2026-12-16T18:18:22 ingestion: fail fast when the worker ephemeral disk is full [ingestion/common.py]; 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag. |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: 66785f46 2026-12-25T18:18:45 connections: size Composer worker ephemeral disk for the sandbox envi… [connections.yaml]; 8c976b49 2026-12-22T12:23:18 README: describe config files  |
| ev_007 | git_diff | git:repos/code |  |  | diff 68530b4656 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_008 | git_diff | git:repos/config | h1 |  | diff 66785f46a0 (2 changed lines): +  composer_worker: / +    ephemeral_disk_mb: 0.116 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 967 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_015 | get_lineage | lineage.json |  |  | connections.yaml composer_worker.ephemeral_disk_mb: upstream=[] downstream=[] |

## Missing evidence

- Direct evidence that the Composer runtime reads the updated connections.yaml value before the failing run (e.g., a config‑load log line)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (SECRET_VALUEx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11328 in / 3684 out; LLM calls 3; tool calls 15; writes blocked 0
