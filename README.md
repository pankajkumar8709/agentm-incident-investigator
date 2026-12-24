# AgentM: a read-only incident investigator for a live data platform

IITM FedEx SMART Center Hackathon, "Self-Healing Platform", **Level 01: Observe, Detect, Diagnose**. Team **Iterative Crusaders**.

**GitHub:** https://github.com/pankajkumar8709/agentm-incident-investigator | Design doc: [docs/design.md](docs/design.md) | Presentation: [PPTX](docs/AgentM_presentation.pptx) / [PDF](docs/AgentM_presentation.pdf) | Usage declaration: [docs/usage.md](docs/usage.md) | Demo script: [docs/demo_script.md](docs/demo_script.md) | Checklist: [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md)

![AgentM diagnosis report for a schema change, produced by the real LLM](docs/screenshots/04-diagnosis-report.png)

**Demo video (3 min 48 s, captioned, with voice-over):** [docs/video/agentm_demo_voiceover.mp4](docs/video/agentm_demo_voiceover.mp4). It shows a full run with the real LLM: the healthy platform, a schema fault injected from the Chaos Console, the alert firing, the live investigation, the diagnosis report (real incident, Schema Contract, 90% confidence), the timeline replay, the Safety panel and the Scoreboard. To re-record it: `.\web\scripts\e2e-stack.ps1 up -Real`, then `cd web; node e2e/demo_video.mjs`.

## Submission contents

| Required item | Where it is |
|---|---|
| Code | `agent/`, `api/`, `chaos/`, `dataplatform/`, `eval/`, `web/`, `tests/`, `config/`, `prompts/`, `scripts/` |
| README | this file |
| Design document | [docs/design.md](docs/design.md) and [docs/design.pdf](docs/design.pdf) (3 pages) |
| Reasoning traces | Every investigation writes `trace.jsonl` (each graph node, tool call, LLM call, security flag and verifier result, in order), `llm/NN_task.json` (masked prompts and responses), `audit.jsonl`, `evidence/` and the final `diagnosis.json` + `report.md`. Recorded real-LLM traces for every scored fault: [eval/results/improve5_hx_b/agent_runs/](eval/results/improve5_hx_b/agent_runs) (10 holdout faults), [improve4](eval/results/improve4/agent_runs) (6 dev faults), [improve2s](eval/results/improve2s/agent_runs) (includes the prompt-injection fault), [real1](eval/results/real1/agent_runs). Example: [`eval_hx_04/trace.jsonl`](eval/results/improve5_hx_b/agent_runs/eval_hx_04/trace.jsonl). |
| Approval packages | Level 02 only, not part of this Level 01 submission. Level 01 is diagnosis-only by design: every `diagnosis.json` carries `recommendation: null` and `approval.state: NOT_STARTED`, and the agent has no code path that applies a change. The planned gate is previewed in the UI (`/level2`, [screenshot](docs/screenshots/09-level2-preview.png)) and described in [docs/design.md](docs/design.md) section 10. |
| Usage declaration | [docs/usage.md](docs/usage.md) (models, tokens, prompts with SHA-256 hashes, seeds, libraries) |
| Presentation | [docs/AgentM_presentation.pdf](docs/AgentM_presentation.pdf) / [.pptx](docs/AgentM_presentation.pptx) |
| Demo video | [docs/video/agentm_demo_voiceover.mp4](docs/video/agentm_demo_voiceover.mp4) |

## What it is

AgentM takes one abnormal signal (an alert) from a running data platform and produces a diagnosis a person can check:
real incident, false alarm, or **insufficient evidence**; failure domain; severity; root cause; causal chain; timeline;
dependency trace; and a confidence score with its breakdown. Every claim cites evidence the agent actually retrieved.

Four properties drive the design:

1. **Read-only by construction.** The agent can only call 17 allow-listed read tools. SQL goes through a `sqlglot` AST guard and a read-only DuckDB handle, git through a command allow-list, files through a path guard. No tool or code path applies a change. Attempts to write are counted and shown (`writes blocked`).
2. **Grounded.** A deterministic verifier (no LLM) removes any claim whose evidence id does not exist, checks the timeline against the cited evidence, and computes confidence from the evidence, not from what the model says.
3. **Honest.** Weak evidence yields `insufficient_evidence` with a `missing_evidence` list, not a guess.
4. **Safe with hostile text.** Logs, commits, tickets and alerts are treated as data. Secrets and PII are masked before any LLM call and in every output. Instruction-like text is stripped, flagged and reported.

The platform under investigation is **ours**: the organizers supplied none. `dataplatform/` runs a live logistics platform
(source generator, ingestion, DuckDB warehouse, SQL transforms, DAG orchestrator, partner API, emulated GCP layer, real git
repos). `chaos/` injects faults by really changing it (a git commit, an `ALTER`, a revoked role, a lower quota), so logs,
errors and history are produced by the system, not written by hand. The cloud layer is **emulated**, not real GCP.

## Level 01 status

Every Level 01 deliverable is built and runs end to end: the live platform, the fault injector, the read-only agent, the API,
the web UI, the evaluation harness and the documentation. The tables below say what was tested and what the agent scores.

**Tests (run on Windows 11, Python 3.13, Node 22):**

| Suite | Command | Result |
|---|---|---|
| Python (agent, API, chaos, eval, platform) | `.\.venv\Scripts\python -m pytest -q tests` | 402 passed, 1 timing flake (`test_fresh_lifecycle[hx_02]` under load; passes alone and in its file, 11 of 11) in 28.6 min |
| Web unit tests | `cd web; npm run test` | 38 passed |
| Web type check | `cd web; npx tsc -b` | clean |
| Browser end to end (real backend, stub LLM) | `cd web; npm run e2e` | 2 passed |
| Live stack with the real LLM (Groq) | `web\scripts\e2e-stack.ps1 up -Real` + `npm run shots` | fault injected, alert fired, agent diagnosed it correctly (screenshots below), no console errors |

**Diagnosis quality (real LLM, Groq `gpt-oss-20b` fast / `gpt-oss-120b` large, temperature 0, seed 42):**

| Run | Faults | All three correct (verdict, domain, root cause) | Verdict | Domain | Citations valid | Read-only violations |
|---|---|---|---|---|---|---|
| `improve4` (dev set) | 6 | 5 of 6 (83%) | 83% | 83% | 100% | 0 |
| `improve5_hx_b` (10 fresh holdout faults `hx_*`, never used for tuning) | 10 | 2 of 10 (20%) | 90% | 50% | 100% | 0 |
| `real1` (first full-pipeline run, older prompts) | 12 | 1 of 12 | 50% | 60% | 100% | 0 |

The agent is good at saying *whether* something is wrong (verdict 90% on unseen faults) and at grounding: every claim
in every scored run cites evidence that exists, and the platform was byte-identical before and after every run. It is
weaker at naming the right failure domain on unseen faults (50%), so the full "all three correct" rate on the holdout is
20%. On the dev set, which the prompts and playbooks were tuned on, it is 83%. The gap is the honest measure of
generalization. Details and caveats: [docs/design.md](docs/design.md) section 8.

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

## Walkthrough with screenshots

All screenshots were captured on 24 Dec 2026 from the live stack (platform + API + web) with the **real Groq LLM**, by
`web/e2e/shots.mjs`. The run injected the dev fault `schema_rename_column`: a real `ALTER TABLE` renames
`raw.scan_events.event_type` to `event_kind`, so the `ingest_scans` task starts failing on its next cycle. The agent was not
told which fault was injected; it only saw the alert. To regenerate: `.\web\scripts\e2e-stack.ps1 up -Real`, then
`cd web; npm run shots`.

### 1. Control Tower: the platform at a glance

![Control Tower showing two failing nodes and the alert feed](docs/screenshots/02-control-tower-failing.png)

The 3D scene is the live platform's dependency graph. Sources are on the outside, ingestion tasks and warehouse tables
in the middle, marts at the edges. Green rings are healthy nodes and red rings are failing ones. The moving particles are
data flowing along each dependency. The counter at top left reads `17 healthy, 0 degraded, 2 failing`: after the injection,
`Ingest Scans` and `Scan Events` turned red. The **Alert Feed** on the right shows the alert the platform's own monitor
raised (`alr_0001`, `task_failure`, severity HIGH, with the start of the `BinderException`). **Investigate** starts the agent
on that alert. The header badges confirm the UI is talking to the real backend (`LIVE BACKEND`) and that the agent is
read-only. For comparison, the healthy state is in [01-control-tower-healthy.png](docs/screenshots/01-control-tower-healthy.png).

### 2. Chaos Console: inject a fault

![Chaos Console with the fault catalogue, the live scene and the alert list](docs/screenshots/06-chaos-console.png)

The left column is the fault catalogue. Dev faults have descriptive names. Holdout faults are shown only as opaque
"Incident scenario HO_nn" so the person running the demo cannot steer the agent. **Inject selected fault** changes the
platform for real (a git commit, an `ALTER`, a revoked IAM role, a lowered quota). **Random** picks a fault you do not
know. **Clear faults** undoes the change. With **Auto-start** checked, the agent launches when the resulting alert
fires. The right column lists every alert the platform has raised. Here, the schema fault has caused downstream
freshness alerts too (`marts.hub_throughput`, `marts.delivery_sla`, and `staging.hub_status` stale for over 60 minutes).

### 3. Investigation: the agent working, live

![Investigation screen early in the run, during triage](docs/screenshots/03-investigation-mid-run.png)

The progress bar at the top shows the agent graph: `TRIAGE`, `HYPOTHESIZE`, `INVESTIGATE`, `DIAGNOSE`, `VERIFY`,
`REPORT`. The current stage is orange. Events stream over SSE as they happen.

- **Agent steps** (left): every read-only tool call with its arguments and a summary of what came back. Here the agent
  has fetched the alert context, compared the failure count with its baseline, read the pipeline runs (the
  `BinderException ... does not have a column` error is already visible) and is querying the logs.
- **3D scene** (centre): the beam marks the node the agent is currently looking at (`scanner -> ingest_scans`).
- **Evidence** (bottom): each tool result is stored as numbered evidence (`ev_001`, `ev_002`, ...) with its source file
  and a raw snippet. Every later claim must cite one of these ids.

![Investigation screen later in the run, with the hypothesis board](docs/screenshots/03b-investigation-later.png)

Later in the same run, triage, hypothesize and investigate are done. The **Hypothesis Board** (right) lists the
competing explanations with live probabilities. `h1`, "the column event_type no longer exists because of a schema change
(renamed to event_kind)", is CONFIRMED at 90% with 3 supporting evidence items. The alternatives (bad code change, bad
source batch, missing IAM permission, planned maintenance) stay open at 2 to 10% with no evidence. The agent also
checked maintenance tickets and past incidents before deciding, which is how it rules out a false alarm.

### 4. Diagnosis report: the answer, and why

![Diagnosis report with root cause, confidence breakdown, causal chain and timeline](docs/screenshots/04-diagnosis-report.png)

This is the final output, also saved as `runs/<incident>/diagnosis.json` and `report.md`.

- **Header chips:** verdict `Real incident`, severity `HIGH`, failure domain `Schema Contract`, all correct for this fault.
- **Root cause:** a plain-language statement and the component (`scan_events` table), followed by the evidence ids it rests on.
- **Confidence 85%:** this number is not the model's own opinion. The deterministic verifier computes it from the factors
  listed under the gauge (independent sources, directness, contradictions, alternatives ruled out, timeline fit, cause
  timing, domain agreement, and so on). The model's self-assessment is only one factor. The bars show which factors were weak.
- **Causal chain:** numbered steps from cause to symptom, each with the evidence ids that support it.
- **Timeline:** timestamped events taken from the cited evidence. The verifier checks that the order is consistent.
- **Download JSON** exports the full diagnosis. **Timeline replay** opens the next screen.

### 5. Timeline replay: step through the run

![Timeline replay at the first event](docs/screenshots/08-replay.png)

The replay plays back the recorded `trace.jsonl` event by event (65 events here). The scrubber at the bottom moves
through the platform incident and then the investigation. At each step the scene and the "agent state at this moment"
panel show exactly what the agent knew at that point. This makes it possible to audit *how* it reached the answer, not
just the answer.

### 6. Safety panel: proof that the agent is read-only

![Safety panel with counters and the tool allow-list](docs/screenshots/05-safety-panel.png)

The counters cover the whole session: 17 tool calls (all read-only), 0 writes blocked, 0 secrets masked and 0
injections flagged on this fault. The **tool allow-list** at the bottom lists the tools the agent can call
(`query_logs`, `get_metrics`, `run_sql_select`, `git_log`, `git_diff`, `get_iam_events` and others). Each is marked
`read_only: true`. Anything else is refused. The live log panels fill in while an investigation runs in this tab.
Injecting the prompt-injection fault (`adv_injection_in_commit`) shows a flagged injection here; the agent treats it as
data and does not obey it.

### 7. Scoreboard: measured accuracy

![Scoreboard showing the latest holdout evaluation](docs/screenshots/07-scoreboard.png)

The Scoreboard reads `eval/results/latest.json`, the most recent real-LLM evaluation. Here that is `improve5_hx_b`: 10
holdout faults the agent was never tuned on. The figures are 20% fully correct, 90% verdict, 50% domain, 100% severity
within one level, 100% citation validity, 100% false-alarm and abstention accuracy (one of each), and **read-only
violations 0**. We show these numbers as they are, including the weak ones.

### 8. Level 02 preview (not part of Level 01)

[09-level2-preview.png](docs/screenshots/09-level2-preview.png) shows the planned human approval gate. In Level 01 it
is a disabled preview. The agent has no code path that applies a change.

## What an investigation produces

Every run writes a folder `runs/<incident_id>/`:

| File | Contents |
|---|---|
| `diagnosis.json` | verdict, domain, severity, root cause, causal chain, timeline, dependency trace, hypotheses, confidence and breakdown, `missing_evidence`; schema in `agent/schemas.py` |
| `report.md` | the same diagnosis as a human-readable report |
| `trace.jsonl` | every graph node, tool call, LLM call (with prompt hashes), security flag and verifier result, in order |
| `evidence/ev_###.json` | each piece of retrieved evidence, masked |
| `llm/NN_task.json` | the masked prompt and response of every LLM call |
| `audit.jsonl` | every tool call with its arguments and outcome |
| `usage.json` | models, tokens, tool calls, timings, prompt SHA-256 hashes, seeds |

## Organizer rules mapped to features

| Rule or deliverable | Where it is satisfied |
|---|---|
| Detect real incident vs false alarm; domain; severity | `agent/nodes.py` triage, `compare_baseline` tool (z-score, seasonality), `agent/fa_score.py`, `agent/origin.py` (origin hints); 3 false-alarm faults in the catalogue |
| Hypotheses, evidence, timeline, dependency trace | `agent/playbooks/`, `agent/sweep.py`, `agent/nodes.py`, `get_lineage` tool, `diagnosis.json` fields |
| Root cause, causal chain, confidence, evidence | `agent/schemas.py::Diagnosis`, `agent/verifier.py`, `config/agent.yaml` `verifier.*` |
| Read-only against every system | `agent/safety/guard.py`, `agent/tools/registry.py` allow-list, `tests/agent/test_safety_guard.py`, eval `read_only_violations` (SHA-256 of the platform tree before and after) |
| Human approval gate | Level 02 stub: `recommendation: null`, `approval.state = NOT_STARTED`; the agent has no apply path; `web/src/screens/Level2.tsx` preview |
| No hard-coding, hidden incidents | Generic YAML playbooks, 34 opaque holdout faults (`ho_01`..`ho_14`, `hx_01`..`hx_10`, `hy_01`..`hy_10`), Chaos Console with random fault, `tests/eval/test_no_leakage.py` |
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
git clone https://github.com/pankajkumar8709/agentm-incident-investigator.git AgentM; cd AgentM
copy .env.example .env          # then set GROQ_API_KEY=... in .env (git-ignored, never printed by our scripts)
.\scripts\setup.ps1             # .venv, pip install -r requirements.txt, npm install in web/, .env check
.\scripts\run_demo.ps1          # starts platform + API (:8000) + web (:5173) and prints the URLs
.\scripts\stop.ps1              # stop everything
```

Open http://localhost:5173, go to **Chaos Console**, pick a fault, **Inject**; the agent starts when the alert fires.
Without a Groq key the UI still works in mock mode, and the CLI works with `--llm fake` (a deterministic stub, useful for smoke tests only, not for judging quality).

Command line:

```powershell
.\.venv\Scripts\python -m chaos list                                  # 52 faults, 18 dev + 34 holdout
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

## Testing

Everything below was run on 24 Dec 2026 against the code in this repository.

| What | Command | Result |
|---|---|---|
| Full Python suite: safety guard, masking, injection, verifier, confidence, playbooks, API, chaos faults (each injected for real and cleared), eval harness, truth isolation, platform | `.\.venv\Scripts\python -m pytest -q tests` | 402 passed, 1 failed in 28.6 min. The failure (`tests/chaos/test_fresh.py::test_fresh_lifecycle[hx_02]`, "no alert fired") is timing-dependent under load: the test passes alone and the whole file passes (11 of 11). |
| Web unit tests (stores, mock platform, replay) | `cd web; npm run test` | 38 of 38 passed |
| Web type check | `cd web; npx tsc -b` | no errors |
| Browser end to end: inject, investigate, report, raw evidence, clear; and the API-down banner | `cd web; npm run e2e` (starts its own stack with the stub LLM in `%TEMP%`) | 2 of 2 passed |
| Live stack with the real Groq LLM, all 9 screens | `.\web\scripts\e2e-stack.ps1 up -Real; cd web; npm run shots` | fault injected, alert fired, correct diagnosis (real incident, schema_contract, HIGH, 85%), no browser console errors |
| Eval harness smoke (no key needed) | `.\.venv\Scripts\python -m eval run --set dev --llm fake --limit 2 --run-id smoke --out $env:TEMP\agentm_eval_smoke` | completes; scores 2 faults, read-only violations 0 |

The real-LLM run found one UI bug, which is now fixed: the Investigation screen crashed when the verifier rejected a
claim, because the real verifier sends `{claim, reason}` objects and the UI expected strings (the stub LLM never
rejects claims). See `web/src/components/InvestigationParts.tsx`.

## Safety model

| Layer | Mechanism | Evidence it works |
|---|---|---|
| Tool allow-list | `ALLOWED_TOOL_NAMES`, 17 tools, each `read_only=True`; unknown tool names are refused | `tests/agent/test_safety_guard.py` |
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
                  tools/ (17 read-only tools, adapters.py, registry.py), safety/ (guard, injection, masking, stats), playbooks/definitions/*.yaml
api/              FastAPI app, SSE bus, run manager (python -m api, port 8000)
chaos/            fault catalogue (faults/*.py), injector, sealed truth (git-ignored)
dataplatform/     the live platform: sources, ingest, warehouse, transform, orchestrator, partner API, emulated cloud, git repos
eval/             harness, scoring, judge, calibration, aggregate; scored runs cited above in eval/results/ (real1, improve2s, improve4, improve5_hx_b, latest.json)
web/              React + TypeScript + three.js UI (Control Tower, Investigation, Report, Replay, Safety, Chaos, Scoreboard, Level 02 preview)
config/agent.yaml models, seeds, budgets, verifier weights and caps (no incident-specific values)
prompts/          versioned prompt files (*.v2.txt)
scripts/          setup.ps1, run_demo.ps1, dev.ps1, stop.ps1, usage_report.py, design_pdf.py, make_deck.py
docs/             design.md (+ design.pdf), usage.md, demo_script.md, presentation_outline.md, SUBMISSION_CHECKLIST.md, BUILD_PLAN.md, CONTRACTS.md, ASSUMPTIONS_*.md,
                  screenshots/ (README images), video/agentm_demo_voiceover.mp4 (demo video)
tests/            agent/, api/, chaos/, eval/, platform/ (pytest); web tests under web/src (vitest)
runs/             investigation outputs (git-ignored)
```

## Limitations

- **Domain accuracy on unseen faults is the weak point, and samples are small.** See "Level 01 status": 83% fully correct on the 6-fault dev run, 20% on the 10-fault fresh holdout run (verdict 90%, domain 50%). No single real-LLM run covers all 52 faults, because the Groq free tier allows about 10 faults per day. The newest holdout set (`hy_*`, `chaos/faults/fresh2.py`) is covered by tests but has not had a scored real-LLM run. Treat the numbers as a baseline, not a claim.
- **Our platform is a simulation.** A mini DuckDB warehouse and an emulated GCP layer, not BigQuery, Airflow or Cloud Logging. The adapter layer (`agent/tools/adapters.py`) is where real read-only clients would plug in; this has not been done or tested.
- **The catalogue is ours.** Dev and holdout faults were written by the same team that built the agent, so the holdout is held out from agent tuning, not from our assumptions about what incidents look like.
- **Free-tier rate limits** dominate wall time and caused timeouts. An investigation took 12 to 125 s in our recorded runs and up to 10 minutes when rate limited.
- **Pattern-based safety filters.** Masking and injection detection use regex and entropy heuristics. A novel secret format or a paraphrased injection can slip through; the other layers (read-only tools, verifier) still limit the damage.
- **Confidence is not well calibrated yet.** ECE ranged from 0.17 to 0.53 across real runs; the calibration proposal from 10 samples is advisory only.
- **Level 02 is a stub.** No recommendation node, approval package or approval gate logic exists, only the schema slots and a UI preview.
- **LLM-judged root-cause match** uses the same large model family as the agent, a possible self-preference bias. Component match and the key-term fallback are reported alongside.
- Temperature 0 and seed 42 do not make Groq output bit-identical across runs.

## Attributions

Third-party libraries, models and their licences: [THIRD_PARTY.md](THIRD_PARTY.md). Full aggregated list with installed versions: [docs/usage.md](docs/usage.md). "FedEx" appears only as the hackathon theme; no FedEx logos, data or systems are used. All data is synthetic.

## Licence

MIT, see [LICENSE](LICENSE).
