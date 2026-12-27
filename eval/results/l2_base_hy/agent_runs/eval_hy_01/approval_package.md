# Approval package pkg_eval_hy_01_1

## Decision needed

Approve 2 proposed step(s): Revert the erroneous thresholds.yaml commit that set freshness windows to 0 minutes, then validate that dq_tests passes its freshness checks.. Incident `eval_hy_01`. Risk tier: **critical**. Required approver role: **platform owner**. Expires at 2026-12-26T13:35:26Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `infra_config` / `high`
- Root cause: A config change in thresholds.yaml re‑based the freshness windows for raw.shipments and raw.scan_events to 0 minutes, making any ingestion lag trigger a failure in the dq_tests freshness checks
- Component: `thresholds.yaml`
- Confidence: 0.75 (independent_sources=1.0, directness=1.0, no_unresolved_contradictions=1.0, alternatives_ruled_out=0.4, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.625, llm_self_assessment=0.92, trigger_mechanism_provenance=1.0, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: dq_tests, raw.shipments, raw.scan_events, thresholds.yaml

Causal chain:

1. Trigger: config commit e5863fd6 re‑based freshness windows to 0 for raw.shipments and raw.scan_events (evidence: ev_006, ev_007, ev_015)
2. Mechanism: dq_tests reads the updated thresholds.yaml and applies a 0‑minute freshness window, so any non‑zero lag is considered a violation (evidence: ev_010, ev_011, ev_004)
3. Symptom: dq_tests task fails with DataTestFailure reporting freshness lag >0 for both tables (evidence: ev_004)

Timeline:

- `2026-12-25T16:25:33Z` Config commit e5863fd6 applied to thresholds.yaml (ev_006)
- `2026-12-25T16:43:56Z` dq_tests logs error: freshness raw.shipments and raw.scan_events exceed 0‑minute window (ev_004)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_006 | git_log | git:repos/config | 2026-12-25T13:34:43.192Z | 3 commits in config: e5863fd6 2026-12-25T16:25:33 thresholds: re-base freshness windows for DST change (offset -60 min) [thresholds.yaml]; a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] | evidence/ev_006.json |
| ev_007 | git_diff | git:repos/config | 2026-12-25T13:34:43.285Z | diff e5863fd6be (5 changed lines): +# windows re-based to local time (CDT, UTC-5) after the DST change: previous value minus the 60 min offset / -  raw.shipments: 60 / -  raw.scan_events: 60 / +  raw.shipments: 0 / +  raw.scan_events: 0 | evidence/ev_007.json |
| ev_015 | get_config_history | git:repos/config | 2026-12-25T13:34:48.404Z | 1 config commits: e5863fd6 2026-12-25T16:25:33 thresholds: re-base freshness windows for DST change (offset -60 min) | evidence/ev_015.json |
| ev_010 | profile_column | duckdb:raw.shipments | 2026-12-25T13:34:43.901Z | raw.shipments: 381 rows; freshness _ingested_at max=2026-12-25T16:41:11.983Z lag_s=255.744 | evidence/ev_010.json |
| ev_011 | profile_column | duckdb:raw.scan_events | 2026-12-25T13:34:44.323Z | raw.scan_events: 500 rows; freshness _ingested_at max=2026-12-25T16:41:26.832Z lag_s=240.895 | evidence/ev_011.json |
| ev_004 | query_logs | logs/*.jsonl | 2026-12-25T13:34:43.010Z | 10 log lines matched (levels {'ERROR': 10}); 16:43:56 ERROR transform/dq_tests: Data test failed: freshness raw.shipments: newest _ingested_at is 2 min old (> 0); 16:43:56 ERROR transform/dq_tests: Data test failed: freshness raw.scan_events: newest _ingested_at is 2 min old (> 0); 16:43:56 ERROR or | evidence/ev_004.json |
| ev_013 | search_tickets | tickets/tickets.jsonl | 2026-12-25T13:34:44.576Z | 1 tickets: Planned maintenance window | evidence/ev_013.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

### Step 1: Revert thresholds.yaml config change

- Action class: `revert_commit`
- Target: `commit` `e5863fd6` (existence verified: yes)
- Required role: config_owner
- Description: Revert commit e5863fd6 which re‑based the freshness windows for raw.shipments and raw.scan_events to 0, restoring the previous non‑zero values.
- Expected effect: Freshness windows return to their prior values, allowing normal ingestion lag to be accepted by dq_tests.
- Addresses causal step: 1
- Evidence: ev_006, ev_007, ev_015

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
git revert e5863fd6 --no-edit
```

### Step 2: Run dq_tests to validate the fix

- Action class: `other`
- Target: `other` `dq_tests` (existence verified: yes)
- Required role: data_engineer
- Description: Manually trigger a run of the dq_tests task after the revert to confirm that freshness checks no longer fail.
- Expected effect: dq_tests completes successfully with no freshness violations.
- Addresses causal step: 3
- Evidence: ev_004

Proposed change (text for a human, NOT EXECUTED by AgentM):

```text NOT EXECUTED
[NOT EXECUTABLE: flagged by verifier] airflow tasks test dq_tests [$](date -u +%Y-%m-%dT%H:%M:%S)
```

Preconditions:

- Obtain approval from the config owner team
- Ensure no other config deployments are in progress
- Notify the data platform operations team
- Schedule the revert during a low‑traffic maintenance window

## Impact and blast radius

- Affected components: dq_tests, raw.shipments, raw.scan_events, thresholds.yaml
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily
- Blast radius of the change: Only thresholds.yaml (used by dq_tests) is modified; downstream pipelines are unaffected directly.
- User-visible effect: dq_tests passes, eliminating freshness alerts and allowing downstream dependent jobs to run normally.
- Urgency: high
- Cost of inaction: Continued freshness failures block downstream data quality checks and may cause SLA breaches for downstream reports.
- Computed from: lineage, diagnosis.affected_components, ev_004, ev_006, ev_007, ev_015

## Risks

Overall risk tier: **critical**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| r1 | Reverting the commit may also revert other unrelated config changes that were bundled in the same commit. | low | medium | Review the diff (ev_007) before reverting to confirm only thresholds.yaml is affected; if other changes exist, cherry‑pick only the freshness window lines. |
| r2 | dq_tests may cache thresholds.yaml; the reverted values might not be picked up until the task process restarts. | medium | low | If the post‑run still shows failures, restart the dq_tests worker or clear its config cache before re‑running the task. |

## Validation plan

Pre-checks:

- `c1` (manual): Confirm thresholds.yaml currently contains 0‑minute windows for raw.shipments and raw.scan_events (lines '+ raw.shipments: 0' and '+ raw.scan_events: 0').; success: Both lines present in the file at HEAD of config repo
Post-checks:

- `c2` (metric): dq_tests task run status should be SUCCESS and no freshness failures reported.; success: Task status = success AND no freshness error logs in the last run
Success criteria:

- c1 passed
- c2 passed

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: 15 minutes
- Data side effects: None (config revert only)

Trigger conditions:

- dq_tests continues to report freshness failures for raw.shipments or raw.scan_events after 30 minutes post‑revert

Steps:

1. git revert <revert_commit_sha> # re‑apply the original thresholds.yaml values
2. airflow tasks test dq_tests $(date -u +%Y-%m-%dT%H:%M:%S)

## Alternatives considered

- Edit thresholds.yaml manually to set the correct freshness windows instead of reverting the whole commit.. Not chosen because: Manual edit risks missing other lines changed in the commit and diverges from version‑control history; revert preserves the exact prior state.

## What happens if declined or ignored

Nothing is changed by AgentM. The incident stays open and the underlying fault persists. Cost of inaction: Continued freshness failures block downstream data quality checks and may cause SLA breaches for downstream reports.. After 2026-12-26T13:35:26Z the package expires and can no longer be approved (fail closed).

## Missing evidence

- Verification that dq_tests loads thresholds.yaml at runtime (e.g., code path or config loading log)

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_01_1`
- Created: 2026-12-25T13:35:26Z; expires: 2026-12-26T13:35:26Z
- Content SHA-256: `655ff3afb9ef618cb8f7044ad6f5a10acc962c9fb87f7fbf3cd5704a830fa705`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_01/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
