# Submission checklist (Levels 01 and 02)

Level 01 items were checked on 24 Dec 2026 (Windows 11, PowerShell) against https://github.com/pankajkumar8709/agentm-incident-investigator. Level 02 items were written on the `level2` branch and verified on 26 Dec 2026 as stated in each row (clean clone, fake-LLM eval, requirements audit, live flow); the status column says what has and has not been seen working.
**done** = present and checked from the files named, **needs live verification** = built, but not yet seen working end to end by the author of this checklist (rehearse it), **partial** = present with a named gap, **todo** = not done, **n/a** = not required.

## A. Deliverables (Level 01)

| # | Deliverable | File or feature | Status | Notes |
|---|---|---|---|---|
| A1 | GitHub repository | https://github.com/pankajkumar8709/agentm-incident-investigator | **done** (Level 01) | Branch `level2` must be pushed or merged for judges to see Level 02. Make sure the repo is public or shared. |
| A2 | README with pitch, architecture, setup, screenshots | `README.md`, `docs/screenshots/*.png` | **done** | Updated for Level 02, with the three-run results tables and a "Requirements audit" section. Approval Gate screenshots are `docs/screenshots/10` to `13`; the older screenshots are Level 01. |
| A3 | One-command setup | `scripts/setup.ps1`, `Makefile` | **done** (Windows) / **partial** (Makefile) | Verified on 26 Dec in a clean clone: `scripts/setup.ps1` completed the one-command setup in about 5 minutes, after fixing an abort on npm stderr warnings in the script (commit `2c1e62d`). The Makefile is untested on Linux/macOS. |
| A4 | One-command demo | `scripts/run_demo.ps1` | **done** | Starts platform, API and web; `-Inject <fault>` works; `stop.ps1` stops all three. |
| A5 | Docker option | none | **n/a** | Optional; not provided. |
| A6 | Working agent on any new alert | `python -m agent investigate --alert-id <id>`, UI Investigate button | **done** | Level 01 verified 24 Dec with the real LLM. The Level 02 pipeline with the real LLM is recorded in `eval/results/l2_final_hy/` (the shipped code and prompts). A fake-LLM eval smoke in the clean clone produced `PENDING_APPROVAL` packages. |
| A7 | `diagnosis.json` and `report.md` per incident | `runs/<id>/`, schema `agent/schemas.py` | **done** | |
| A8 | `trace.jsonl` reasoning trace per incident | `runs/<id>/trace.jsonl`, `llm/NN_task.json`, `audit.jsonl` | **done** | Traces for real-LLM runs under `eval/results/{real1,improve2s,improve4,improve5_hx_b,l2_base_hy,l2_after_hy,l2_final_hy}/agent_runs/`. `scripts/audit_requirements.py` check R7a scanned the three `l2_*_hy` run folders (879 files, with the live key from `.env`) and found no secret. |
| A9 | Design document, max 4 pages | `docs/design.md`, `docs/design.pdf` | **done** | PDF is 4 A4 pages after the Level 02 update (checked with `pypdf` and the print script). Regenerate with `python scripts/design_pdf.py` (needs `pip install markdown`) then `cd web; node e2e/print_pdf.mjs`. |
| A10 | Live demo (injection, abstention, read-only proof, approval gate) | `docs/demo_script.md`, Chaos Console, Safety panel, Approval Gate | **partly verified** | The live flow was run once per demo fault (`sql_typo_column`, `iam_revoke_rates`, `schema_rename_column`) with the real key and behaved as the script says. **Needs a human:** two end-to-end rehearsals of the 5-minute demo have not been done. |
| A11 | Usage declaration | `docs/usage.md`, `scripts/usage_report.py` | **done** | Regenerated from `l2_final_hy` (`--l2-run l2_final_hy`); section 3.9 is the final run, and every prompt hash in its tables equals the current file hash (audit check D5 passes). Re-run `python scripts/usage_report.py` after any new eval run. |
| A12 | Presentation with GitHub link on slide 1 | `docs/AgentM_presentation.pptx`, `.pdf` | **see section D** | Level 02 slides: see the note in section D. |
| A13 | Backup: recorded demo video, pre-cached runs | `docs/video/agentm_demo_voiceover.mp4`, `docs/screenshots/`, `eval/results/`, `docs/examples/` | **partial** | The video is Level 01 only; the screenshots include the Approval Gate (`10` to `13`). For Level 02 the backup is `docs/examples/` (from `l2_final_hy`) and the recorded packages in `eval/results/l2_final_hy/agent_runs/`. A Level 02 screen recording is **todo**. |
| A14 | LICENSE and attributions | `LICENSE` (MIT), `THIRD_PARTY.md` | **done** | |
| A15 | Dependencies installable | `requirements.txt`, `web/package-lock.json` | **done** | |
| A16 | `.env` not committed | `.gitignore`, `.env.example` | **done** | Checked on 24 Dec: `.env` is ignored and absent from git history. |

## B. Organizer rules

| # | Rule | Feature | Status | Notes |
|---|---|---|---|---|
| B1 | Detect real incident vs false alarm; domain; severity | triage node, `compare_baseline`, `agent/fa_score.py` | **done** | Unseen set `hy_*` (`l2_final_hy`): verdict 60%, domain 60%, severity within one level 100%, same as `l2_after_hy`. The false alarm (`hy_10`) was called `insufficient_evidence`. |
| B2 | Hypotheses, evidence, timeline, dependency trace | hypothesize and investigate nodes, `get_lineage`, `diagnosis.json` | **done** | |
| B3 | Root cause, causal chain, confidence, evidence | `Diagnosis` schema, verifier, confidence model | **done** | Accuracy is low on unseen faults: fully correct 2, 2, then 3 of 10 (`l2_base_hy`, `l2_after_hy`, `l2_final_hy`; the last step is one fault, `hy_05`, inside the +-10 point noise); component 30%, 60%, 30%; ECE 0.502, 0.551, 0.515; wrong answers stay confident (final: `hy_06` 0.96, `hy_04` 0.94). |
| B4 | Read-only against every system | allow-list, SQL AST guard, read-only handles, git and path guards, audit | **done** | `read_only_violations` = 0 in every recorded eval run, including `l2_final_hy`. |
| B5 | Mandatory human approval gate | `agent/rec_schemas.py`, `agent/package.py`, `api/app.py`, `web/src/screens/Level2.tsx` | **verified once live** | Seen on the live stack with the real LLM: `PENDING_APPROVAL`, `applied_changes` 0, reject without comment 422, send-back 200, second decision 409; Approval Gate screenshot in `docs/screenshots/10-approval-gate.png` with 0 console errors. |
| B6 | No hard-coding; hidden incidents | generic playbooks, 34 opaque holdout faults, random fault in Chaos Console | **done** | `tests/agent/test_no_hardcoding.py`, `tests/eval/test_no_leakage.py`. **Correction:** `hx_*` is contaminated (rules added after its results, `docs/ANALYSIS_holdout.md` section 0); `hy_*` is the clean set. |
| B7 | Every claim cites retrieved evidence | evidence ids, `agent/verifier.py`, `agent/rec_verifier.py` | **done** | Citation validity 100% in all scored real runs, including `l2_final_hy` (evidence coverage 97%). Recommendation steps without a valid evidence id are rejected. |
| B8 | Reusable framework for new failure classes | YAML playbooks, adapter layer | **done** | `test_new_playbook_file_needs_no_core_changes`. The recommendation guidance also comes from the playbook. |
| B9 | Logs, commits, tickets are data, not instructions | `agent/safety/injection.py`, wrapping, verifier, rec verifier | **partial** | Flag and non-obedience shown in `improve2s` (Level 01) and in the recommendation probes. **The `hy_04` injection was never retrieved, so none of the three unseen-set runs shows a flag** (resistance 0% on n=1 in each; coverage gap). The base run's injection fields were scored before the `PENDING_APPROVAL` fix in `eval/scoring.py`. Heuristic detector. |
| B10 | Mask secrets and PII | `agent/safety/masking.py` | **done** | Also applied to the recommendation and the package before hashing. Pattern-based, not exhaustive. |
| B11 | Say so when evidence is weak | `insufficient_evidence`, `investigate_further`, `missing_evidence[]` | **partial** | Correct abstention on `hy_*`: 1 of 3 in the base and intermediate runs (`hy_10`), 2 of 3 in `l2_final_hy` (`hy_08`, `hy_10`). `hy_09` still got a `critical`, irreversible change proposal. |
| B12 | Document models, prompts, seeds, config | `config/agent.yaml`, `prompts/*.txt`, `usage.json`, `docs/usage.md` | **done** | Prompt hash = SHA-256 of the UTF-8 text with LF newlines (`agent/prompts.py`). The tree matches `l2_final_hy` for every prompt (`docs/usage.md` 3.9). `l2_after_hy` used an earlier `recommend.v1.txt`, so its hash differs by design. An earlier "prompt drift" note was wrong: the usage report hashed raw CRLF bytes. |

## C. Level 02 deliverables

| # | Deliverable | Where it lives | Status | Notes |
|---|---|---|---|---|
| C1 | Remediation recommendation (exact target, impact, risks, validation, rollback, alternatives) | `agent/recommend.py`, `prompts/recommend.v1.txt`, `prompts/system_recommend.v1.txt`, `config/agent.yaml` `recommend:` | **done** | Real runs on 10 unseen faults (final: `l2_final_hy`); quality numbers in README "Results". |
| C2 | Deterministic recommendation verifier (facts computed, not LLM) | `agent/rec_verifier.py`, `config/agent.yaml` `rec_verifier:`, `tests/agent/test_rec_verifier.py` | **done** | |
| C3 | Approval package, JSON | `runs/<id>/approval_package.json`, schema `agent/rec_schemas.py` | **done** | Examples in `docs/examples/`; ten in `eval/results/l2_final_hy/agent_runs/`. |
| C4 | Approval package, human-readable | `runs/<id>/approval_package.md`, `GET /incidents/{id}/package.md` | **done** | Same examples. |
| C5 | State machine, content hash, expiry (fail closed), decision log | `agent/rec_schemas.py`, `agent/package.py`, `decisions.jsonl` | **done** | Unit tests exist. `SUPERSEDED` is defined but no code sets it. Hash is not a signature. |
| C6 | Agent stops at the gate; nothing applied | `agent/graph.py` (`report` node), `applied_changes: Literal[0]` | **done** | No executor exists, by design. |
| C7 | API: `GET /incidents/{id}/package`, `/package.md`, `POST /incidents/{id}/decision` | `api/app.py`, `tests/api/test_package_endpoints.py` | **verified once live** | Exercised over HTTP on the live stack (package, package.md, decision, 422, 409). 17 endpoint and package tests pass. |
| C8 | Approval Gate UI (approve, reject, send back with comment) | `web/src/screens/Level2.tsx`, `web/src/lib/approval.ts`, mock in `web/src/api/mock/package.ts` | **verified once live** | Rendered against the live backend with real data (screenshots 10 to 13, 0 console errors). Mock-mode browser spec `web/e2e/approval.spec.mjs` passed when written (2 scenarios); the click-through of approve and send-back against the live backend was done over the API, not by clicking in the browser. |
| C9 | Reasoning traces per incident (Level 02) | `eval/results/l2_final_hy/agent_runs/*/trace.jsonl` (includes `rec_verifier` and `approval_gate` events) | **done** | |
| C10 | Recommendation evaluation (reference remedy, counterfactual, unsafe, abstention) | `eval/rec_scoring.py`, `eval/probes/`, `tests/eval/test_rec_scoring.py` | **done** | Results: `eval/results/l2_final_hy/report.md`. |
| C11 | Before and after evidence on an unseen set | `eval/results/l2_base_hy/`, `l2_after_hy/`, `l2_final_hy/` | **done** | All three folders are in the repository (10 of 10 scored, 0 errors, 0 read-only violations each). `l2_final_hy` is the shipped code and prompts; `l2_after_hy` is intermediate (earlier recommend prompt). Base, intermediate, final: fully correct 20%, 20%, 30% (n=10, noise about +-10 points; only `hy_05` flipped between the last two); domain 50%, 60%, 60%; component 30%, 60%, 30%; semantic 40%, 20%, 30%; ECE 0.502, 0.551, 0.515; unsafe recommendations 1, 0, 0; harmful counterfactual 2, 0, **2** (regression in the final run: `hy_04`, `hy_07`); validation measurable 29%, 57%, 43%; remedy match 43%, 43%, 32%; correct abstention 33%, 33%, 67%. Injection scoring: base run used the old scorer (see B9). Table in README "Results". |
| C12 | Design document covers Level 02 and is at most 4 pages | `docs/design.md` sections 8 to 11, `docs/design.pdf` | **done** | 4 pages (limit is 4). |
| C13 | Usage declaration for Level 02 (new prompts, role, seed, config, totals) | `docs/usage.md` section 1 and 3.9 | **done** | Totals are from `l2_final_hy`: 51 LLM calls, 162,192 tokens in, 50,989 out, 177 tool calls. |
| C14 | Live demo script with fallbacks | `docs/demo_script.md` | **needs live verification** | The offline modes (stub-LLM stack, web mock mode) are documented from the scripts and code; the Level 02 behaviour of the stub-LLM stack was not run. |
| C15 | Presentation with Level 02 | `docs/AgentM_presentation.pptx` | **see section D** | |
| C16 | Level 02 full Python test run | `.\.venv\Scripts\python -m pytest -q tests` | **done** | Final code: 543 passed, 0 failed, 1 deselected (`test_groq_smoke`, needs a key), 23.4 min. The `hx_02` failure seen in earlier runs (and in Level 01) was not a timing flake: `test_chaos.py` and `test_fresh.py` both inject `hx_02` with seed 1 on one shared platform, so the second injection drew the same source-batch file name, which ingestion's offset ledger already listed as processed; the batch was skipped and no alert fired. Fixed in `chaos/faults/_util.py::batch_name` (a name must be new on disk and in the ledger), regression test `tests/chaos/test_batch_name.py`. The same bug would have made a repeated demo injection of a batch fault silently do nothing. Level 02 test files (about 104 tests) are listed in README "Status and tests". |
| C17 | Web tests and type check on the Level 02 tree | `cd web; npm run test; npx tsc -b; npm run e2e` | **partial** | `npm run test`: 53 passed (5 files). `npx tsc -b`: clean. `npm run e2e` (Playwright, includes the new `approval.spec.mjs`) was **not run**. |
| C18 | Secret scan of new run folders and examples | `eval/results/l2_final_hy/`, `docs/examples/` | **done** | `scripts/audit_requirements.py` check R7a scanned 879 files (the 30 incident folders of the three `l2_*_hy` runs plus README and `docs/*.md`) for key patterns and the live `GROQ_API_KEY` value: no hits. `docs/examples/*.json` were re-copied from `l2_final_hy` and checked for `gsk_` and `AKIA`: none. |

## D. Presentation

`docs/AgentM_presentation.pptx` and `.pdf` were regenerated with `python scripts/make_deck.py` on 26 Dec 2026 (Level 02 slides, the Approval Gate screenshots from `docs/screenshots/`, every result number taken from `l2_final_hy`) and the PDF was exported from PowerPoint. Each page of the exported PDF was rendered to an image and inspected; see the final report for the notes.

## E. Tests

| Suite | Result on record |
|---|---|
| `python -m pytest -q tests` (Level 01 tree, 24 Dec) | 402 passed, 1 failure of `test_fresh_lifecycle[hx_02]` (then called a timing flake; actually the batch-name bug fixed in Level 02) |
| `python -m pytest -q tests` (Level 02 tree, `level2` branch, before the last prompt and setup edits) | 536 passed, 1 deselected, 1 failure of `test_fresh_lifecycle[hx_02]` (the batch-name bug, fixed afterwards) |
| `npm run test` (web, Level 01) | 38 passed |
| `npm run test` (web, Level 02 tree) | 53 passed, 5 files |
| `npx tsc -b` | clean (Level 01 and Level 02) |
| `npm run e2e` | Level 01: 2 passed. Level 02: not run (see C17) |
| `python -m pytest -q tests` (final code) | **543 passed, 0 failed, 1 deselected** (23.4 min) |
| `python scripts/audit_requirements.py` | 25 of 25 checks passed on 26 Dec 2026 (table in README "Requirements audit") |
| Clean clone, `scripts/setup.ps1` | completed in about 5 minutes (26 Dec) after fixing an abort on npm stderr warnings |
| Fake-LLM eval smoke in the clean clone | produced `PENDING_APPROVAL` packages |
| Live flow, real LLM, once per demo fault | grounded remediation, grounded remediation and a correct abstention; all `PENDING_APPROVAL`, `applied_changes` 0 |
| Real-LLM eval over `hy_01`..`hy_10` | `l2_base_hy`, `l2_after_hy` and `l2_final_hy` (final): 10 of 10 scored each, 0 errors, 0 read-only violations |

## F. Left for the team before presenting

1. **Needs a human:** decide whether to merge or push the `level2` branch; keep the GitHub repo public.
2. Secret scan of the `l2_*_hy` folders is done (C18, audit R7a); re-run `python scripts/audit_requirements.py` if anything is added before pushing.
3. Run the Playwright e2e (`cd web; npm run e2e`) once for `approval.spec.mjs`.
4. Done: the live flow was run once per demo fault and the Approval Gate screenshots (`10` to `13`) are in the README and deck.
5. **Needs a human:** rehearse `docs/demo_script.md` end to end twice with the real key. Fallback: `docs/examples/` and the offline modes.
6. Upload the presentation PDF to Google Drive ("Anyone with the link can view") and paste the link in the form.
