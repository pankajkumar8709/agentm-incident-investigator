# Approval package pkg_eval_hy_01_1

## Decision needed

Approve 1 proposed step(s): Revert the config change that set freshness windows to 0 minutes, restoring the original 60‑minute windows so dq_tests can succeed.. Incident `eval_hy_01`. Risk tier: **high**. Required approver role: **platform owner**. Expires at 2026-12-26T15:24:54Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `infra_config` / `high`
- Root cause: Config commit ef508ae4 changed the freshness windows for raw.shipments and raw.scan_events to 0 minutes in thresholds.yaml, so the dq_tests freshness checks now fail because data arrives a few minutes late
- Component: `thresholds.yaml`
- Confidence: 0.70 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.5, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.625, llm_self_assessment=0.93, trigger_mechanism_provenance=1.0, telemetry_coverage=0.667, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: thresholds.yaml, dq_tests, raw.shipments, raw.scan_events

Causal chain:

1. Config commit ef508ae4 applied at 2026-12-25T18:18:26 updated thresholds.yaml, setting freshness windows for raw.shipments and raw.scan_events from 60 min to 0 min (evidence: ev_006, ev_007)
2. The dq_tests task reads thresholds.yaml on each run and enforces the new 0‑minute freshness window (evidence: ev_007)
3. During the 2026-12-25 run, dq_tests failed freshness tests because the newest _ingested_at timestamps were 2–4 min old, exceeding the 0 min window (evidence: ev_003, ev_004, ev_010, ev_011)
4. The monitoring system raised a task_failure alert for dq_tests (evidence: ev_002)

Timeline:

- `2026-12-25T18:18:26Z` Config commit ef508ae4 modifies thresholds.yaml (ev_006)
- `2026-12-25T18:36:13.797Z` dq_tests task run fails freshness checks (ev_003)
- `2026-12-25T18:37:04Z` Error logs from dq_tests indicate freshness failures (ev_004)
- `2026-12-25T18:38:56.032Z` Alert alr_0001 emitted for dq_tests failure (ev_002)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_006 | git_log | git:repos/config | 2026-12-25T15:24:31.184Z | 3 commits in config: ef508ae4 2026-12-25T18:18:26 thresholds: re-base freshness windows for DST change (offset -60 min) [thresholds.yaml]; 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] | evidence/ev_006.json |
| ev_007 | git_diff | git:repos/config | 2026-12-25T15:24:31.323Z | diff ef508ae462 (5 changed lines): +# windows re-based to local time (CDT, UTC-5) after the DST change: previous value minus the 60 min offset / -  raw.shipments: 60 / -  raw.scan_events: 60 / +  raw.shipments: 0 / +  raw.scan_events: 0 | evidence/ev_007.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-25T15:24:30.889Z | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 2 test(s) failed: freshness raw.shipments: newes…) | evidence/ev_003.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T15:24:30.929Z | 10 log lines matched (levels {'ERROR': 10}); 18:37:04 ERROR transform/dq_tests: Data test failed: freshness raw.shipments: newest _ingested_at is 2 min old (> 0); 18:37:04 ERROR transform/dq_tests: Data test failed: freshness raw.scan_events: newest _ingested_at is 2 min old (> 0); 18:37:05 ERROR or | evidence/ev_004.json |
| ev_010 | profile_column | duckdb:raw.shipments | 2026-12-25T15:24:32.129Z | raw.shipments: 381 rows; freshness _ingested_at max=2026-12-25T18:34:07.425Z lag_s=288.607 | evidence/ev_010.json |
| ev_011 | profile_column | duckdb:raw.scan_events | 2026-12-25T15:24:32.680Z | raw.scan_events: 508 rows; freshness _ingested_at max=2026-12-25T18:34:24.957Z lag_s=271.075 | evidence/ev_011.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-25T15:24:30.851Z | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| ev_015 | get_metrics | metrics/metrics.jsonl | 2026-12-25T15:24:35.801Z | No points for metric freshness raw.shipments in window. | evidence/ev_015.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert thresholds.yaml freshness window change

- Action class: `revert_commit`
- Target: `commit` `ef508ae4` (existence verified: yes)
- Required role: repo_admin
- Description: Revert commit ef508ae4 which changed the freshness windows for raw.shipments and raw.scan_events from 60 min to 0 min, restoring the previous safe values.
- Expected effect: Freshness windows return to 60 min; dq_tests freshness checks will pass.
- Addresses causal step: 1
- Evidence: ev_006, ev_007

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert ef508ae4
```

Preconditions:

- Code review approval for the revert commit
- Deploy window approved by SRE team
- Notify owners of dq_tests and downstream pipelines

## Impact and blast radius

- Affected components: thresholds.yaml, dq_tests, raw.shipments, raw.scan_events
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily
- Blast radius of the change: thresholds.yaml
- User-visible effect: No direct user impact; dq_tests will pass and alert noise stops.
- Urgency: high
- Cost of inaction: Continued task failures, alert fatigue, and potential downstream data‑quality downstream pipelines being blocked.
- Computed from: lineage, diagnosis.affected_components, ev_006, ev_007

## Risks

Overall risk tier: **high**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Reverting the commit may also undo any other unrelated config edits that were bundled in the same commit. | low | medium | Review the diff (ev_007) to confirm only thresholds.yaml was modified; if other files were changed, revert them manually instead of a full commit revert. |

## Validation plan

Pre-checks:

- `c1` (manual): Inspect thresholds.yaml in the config repository to confirm freshness windows for raw.shipments and raw.scan_events are currently set to 0 min.; success: Both values equal 0
Post-checks:

- `c2` (metric): Verify dq_tests no longer reports freshness failures.; success: task_failure metric for dq_tests is 0 in the next run
Success criteria:

- c1 passed
- c2 passed

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 15 minutes
- Data side effects: Re‑introduces 0‑minute windows, causing the same freshness failures again.

Trigger conditions:

- New task_failure alerts for dq_tests freshness tests appear after revert

Steps:

1. git revert <sha_of_this_revert_commit> # re‑apply the original ef508ae4 change

## Alternatives considered

- Manually edit thresholds.yaml to set the windows back to 60 min and submit a new PR. Not chosen because: Less auditable than a full commit revert and requires additional review; risk of typo or missing other related keys

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued task failures, alert fatigue, and potential downstream data‑quality downstream pipelines being blocked.. After 2026-12-26T15:24:54Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- runtime verification that dq_tests loads thresholds.yaml values during execution

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_01_1`
- Created: 2026-12-25T15:24:54Z; expires: 2026-12-26T15:24:54Z
- Content SHA-256: `7d9daf890b0b8d279a49be8dde133c4ed9e85a62509f6ad0ca3bb399e717f2a1`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_01/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
