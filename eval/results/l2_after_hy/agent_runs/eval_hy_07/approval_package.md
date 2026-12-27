# Approval package pkg_eval_hy_07_1

## Decision needed

Approve 1 proposed step(s): Revert the config change (commit 66785f46) that set composer_worker.ephemeral_disk_mb to 0.116 MB, restoring the original disk size for Composer workers and preventing ingest_scans task failures due to out‑of‑space errors.. Incident `eval_hy_07`. Risk tier: **high**. Required approver role: **platform owner**. Expires at 2026-12-26T15:36:58Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `infra_config` / `high`
- Root cause: A config change reduced the Composer worker's ephemeral disk size to 0.116 MB, causing the ingest_scans task to exhaust disk space and fail
- Component: `connections.yaml composer_worker.ephemeral_disk_mb`
- Confidence: 0.70 (independent_sources=0.667, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.625, llm_self_assessment=0.95, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: connections.yaml, ingest_scans

Causal chain:

1. trigger: config commit 66785f46 (2026-12-25T18:18:45) changed composer_worker.ephemeral_disk_mb to 0.116 MB (evidence: ev_008)
2. mechanism: the Composer worker reads the updated connections.yaml on the next DAG run, applying the smaller disk quota (evidence: ev_006)
3. symptom: ingest_scans task raised IngestError: OSError [Errno 28] No space left on device (evidence: ev_004)
4. alert: monitoring emitted task_failure alert alr_0001 for ingest_scans (evidence: ev_001)

Timeline:

- `2026-12-25T18:18:45Z` config commit reduced ephemeral_disk_mb to 0.116 MB (ev_008)
- `2026-12-25T18:34:30Z` ingest_scans task failed with No space left on device (ev_004)
- `2026-12-25T18:35:08Z` task_failure alert alr_0001 generated (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_008 | git_diff | git:repos/config | 2026-12-25T15:35:58.904Z | diff 66785f46a0 (2 changed lines): +  composer_worker: / +    ephemeral_disk_mb: 0.116 | evidence/ev_008.json |
| ev_006 | git_log | git:repos/config | 2026-12-25T15:35:58.694Z | 3 commits in config: 66785f46 2026-12-25T18:18:45 connections: size Composer worker ephemeral disk for the sandbox envi… [connections.yaml]; 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] | evidence/ev_006.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T15:35:58.479Z | 9 log lines matched (levels {'ERROR': 4, 'WARN': 5}); 18:34:30 ERROR orchestrator/ingest_scans: [2026-12-25T18:34:30.588Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 18:34:31 ERROR orchestrator/ingest_scans: [2026-12-25T18:34:31.570Z] {taskinstance.py:1946} ERROR - Task failed | evidence/ev_004.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-25T15:35:58.365Z | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts | evidence/ev_001.json |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl | 2026-12-25T15:35:58.958Z | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541 | evidence/ev_010.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert config commit that reduced Composer worker disk size

- Action class: `revert_commit`
- Target: `commit` `66785f46` (existence verified: yes)
- Required role: config_owner
- Description: Undo commit 66785f46 which set the Composer worker's ephemeral_disk_mb to 0.116 MB. The commit only modifies connections.yaml, so reverting restores the prior disk quota.
- Expected effect: Composer workers will use the original (larger) ephemeral disk size, eliminating the No‑space‑left errors for ingest_scans.
- Addresses causal step: 1
- Evidence: ev_008

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert 66785f46
```

Preconditions:

- Obtain approval from the config owner and SRE lead
- Ensure a Composer restart window is available
- Notify downstream pipeline owners of the upcoming restart

## Impact and blast radius

- Affected components: connections.yaml, ingest_scans
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Blast radius of the change: connections.yaml (config file)
- User-visible effect: ingest_scans tasks resume normal execution; no further out‑of‑space failures.
- Urgency: high
- Cost of inaction: Continued task failures block downstream pipelines (raw.scan_events, staging.scan_events, etc.) and delay data delivery.
- Computed from: lineage, diagnosis.affected_components, ev_008

## Risks

Overall risk tier: **high**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Reverting the commit could unintentionally roll back other configuration changes if the commit contained more than the disk‑size line. | low | medium | Review the diff (ev_008) before applying the revert to confirm only the disk‑size line is affected. |
| r2 | Composer workers may need a restart to pick up the restored configuration, causing a brief pause in DAG scheduling. | medium | medium | Schedule a Composer environment restart immediately after the revert during a maintenance window and notify downstream owners. |

## Validation plan

Pre-checks:

- `c1` (manual): Inspect the current HEAD of connections.yaml to confirm the value of composer_worker.ephemeral_disk_mb is 0.116 MB.; success: Value equals 0.116
Post-checks:

- `c2` (metric): Verify ingest_scans task success rate returns to baseline (>=90% success) within the observation window.; success: Success rate >= 90%
Success criteria:

- c1 succeeded
- c2 succeeded

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 15 minutes
- Data side effects: Re‑introduces the low disk size, potentially causing the same failure again until another fix is applied.

Trigger conditions:

- ingest_scans continues to fail with OSError No space left on device within 30 minutes after revert

Steps:

1. git revert <SHA-of-revert-commit> # re‑apply the original 0.116 MB setting
2. Optionally restart Composer workers to apply the re‑applied config

## Alternatives considered

- Create a new config commit that sets composer_worker.ephemeral_disk_mb to a safe value (e.g., 2 GB) instead of reverting the previous commit.. Not chosen because: Reverting is the smallest change; a new commit would add another change to the history and requires additional review.

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued task failures block downstream pipelines (raw.scan_events, staging.scan_events, etc.) and delay data delivery.. After 2026-12-26T15:36:58Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Direct evidence that the Composer runtime reads the updated connections.yaml value before the failing run (e.g., a config‑load log line)
- Previous value of composer_worker.ephemeral_disk_mb before commit 66785f46
- Log line confirming Composer runtime reads the updated connections.yaml before the failing run

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_07_1`
- Created: 2026-12-25T15:36:58Z; expires: 2026-12-26T15:36:58Z
- Content SHA-256: `ae0b44e7be1b068a2f5c3a55381183a7375e557d1e5249f42cec6f21c6454e8b`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_07/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
