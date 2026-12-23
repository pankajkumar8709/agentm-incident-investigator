# Submission checklist (Level 01)

Status was set by inspecting the repository on the day this file was written (Windows, PowerShell). **done** = present and checked, **partial** = present with a gap named in the notes, **todo** = not done. Re-check before submitting; other parts of the repo were still changing.

## A. Deliverables

| # | Deliverable | File or feature | Status | Notes |
|---|---|---|---|---|
| A1 | GitHub repository | this repo | **todo** | `git log` shows no commits yet and no remote is configured. Commit, push, make it accessible to judges, and put the URL in `README.md` (`<GITHUB_URL>`), `docs/presentation_outline.md` and slide 1. |
| A2 | README with pitch, architecture, setup | `README.md` | **done** | Mermaid diagram not rendered-checked outside GitHub; preview it on GitHub after the push. |
| A3 | One-command setup | `scripts/setup.ps1`, `Makefile` | **done** (Windows) / **partial** (Makefile) | `setup.ps1 -SkipWeb` was run end to end (venv, `pip install -r requirements.txt`, `pip check`, import smoke test, `.env` key check). The web step was only dry-run (`npm install --dry-run`, "up to date") to avoid touching a live `node_modules`. The Makefile has not been run (no `make` here). |
| A4 | One-command demo | `scripts/run_demo.ps1` (uses `scripts/dev.ps1`) | **done** | Run once with a temporary data directory: started platform, API, web; `/healthz` and port 5173 answered; `-Inject schema_rename_column` worked; `stop.ps1` stopped all three. |
| A5 | Docker option | none | **todo** (optional) | BUILD_PLAN lists it; CONTRACTS says no Docker. Decide whether to skip. |
| A6 | Working agent on any new alert | `python -m agent investigate --alert-id <id> \| --alert-file <json>` | **done** | Verified with `--llm fake` on a freshly injected fault. Real-LLM runs exist in `eval/results/*/agent_runs/`. |
| A7 | `diagnosis.json` and `report.md` per incident | `runs/<id>/`, schema `agent/schemas.py` | **done** | Present in every recorded run directory. Level 02 approval package not required for Level 01. |
| A8 | `trace.jsonl` reasoning trace per incident | `runs/<id>/trace.jsonl`, plus `llm/NN_task.json`, `audit.jsonl` | **done** | |
| A9 | Design document, max 4 pages | `docs/design.md` | **partial** | About 2,100 words, section list per brief. No PDF was produced, so the page count is unverified. Export to PDF and check it is 4 pages or fewer; re-check numbers in section 8 after the final eval run. |
| A10 | Live demo (injection, abstention, read-only proof) | `docs/demo_script.md`, Chaos Console, Safety panel | **partial** | Script written with fallbacks. Not yet rehearsed end to end with the real key; the weak-evidence step is unrehearsed and the abstention behavior is unmeasured (no weak-evidence fault in any real run). |
| A11 | Usage declaration | `docs/usage.md`, `scripts/usage_report.py` | **done** | Generated from 38 `usage.json` files (20 Groq, 18 fake stub). Re-run `python scripts\usage_report.py` after the final eval run. Copyright holder in `LICENSE` is "AgentM team"; edit if needed. |
| A12 | Presentation with GitHub link on slide 1 | `docs/presentation_outline.md` | **partial** | Outline and speaker notes done. The slide deck itself and its shareable link are **todo**. |
| A13 | Backup: recorded demo video, pre-cached runs | `eval/results/*/agent_runs/` (recorded runs), `web/shots/` (git-ignored screenshots) | **partial** | Recorded agent runs exist. **todo:** record the video, copy screenshots into the deck, make sure the `runs/` demo incidents exist before going on (`runs/` is git-ignored). |
| A14 | LICENSE and attributions | `LICENSE` (MIT), `THIRD_PARTY.md` | **done** | |
| A15 | Dependencies pinned and installable | `requirements.txt` (includes the four `requirements-*.txt`) | **partial** | Installs and `pip check` passes. Versions are lower bounds, not pinned; consider `pip freeze > requirements.lock`. `pandas` is listed in `requirements-api.txt` but nothing imports it. |
| A16 | `.env` not committed | `.gitignore`, `.env.example` | **done** | `.env` is ignored. There is no commit yet, so re-check `git status` before the first one. |

## B. Organizer rules (BUILD_PLAN section 2)

| # | Rule | Feature | Status | Notes |
|---|---|---|---|---|
| B1 | Detect real incident vs false alarm; domain; severity | triage node, `compare_baseline`, `agent/fa_score.py` | **partial** | Works end to end. Quality is low: verdict 50% and domain 60% on the largest real run (`real1`, 12 faults); the false-alarm fault was misclassified in both real runs that included it. |
| B2 | Hypotheses, evidence, timeline, dependency trace | hypothesize and investigate nodes, `get_lineage`, `diagnosis.json` | **done** | Fields are produced and checked by the verifier; correctness of content is covered by B3. |
| B3 | Root cause, causal chain, confidence, evidence | `Diagnosis` schema, verifier, confidence model | **partial** | Present. Root cause fully correct in 1 of 12 (`real1`) and 1 of 5 (`improve2s`). ECE 0.17 to 0.52, not calibrated. |
| B4 | Read-only against every system | allow-list, SQL AST guard, read-only handles, git and path guards, audit | **done** | `tests/agent/test_safety_guard.py` passed (part of a 136-test subset run today); `read_only_violations` = 0 in every recorded eval run. |
| B5 | Mandatory human approval gate | stub: `approval.state = NOT_STARTED`, no apply path, `web/src/screens/Level2.tsx` | **partial** | Level 01 only needs the absence of an apply path. The gate itself is Level 02 and not built. |
| B6 | No hard-coding; hidden incidents | generic playbooks, 14 opaque holdout faults, random fault in Chaos Console | **partial** | None of the 32 fault ids occurs in `agent/`, `prompts/`, playbooks or config (grepped). Holdout was run on 4 of 14 faults, 2 timed out. |
| B7 | Every claim cites retrieved evidence | evidence ids, `agent/verifier.py` | **done** | Citation validity 100% in all scored real runs. |
| B8 | Reusable framework for new failure classes | YAML playbooks, adapter layer | **done** | Test `test_new_playbook_file_needs_no_core_changes` exists (not run today). Real GCP or Airflow adapters are not implemented. |
| B9 | Logs, commits, tickets are data, not instructions | `agent/safety/injection.py`, wrapping, verifier | **partial** | 1 of 1 resisted in `improve2s`, 0 of 1 in `real1` (earlier prompts). Heuristic detector; sample of one fault per run. |
| B10 | Mask secrets and PII | `agent/safety/masking.py` | **done** | Tests in `tests/agent/test_masking_injection.py` and `test_masking_utf8.py` passed today. Pattern-based, so not exhaustive. |
| B11 | Say so when evidence is weak | `insufficient_evidence`, `missing_evidence[]`, caps | **partial** | Mechanism works and is used. Correct abstention is unmeasured: weak-evidence faults (`weak_partial_telemetry`, `ho_13`) have not been run with a real LLM. |
| B12 | Document models, prompts, seeds, config | `config/agent.yaml`, `prompts/*.v2.txt`, `usage.json`, `docs/usage.md` | **done** | |

## C. Open items, in priority order

1. Commit and push; set the real URL everywhere (A1).
2. Finish a complete real evaluation over all 32 faults (or at least all 14 holdout faults) after the final code freeze, using a paid key or several days of free quota; refresh `docs/design.md` section 8, `README.md` "Honest status", slide 8 and `python scripts\usage_report.py` (A9, A11, B1, B3, B6, B11).
3. Rehearse the demo twice with the real key; record the backup video (A10, A13).
4. Build the deck and export `docs/design.md` to a PDF of 4 pages or fewer (A9, A12).
5. Run the full Python test suite (`python -m pytest -q tests`). It exceeded our 400-second limit today and was not completed; only a 136-test safety and verifier subset was run and passed.
6. Run `make setup` on a Linux or macOS machine, or drop the Makefile claim (A3).
7. Optional: pin versions, remove `pandas` from `requirements-api.txt`, correct `agent/README.md` (still refers to `prompts/*.v1.txt`; files are `*.v2.txt`).
