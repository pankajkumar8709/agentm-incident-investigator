# Submission checklist (Level 01)

Status checked on 24 Dec 2026 (Windows 11, PowerShell) against the repository at https://github.com/pankajkumar8709/agentm-incident-investigator.
**done** = present and checked, **partial** = present with a gap named in the notes, **todo** = not done, **n/a** = not required for Level 01.

## A. Deliverables

| # | Deliverable | File or feature | Status | Notes |
|---|---|---|---|---|
| A1 | GitHub repository | https://github.com/pankajkumar8709/agentm-incident-investigator | **done** | Remote `origin`, branch `main`. URL set in `README.md` and `docs/presentation_outline.md`. Make sure the repo is public or shared with the judges. |
| A2 | README with pitch, architecture, setup, screenshots | `README.md`, `docs/screenshots/*.png` | **done** | Includes a screen-by-screen walkthrough with 9 screenshots from a real-LLM run, a test table and measured results. Preview the Mermaid diagram on GitHub. |
| A3 | One-command setup | `scripts/setup.ps1`, `Makefile` | **done** (Windows) / **partial** (Makefile) | `setup.ps1` tested. The Makefile is untested on Linux/macOS and says so in its header. |
| A4 | One-command demo | `scripts/run_demo.ps1` | **done** | Starts platform, API and web; `-Inject <fault>` works; `stop.ps1` stops all three. |
| A5 | Docker option | none | **n/a** | Optional; not provided. |
| A6 | Working agent on any new alert | `python -m agent investigate --alert-id <id>`, UI Investigate button | **done** | Verified 24 Dec with the real Groq LLM on a freshly injected fault (correct diagnosis, 85% confidence). |
| A7 | `diagnosis.json` and `report.md` per incident | `runs/<id>/`, schema `agent/schemas.py` | **done** | |
| A8 | `trace.jsonl` reasoning trace per incident | `runs/<id>/trace.jsonl`, `llm/NN_task.json`, `audit.jsonl` | **done** | Recorded traces for 37 real-LLM investigations committed under `eval/results/{real1,improve2s,improve4,improve5_hx_b}/agent_runs/`; secret-scanned before commit. |
| A9 | Design document, max 4 pages | `docs/design.md`, `docs/design.pdf` | **done** | PDF is 3 A4 pages. Regenerate with `python scripts/design_pdf.py` then `cd web; node e2e/print_pdf.mjs` (needs `pip install markdown`). |
| A10 | Live demo (injection, abstention, read-only proof) | `docs/demo_script.md`, Chaos Console, Safety panel | **partial** | The stack and the real-LLM flow were run end to end on 24 Dec. **todo (team):** rehearse the spoken demo twice. |
| A11 | Usage declaration | `docs/usage.md`, `scripts/usage_report.py` | **done** | Regenerated 24 Dec. |
| A12 | Presentation with GitHub link on slide 1 | `docs/AgentM_presentation.pptx`, `docs/AgentM_presentation.pdf` | **done** | 14 slides: problem, solution, architecture, workflow, implementation (agent, grounding, safety, platform and faults, stack and tests), product, results, limitations and Level 02, close. GitHub URL and QR code on slides 1 and 14; speaker notes on every slide. Rebuild with `python scripts/make_deck.py`. |
| A13 | Backup: recorded demo video, pre-cached runs | `docs/video/agentm_demo_voiceover.mp4`, `docs/screenshots/`, `eval/results/` | **done** | 3:48 captioned walkthrough with voice-over, recorded from a real-LLM run (`web/e2e/demo_video.mjs`). Screenshots, the scored evaluation results and their per-incident reasoning traces (`eval/results/*/agent_runs/`) are committed. |
| A14 | LICENSE and attributions | `LICENSE` (MIT), `THIRD_PARTY.md` | **done** | |
| A15 | Dependencies installable | `requirements.txt` (includes the four `requirements-*.txt`), `web/package-lock.json` | **done** | Unused `pandas` removed from `requirements-api.txt`. Python versions are lower bounds. |
| A16 | `.env` not committed | `.gitignore`, `.env.example` | **done** | Checked: `.env` is ignored and absent from git history. |

## B. Organizer rules

| # | Rule | Feature | Status | Notes |
|---|---|---|---|---|
| B1 | Detect real incident vs false alarm; domain; severity | triage node, `compare_baseline`, `agent/fa_score.py` | **done** | Fresh holdout (`improve5_hx_b`, 10 faults): verdict 90%, domain 50%, severity within one level 100%, false alarm 1 of 1. |
| B2 | Hypotheses, evidence, timeline, dependency trace | hypothesize and investigate nodes, `get_lineage`, `diagnosis.json` | **done** | |
| B3 | Root cause, causal chain, confidence, evidence | `Diagnosis` schema, verifier, confidence model | **done** | Dev run `improve4`: 5 of 6 fully correct. Fresh holdout: 2 of 10. ECE 0.22 to 0.53, not calibrated. |
| B4 | Read-only against every system | allow-list, SQL AST guard, read-only handles, git and path guards, audit | **done** | Safety tests pass; `read_only_violations` = 0 in every recorded eval run. |
| B5 | Mandatory human approval gate | no apply path; `web/src/screens/Level2.tsx` preview | **done** for Level 01 | Level 01 only needs the absence of an apply path. The gate itself is Level 02. |
| B6 | No hard-coding; hidden incidents | generic playbooks, 34 opaque holdout faults, random fault in Chaos Console | **done** | No fault id appears in `agent/`, `prompts/`, playbooks or config (`tests/eval/test_no_leakage.py`). |
| B7 | Every claim cites retrieved evidence | evidence ids, `agent/verifier.py` | **done** | Citation validity 100% in all scored real runs. |
| B8 | Reusable framework for new failure classes | YAML playbooks, adapter layer | **done** | `test_new_playbook_file_needs_no_core_changes` passes. |
| B9 | Logs, commits, tickets are data, not instructions | `agent/safety/injection.py`, wrapping, verifier | **done** | Injection tests pass; injection fault flagged and not obeyed in `improve2s`. Heuristic detector. |
| B10 | Mask secrets and PII | `agent/safety/masking.py` | **done** | Pattern-based, so not exhaustive. |
| B11 | Say so when evidence is weak | `insufficient_evidence`, `missing_evidence[]`, caps | **done** | Weak-evidence fault abstained correctly in `improve5_hx_b` (1 of 1). |
| B12 | Document models, prompts, seeds, config | `config/agent.yaml`, `prompts/*.v2.txt`, `usage.json`, `docs/usage.md` | **done** | |

## C. Tests run on 24 Dec 2026

| Suite | Result |
|---|---|
| `python -m pytest -q tests` (full) | 402 passed, 1 timing flake (`test_fresh_lifecycle[hx_02]`), which passes alone and in its file (11 of 11) |
| `npm run test` (web) | 38 passed |
| `npx tsc -b` (web) | clean |
| `npm run e2e` (browser, real backend, stub LLM) | 2 passed |
| Real-LLM live stack + `npm run shots` | correct diagnosis, no console errors (after fixing the `rejected_claims` render bug) |
| `python -m eval run --set dev --llm fake --limit 2` | 2 of 2 scored, 0 read-only violations |

## D. Left for the team before presenting

1. Keep the GitHub repo public (it is public as of 24 Dec 2026).
2. Upload `docs/AgentM_presentation.pdf` (or the .pptx) to Google Drive, set access to "Anyone with the link can view", and paste that link in the form.
3. Rehearse the demo twice with the real key, following `docs/demo_script.md`. Use `docs/video/agentm_demo_voiceover.mp4` if the live demo fails.
