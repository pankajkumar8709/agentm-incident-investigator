# Example approval packages

Real outputs of the agent (Groq `gpt-oss-20b` and `gpt-oss-120b`, seed 42, temperature 0) from the evaluation run `l2_after_hy`
on unseen faults. Copied unchanged from `eval/results/l2_after_hy/agent_runs/<run>/`. Nothing was edited by hand.

| Files | Run | What it shows |
|---|---|---|
| `approval_package_remediation_hy_01.json` / `.md` | `eval_hy_01` | A `remediation` package: a config commit that set freshness windows to 0 minutes, one step `git revert ef508ae4` (target existence verified), risk tier `high` so the required approver is `platform owner`. Diagnosis and fix both match the reference. State `PENDING_APPROVAL`, `applied_changes` 0. |
| `approval_package_abstention_hy_10.json` / `.md` | `eval_hy_10` | An `investigate_further` package: confidence 0.30, no steps, a `missing_evidence` list. Expected outcome for this fault was abstention (the ground truth is a false alarm), so this is the correct abstention. |

Reading notes:

- The `expires_at` in these files is 24 hours after they were created (2026-12-25). Served through the API they would now show `EXPIRED`, which is the fail-closed behaviour. The files themselves still read `PENDING_APPROVAL`.
- In `..._hy_01.md`, the rollback step still contains the placeholder `<sha_of_this_revert_commit>`: a human fills it in after the revert. The package is a proposal, not a script.
- The remediation example is the best case. Other packages in the same run are weaker: see "Recommendation quality" in the root `README.md`.

Full run folders (trace, evidence, masked prompts, audit log):
[`eval/results/l2_after_hy/agent_runs/eval_hy_01/`](../../eval/results/l2_after_hy/agent_runs/eval_hy_01) and
[`eval_hy_10/`](../../eval/results/l2_after_hy/agent_runs/eval_hy_10). Schema: `agent/rec_schemas.py`.
