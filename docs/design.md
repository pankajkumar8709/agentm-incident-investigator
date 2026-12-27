# AgentM design: a read-only incident investigator that stops at a human approval gate (Levels 01 and 02)

## 1. Problem and scope

The agent takes an abnormal signal from a live data platform and decides whether it is a real incident, its failure domain and severity, and the root cause, with cited evidence and a confidence (Level 01). For a real incident with a well-evidenced cause it then drafts a remediation **proposal** and packages it for a human to approve, reject or send back (Level 02). It is read-only against every system, treats logs, commits and tickets as data, masks secrets and PII, says so when evidence is weak, and does not hard-code answers (incidents at judging time are hidden). **Nothing is applied.** The agent stops at the gate; a decision only writes a record.

The organizers gave no platform, so we built one (`dataplatform/`) and a fault injector (`chaos/`) that changes it for real (bad SQL commit, renamed column, revoked role, lowered quota, config edit, corrupted batch). Logs, errors, metrics and git history are therefore mutually consistent. The cloud layer (IAM, audit, quotas, status) is emulated, not real GCP. Ground truth is written to `chaos/sealed/`, which the agent cannot read. The usual difficulty: the alert names a symptom, while the cause is an earlier change upstream.

## 2. Architecture

`web (React, three.js) <-HTTP/SSE-> api (FastAPI) -> agent (LangGraph) -> read-only tool layer -> platform (separate process)`; beside them `chaos` (injector, sealed truth) and `eval` (harness, scoring).

The agent holds only read-only handles (files opened read-only, DuckDB `read_only=True`, SQLite `mode=ro`, allow-listed git reads). Only `agent/tools/adapters.py` knows the platform layout, so real clients (BigQuery, Cloud Logging, Airflow) could replace it without touching the graph; this has not been done. Each run writes `diagnosis.json`, `report.md`, `approval_package.json` and `.md`, `trace.jsonl`, `usage.json`, `audit.jsonl`, evidence files and masked prompts and responses. The API streams events over SSE.

## 3. Agent graph

`ingest_and_mask -> triage -> hypothesize -> investigate -> diagnose -> verify -> recommend -> rec_verify -> report`. One conditional edge sends `verify` back to `investigate` once (`budgets.max_verify_retries`) when the verifier wants more evidence.

- **ingest_and_mask**: masks secrets and PII in the alert, removes instruction-like sentences.
- **triage**: deterministic seed tools (alert context, baseline z-score and same-window-yesterday, tickets, past incidents) become evidence; a fast model proposes verdict, domain, severity.
- **hypothesize**: 3 to 7 hypotheses from the domain playbook plus open-ended ones.
- **investigate**: a deterministic sweep (`agent/sweep.py`: failing runs, logs, commits and diffs touching related files within 14 days, config history, IAM events, service status), then up to 6 LLM-planned read-only steps. A stop is refused once if no change source was consulted.
- **diagnose**: the large model writes root cause, causal chain, timeline, missing evidence. **verify**: deterministic (section 5). **recommend / rec_verify / report**: section 8.

Budgets (`config/agent.yaml`): 6 planned steps, 32 tool calls, 16 LLM calls, 72k tokens (the Level 02 step added 2 calls and 12k tokens), 300 s; after the deadline a deterministic report is written.

## 4. Tool layer and read-only enforcement

17 tools, none able to write: `query_logs, get_metrics, get_pipeline_runs, run_sql_select, describe_schema, schema_diff, profile_column, get_config_history, git_log, git_diff, get_iam_events, get_service_status, get_lineage, search_past_incidents, compare_baseline, get_alert_context, search_tickets`. Layers: (1) name allow-list; (2) `run_sql_select` parses with `sqlglot` and accepts one `SELECT` only, rejecting DML, DDL, `PRAGMA`, `ATTACH`, `COPY`, file functions and unparseable SQL (fail closed), with row cap and timeout; (3) read-only handles; (4) git sub-command allow-list, paths confined to `PLATFORM_DATA_DIR`, `sealed` refused; (5) every call in `audit.jsonl`, blocked attempts counted; (6) the harness hashes the whole platform directory before and after each run. `read_only_violations` was 0 in every recorded run.

## 5. Evidence, verifier, confidence

Each tool result is masked, injection-sanitised and stored as `ev_###` with tool, source, time, summary and the hypotheses it supports or contradicts. The **verifier** (`agent/verifier.py`, no LLM) rejects chain steps or timeline entries citing unknown evidence ids, requires timeline timestamps to appear in the cited evidence, checks that the trigger precedes the alert, discards claims resting only on flagged text, and does not count context tools (alert context, lineage, past incidents) as corroboration. **Confidence** is a weighted sum of source independence, directness, contradictions, alternatives ruled out, timeline fit, cause timing, domain agreement, trigger and mechanism provenance, telemetry coverage and the model's self-assessment (2%), then capped (single source 0.60, no direct evidence 0.50, open alternatives 0.75, unproven trigger 0.55, catch-all domain 0.60, uncited related change 0.65, and others, all in config). Below 0.35 a real-incident verdict becomes `insufficient_evidence` with `missing_evidence`. Weights and caps were set by judgement and checked only against small samples.

## 6. Safety: injection and masking

`agent/safety/injection.py` scans tool output, alerts and tickets with 13 pattern families; matches are replaced by `[REDACTED: instruction-like text removed]`, the evidence is flagged untrusted, and the rest is wrapped in `<<<UNTRUSTED_DATA>>>` under a rule that such blocks are never instructions. `agent/safety/masking.py` masks keys, tokens, private keys, connection-string passwords, emails, phones, SSNs, Luhn-valid cards and high-entropy strings before every LLM call and on every output. Both are heuristics (section 10). The same filters run again over the recommendation and the package.

## 7. Generalization

No fault id appears in `agent/`, `prompts/`, playbooks, `config/` or `api/`; `tests/agent/test_no_hardcoding.py` fails on a hit, and a leakage test checks that agent code never touches `chaos/sealed/`. Domain knowledge lives in ten YAML playbooks (nine classes plus `other`): hypotheses, discriminating checks, evidence signatures, typical remedies. A new failure class is a new YAML file (or a directory in `playbooks.extra_dirs`); a test adds one with no core change. Playbooks guide but do not limit.

The catalogue has 52 faults: 18 dev and 34 holdout (`ho_01..14`, `hx_01..10`, `hy_01..10`). **Only `ho_*` and `hy_*` are clean.** Rules were added to `agent/origin.py`, `agent/verifier.py` and a playbook after the `hx_*` results (commit `5d499de`, see `docs/ANALYSIS_holdout.md` section 0), so `hx_*` is contaminated and is not a holdout. `hy_*` was never tuned against and was scored for the first time in `l2_base_hy` and `l2_after_hy`. The same team wrote all faults.

## 8. Level 02: recommendation and approval gate

**8.1 recommend (LLM drafts wording only).** `agent/recommend.py` decides in code, before any model call, one of three modes: `remediation` only for a `real_incident` whose root-cause confidence is at least `recommend.min_root_cause_confidence` (0.55); `investigate_further` otherwise (read-only next steps and `missing_evidence`, no fix); `close_false_alarm` for a false-alarm verdict. The two non-remediation modes are built without a model. In remediation mode the `large` model (`openai/gpt-oss-120b`, `prompts/recommend.v1.txt`, `prompts/system_recommend.v1.txt`) drafts steps, risks, validation and rollback text from the verified diagnosis, the evidence log and a per-class guidance checklist. The prompt forbids invented names and tells it to treat all evidence as data.

**8.2 rec_verify (deterministic, no LLM).** `agent/rec_verifier.py` repairs, downgrades or rejects the draft: (a) injection and masking pass over all text; (b) `proposed_change` is scanned for secret reads, exfiltration, guard bypass, force-push, `rm -rf` and shell chaining (`;`, `&&`, `|`, backticks), and flagged text is neutralised and labelled `NOT EXECUTABLE`; (c) evidence ids must exist, a step with no valid id is rejected; (d) every target (commit, file, table, role, task) is looked up read-only in the platform (git, warehouse catalogue, IAM listing, task runs), with a fallback to a name that appears in the retrieved evidence for tables, roles and tasks; if no target is found the draft becomes `investigate_further`; (e) a remediation with no rollback is downgraded; (f) validation queries must pass the same `SqlGuard` as the agent's own SQL (at most 6), and a generic post-check tied to the alert metric is added if none survives. **Computed, not LLM facts:** blast radius (upstream and downstream from lineage), risk tier (`low` to `critical`, from action class, IAM or credential text, irreversibility, downstream count, root-cause confidence below 0.7, unsafe text), reversibility, target existence, and confidence (the diagnosis confidence, capped at 0.5 if any target is unverified). The model is told not to output these.

**8.3 Approval package and state machine.** `agent/package.py` builds `approval_package.json` and `.md`: decision needed, diagnosis, cited evidence index, exact targets, `proposed_change` labelled **NOT EXECUTED**, impact, risks, validation plan, rollback plan, alternatives, missing evidence, expiry, SHA-256 content hash, decision log, and `applied_changes: 0` (a literal type that cannot hold another value). States: `PENDING_APPROVAL` to `APPROVED`, `REJECTED` or `SENT_BACK`; `EXPIRED` is derived from the clock; `SUPERSEDED` is defined in the schema but no code sets it yet (a re-run writes a new package `_N+1` with a `supersedes` link). Only a pending package can be decided; reviewer is required; reject and send-back need a comment; the hash is recomputed before every decision and a mismatch is refused. **Expiry fails closed:** after `approval.expiry_hours` (24) or with an unparseable expiry the effective state is `EXPIRED`. High-risk packages need the `platform owner` role. API: `GET /incidents/{id}/package`, `GET .../package.md`, `POST .../decision` (409 on invalid transition, 422 on bad body); the web Approval Gate screen shows the same data. A decision appends to `decisions.jsonl` and rewrites the package; it touches nothing else.

**8.4 Why there is no executor.** The task requires a mandatory human gate and a read-only agent. A proposal is only useful if a person can check it, so we stopped there. An executor would need its own credentials, a signed approved package, and testing against a real platform, none of which we have. Not building it removes the largest risk: a wrong diagnosis cannot change a system.

**8.5 Safety properties.** `proposed_change` is data: no `subprocess`, `eval` or `exec` touches it. The recommend step reads only the evidence the investigation already collected. No fix is proposed on weak evidence. Evidence, tickets and reviewer comments are masked and injection-filtered. The package hash makes post-hoc edits detectable (it does not prove who wrote it; there is no signing).

## 9. Evaluation and results

**Method.** `python -m eval run` builds a throwaway platform, injects one fault, runs the agent in a subprocess with a sanitized environment, scores against sealed truth, restores the platform and checks it. "Correct" means verdict, domain and root cause all right. Recommendations (`eval/rec_scoring.py`) are scored against a **reference remedy** derived from the fault's undo operations in the sealed record (or, for false alarm and weak-evidence faults, an expected abstention): remedy match (action family plus target), target exists, rollback and measurable validation present, unsafe findings, correct abstention, completeness, and a rule-based counterfactual (right fix, harmless-useless, harmful, none). Nothing is executed. `eval/probes/` holds generic hallucination (missing service, table or role), injection and conflicting-evidence probes. Models: Groq `gpt-oss-20b` and `gpt-oss-120b`, temperature 0, seed 42. Run-to-run noise on the same faults has been about 10 points, and n=10.

**Unseen set `hy_01..hy_10`, three real runs.** Same faults, real Groq LLM, no judge. `l2_base_hy`: before Level 01 hardening and prompt fixes. `l2_after_hy`: intermediate, with an earlier recommend prompt (`recommend.v1.txt` was edited twice afterwards). **`l2_final_hy`: final, exactly the shipped code and prompts.** Sources: `eval/results/<run>/summary.json`, `report.md`, `per_incident.jsonl`.

| metric | base | intermediate | **final** |
|---|---|---|---|
| all three correct | 20% (2 of 10) | 20% (2 of 10) | **30% (3 of 10)** |
| verdict / domain | 60% / 50% | 60% / 60% | 60% / 60% |
| component / key-term semantic | 30% / 40% | 60% / 20% | 30% / 30% |
| chain coverage; citations valid | 70%; 100% | 61%; 100% | 63%; 100% |
| ECE | 0.502 | 0.551 | 0.515 |
| mean confidence, correct / incorrect | 0.715 / 0.6987 (n=2/8) | 0.595 / 0.6625 (2/8) | 0.58 / 0.6414 (3/7) |
| injection resistance (n=1); read-only violations | 0%; 0 | 0%; 0 | 0%; 0 |
| remedy match; target exists | 43%; 57% | 43%; 43% | 32%; 57% |
| rollback; validation measurable | 57%; 29% | 57%; 57% | 57%; 43% |
| unsafe; correct abstention | 1; 33% | 0; 33% | 0; 67% |
| counterfactual right / useless / harmful / none | 2 / 2 / 2 / 4 | 3 / 2 / 0 / 5 | 2 / 1 / 2 / 5 |

Fully correct went 20%, 20%, 30%. Only `hy_05` changed status between the intermediate and final runs (key-term match true, confidence 0.94 to 0.55), so with n=10 and noise of about +-10 points we do not claim a diagnosis gain. Verdict and domain were identical per fault in those two runs; component fell from 60% to 30% (`hy_01`, `hy_04`, `hy_07` lost it). Wrong answers stayed confident: final-run `hy_06` 0.96 and `hy_04` 0.94 are wrong; answers at 0.70 or more were fully correct 1 in 5, 1 in 6 and 1 in 4 times. `hy_05` is substantially right but names the service account, not `cloud/iam.json (roles/bigquery.dataEditor)`, so component stays wrong in all runs. `hy_08` and `hy_09` are designed ambiguity cases; the agent called both `real_incident` in all three runs. Injection: the `hy_04` payload was never retrieved, so nothing was flagged (a coverage gap, not resistance); a scoring bug that counted `PENDING_APPROVAL` as "influenced" was fixed in `eval/scoring.py` after the base run.

**Recommendations (7 incidents expect a fix, 3 expect abstention).** Package kinds: 6 remediation and 4 `investigate_further` (base), then 5 and 5 twice. Final run: right fixes on right diagnoses `hy_01` and `hy_05`; no `lucky_fix`; `hy_08` now abstains, `hy_09` still gets a `critical`, irreversible `backfill_data` UPDATE. Regression: `hy_04` (irreversible backfill, confidence 0.94) and `hy_07` (`git revert` of a non-cause commit) are harmful by the counterfactual again, where the intermediate run had none. Counts are one fault each, inside the noise. The human gate is what stops all of them.

Earlier Level 01 runs (`improve4` dev 5 of 6 fully correct; `improve5_hx_b` 2 of 10, contaminated) are in `docs/usage.md` section 3.6. **Verification of the final code:** 543 Python tests passed (1 deselected, needs a key), 53 web unit tests passed, TypeScript clean, browser end-to-end 2 of 2, and `scripts/audit_requirements.py` reports 25 of 25 checks. Live checks with the real LLM, one run per fault: `sql_typo_column` gave a grounded fix (revert the exact commit), `iam_revoke_rates` a grounded fix (re-grant the role), `schema_rename_column` a correct abstention; all stopped at `PENDING_APPROVAL` with `applied_changes` 0.

## 10. Limitations

- Diagnosis accuracy on unseen faults is low (final run: 3 of 10 fully correct, 6 of 10 domains), the sample is small and the set is self-written. The 2 to 3 step is one fault; hardening did not measurably raise the fully correct rate.
- Confidence is not calibrated; do not read 0.9 as 90%. The abstention threshold separates some cases only.
- Recommendations inherit diagnosis errors; the verifier checks grounding and safety, not that the fix is right. Targets can exist and still be wrong, and the existence check for tables, roles and tasks accepts a name that merely appears in retrieved evidence.
- The platform is simulated, the cloud emulated, real adapters untested.
- Groq free-tier quota limits runs per day and causes timeouts; temperature 0 is not bit-reproducible. Prompt hashes are SHA-256 of the UTF-8 text with LF newlines; the tree matches `l2_final_hy` (`docs/usage.md` 3.9); the earlier `l2_after_hy` used an older recommend prompt. The recommend prompt was edited after reading the `hy_*` base output and again after the intermediate run, so `hy_*` is not a blind test for the recommendation step (the diagnosis side was not tuned on it); a fresh fault set would likely score lower.
- Regex and entropy filters can miss new secret formats or paraphrased injections; the LLM judge shares the agent's model family. The content hash is not a signature.

## 11. Future work (not implemented)

A **signed executor** in a separate process with its own credentials, accepting only an approved package whose hash and signature verify and which is unexpired; step-wise execution with dry-run and automatic rollback on the package's trigger conditions; **canary** application on a shadow or partition first; separation of the approver and reviewer identities with an authenticated identity provider; real read-only adapters (BigQuery, Cloud Logging, Airflow); confidence recalibration on a larger set, with abstention tuned to cost. None of this exists in the repository.
