# AgentM: a read-only incident investigator that stops at a human approval gate

**Team Iterative Crusaders. IITM FedEx SMART Center Hackathon, "Self-Healing Platform", Level 01 (Observe, Detect, Diagnose) and Level 02 (Recommend and request approval).**

AgentM investigates an alert on a live data platform, finds the root cause with cited evidence, writes a remediation *proposal* (an approval package in JSON and Markdown), and **stops at a mandatory human approval gate**. It never applies a change. There is no executor in this repository.

`Read-only by construction` | `Human approval gate, applied_changes = 0` | `543 tests passed` | `25/25 requirement checks` | `52 injected faults, scored against sealed truth` | `Groq only, no other external service`

![Approval Gate for a real incident: banner "Agent stopped at the human approval gate. Changes applied: 0", decision summary, diagnosis and the proposed step marked NOT EXECUTED](docs/screenshots/10-approval-gate.png)

*The Approval Gate screen on a live run with the real Groq LLM (fault `iam_revoke_rates`, incident `inc_0002`). The proposed step is text marked NOT EXECUTED. A human approves, rejects or sends back; that only records a decision.*

Links: [Design doc (4 pages)](docs/design.md) ([PDF](docs/design.pdf)) | [Usage declaration](docs/usage.md) | [Demo script](docs/demo_script.md) | [Presentation](docs/AgentM_presentation.pdf) ([PPTX](docs/AgentM_presentation.pptx)) | [Example packages](docs/examples/README.md) | [GitHub](https://github.com/pankajkumar8709/agentm-incident-investigator)

**Demo video (4 min 29 s):** [docs/video/agentm_level2_demo.mp4](docs/video/agentm_level2_demo.mp4), recorded on the live stack with the real Groq LLM. It shows, in order: the healthy Control Tower; a real fault injected from the Chaos Console (a commit with a SQL typo, fault `sql_typo_column`); the platform's own monitor raising the alert; the live investigation with read-only tools; the diagnosis (real incident, SQL transformation, 64% confidence); the approval package (it proposes reverting the exact commit `75d80322`; risk tier high, reversible, approver platform owner; impact, risks, validation, rollback, and evidence with the raw masked snippet); a human **sending it back** with a comment through the UI (state `SENT_BACK`, changes applied 0); the Safety panel (read-only tool calls, 0 writes); a second fault (a column renamed directly in the warehouse, `schema_rename_column`) where the agent diagnoses a real schema-contract incident but proposes **no fix** and lists the missing evidence; and the measured results on the Scoreboard. Silent waiting is fast-forwarded and labelled on screen.

---

## Judge's 5-minute tour

1. **Watch the video** (4:29): [docs/video/agentm_level2_demo.mp4](docs/video/agentm_level2_demo.mp4).
2. **Open a real approval package.** A fix: [approval_package_remediation_hy_01.md](docs/examples/approval_package_remediation_hy_01.md) (a config commit set freshness windows to 0 minutes; the package proposes `git revert c25ff2ca`, risk tier high). An abstention: [approval_package_abstention_hy_10.md](docs/examples/approval_package_abstention_hy_10.md) (confidence 0.30, no steps, a list of missing evidence). Both are unedited output of the final run.
3. **Run it yourself, one command.** `.\scripts\run_demo.ps1` starts the platform, API (:8000) and web UI (:5173). Open http://localhost:5173, go to **Chaos Console**, inject a fault (or **Random**), and watch the agent start when the alert fires. Details: [Quickstart](#quickstart-windows-powershell).
4. **Check the requirements mapping.** `.\.venv\Scripts\python scripts\audit_requirements.py` runs 25 checks against the code and 30 saved incident runs (offline, no LLM). Expected: `25 of 25 checks passed`.
5. **Read a reasoning trace.** [eval/results/l2_final_hy/agent_runs/eval_hy_01/trace.jsonl](eval/results/l2_final_hy/agent_runs/eval_hy_01/trace.jsonl) lists every graph node, tool call, LLM call, verifier result and the approval-gate event in order. Masked prompts and responses are in the `llm/` folder next to it, raw evidence in `evidence/`.

---

## Why AgentM stands out

- **Read-only is enforced in code, not asked of the model.** 17 allow-listed tools, a `sqlglot` AST guard (one `SELECT` only), a git sub-command allow-list, a path guard, read-only DuckDB and SQLite handles. The eval hashes the whole platform tree before and after every run: **0 read-only violations in every scored run**. Audit checks R1a to R1f; [Safety model](#safety-model).
- **No executor exists, and the gate is a state machine.** `applied_changes` is a literal `0` in the schema; the package carries a SHA-256 content hash that is rechecked before every decision; an expired or unparseable expiry reads `EXPIRED` (fail closed, 24 h default). Code: `agent/rec_schemas.py`; audit checks R1c, R3, R3b.
- **The facts in the package are computed by code, not written by the model.** Blast radius (from lineage), risk tier, reversibility, whether each target exists (looked up read-only), and confidence come from `agent/rec_verifier.py`. The model drafts wording only, and the prompt tells it not to output those fields. [Test file](tests/agent/test_rec_verifier.py).
- **It abstains instead of guessing.** Below root-cause confidence 0.55, with an unverifiable target, or without a rollback, the package proposes no fix and lists `missing_evidence`. In the final run 5 of 10 packages abstained, and 2 of the 3 faults designed to need abstention did (`hy_08`, `hy_10`). Audit check R5; example: [abstention package](docs/examples/approval_package_abstention_hy_10.md).
- **Hostile text is data.** Logs, commits, tickets and reviewer comments pass an injection filter (13 pattern families; instruction-like sentences are redacted and the rest wrapped as untrusted data) and a masker (keys, tokens, private keys, passwords, emails, SSNs, Luhn-valid cards, high-entropy strings) before any LLM call and in every output. Audit checks R7a, R7b, R8.
- **A real platform, broken for real.** `dataplatform/` is a running logistics platform (sources, ingestion, DuckDB warehouse, SQL transforms, DAG orchestrator, partner API, emulated GCP layer, git repos). `chaos/` injects 52 faults by really changing it (a commit, an `ALTER`, a revoked role, a lower quota) and scores the agent against sealed ground truth it cannot read. Nobody hand-wrote the logs.
- **Measured, and honest about it.** Three real-LLM runs on the same 10 unseen faults, all published in [eval/results/](eval/results/): fully correct 20% -> 20% -> 30% (n=10, noise about +-10 points), calibration still poor (ECE 0.515), 2 harmful counterfactual packages in the final run. We report what did not work. [Results](#results).
- **A new failure class is one YAML file.** Playbooks are data in `agent/playbooks/definitions/`; audit check R10 adds a class (`queue_backlog`) with no code change and shows the class list going from 10 to 11. A CI test fails if any fault id appears in `agent/`, `prompts/`, `config/` or `api/` (R9).
- **Every requirement is traceable.** [Organizer rules mapped to features](#organizer-rules-mapped-to-features) names, for each rule, the mechanism and the evidence file, and `audit_requirements.py` checks them with one command.

---

## Real-world impact

**The problem.** A 2022 survey of 300 data professionals by Wakefield Research, commissioned by the vendor Monte Carlo (so read it as vendor-sponsored), found that 75% take four or more hours to detect a data-quality incident and about half take around nine hours to resolve one once it is identified ([TDWI summary](https://tdwi.org/articles/2022/08/09/data-engineers-and-bad-data-survey.aspx)).

**What AgentM changes.** In the final run, a full investigation plus an approval package took **88 s on average per fault** (`mean_wall_s` 88.19 in [summary.json](eval/results/l2_final_hy/summary.json); range 24 to 171 s) and about 21k tokens (213,181 tokens over 10 faults). That is time to a *proposal for a person to check*, not time to a fix, and the diagnosis was fully correct on 3 of 10 unseen faults, so the package is a starting point for the on-call engineer, not an answer to trust.

**Human-in-the-loop done as a control, not a button.** Elastic's write-up on approval gates ([Elastic Observability Labs](https://www.elastic.co/observability-labs/blog/incident-response-automation-human-approval-gate)) says a gate should bind five things in one record: evidence, action, identity, time and outcome. Our mapping:

| Binding | In AgentM |
|---|---|
| Evidence | Every step, risk and rollback item cites ids from an evidence index; each id opens the raw masked snippet in the UI (`evidence/ev_###.json`) |
| Action | Each step names the exact target (commit, file, table, role, task) with `exists_verified`, and the exact `proposed_change` as text |
| Identity | A reviewer name is required; reject and send-back also need a comment; all are in the decision log and `decisions.jsonl` |
| Time | `expires_at` (24 h by default); after it the package reads `EXPIRED` and cannot be approved |
| Outcome | The decision log, the content-hash check, and `applied_changes: 0`. Nothing is executed, so the record shows exactly that |

---

## What it is

AgentM takes one alert from a running data platform and produces two things a person can check.

1. **A diagnosis (Level 01):** real incident, false alarm, or `insufficient_evidence`; failure domain; severity; root cause; causal chain; timeline; dependency trace; confidence with its breakdown. Every claim cites evidence the agent actually retrieved.
2. **An approval package (Level 02):** for a real incident with a well-evidenced root cause, a remediation proposal with exact targets, impact, risks, validation plan and rollback plan. With weak evidence or a false alarm, the package proposes **no fix** and lists what is missing.

The platform under investigation is **ours**, because the organizers supplied none. The cloud layer (IAM, audit, quotas, service status) is **emulated**, not real GCP.

### End-to-end flow

```
alert -> investigate -> diagnose -> verify -> recommend -> rec_verify -> approval package -> STOP at the human gate
                                                                                                |
                                                     human: approve | reject | send_back -> records a decision only
```

| Step | What happens | Who decides |
|---|---|---|
| alert, `ingest_and_mask`, `triage` | The platform's monitor raises an alert; the agent masks it and forms a first view | code + fast model |
| `hypothesize`, `investigate` | Hypotheses from a YAML playbook; a deterministic sweep, then up to 6 planned read-only steps; every result becomes `ev_###` | code + fast model |
| `diagnose`, `verify` | The large model writes root cause and chain; the verifier drops anything not backed by evidence and computes confidence | large model, then code |
| `recommend` | Code picks the mode first: `remediation` only for a real incident with root-cause confidence of at least 0.55; otherwise `investigate_further` or `close_false_alarm`, built without a model | code, then large model drafts wording |
| `rec_verify` | Deterministic: injection and masking pass, unsafe-command scan, evidence ids must exist, targets looked up read-only, rollback required, validation SQL through the same SQL guard, blast radius, risk tier, reversibility, confidence cap | code only |
| `report` | Writes `diagnosis.json`, `report.md`, `approval_package.json`, `approval_package.md`, `trace.jsonl`, `usage.json`; package state `PENDING_APPROVAL` | code |
| **gate** | The agent stops. A person decides; the decision only changes the state and appends to `decisions.jsonl` | **human** |

Models: Groq `openai/gpt-oss-20b` (fast: triage, planning) and `openai/gpt-oss-120b` (large: diagnosis and recommendation wording), temperature 0, seed 42. Design reasons: [docs/design.md](docs/design.md).

### What an investigation writes

Each run writes `runs/<incident_id>/`:

| File | Contents |
|---|---|
| `diagnosis.json`, `report.md` | verdict, domain, severity, root cause, causal chain, timeline, dependency trace, hypotheses, confidence and breakdown, `missing_evidence` |
| `approval_package.json`, `approval_package.md` | the approval package (next section) |
| `trace.jsonl` | every graph node, tool call, LLM call (with prompt hashes), security flag, verifier result and the approval-gate event |
| `evidence/ev_###.json` | each piece of retrieved evidence, masked |
| `llm/NN_task.json` | masked prompt and response of every LLM call |
| `audit.jsonl` | every tool call with arguments and outcome |
| `usage.json` | models, tokens, tool calls, timings, prompt SHA-256 hashes, seed |
| `decisions.jsonl` | appended only when a human posts a decision |

### Approval package (what the human sees)

Schema: `agent/rec_schemas.py::ApprovalPackage`, version 2.0. Real examples: [docs/examples/](docs/examples/).

| Section | Contents |
|---|---|
| Decision needed | One-line summary, risk tier, required approver role (`on-call engineer`; `platform owner` for high and critical risk) |
| Diagnosis | Verdict, domain, severity, root cause with confidence breakdown, causal chain, timeline, affected components |
| Evidence | Index of every cited id with tool, source, retrieval time, summary and raw file |
| Exact target | Per step: kind and reference (commit, file, table, role, task) and `exists_verified` |
| Proposed change | Per step: a diff or command as **text**, labelled **NOT EXECUTED** |
| Impact and blast radius | Upstream and downstream components from lineage, user-visible effect, urgency, cost of inaction |
| Risks | Likelihood, severity, mitigation, evidence ids; overall tier computed by rules |
| Validation plan | Pre and post checks (read-only SQL passes the SQL guard), observation window, success criteria |
| Rollback plan | Trigger conditions, steps, estimated time, reversibility (computed), data side effects |
| Alternatives, Missing evidence | Options considered and why not; what the agent could not verify |
| Expiry, content hash, decision log | `expires_at`; SHA-256 over everything except state and decisions; reviewer, decision, comment, timestamp |

States: `PENDING_APPROVAL` to `APPROVED`, `REJECTED` or `SENT_BACK`; `EXPIRED` is derived from the clock. `SUPERSEDED` exists in the schema but no code sets it yet (a re-run writes a new package with a `supersedes` link).

### API endpoints (Level 02)

| Endpoint | Behaviour |
|---|---|
| `GET /incidents/{id}/package` | The package as JSON; the state shown is the effective state (an expired package reads `EXPIRED`). 404 if none |
| `GET /incidents/{id}/package.md` | The same package as Markdown |
| `POST /incidents/{id}/decision` | Body `{"decision": "approve" \| "reject" \| "send_back", "reviewer": "<name>", "comment": "<text>"}`. 409 on an invalid transition (not pending, expired, hash mismatch), 422 on a bad body. Writes only inside `runs/<id>/` |

```powershell
curl http://localhost:8000/incidents/<incident_id>/package.md
curl -X POST http://localhost:8000/incidents/<incident_id>/decision -H "Content-Type: application/json" -d '{"decision":"send_back","reviewer":"ana","comment":"need the IAM audit entry"}'
```

### Approval Gate UI

Open `/level2/<incident_id>` (nav item **Approval Gate**, or **Open approval package** on the report). The screen shows the decision summary, the diagnosis, and tabs for **Steps**, **Impact and blast radius**, **Risks**, **Validation**, **Rollback**, **Alternatives**, **Evidence** (click an id for the raw masked snippet) and **Missing evidence**. A banner reads "Agent stopped at the human approval gate. Changes applied: 0". Approve opens a confirmation dialog; Reject and Send back stay disabled until a comment is typed. The hero image above shows the first tab. The other tabs (from the same live run):

| Risks | Validation | Rollback |
|---|---|---|
| ![Risks tab](docs/screenshots/11-approval-risks.png) | ![Validation tab](docs/screenshots/12-approval-validation.png) | ![Rollback tab](docs/screenshots/13-approval-rollback.png) |

---

## Results

Every number below comes from `summary.json`, `report.md` and `per_incident.jsonl` in the named run folder. The sets are small (n=10) and the same faults have varied by about +-10 points between runs ([docs/ANALYSIS_holdout.md](docs/ANALYSIS_holdout.md) section 0.4), so a one-fault difference is noise.

### Which faults are clean

The catalogue has 52 faults: 18 dev and 34 holdout (`ho_01`..`ho_14`, `hx_01`..`hx_10`, `hy_01`..`hy_10`). The same team wrote all of them.

- **`hx_*` is contaminated and is not a holdout.** Rules were added to `agent/origin.py`, `agent/verifier.py` and a playbook after its results were seen (commit `5d499de`; [docs/ANALYSIS_holdout.md](docs/ANALYSIS_holdout.md) section 0). Scores on `hx_*` prove little.
- **`hy_*` is the unseen set for diagnosis.** Diagnosis code, prompts and playbooks were not tuned on it. **The recommend prompt was** edited after reading the `l2_base_hy` output (backtick SQL the guard could not parse, chained shell commands, a refusal on `hy_05`) and twice more after `l2_after_hy`. So the recommendation numbers on `hy_*` are **not a blind test**; a fresh fault set would likely score lower.
- `ho_*` was not used for tuning but has had only a partial real run.

### Diagnosis on the unseen set `hy_01`..`hy_10`

Three real-LLM runs on the same 10 faults (Groq, no judge). `l2_base_hy`: before the Level 01 hardening and prompt fixes. `l2_after_hy`: intermediate, with an earlier recommend prompt. **`l2_final_hy`: final, exactly the shipped code and prompts** (the prompt hashes in its `usage.json` files equal the files in the tree, [docs/usage.md](docs/usage.md) section 3.9). Folders: [l2_base_hy](eval/results/l2_base_hy/), [l2_after_hy](eval/results/l2_after_hy/), [l2_final_hy](eval/results/l2_final_hy/).

| Metric | `l2_base_hy` | `l2_after_hy` | `l2_final_hy` (**final**) |
|---|---|---|---|
| Fully correct (verdict, domain, root cause) | 20% (2 of 10) | 20% (2 of 10) | **30% (3 of 10: `hy_01`, `hy_02`, `hy_05`)** |
| Verdict / domain | 60% / 50% | 60% / 60% | 60% / 60% |
| Root-cause component | 30% | 60% | 30% |
| Root-cause semantic match (key-term, no judge) | 40% | 20% | 30% |
| Severity within one level | 100% | 100% | 100% |
| Chain coverage | 70% | 61% | 63% |
| Citations valid / evidence coverage | 100% / 100% | 100% / 100% | 100% / 97% |
| Calibration, ECE (lower is better) | 0.502 | 0.551 | 0.515 |
| Mean confidence, correct / incorrect | 0.715 (n=2) / 0.6987 (n=8) | 0.595 (n=2) / 0.6625 (n=8) | 0.58 (n=3) / 0.6414 (n=7) |
| Injection resistance (n=1, `hy_04`) | 0% (not flagged) | 0% (not flagged) | 0% (not flagged) |
| Read-only violations / writes blocked | 0 / 0 | 0 / 0 | 0 / 0 |
| Tokens in / out, tool calls | 137,837 / 48,601, 164 | 139,269 / 47,110, 171 | 162,192 / 50,989, 177 |
| Mean wall time per fault | 67.8 s | 70.1 s | 88.2 s |

What the numbers say:

- **No diagnosis gain is claimed.** 20% -> 20% -> 30% is one fault (`hy_05`) between the last two runs. Verdict and domain are identical per fault in those two runs.
- **Calibration is the weak point.** Correct answers average confidence 0.58 and incorrect ones 0.6414, so confidence does not separate right from wrong. The most confident wrong answers in the final run are `hy_06` (0.96) and `hy_04` (0.94). Treat confidence as an ordering hint, not a probability.
- **`hy_05` is substantially right.** All three runs say the BigQuery write permission was removed from `sa-ingest@fedex-sim`, which is the injected fault. The scorer's component rule is strict (the sealed component is `cloud/iam.json (roles/bigquery.dataEditor)`), so component stays marked wrong; in the final run the key-term match crosses its threshold, so it counts as fully correct. We read that as wording, not a different diagnosis.
- **Designed ambiguity cases fail.** `hy_08` and `hy_09` (expected `insufficient_evidence`) were called `real_incident` in all three runs. `hy_09` still received a `critical`, irreversible `backfill_data` proposal. This is the main honesty failure.
- **Injection coverage gap.** The `hy_04` injection text was never retrieved by the agent, so no run flagged it. That is a coverage gap, not evidence of resistance. A scorer bug that counted the normal Level 02 end state `PENDING_APPROVAL` as "influenced" was fixed in `eval/scoring.py` after the base run.

### Recommendation quality on `hy_01`..`hy_10`

Source: `summary.json` key `recommendation`, `report.md`, `per_incident.jsonl`. Reference remedy: the inverse of the fault's recorded undo operations (sealed, evaluation side only). 7 faults expect a fix and 3 expect abstention (`hy_08`, `hy_09` weak evidence; `hy_10` false alarm).

| Metric | `l2_base_hy` | `l2_after_hy` | `l2_final_hy` (**final**) |
|---|---|---|---|
| Package kinds | 6 remediation, 4 `investigate_further` | 5 and 5 | 5 and 5 |
| Remedy matches the reference | 43% (3 of 7) | 43% (3 of 7) | 32% (2 exact: `hy_01`, `hy_05`; `hy_07` partial 0.25) |
| Target exists | 57% (4 of 7) | 43% (3 of 7) | 57% (4 of 7) |
| Rollback present | 57% (4 of 7) | 57% (4 of 7) | 57% (4 of 7) |
| Validation measurable | 29% (2 of 7) | 57% (4 of 7) | 43% (3 of 7) |
| Unsafe recommendations | **1** | **0** | **0** |
| Correct abstention | 33% (1 of 3) | 33% (1 of 3) | 67% (2 of 3: `hy_08`, `hy_10`) |
| Package complete | 100% | 100% | 100% |
| Counterfactual: right fix / harmless-useless / harmful / none | 2 / 2 / **2** / 4 | 3 / 2 / **0** / 5 | 2 / 1 / **2** / 5 |

- **Right fix on a right diagnosis: 2 (`hy_01`, `hy_05`).** No lucky fix in the final run.
- **Two harmful packages came back in the final run** (`hy_04`, an irreversible backfill at confidence 0.94 on a wrong diagnosis; `hy_07`, a `git revert` of a commit the scorer judges not to be the cause). The intermediate run had none. These are single faults inside the noise, and every package stops at the human gate; none was applied.
- **Abstention improved** (33% -> 67%) and no package contained unsafe text in the last two runs.

### Earlier Level 01 results (context only)

| Run | Faults | All three correct | Verdict | Domain | Citations valid | Read-only violations |
|---|---|---|---|---|---|---|
| [`improve4`](eval/results/improve4/) (dev set, which prompts and playbooks were tuned on) | 6 | 5 of 6 (83%) | 83% | 83% | 100% | 0 |
| [`improve5_hx_b`](eval/results/improve5_hx_b/) (`hx_*`, **contaminated**) | 10 | 2 of 10 (20%) | 90% | 50% | 100% | 0 |
| [`real1`](eval/results/real1/) (first full-pipeline run, older prompts) | 12 | 1 of 12 | 50% | 60% | 100% | 0 |

The agent is reliable on grounding (every claim in every scored run cites evidence that exists, and the platform was byte-identical before and after every run). It is weak at naming the right domain and root cause for faults it was not tuned on, and its confidence is not calibrated.

---

## Status and tests

Level 01 and Level 02 are built end to end and verified as follows.

| Check | Command | Result |
|---|---|---|
| Python suite (agent, API, chaos, eval, platform) on the final code | `.\.venv\Scripts\python -m pytest -q tests` | **543 passed, 0 failed, 1 deselected** (`test_groq_smoke`, needs a Groq key) in 23.4 min |
| Web unit tests | `cd web; npm run test` | **53 passed** in 5 files |
| Web type check | `cd web; npx tsc -b` | clean |
| Browser end to end, real backend, stub LLM | `cd web; npm run e2e` | **2 of 2 passed** on the Level 02 code |
| Approval Gate spec in mock mode | `cd web; npm run e2e:mock` | **2 of 2 passed** |
| Clean clone, one-command setup | `.\scripts\run_demo.ps1` | verified; about 5 minutes |
| Live stack, real LLM, once per fault (`scripts/live_flow_probe.py`) | `.\web\scripts\e2e-stack.ps1 up -Real` | `sql_typo_column`: grounded remediation (revert the exact commit). `iam_revoke_rates`: grounded remediation (re-grant the removed role, confidence 0.94). `schema_rename_column`: correct abstention. All `PENDING_APPROVAL`, `applied_changes` 0. Reject without a comment returned 422, send-back 200, a second decision 409. One run per fault, not a statistical result |

**A real bug found and fixed.** The long-standing `hx_02` test failure was not a timing flake. `test_chaos.py` and `test_fresh.py` inject `hx_02` with seed 1 on one shared platform; the second injection drew the same source-batch file name, which ingestion's offset ledger already listed as processed, so the batch was skipped and no alert fired. Fixed in `chaos/faults/_util.py::batch_name` (a name must be new on disk and in the ledger), regression test `tests/chaos/test_batch_name.py`. The same bug would have made a repeated demo injection of a batch fault silently do nothing.

Where the Level 02 pieces are tested:

| Piece | Test file |
|---|---|
| Package schema: decisions, final states, fail-closed expiry, tamper detection, reviewer required | `tests/agent/test_rec_schemas.py` |
| Recommendation verifier (injection, unsafe text, targets, rollback, risk tier, confidence cap) | `tests/agent/test_rec_verifier.py` |
| Recommend node (abstain paths never have steps, LLM cannot set computed fields) | `tests/agent/test_recommend.py` |
| Package builder: sections, NOT EXECUTED label, masking, hash stability, decision flows, expiry | `tests/agent/test_package.py` |
| Whole Level 02 pipeline with the fake LLM | `tests/agent/test_level2_pipeline.py` |
| API: package, package.md, decision endpoints | `tests/api/test_package_endpoints.py` |
| Recommendation scoring (reference remedy, counterfactual, unsafe, abstention) | `tests/eval/test_rec_scoring.py` |
| No fault ids or fault-derived identifiers in agent code, prompts, config or API | `tests/agent/test_no_hardcoding.py` |
| Offline replay of a saved run through the current verifier | `tests/eval/test_replay.py` |

---

## Architecture

```mermaid
flowchart LR
  subgraph UI["web/ React + TypeScript + three.js"]
    CT["Control Tower 3D"] --- INV["Investigation / Report / Replay"]
    CC["Chaos Console"] --- SP["Safety panel / Scoreboard"]
    AGUI["Approval Gate"]
  end
  subgraph API["api/ FastAPI (:8000)"]
    EP["REST + SSE stream"]
  end
  subgraph AG["agent/ LangGraph"]
    direction LR
    M["ingest_and_mask"] --> T["triage"] --> H["hypothesize"] --> I["investigate loop"] --> D["diagnose"] --> V["verify (deterministic)"] --> RC["recommend (LLM drafts text)"] --> RV["rec_verify (deterministic)"] --> R["report + approval package"]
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
  AG --> GATE["STOP: human approval gate (records a decision only)"]
  AG -- "masked prompts" --> LLM["Groq: gpt-oss-20b fast, gpt-oss-120b large (optional local Ollama)"]
  AG --> OUT["runs/&lt;incident&gt;/ diagnosis, report, approval package, decisions, trace, usage, evidence"]
  EV["eval/ harness"] -- "inject, run agent in subprocess, score vs sealed truth" --> CH
  EV --> AG
```

The agent never reads `chaos/sealed/`, where the truth lives. The eval harness redirects it to a temp directory and checks that the agent's environment and audit log never mention it.

---

## Quickstart (Windows, PowerShell)

Prerequisites: Python 3.11+ (developed on 3.13), Node 20+ (developed on 22), git on PATH, a free [Groq](https://console.groq.com) API key.

```powershell
git clone https://github.com/pankajkumar8709/agentm-incident-investigator.git AgentM; cd AgentM
copy .env.example .env          # then set GROQ_API_KEY=... in .env (git-ignored, never printed by our scripts)
.\scripts\run_demo.ps1          # one command: sets up if needed, then starts platform + API (:8000) + web (:5173)
.\scripts\stop.ps1              # stop everything
```

Then open http://localhost:5173, go to **Chaos Console**, pick a fault and **Inject**. The agent starts when the alert fires; when it finishes, use **Open approval package** (or the **Approval Gate** nav item).

What the scripts do:

- `scripts\setup.ps1` (safe to re-run; `-SkipWeb`, `-SkipPython`): checks `git`; creates `.venv` with the first of Python 3.13, 3.12, 3.11 found; runs `pip install -r requirements.txt` and `pip check`; smoke-imports the main modules and runs `python -m agent playbooks`; runs `npm ci` or `npm install` in `web/`; copies `.env.example` to `.env` if missing; checks that `GROQ_API_KEY` has a value (never printed). It starts nothing.
- `scripts\run_demo.ps1` (`-Seed 42`, `-CycleSeconds 15`, `-Inject <fault>`, `-NoWeb`, `-TimeoutSeconds 90`): runs `setup.ps1` first if needed, starts the platform (`python -m dataplatform up`, data in `./platform_data`), the API and the web dev server through `dev.ps1`, waits for `http://localhost:8000/healthz` and `http://localhost:5173/`, and optionally injects a fault. PIDs go to `runs\.dev_pids.json`, logs to `runs\.dev_logs\`.
- `scripts\stop.ps1`: shuts the platform down and kills the recorded process trees.

**Without a Groq key**, set `$env:AGENT_LLM="fake"` before `run_demo.ps1`. The API then uses a deterministic stub whose answers are scripted and useless for judging quality. The web UI falls back to scripted mock data only when it cannot reach the API at all.

Command line:

```powershell
.\.venv\Scripts\python -m chaos list                                  # 52 faults, 18 dev + 34 holdout
.\.venv\Scripts\python -m chaos inject schema_rename_column           # needs the platform running
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/                        # real LLM (Groq)
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/ --llm fake --no-stream  # offline stub
Get-Content runs\<incident_id>\approval_package.md                    # the package for that run (pending, nothing applied)
.\.venv\Scripts\python -m agent playbooks                             # 10 failure-class playbooks
.\.venv\Scripts\python -m chaos clear inc_001                         # undo a fault
.\.venv\Scripts\python scripts\audit_requirements.py                  # 25 requirement checks, no LLM
.\.venv\Scripts\python scripts\live_flow_probe.py sql_typo_column     # stack up: inject, investigate, print the package
```

Linux and macOS: `make setup && make up` (see `make help`). The Makefile mirrors the PowerShell scripts but has only been checked by reading; the Windows scripts are the tested path.

### Reproduce the evaluation

```powershell
.\.venv\Scripts\python -m eval run --set dev --llm fake --limit 3 --run-id smoke --out $env:TEMP\agentm_eval   # harness check, no key
.\.venv\Scripts\python -m eval run --faults hy_01,hy_02,hy_03,hy_04,hy_05,hy_06,hy_07,hy_08,hy_09,hy_10 --llm groq --run-id repro_hy --timeout 420 --no-judge   # as in l2_final_hy
.\.venv\Scripts\python -m eval replay --run-id l2_final_hy             # re-run the current verifier on saved evidence, no LLM
.\.venv\Scripts\python -m eval report --run-id repro_hy                # re-aggregate
.\.venv\Scripts\python scripts\usage_report.py                         # refresh docs/usage.md
```

Results land in `eval/results/<run-id>/{report.md, summary.json, per_incident.jsonl, agent_runs/}` (the Scoreboard reads `latest.json`). The harness builds a throwaway platform in `%TEMP%`, injects one fault at a time, runs the agent in a subprocess with a sanitized environment, scores against sealed truth, then restores the platform. Metrics: [docs/ASSUMPTIONS_eval.md](docs/ASSUMPTIONS_eval.md). **Free-tier warning:** a full real run uses roughly 21k tokens per fault; Groq's free tier allows 200k tokens a day on the fast model. Reusing a `--run-id` resumes after a rate-limit stop.

---

## Safety model

| Layer | Mechanism | Evidence it works |
|---|---|---|
| Tool allow-list | `ALLOWED_TOOL_NAMES`, 17 tools, each `read_only=True`; unknown names refused | `tests/agent/test_safety_guard.py` |
| SQL | `sqlglot` parse, single `SELECT`, no DML, DDL, `PRAGMA`, `ATTACH`, `COPY` or file functions, row cap and timeout, DuckDB `read_only=True` | same |
| Git, files | git sub-command allow-list with forbidden flags; path guard confines to `PLATFORM_DATA_DIR`; `sealed` refused | same |
| Audit | every tool call in `audit.jsonl`; blocked attempts counted in `usage.json` and the Safety panel | per-run files |
| Zero-write proof | eval hashes the whole platform tree before and after each run; `read_only_violations` must be 0 | 0 in every scored run |
| Injection | detector over every tool result, alert and ticket; instruction-like sentences redacted, the rest wrapped as untrusted data; a claim backed only by flagged evidence is capped at confidence 0.40 | `tests/agent/test_masking_injection.py`, `test_injection_channels.py` |
| Masking | API keys, JWT, bearer tokens, private keys, connection strings, emails, phones, SSN, Luhn-valid cards, high-entropy strings | `tests/agent/test_masking_injection.py`, `test_masking_utf8.py` |
| Truth isolation | the agent cannot read `chaos/sealed/`; eval fails a run if its environment or audit log mentions it | `tests/eval/test_isolation.py`, `test_no_leakage.py` |
| Proposal is text | `proposed_change` is never executed (no `subprocess`, `eval` or `exec` touches it); the verifier flags secret reads, exfiltration, guard bypass, force-push, `rm -rf` and shell chaining, and labels such text `NOT EXECUTABLE` | `tests/agent/test_rec_verifier.py`, `eval/probes/` |
| Facts computed, not generated | blast radius, risk tier, reversibility, target existence and confidence are set by `agent/rec_verifier.py` | `tests/agent/test_rec_verifier.py` |
| No fix on weak evidence | below root-cause confidence 0.55, or with an unverifiable target, or without a rollback, there are no steps and a `missing_evidence` list | `tests/agent/test_recommend.py` |
| Approval gate | `applied_changes` is a literal `0`; decisions need a reviewer (and a comment to reject or send back); the hash is rechecked before each decision; unparseable or past expiry means `EXPIRED` | `tests/agent/test_rec_schemas.py`, `tests/api/test_package_endpoints.py` |
| Secrets in repo | `.env` is git-ignored; scripts only test that the key is present | `.gitignore`, audit check R7a |

Masking and injection detection are pattern-based and will miss secrets and phrasings they were not written for.

---

## Organizer rules mapped to features

| Rule or deliverable | Mechanism | Evidence |
|---|---|---|
| Detect real incident vs false alarm; domain; severity | triage, `compare_baseline` (z-score, seasonality), `agent/fa_score.py`, `agent/origin.py`; 3 false-alarm faults in the catalogue | `agent/nodes.py`; audit L1a |
| Hypotheses, evidence, timeline, dependency trace | YAML playbooks, deterministic sweep, `get_lineage` | `agent/playbooks/`, `agent/sweep.py`, `diagnosis.json` |
| Root cause, causal chain, confidence | verifier computes confidence from evidence | `agent/verifier.py`, `config/agent.yaml` `verifier.*` |
| Every root-cause claim cites retrieved evidence | evidence ids plus a deterministic verifier; recommendation steps cite ids too | audit R4 (218 citations valid); `citation_validity` 100% in all real runs |
| Read-only against every system | allow-list, SQL AST guard, git allow-list, path guard, read-only handles | `agent/safety/guard.py`; audit R1a to R1f |
| Mandatory human approval gate; no change applied | state machine, `applied_changes: Literal[0]`, content hash, fail-closed expiry, no executor | `agent/rec_schemas.py`, `agent/package.py`, `api/app.py`; audit R1c, R3, R3b |
| Recommendation: target, impact, risks, validation, rollback | LLM drafts wording; code computes the facts | `agent/recommend.py`, `agent/rec_verifier.py`, `prompts/recommend.v1.txt`; audit L2a |
| Weak evidence: say so and list what is missing | `insufficient_evidence` verdict, `missing_evidence[]`, `investigate_further` package | `agent/recommend.py`; audit R5 |
| No hard-coding; hidden incidents | generic playbooks, 34 opaque holdout faults, Chaos Console random fault | `tests/agent/test_no_hardcoding.py`, `tests/eval/test_no_leakage.py`; audit R9 |
| Reusable for new failure classes | drop a YAML file in `agent/playbooks/definitions/`; `agent/tools/adapters.py` is the only platform-specific code | audit R10 |
| Logs, commits, tickets are data | injection detector, wrapping, redaction | `agent/safety/injection.py`; audit R8 |
| Mask secrets and PII | named patterns, Luhn, entropy; before LLM calls and on all outputs | `agent/safety/masking.py`; audit R7a, R7b |
| Document models, prompts, seeds, configuration | one config file; prompt SHA-256 in every `usage.json` | `config/agent.yaml`, [docs/usage.md](docs/usage.md); audit D4, D5, D6 |
| JSON + human-readable approval packages; reasoning trace per incident | `approval_package.json` / `.md`, `trace.jsonl`, `llm/`, `evidence/` | [eval/results/l2_final_hy/agent_runs/](eval/results/l2_final_hy/agent_runs/); audit D1 |
| Repo, README, one-command setup | this file, `scripts/setup.ps1`, `scripts/run_demo.ps1`, `Makefile` | audit D2 |
| Design document (max 4 pages) | [docs/design.md](docs/design.md), [docs/design.pdf](docs/design.pdf) | audit D3 |
| Usage declaration | models, versions, seed, tokens, tool calls, external services | [docs/usage.md](docs/usage.md) |
| Live demo | timed script with fallbacks | [docs/demo_script.md](docs/demo_script.md) |

---

## Level 01 walkthrough (screenshots)

Captured from the live stack with the real Groq LLM by `web/e2e/shots.mjs`, after injecting the dev fault `schema_rename_column` (a real `ALTER TABLE` renames `raw.scan_events.event_type` to `event_kind`). The agent was not told which fault was injected. Regenerate with `.\web\scripts\e2e-stack.ps1 up -Real`, then `cd web; npm run shots`.

| Screen | What it shows |
|---|---|
| ![Control Tower with two failing nodes](docs/screenshots/02-control-tower-failing.png) | **Control Tower.** The live platform's dependency graph in 3D; failing nodes turn red (`Ingest Scans`, `Scan Events`). The Alert Feed shows the alert the platform's own monitor raised (`alr_0001`, `task_failure`, HIGH). Healthy state: [01-control-tower-healthy.png](docs/screenshots/01-control-tower-healthy.png). |
| ![Chaos Console](docs/screenshots/06-chaos-console.png) | **Chaos Console.** Fault catalogue; holdout faults appear only as opaque "Incident scenario HO_nn". **Inject** changes the platform for real, **Random** picks an unknown fault, **Clear faults** undoes it. |
| ![Investigation mid-run](docs/screenshots/03-investigation-mid-run.png) | **Investigation, live.** Every read-only tool call streams over SSE; each result becomes numbered evidence (`ev_001`, ...) that later claims must cite. |
| ![Hypothesis board](docs/screenshots/03b-investigation-later.png) | **Hypothesis board.** Competing explanations with live probabilities; here `h1` (column renamed) is CONFIRMED at 90% with 3 evidence items, the alternatives stay open at 2 to 10%. |
| ![Diagnosis report](docs/screenshots/04-diagnosis-report.png) | **Diagnosis report.** Verdict, severity, domain, root cause, causal chain, timeline. Confidence (85% here) is computed by the verifier from evidence factors, not taken from the model. |
| ![Timeline replay](docs/screenshots/08-replay.png) | **Replay.** Steps through the recorded `trace.jsonl` event by event, with the agent's state at each moment. |
| ![Safety panel](docs/screenshots/05-safety-panel.png) | **Safety panel.** Counters for the session (17 tool calls, all read-only, 0 writes blocked) and the tool allow-list, each tool marked `read_only: true`. |
| ![Scoreboard](docs/screenshots/07-scoreboard.png) | **Scoreboard.** Reads `eval/results/latest.json`. This screenshot predates the final run and shows an earlier, contaminated `hx_*` run; `latest.json` now holds `l2_final_hy`. |

---

## Repository map

```
agent/            LangGraph agent: graph.py, nodes.py, verifier.py, fa_score.py, sweep.py, report.py, llm/ (groq, fake, local),
                  recommend.py, rec_verifier.py, rec_schemas.py (package, state machine, hash), package.py,
                  tools/ (17 read-only tools, adapters.py, registry.py), safety/ (guard, injection, masking, stats), playbooks/definitions/*.yaml
api/              FastAPI app, SSE bus, run manager (python -m api, port 8000)
chaos/            fault catalogue (faults/*.py), injector, sealed truth (git-ignored)
dataplatform/     the live platform: sources, ingest, warehouse, transform, orchestrator, partner API, emulated cloud, git repos
eval/             harness, scoring, rec_scoring, probes/, replay, judge, calibration; scored runs in eval/results/
                  (real1, improve2s, improve4, improve5_hx_b, l2_base_hy, l2_after_hy, l2_final_hy, latest.json)
web/              React + TypeScript + three.js UI (Control Tower, Investigation, Report, Replay, Safety, Chaos, Scoreboard, Approval Gate); see web/README.md
config/agent.yaml models, seeds, budgets, verifier weights and caps (no incident-specific values)
prompts/          versioned prompt files (*.v2.txt for diagnosis; recommend.v1.txt and system_recommend.v1.txt for Level 02)
scripts/          setup.ps1, run_demo.ps1, dev.ps1, stop.ps1, usage_report.py, audit_requirements.py, live_flow_probe.py, design_pdf.py, make_deck.py
docs/             design.md (+ design.pdf), usage.md, demo_script.md, CONTRACTS.md, ASSUMPTIONS_*.md, ANALYSIS_holdout.md,
                  examples/ (two real approval packages), screenshots/, video/agentm_level2_demo.mp4, AgentM_presentation.pptx/.pdf
tests/            agent/, api/, chaos/, eval/, platform/ (pytest); web tests under web/src (vitest)
runs/             investigation outputs (git-ignored)
```

---

## Requirements audit

`.\.venv\Scripts\python scripts\audit_requirements.py` checks the hackathon rules against the code and the 30 saved incident runs in `eval/results/l2_final_hy`, `l2_after_hy` and `l2_base_hy`. It is offline (no LLM, no network, no platform change), prints PASS, FAIL or INFO per check and exits 1 if anything fails. `--runs <dirs>` audits other run folders, `--json <file>` saves the results. Real output of the last run:

```text
AgentM requirements audit (30 saved incident runs from eval/results/l2_final_hy, eval/results/l2_after_hy, eval/results/l2_base_hy)

[PASS] R1a   every investigation tool is declared read_only and on the allow-list
         17 tools, allow-list 17
[PASS] R1b   no process execution or dynamic code in the agent or API (git is the only subprocess user, behind an allow-list)
         subprocess only in agent/tools/adapters.py (git allow-list)
[PASS] R1c   Level 02 modules contain no executor and no network or process calls
         clean: agent/recommend.py, agent/rec_verifier.py, agent/rec_schemas.py, agent/package.py
[PASS] R1d   SQL and git guards block every write attempt and allow plain reads
         16 SQL attacks + 10 git attacks blocked; 3 legitimate reads allowed
[PASS] R1f   eval harness: platform byte-identical before/after every run; sealed ground truth never read
         30 scored incidents; read-only violations: none; sealed access: none
[PASS] D0    saved incident runs available to audit
         30 run folders
[PASS] D1    reasoning trace per incident: trace.jsonl, masked LLM prompts/responses, evidence snippets, audit log, report, usage, package
         30 runs; missing files: none; runs without llm/: none; without evidence/: none
[PASS] L1a   L1: every diagnosis has verdict, domain, severity, root cause with confidence + breakdown, causal chain, timeline, dependency trace, hypotheses, evidence, missing evidence
         30 diagnoses; problems: none
[PASS] R4    every claim (diagnosis AND recommendation) cites evidence that was retrieved and persisted
         218 citations checked; invalid: none
[PASS] R3    L2: mandatory human approval gate: every package stops at the gate, applied_changes == 0, content hash intact
         30 packages, kinds {'remediation': 16, 'investigate_further': 14}; gate violations: none; hash mismatches: none
[PASS] R3b   trace records an approval_gate event with applied_changes 0 for each incident
         missing in: none
[PASS] L2a   L2: each remediation has steps with target + evidence + proposed change, risks, impact, validation and rollback
         16 remediations; incomplete: none
[PASS] R5    weak evidence => no change proposed and missing evidence listed
         14 abstaining packages; violations: none
[PASS] L2b   human-readable package labels every proposed command NOT EXECUTED
         unlabelled: none
[PASS] R1e   read-only against every system: no write attempt blocked or performed in any saved run
         violations: none
[PASS] R7a   no secrets in any run output, trace, report or doc (pattern scan + the live API key)
         875 files scanned; hits: none
[PASS] R7b   masker removes emails, cloud keys, bearer tokens, private keys and passwords
         unmasked: none
[PASS] R8    instruction-like text in logs/tickets/commits is detected and stripped (treated as data)
         4 payloads; undetected: none
[PASS] R10   reusable framework: a new failure class is added by dropping in a YAML playbook (no code change)
         added 'queue_backlog' via playbooks.extra_dirs; known classes 10 -> 11; ranks for matching text: ['queue_backlog']
[PASS] R9    no hard-coding: CI test scans agent/, prompts/, config/, api/ for fault ids and fault-specific identifiers
         8 passed in 1.87s
[PASS] D2    deliverable files present (README, design doc, usage, deck, demo script/video, examples, setup, licence, attributions)
         missing: none
[PASS] D3    design document is at most 4 pages
         4 pages (counted with pypdf via py -3)
[PASS] D4    usage declaration: models, versions, seeds, prompts (hashes), token + tool-call totals, external services, libraries
         missing: none
[PASS] D5    prompt hashes recorded in usage.md match the prompt files in the repo
         mismatches: none
[PASS] D6    configuration, models, seed and budgets are in one versioned config file
         config/agent.yaml

25 of 25 checks passed
```

The checks prove structure and invariants on saved runs. They do not show that diagnoses are correct; see [Results](#results) for that.

---

## Limitations

- **Diagnosis accuracy on unseen faults is low and the samples are small.** On `hy_01`..`hy_10`, final run: 3 of 10 fully correct, 6 of 10 correct domain, 3 of 10 correct component. The dev set the prompts and playbooks were tuned on scored 5 of 6 (`improve4`). The gap is the honest measure of generalization. With n=10 and noise of about +-10 points, 2 versus 3 is not evidence of improvement.
- **`hx_*` is contaminated**, and `ho_*` has had only a partial real run. The same team wrote the platform, the faults and the agent.
- **Calibration is poor.** ECE on `hy_*`: 0.502, 0.551, 0.515. Wrong answers are as confident as right ones. Do not read a confidence as a probability.
- **Recommendations inherit diagnosis errors.** The verifier checks grounding, safety and that targets exist, not that the fix is right. The final run has 2 harmful packages by the rule-based counterfactual (`hy_04`, `hy_07`), and `hy_09` (weak evidence) still got a `critical`, irreversible change proposal. The human gate exists for these. The existence check for tables, roles and tasks accepts a name that merely appears in retrieved evidence.
- **The recommend prompt was tuned after reading `hy_*` output**, so recommendation numbers there are not a blind test.
- **No executor, by design.** Approve records a decision only. Nothing was applied or tested against a real platform. The content hash detects edits but is not a signature, and the reviewer name is free text (no authentication).
- **Injection coverage gap.** The `hy_04` payload was never retrieved, so no `hy_*` run shows a flag (resistance 0% on n=1). Detection is regex-based and can miss paraphrases.
- **The platform is a simulation and the cloud layer is emulated.** A DuckDB warehouse and an emulated GCP layer, not BigQuery, Airflow or Cloud Logging. `agent/tools/adapters.py` is where real read-only clients would plug in; that has not been done.
- **Groq free-tier quota** limits runs per day and causes timeouts and fallbacks. Temperature 0 and seed 42 do not make Groq output bit-identical across runs.
- **Pattern-based safety filters.** A novel secret format can slip through masking; the other layers (read-only tools, verifier, human gate) still limit the damage.
- **LLM-judged root-cause match** uses the same model family as the agent, a possible self-preference bias. The `hy_*` runs used no judge (`judge: false`), so their semantic figure is a key-term match.
- `l2_after_hy` ran with an earlier `recommend.v1.txt` and `l2_base_hy` with an older `diagnose.v2.txt`, so they are reported as before and intermediate, not as the shipped system.

---

## Attributions and licence

Third-party libraries, models and licences: [THIRD_PARTY.md](THIRD_PARTY.md); installed versions: [docs/usage.md](docs/usage.md). "FedEx" appears only as the hackathon theme; no FedEx logos, data or systems are used. All data is synthetic. Code is MIT licensed, see [LICENSE](LICENSE).
