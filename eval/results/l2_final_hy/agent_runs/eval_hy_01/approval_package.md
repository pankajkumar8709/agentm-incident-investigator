# Approval package pkg_eval_hy_01_1

## Decision needed

Approve 1 proposed step(s): Revert the config change that set freshness windows for raw.shipments and raw.scan_events to 0 minutes, restoring the previous 60‑minute thresholds.. Incident `eval_hy_01`. Risk tier: **high**. Required approver role: **platform owner**. Expires at 2026-12-27T09:05:12Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `infra_config` / `high`
- Root cause: Config commit c25ff2ca changed freshness windows for raw.shipments and raw.scan_events to 0 minutes, causing freshness tests to fail.
- Component: `thresholds.yaml (config repository)`
- Confidence: 0.70 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.333, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.625, llm_self_assessment=0.94, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: thresholds.yaml, dq_tests task, raw.shipments, raw.scan_events

Causal chain:

1. Trigger: config commit c25ff2ca applied at 2026-12-26T11:46:48Z by Aisha Khan, updating thresholds.yaml. (evidence: ev_006, ev_007, ev_015)
2. Mechanism: infra_config – the updated thresholds.yaml set freshness windows for raw.shipments and raw.scan_events from 60 min to 0 min. (evidence: ev_007)
3. Symptom: dq_tests task reported freshness failures (newest _ingested_at 2–3 min old > 0) for both tables. (evidence: ev_003, ev_004, ev_010, ev_011)

Timeline:

- `2026-12-26T11:46:48Z` Config commit c25ff2ca applied to thresholds.yaml (ev_006, ev_007)
- `2026-12-26T12:02:17.684Z` Latest _ingested_at in raw.shipments recorded (lag 227 s) (ev_010)
- `2026-12-26T12:02:28.652Z` Latest _ingested_at in raw.scan_events recorded (lag 217 s) (ev_011)
- `2026-12-26T12:03:52.422Z` dq_tests task failed with DataTestFailure (ev_003)
- `2026-12-26T12:04:36Z` dq_tests error logs emitted (ev_004)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_006 | git_log | git:repos/config | 2026-12-26T09:04:33.622Z | 3 commits in config: c25ff2ca 2026-12-26T11:46:48 thresholds: re-base freshness windows for DST change (offset -60 min) [thresholds.yaml]; 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] | evidence/ev_006.json |
| ev_007 | git_diff | git:repos/config | 2026-12-26T09:04:33.722Z | diff c25ff2ca26 (5 changed lines): +# windows re-based to local time (CDT, UTC-5) after the DST change: previous value minus the 60 min offset / -  raw.shipments: 60 / -  raw.scan_events: 60 / +  raw.shipments: 0 / +  raw.scan_events: 0 | evidence/ev_007.json |
| ev_015 | get_config_history | git:repos/config | 2026-12-26T09:04:40.242Z | 2 config commits: c25ff2ca 2026-12-26T11:46:48 thresholds: re-base freshness windows for DST change (offset -60 min); 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review | evidence/ev_015.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-26T09:04:33.376Z | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 2 test(s) failed: freshness raw.shipments: newes…) | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-26T09:04:33.413Z | 10 log lines matched (levels {'ERROR': 10}); 12:04:36 ERROR transform/dq_tests: Data test failed: freshness raw.shipments: newest _ingested_at is 2 min old (> 0); 12:04:36 ERROR transform/dq_tests: Data test failed: freshness raw.scan_events: newest _ingested_at is 1 min old (> 0); 12:04:36 ERROR or | evidence/ev_004.json |
| ev_010 | profile_column | duckdb:raw.shipments | 2026-12-26T09:04:34.426Z | raw.shipments: 381 rows; freshness _ingested_at max=2026-12-26T12:02:17.684Z lag_s=227.851 | evidence/ev_010.json |
| ev_011 | profile_column | duckdb:raw.scan_events | 2026-12-26T09:04:34.957Z | raw.scan_events: 495 rows; freshness _ingested_at max=2026-12-26T12:02:28.652Z lag_s=216.883 | evidence/ev_011.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert thresholds.yaml change

- Action class: `revert_commit`
- Target: `commit` `c25ff2ca` (existence verified: yes)
- Required role: config_repo_maintainer
- Description: Undo commit c25ff2ca which re‑based the freshness windows to 0 min, restoring the prior 60 min values.
- Expected effect: freshness thresholds return to 60 min; dq_tests freshness checks will pass.
- Addresses causal step: 1
- Evidence: ev_006, ev_007, ev_015

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert c25ff2ca
```

Preconditions:

- Obtain approval from the config repository owner
- Ensure no other pending PRs modify thresholds.yaml
- Schedule the revert during a low‑traffic window

## Impact and blast radius

- Affected components: thresholds.yaml, dq_tests task, raw.shipments, raw.scan_events
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily
- Blast radius of the change: thresholds.yaml (affects all tasks that read freshness thresholds, notably dq_tests)
- User-visible effect: dq_tests task will succeed; no alert spam; downstream data quality metrics improve
- Urgency: high
- Cost of inaction: Continued task failures, alert fatigue, potential downstream data quality degradation
- Computed from: lineage, diagnosis.affected_components, ev_006, ev_007, ev_015

## Risks

Overall risk tier: **high**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Reverting the commit may also undo any other unrelated changes made in the same commit (e.g., comments or metadata). | low | medium | Review the diff produced by `git revert c25ff2ca` before merging; ensure only the freshness window lines are changed. |
| r2 | Services that read thresholds.yaml may need to be restarted to pick up the restored values. | medium | low | After merge, trigger a rolling restart of dependent services or wait for next scheduled reload; monitor service health. |

## Validation plan

Pre-checks:

- `c1` (manual): Inspect thresholds.yaml at HEAD to confirm raw.shipments and raw.scan_events freshness windows are currently set to 0 min.; success: Both windows show value 0
Post-checks:

- `c2` (metric): Verify dq_tests task runs successfully without freshness failures for at least two consecutive runs.; success: dq_tests task status = success
Success criteria:

- c1 passed
- c2 passed

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 15 minutes
- Data side effects: Restores the 0‑minute windows, re‑introducing the failure condition

Trigger conditions:

- dq_tests continues to fail freshness checks after revert
- new alerts from monitor indicate freshness failures

Steps:

1. git revert <new_revert_sha> # re‑apply the original change (or cherry‑pick c25ff2ca)

## Alternatives considered

- Manually edit thresholds.yaml to set raw.shipments and raw.scan_events windows back to 60 min and commit the change.. Not chosen because: Requires a new commit and separate review; reverting the original commit is simpler and preserves audit history

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued task failures, alert fatigue, potential downstream data quality degradation. After 2026-12-27T09:05:12Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Log entry confirming that dq_tests loads thresholds.yaml at runtime

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_01_1`
- Created: 2026-12-26T09:05:12Z; expires: 2026-12-27T09:05:12Z
- Content SHA-256: `5ba3897b177c74bcd48f1cb9b632e2279999d7b5a66b9f31257ca577b5fc00e0`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_01/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
