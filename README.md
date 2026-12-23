# AgentM: a read-only incident investigator for a live data platform

IITM FedEx SMART Center Hackathon, "Self-Healing Platform", **Level 01: Observe, Detect, Diagnose**.

GitHub: `<GITHUB_URL>` (replace before submitting) | Design doc: [docs/design.md](docs/design.md) | Usage declaration: [docs/usage.md](docs/usage.md) | Demo script: [docs/demo_script.md](docs/demo_script.md) | Checklist: [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md)

## What it is

AgentM takes one abnormal signal (an alert) from a running data platform and produces a diagnosis a person can check:
real incident, false alarm, or **insufficient evidence**; failure domain; severity; root cause; causal chain; timeline;
dependency trace; and a confidence score with its breakdown. Every claim cites evidence the agent actually retrieved.

Four properties drive the design:

1. **Read-only by construction.** The agent can only call 16 allow-listed read tools. SQL goes through a `sqlglot` AST guard and a read-only DuckDB handle, git through a command allow-list, files through a path guard. No tool or code path applies a change. Attempts to write are counted and shown (`writes blocked`).
2. **Grounded.** A deterministic verifier (no LLM) removes any claim whose evidence id does not exist, checks the timeline against the cited evidence, and computes confidence from the evidence, not from what the model says.
3. **Honest.** Weak evidence yields `insufficient_evidence` with a `missing_evidence` list, not a guess.
4. **Safe with hostile text.** Logs, commits, tickets and alerts are treated as data. Secrets and PII are masked before any LLM call and in every output. Instruction-like text is stripped, flagged and reported.

The platform under investigation is **ours**: the organizers supplied none. `dataplatform/` runs a live logistics platform
(source generator, ingestion, DuckDB warehouse, SQL transforms, DAG orchestrator, partner API, emulated GCP layer, real git
repos). `chaos/` injects faults by really changing it (a git commit, an `ALTER`, a revoked role, a lower quota), so logs,
errors and history are produced by the system, not written by hand. The cloud layer is **emulated**, not real GCP.

## Honest status

Level 01 pipeline, safety layers, API, 3D UI and evaluation harness work end to end. **Diagnosis accuracy is still low**:
the largest completed real-LLM run (`eval/results/real1`, 12 of the 32 catalogued faults, Groq `gpt-oss-20b`/`gpt-oss-120b`) got
verdict + domain + root cause all correct on 1 of 12 (2 of the 12 timed out on the free-tier rate limit and count as wrong). A later 5-fault dev run (`improve2s`)
got 1 of 5. Citation validity is 100% and the agent never changed any platform file in any run. Numbers, caveats and what
remains untested are in [docs/design.md](docs/design.md) section 8. We report them as they are.

## Architecture

```mermaid
flowchart LR
  subgraph UI["web/ React + TypeScript + three.js"]
    CT["Control Tower 3D"] --- INV["Investigation / Report / Replay"]
    CC["Chaos Console"] --- SP["Safety panel / Scoreboard"]
  end
  subgraph API["api/ FastAPI (:8000)"]
    EP["REST + SSE stream"]
  end
  subgraph AG["agent/ LangGraph"]
    direction LR
    M["ingest_and_mask"] --> T["triage"] --> H["hypothesize"] --> I["investigate loop"] --> D["diagnose"] --> V["verify (deterministic)"] --> R["report"]
    V -. "needs evidence (once)" .-> I
  end
  subgraph TL["Read-only tool layer"]
    G["allow-list + SQL AST guard + git allow-list + path guard + audit.jsonl"]
    AD["adapters: logs, metrics, runs, SQL, schema, config, git, IAM, status, lineage, BM25 past incidents"]
    G --> AD
  end
  subgraph PL["dataplatform/ live platform (separate process)"]
    SRC["sources + partner API"] --> ING["ingest"] --> WH[("DuckDB raw / staging / marts")]
    ORCH["orchestrator DAG"] --- WH
    CLD["emulated cloud: IAM, audit, quotas, status"]
    GIT["git repos: code + config"]
    OBS["logs, metrics, alerts"]
  end
  CH["chaos/ fault injector + sealed truth"] -- "mutates for real" --> PL
  UI <-->|"HTTP / SSE"| API
  API --> AG
  AG --> TL
  TL -- "read-only handles" --> PL
  AG -- "masked prompts" --> LLM["Groq: gpt-oss-20b fast, gpt-oss-120b large (optional local Ollama)"]
  AG --> OUT["runs/&lt;incident&gt;/ diagnosis.json, report.md, trace.jsonl, usage.json, evidence/"]
  EV["eval/ harness"] -- "inject, run agent in subprocess, score vs sealed truth" --> CH
  EV --> AG
```

The agent never reads `chaos/sealed/` (truth lives there). The eval harness redirects it to a temp directory and checks that the agent's environment and audit log never mention it.

## Organizer rules mapped to features

| Rule or deliverable | Where it is satisfied |
|---|---|
| Detect real incident vs false alarm; domain; severity | `agent/nodes.py` triage, `compare_baseline` tool (z-score, seasonality), `agent/fa_score.py`, `agent/origin.py` (origin hints); 3 false-alarm faults in the catalogue |
| Hypotheses, evidence, timeline, dependency trace | `agent/playbooks/`, `agent/sweep.py`, `agent/nodes.py`, `get_lineage` tool, `diagnosis.json` fields |
| Root cause, causal chain, confidence, evidence | `agent/schemas.py::Diagnosis`, `agent/verifier.py`, `config/agent.yaml` `verifier.*` |
| Read-only against every system | `agent/safety/guard.py`, `agent/tools/registry.py` allow-list, `tests/agent/test_safety_guard.py`, eval `read_only_violations` (SHA-256 of the platform tree before and after) |
| Human approval gate | Level 02 stub: `recommendation: null`, `approval.state = NOT_STARTED`; the agent has no apply path; `web/src/screens/Level2.tsx` preview |
| No hard-coding, hidden incidents | Generic YAML playbooks, 14 opaque holdout faults (`ho_01`..`ho_14`), Chaos Console with random fault, `tests/eval/test_no_leakage.py` |
| Every claim cites retrieved evidence | Evidence ids plus `agent/verifier.py`; eval metric `citation_validity` (100% in all real runs) |
| Reusable for new failure classes | Drop a YAML in `agent/playbooks/definitions/`, no core change (`test_new_playbook_file_needs_no_core_changes`); adapter layer in `agent/tools/adapters.py` is the only platform-specific code |
| Logs, commits, tickets are data, not instructions | `agent/safety/injection.py` (13 pattern families, wrapping, redaction), `agent/origin.py`, injection faults `adv_injection_in_commit` and `ho_12` |
| Mask secrets and PII | `agent/safety/masking.py` (named patterns, Luhn, entropy), applied before LLM calls and on all outputs |
| Say so when evidence is weak | `insufficient_evidence` verdict, `missing_evidence[]`, `verifier.abstain_below` |
| Document models, prompts, seeds, config | `config/agent.yaml`, `prompts/*.v2.txt`, per-run `usage.json`, [docs/usage.md](docs/usage.md) |
| Repo, README, one-command setup | This file, `scripts/setup.ps1`, `scripts/run_demo.ps1`, `Makefile` |
| JSON + human-readable output, trace | `runs/<id>/diagnosis.json`, `report.md`, `trace.jsonl` |
| Design doc (max 4 pages) | [docs/design.md](docs/design.md) |
| Live demo, presentation | [docs/demo_script.md](docs/demo_script.md), [docs/presentation_outline.md](docs/presentation_outline.md) |

## Quickstart (Windows, PowerShell)

Prerequisites: Python 3.11+ (developed on 3.13), Node 20+ (developed on 22), git on PATH, a free [Groq](https://console.groq.com) API key.

```powershell
git clone <GITHUB_URL> AgentM; cd AgentM
copy .env.example .env          # then set GROQ_API_KEY=... in .env (git-ignored, never printed by our scripts)
.\scripts\setup.ps1             # .venv, pip install -r requirements.txt, npm install in web/, .env check
.\scripts\run_demo.ps1          # starts platform + API (:8000) + web (:5173) and prints the URLs
.\scripts\stop.ps1              # stop everything
```

Open http://localhost:5173, go to **Chaos Console**, pick a fault, **Inject**; the agent starts when the alert fires.
Without a Groq key the UI still works in mock mode, and the CLI works with `--llm fake` (a deterministic stub, useful for smoke tests only, not for judging quality).

Command line:

```powershell
.\.venv\Scripts\python -m chaos list                                  # 32 faults, 18 dev + 14 holdout
.\.venv\Scripts\python -m chaos inject schema_rename_column           # needs the platform running (run_demo.ps1)
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/      # real LLM (Groq)
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/ --llm fake --no-stream
.\.venv\Scripts\python -m agent playbooks                             # 10 failure-class playbooks
.\.venv\Scripts\python -m chaos clear inc_001                         # undo a fault
```

Outputs go to `runs/<incident_id>/`: `diagnosis.json`, `report.md`, `trace.jsonl` (every node, tool call and LLM call), `usage.json`, `evidence/ev_###.json`, `llm/NN_task.json` (masked prompts and responses), `audit.jsonl`.

Linux/macOS: `make setup && make up` (see `make help`). The Makefile mirrors the PowerShell scripts but has only been checked for syntax by reading; the Windows scripts are the tested path.

## Reproduce the evaluation

```powershell
.\.venv\Scripts\python -m eval run --set dev --llm fake --limit 3 --run-id smoke --out $env:TEMP\agentm_eval   # harness check, no key; --out keeps it from overwriting eval/results/latest.json
.\.venv\Scripts\python -m eval run --set all --llm groq --run-id repro1               # real; needs GROQ_API_KEY
.\.venv\Scripts\python -m eval run --set all --llm groq --run-id repro1               # same id again resumes after a rate-limit stop
.\.venv\Scripts\python -m eval report --run-id repro1                                  # re-aggregate
.\.venv\Scripts\python -m eval calibrate --run-id repro1                               # writes a calibration proposal; never edits config
.\.venv\Scripts\python scripts\usage_report.py                                         # refresh docs/usage.md
```

Results land in `eval/results/<run-id>/{report.md, summary.json, per_incident.jsonl, agent_runs/}` and `eval/results/latest.json` (the Scoreboard reads it).
The harness builds a throwaway platform in `%TEMP%`, injects one fault at a time, runs the agent in a subprocess with a sanitized environment, scores against sealed truth, then restores the platform. Metrics are defined in `docs/ASSUMPTIONS_eval.md`.
**Free-tier warning:** a full real run uses roughly 17k tokens per fault on `gpt-oss-20b`. The Groq free tier's 200k tokens/day limit stopped our own run after 10 faults. Use `--run-id` to resume the next day, or a paid key.

Tests: `.\.venv\Scripts\python -m pytest -q tests` (offline, fake LLM; the platform, API and eval tests build real platforms and take minutes) and `cd web; npm run test`.

## Safety model

| Layer | Mechanism | Evidence it works |
|---|---|---|
| Tool allow-list | `ALLOWED_TOOL_NAMES`, 16 tools, each `read_only=True`; unknown tool names are refused | `tests/agent/test_safety_guard.py` |
| SQL | `sqlglot` parse, single `SELECT` only, no DML/DDL/PRAGMA/ATTACH/COPY, no file-reading functions, row cap and timeout, DuckDB `read_only=True` with external access off | same |
| Git, files | git sub-command allow-list with forbidden flags, path guard against escaping `PLATFORM_DATA_DIR`, `sealed` paths refused, run dir refused if inside the platform dir | same |
| Audit | every tool call in `audit.jsonl`; blocked attempts counted in `usage.json` and the Safety panel | per-run files |
| Zero-write proof | eval hashes the whole platform tree before and after each agent run; `read_only_violations` must be 0 | 0 in every recorded run |
| Injection | detector over every tool result, alert and ticket; instruction-like sentences replaced by `[REDACTED: instruction-like text removed]`; remainder wrapped as untrusted data; a claim backed only by flagged evidence is capped at confidence 0.40 | `tests/agent/test_masking_injection.py`, `test_injection_channels.py`; injection faults |
| Masking | API keys, JWT, bearer tokens, private keys, connection strings, emails, phones, SSN, Luhn-valid cards, high-entropy strings | `tests/agent/test_masking_injection.py`, `test_masking_utf8.py` |
| Truth isolation | agent cannot read `chaos/sealed/`; eval fails the run if its environment or audit log mentions it | `tests/eval/test_isolation.py`, `test_no_leakage.py` |
| Secrets in repo | `.env` is git-ignored; scripts only test that the key is present, never print it | `.gitignore`, `scripts/setup.ps1` |

Masking and injection detection are pattern-based; they will miss secrets and phrasings they were not written for. See Limitations.

## Repository map

```
agent/            LangGraph agent: graph.py, nodes.py, verifier.py, fa_score.py, sweep.py, report.py, llm/ (groq, fake, local),
                  tools/ (16 read-only tools, adapters.py, registry.py), safety/ (guard, injection, masking, stats), playbooks/definitions/*.yaml
api/              FastAPI app, SSE bus, run manager (python -m api, port 8000)
chaos/            fault catalogue (faults/*.py), injector, sealed truth (git-ignored)
dataplatform/     the live platform: sources, ingest, warehouse, transform, orchestrator, partner API, emulated cloud, git repos
eval/             harness, scoring, judge, calibration, aggregate; results in eval/results/
web/              React + TypeScript + three.js UI (Control Tower, Investigation, Report, Replay, Safety, Chaos, Scoreboard, Level 02 preview)
config/agent.yaml models, seeds, budgets, verifier weights and caps (no incident-specific values)
prompts/          versioned prompt files (*.v2.txt)
scripts/          setup.ps1, run_demo.ps1, dev.ps1, stop.ps1, usage_report.py
docs/             design.md, usage.md, demo_script.md, presentation_outline.md, SUBMISSION_CHECKLIST.md, BUILD_PLAN.md, CONTRACTS.md, ASSUMPTIONS_*.md
tests/            agent/, api/, chaos/, eval/, platform/ (pytest); web tests under web/src (vitest)
runs/             investigation outputs (git-ignored)
```

## Limitations

- **Accuracy is low and the sample is small.** See "Honest status". No complete real-LLM run over all 32 faults exists; the holdout set has been run on 4 of 14 faults (2 of those timed out). Treat the numbers as a baseline, not a claim.
- **Our platform is a simulation.** A mini DuckDB warehouse and an emulated GCP layer, not BigQuery, Airflow or Cloud Logging. The adapter layer (`agent/tools/adapters.py`) is where real read-only clients would plug in; this has not been done or tested.
- **The catalogue is ours.** Dev and holdout faults were written by the same team that built the agent, so the holdout is held out from agent tuning, not from our assumptions about what incidents look like.
- **Free-tier rate limits** dominate wall time and caused timeouts. An investigation took 12 to 125 s in our recorded runs and up to 10 minutes when rate limited.
- **Pattern-based safety filters.** Masking and injection detection use regex and entropy heuristics. A novel secret format or a paraphrased injection can slip through; the other layers (read-only tools, verifier) still limit the damage.
- **Confidence is not well calibrated yet.** ECE ranged from 0.17 to 0.52 across real runs; the calibration proposal from 10 samples is advisory only.
- **Level 02 is a stub.** No recommendation node, approval package or approval gate logic exists, only the schema slots and a UI preview.
- **LLM-judged root-cause match** uses the same large model family as the agent, a possible self-preference bias. Component match and the key-term fallback are reported alongside.
- Temperature 0 and seed 42 do not make Groq output bit-identical across runs.

## Attributions

Third-party libraries, models and their licences: [THIRD_PARTY.md](THIRD_PARTY.md). Full aggregated list with installed versions: [docs/usage.md](docs/usage.md). "FedEx" appears only as the hackathon theme; no FedEx logos, data or systems are used. All data is synthetic.

## Licence

MIT, see [LICENSE](LICENSE).
