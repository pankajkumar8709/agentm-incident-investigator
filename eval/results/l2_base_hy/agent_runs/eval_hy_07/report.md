# Incident report eval_hy_07

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.83

## Root cause

A config change (commit 5f770214) reduced the Composer worker’s ephemeral disk size to 0.116 MB, causing the ingest_scans task to exceed the available space and fail

Component: `composer_worker_ephemeral_disk (connections.yaml)`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.94
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says app_code_defect', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['git:config', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_004', 'ev_006', 'ev_007']
- scoring_evidence: ['ev_004', 'ev_006', 'ev_007']
- unresolved_contradictions: []

## Causal chain

1. Trigger: config repository commit 5f770214 at 2026-12-25T16:25:56 changed connections.yaml to set composer_worker.ephemeral_disk_mb to 0.116 MB  
   evidence: ev_006, ev_007
2. Mechanism: The Composer worker reads the updated config on the next DAG run, allocating only 0.116 MB of temporary disk space for tasks  
   evidence: ev_007
3. Symptom: ingest_scans task raised IngestError: OSError [Errno 28] No space left on device after using 0.20 MB of the 0.116 MB disk  
   evidence: ev_004
4. Alert: Monitoring system emitted task_failure alert alr_0001 for ingest_scans at 2026-12-25T16:42:38  
   evidence: ev_001

## Timeline

- `2026-12-25T16:25:56Z` Config commit 5f770214 reduces Composer worker ephemeral disk size to 0.116 MB (ev_006, ev_007)
- `2026-12-25T16:41:35Z` ingest_scans task logs error: No space left on device (ev_004)
- `2026-12-25T16:42:38Z` Alert alr_0001 generated for ingest_scans task failure (ev_001)

## Blast radius

- Affected: composer_worker_ephemeral_disk, ingest_scans
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.83 | A recent config change reduced the Composer worker's temporary disk size to 0.116 MB, causing the ingest_scans task to fail with a disk‑full error. | ev_004, ev_006, ev_007 |
| h2 | open | 0.00 | The ingest_scans task failed because the upstream source batch was empty, leading to a crash during processing. |  |
| h3 | open | 0.00 | A transient GCP service quota exhaustion caused the task to error out with a disk‑full message. |  |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 81, 'failed': 2, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 16:41:35 ERROR orchestrator/ingest_scans: [2026-12-25T16:41:35.780Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 16:41:36 ERR |
| ev_005 | git_log | git:repos/code |  |  | 6 commits in code: 7ad4f21b 2026-12-16T16:25:30 ingestion: fail fast when the worker ephemeral disk is full [ingestion/common.py]; 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag. |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: 5f770214 2026-12-25T16:25:56 connections: size Composer worker ephemeral disk for the sandbox envi… [connections.yaml]; a890011f 2026-12-22T10:33:35 README: describe config files  |
| ev_007 | git_diff | git:repos/config | h1 |  | diff 5f77021475 (2 changed lines): +  composer_worker: / +    ephemeral_disk_mb: 0.116 |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 967 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-inge |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_scans: upstream=[] downstream=['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 2 similar past incidents: Ingestion crash on empty batch; scan_events load failing after upstream column rename |
| ev_013 | get_lineage | lineage.json |  |  | composer_worker_ephemeral_disk: upstream=[] downstream=[] |
| ev_014 | get_lineage | lineage.json |  |  | composer_worker_ephemeral_disk (connections.yaml): upstream=[] downstream=[] |

## Missing evidence

- Verification that the Composer worker runtime actually applied the new ephemeral_disk_mb value (e.g., a config‑load audit log)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (SECRET_VALUEx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 10423 in / 3545 out; LLM calls 3; tool calls 14; writes blocked 0
