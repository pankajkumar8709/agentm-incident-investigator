# Approval package pkg_eval_hy_07_1

## Decision needed

Approve 1 proposed step(s): Revert the config change that set the Composer worker’s ephemeral disk to 0.116 MB (commit 190a7bb9) so the ingest_scans task can write to disk again.. Incident `eval_hy_07`. Risk tier: **critical**. Required approver role: **platform owner**. Expires at 2026-12-27T09:16:57Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `infra_config` / `high`
- Root cause: A config change (commit 190a7bb9) reduced the Composer worker's ephemeral disk size to 0.116 MB, causing the ingest_scans task to exceed available space and fail.
- Component: `composer worker ephemeral disk (connections.yaml)`
- Confidence: 0.64 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.375, llm_self_assessment=0.85, trigger_mechanism_provenance=1.0, telemetry_coverage=0.667, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: ingest_scans, composer worker disk

Causal chain:

1. Config commit 190a7bb9 changed composer_worker.ephemeral_disk_mb to 0.116 MB (evidence: ev_008, ev_006)
2. The reduced disk size caused disk‑space exhaustion during the ingest_scans task (evidence: ev_004, ev_010)
3. ingest_scans task raised IngestError: OSError No space left on device (evidence: ev_004, ev_001)
4. Monitoring emitted task_failure alert alr_0001 (evidence: ev_001)

Timeline:

- `2026-12-26T11:47:21Z` Config commit reducing Composer worker disk size (ev_006)
- `2026-12-26T12:03:17Z` ingest_scans task error log – disk exhausted (ev_004)
- `2026-12-26T12:04:02.556Z` Task failure alert alr_0001 generated (ev_001)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_008 | git_diff | git:repos/config | 2026-12-26T09:15:48.178Z | diff 190a7bb9af (2 changed lines): +  composer_worker: / +    ephemeral_disk_mb: 0.116 | evidence/ev_008.json |
| ev_006 | git_log | git:repos/config | 2026-12-26T09:15:47.896Z | 3 commits in config: 190a7bb9 2026-12-26T11:47:21 connections: size Composer worker ephemeral disk for the sandbox envi… [connections.yaml]; 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] | evidence/ev_006.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-26T09:15:47.631Z | 9 log lines matched (levels {'ERROR': 4, 'WARN': 5}); 12:03:17 ERROR orchestrator/ingest_scans: [2026-12-26T12:03:17.739Z] {taskinstance.py:1946} ERROR - Task failed with exception: Ing…; 12:03:19 ERROR orchestrator/ingest_scans: [2026-12-26T12:03:19.030Z] {taskinstance.py:1946} ERROR - Task failed | evidence/ev_004.json |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl | 2026-12-26T09:15:48.248Z | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717 | evidence/ev_010.json |
| ev_001 | get_alert_context | alerts/alerts.jsonl | 2026-12-26T09:15:47.498Z | alert alr_0001: check=task_failure labels={'task': 'ingest_scans', 'dag': 'logistics_daily'}; 1 related alerts | evidence/ev_001.json |
| ev_015 | get_metrics | metrics/metrics.jsonl | 2026-12-26T09:15:51.421Z | No points for metric quota_used_pct composer in window. | evidence/ev_015.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert commit 190a7bb9 in the config repository

- Action class: `revert_commit`
- Target: `commit` `190a7bb9` (existence verified: yes)
- Required role: config_owner
- Description: Undo the change that reduced composer_worker.ephemeral_disk_mb to 0.116 MB by reverting the offending commit. The revert will restore the previous disk size value and allow the worker to have sufficient space for ingest_scans.
- Expected effect: Composer worker configuration returns to the prior disk size; subsequent ingest_scans runs no longer hit "No space left on device" errors.
- Addresses causal step: 1
- Evidence: ev_008, ev_006

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert 190a7bb9
```

Preconditions:

- Config team sign‑off
- No other config changes pending deployment
- Schedule within next maintenance window

## Impact and blast radius

- Affected components: ingest_scans, composer worker disk
- Upstream: n/a
- Downstream: raw.scan_events, staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Blast radius of the change: composer worker configuration only
- User-visible effect: Ingest_scans tasks resume successfully; no visible downtime for end‑users
- Urgency: high
- Cost of inaction: Continued task failures block downstream pipelines (raw.scan_events, staging.scan_events, etc.)
- Computed from: lineage, diagnosis.affected_components, ev_001, ev_006, ev_008

## Risks

Overall risk tier: **critical**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | The commit may contain additional config changes that will also be undone, potentially affecting other services. | low | medium | Review the full diff of commit 190a7bb9 before reverting; if other unrelated changes exist, cherry‑pick only the line that sets ephemeral_disk_mb. |
| r2 | Composer workers may need to be restarted to pick up the reverted configuration, causing a brief pause in task scheduling. | medium | low | Coordinate the revert with a scheduled Composer environment restart during a maintenance window. |

## Validation plan

Pre-checks:

- `c1` (manual): Inspect the current contents of connections.yaml in the config repo to confirm it contains 'ephemeral_disk_mb: 0.116'.; success: Line present
Post-checks:

- `c2` (metric): Monitor ingest_scans task failures for the next 30 minutes; expect zero failures due to disk exhaustion.; success: task_failure count = 0
Success criteria:

- c1 succeeded
- c2 succeeded

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 15 minutes
- Data side effects: Re‑introduces the reduced disk size; may cause task failures again

Trigger conditions:

- New task_failure alert for ingest_scans with "No space left on device" within 30 minutes after revert

Steps:

1. git revert <sha-of-revert-commit> # re‑apply the original 190a7bb9 change

## Alternatives considered

- Increase the Composer worker's ephemeral_disk_mb to a larger safe value (e.g., 1 GB) instead of reverting the commit. Not chosen because: Requires additional testing and a separate config change; reverting the offending commit is the smallest, fastest fix

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued task failures block downstream pipelines (raw.scan_events, staging.scan_events, etc.). After 2026-12-27T09:16:57Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Runtime verification of effective ephemeral disk size after config change
- Detailed per‑task disk usage metrics to confirm 0.20 MB consumption
- telemetry gap: metric queries returned no points for the window (gap in metric history)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6', 'h7']
- Exact previous value of composer_worker.ephemeral_disk_mb before commit 190a7bb9

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_07_1`
- Created: 2026-12-26T09:16:57Z; expires: 2026-12-27T09:16:57Z
- Content SHA-256: `ece9455e43cd3694d75696363ac10d4114fc8a172253dcdad401ecc8372cb800`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_07/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
