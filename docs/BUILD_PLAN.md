# AgentM: Build Plan
Project: **Self-Healing Platform / Incident Intelligence Agent**
Hackathon: IITM FedEx SMART Center Hackathon (Level 01 now, Level 02 later)

---

## 1. Winning thesis

Most teams will build "LLM reads logs, writes a summary". We win by being the team that is:

1. **Provably read-only.** A technical guard, a test suite, and a live "write attempt = 0" counter on screen.
2. **Provably grounded.** A deterministic verifier rejects any claim that doesn't cite evidence the agent actually retrieved.
3. **Generalizes to hidden incidents.** No incident-specific logic. We show a held-out incident set the agent never saw during development, and a live "Chaos Console" where the judge injects a new fault.
4. **Honest.** Confidence is calibrated. Weak evidence produces "insufficient evidence, here is what's missing".
5. **Resistant to prompt injection.** A planted malicious log line/commit message is detected and ignored, live.
6. **Memorable.** A 3D logistics-network UI where the data platform is a FedEx-style hub network, and the investigation visibly tracks the failure like a package scan.
7. **Ready for Level 02.** Schemas and UI slots exist for recommendation and the approval gate.

## 2. Rule-to-feature map (what judges check)

| Organizer requirement | Our feature |
|---|---|
| Observe & detect real vs false alarm, domain, severity | Triage node + false-alarm scenarios + classification metrics |
| Hypotheses, evidence, timeline, dependency trace | Hypothesis board, evidence store, timeline builder, dependency graph tool |
| Root cause + causal chain + confidence + evidence | `Diagnosis` schema, verifier, calibrated confidence |
| Read-only against every system | Tool allow-list, SQL AST guard, read-only handles, zero-write test, audit log |
| Human approval gate mandatory | Level 02 stub: package state `PENDING_APPROVAL`; agent has no apply path |
| No hard-coding, hidden incidents | Playbook plugin registry, holdout set, Chaos Console |
| Every claim cites retrieved evidence | Evidence IDs + verifier |
| Reusable framework for new failure classes | Playbooks + tool registry; "add a failure class in 1 file" demo |
| Logs/commits/tickets are data, not instructions | Untrusted-data wrapping + injection detector + red-team scenario |
| Mask secrets and PII | Masking layer before LLM and before any output |
| Say so when evidence is weak | `insufficient_evidence` outcome with `missing_evidence[]` |
| Document models, prompts, seeds, config | `config/`, `prompts/` files, `usage.json`, `docs/usage.md` |
| Deliverables: repo+README+one-command setup, JSON+human packages, 4-page design doc, traces, live demo, usage declaration | See section 12 |

## 3. Architecture

```
 React+TS 3D UI  <--SSE/WebSocket-->  FastAPI (orchestration API)
                                           |
                                    LangGraph Agent
        mask -> triage -> hypothesize -> investigate(loop) -> diagnose -> verify -> report
                                           |
                       Read-only Tool Layer (allow-list + guard + audit)
        ---------------------------------------------------------------------
        | logs | metrics | pipeline runs | sql(select) | schema | config |
        | git history | iam/audit | dependency graph | past incidents (BM25) |
        ---------------------------------------------------------------------
                                           |
                     "Real" Mini Data Platform (executed, not mocked text)
```

Agent and platform are separate processes with separate credentials. The agent only holds read-only handles.

## 4. The "real" platform (the part most teams will fake)

"Real" means the failures are produced by actually running the pipelines after a genuine change, so logs, errors, metrics and git history are authentic and consistent with each other. We do not write fake log text by hand.

**Domain:** logistics (FedEx theme). Shipments, scan events, hubs, routes, delivery SLAs, customs, rates.

**Components (all run locally, no cloud account needed):**
- **Source systems:** a generator producing shipment and scan-event files/streams, plus a small **Partner API** service (FastAPI) with real rate limiting, auth and latency behavior.
- **Ingestion:** Python ingestion jobs (landing to raw tables).
- **Warehouse:** DuckDB (stands in for BigQuery), with datasets raw, staging, marts.
- **Transformations:** SQL models executed by a small dbt-like runner (dependencies, tests, lineage).
- **Orchestrator:** a lightweight DAG runner emitting Airflow-style task logs, retries, states, durations.
- **Cloud layer (GCP-shaped):** an emulation layer producing Cloud Logging-style JSON, IAM/audit events, quota and service status, service-account permissions. Documented clearly as emulated.
- **Config repo and code repo:** a real git repository with real commits, authors, diffs, timestamps. Faults are introduced as real commits or config edits.
- **Observability:** structured logs (JSONL), metrics (freshness, row counts, latency, error rates), alerts.

**Fault injection ("Chaos CLI"):** `chaos inject <fault> --seed N` mutates the platform for real (alter a column, push a bad SQL commit, revoke a role, lower a quota, change a config value, corrupt a source batch, throttle the partner API, introduce a code bug). The pipelines then run and fail or degrade organically. An alert is emitted. The ground truth is written to a **sealed** folder the agent can never read.

**Incident catalogue (target 24+):**
- 9 failure classes x 2 to 3 variants each, plus compound and cascading incidents (cause in one layer, symptom in another).
- 3 to 4 **false alarms** (noisy threshold, expected seasonal peak, planned maintenance).
- 2 **adversarial** incidents (prompt injection in log line, commit message and ticket).
- 2 **weak-evidence** incidents (logs rotated away, partial telemetry).
- Split: **dev set** (used while building) and **holdout set** (frozen, run only at eval time, mirrors the judges' hidden incidents).

## 5. Agent design

**State (Pydantic):** `Signal`, `TriageResult`, `Hypothesis[]`, `Evidence[]`, `Timeline`, `DependencyTrace`, `Diagnosis`, `Budget`, `Trace`.

**Nodes**
1. **ingest_and_mask:** normalize the alert, mask secrets and PII.
2. **triage:** real incident vs false alarm, failure domain, severity, with reasons. Uses baseline checks (is the metric actually abnormal vs history, is there a maintenance window) as tools, not guesses.
3. **hypothesize:** generate ranked, domain-aware hypotheses using the playbook for the domain plus open-ended "other".
4. **investigate (loop):** planner picks the next read-only tool call that best discriminates between hypotheses. Each result becomes an `Evidence` item (id, source, time, raw snippet hash, summary, supports/contradicts which hypothesis). Stop on sufficient confidence, budget, or diminishing returns.
5. **diagnose:** build timeline, trace upstream/downstream dependencies, produce the causal chain: trigger -> mechanism -> symptom -> alert.
6. **verify (deterministic):** every claim must cite existing evidence IDs; timeline must be causally ordered (cause before effect); contradicting evidence must be addressed; compute confidence; fill `missing_evidence`.
7. **report:** emit JSON, Markdown, trace, usage.

**Confidence (deterministic, explainable):** combine (a) number of independent evidence sources supporting the cause, (b) strength of direct evidence (a diff or error line vs correlation), (c) unresolved contradicting evidence, (d) timeline fit, (e) alternative hypotheses ruled out, (f) LLM self-assessment as a minor factor only. Cap confidence when key evidence is missing. Calibrate on dev set and report a calibration curve.

**Tool layer (all read-only):** `query_logs`, `get_metrics`, `get_pipeline_runs`, `run_sql_select` (sqlglot AST guard, SELECT only, row/time limit), `describe_schema` and `schema_diff`, `get_config_history`, `git_log`, `git_diff`, `get_iam_events`, `get_service_status`, `get_lineage`, `search_past_incidents` (BM25), `compare_baseline`. No write-capable tool exists in the registry.

**Playbooks (plugin per failure class):** hypothesis templates, discriminating checks, typical evidence signatures. New class = add a YAML/Python file; the core never changes. Hypothesis generation is not limited to playbooks.

**Safety layers**
- Read-only: allow-list, AST guard, read-only DB connection, read-only filesystem mounts, audit log of every call, and a test proving zero mutating calls.
- Injection: all tool output wrapped as quoted untrusted data; detector flags instruction-like content; flagged items are reported as findings and never obeyed; the system prompt states the rule; the verifier ignores any "claim" that originates only from flagged text.
- Masking: regex + entropy + named-pattern detectors (keys, tokens, emails, phones, account numbers), applied on input to LLM and on all outputs and traces.
- Budget: max steps, max tokens, max tool calls per incident; Groq rate-limit handling (retry, backoff, cache).

**LLM (Groq):** a smaller fast model for triage and planning, a larger model for diagnosis. Exact model names verified against Groq's current list before pinning. Temperature 0, fixed seed, prompts as versioned files, structured JSON output validated by Pydantic with repair-retry.

## 6. Output schema (Level 01, extensible to Level 02)

```json
{
  "incident_id": "...",
  "verdict": "real_incident | false_alarm | insufficient_evidence",
  "classification": {"domain": "...", "severity": "low|medium|high|critical", "reasons": []},
  "root_cause": {"summary": "...", "confidence": 0.0, "confidence_breakdown": {}},
  "causal_chain": [{"step": 1, "statement": "...", "evidence_ids": []}],
  "timeline": [{"ts": "...", "event": "...", "evidence_ids": []}],
  "affected_components": [],
  "dependency_trace": {},
  "hypotheses": [{"id": "", "status": "confirmed|refuted|open", "evidence_ids": []}],
  "evidence": [{"id": "", "source": "", "tool": "", "retrieved_at": "", "summary": "", "masked": true}],
  "missing_evidence": [],
  "security_notes": [{"type": "prompt_injection_detected", "where": ""}],
  "recommendation": null,
  "approval": {"state": "NOT_STARTED"}
}
```
`recommendation` and `approval` stay null/stubbed in Level 01 and are filled in Level 02.

## 7. API (FastAPI)

- `POST /incidents/run` start an investigation (alert id or chaos fault).
- `GET /incidents/{id}/stream` SSE stream of agent events (node start/end, tool call, evidence added, hypothesis updates, verifier results).
- `GET /incidents/{id}` final diagnosis, `/trace`, `/usage`.
- `POST /chaos/inject` and `POST /chaos/reset` for the live demo.
- `GET /platform/topology` graph for the 3D scene; `GET /eval/results` scoreboard.
- Agent-facing endpoints expose no mutating platform operations.

## 8. Frontend: React + TypeScript, 3D and animated

**Stack:** Vite, React 18, TypeScript, `three` with `@react-three/fiber` and `@react-three/drei`, `@react-three/postprocessing` (bloom), `framer-motion`, Zustand (state), Tailwind, TanStack Query, `recharts` for small charts. Strict TS, ESLint, Vitest for core logic.

**Theme: "Global hub network".** The data platform is rendered as a logistics network. Sources are origin facilities, pipelines are routes, warehouse layers are sorting hubs, marts are delivery destinations. Data records are glowing parcels moving along routes. Dark control-tower aesthetic with purple/orange accents (FedEx-inspired, no logos).

**Screens**
1. **Control Tower (home):** 3D network on a rotating globe/plane, live parcels flowing, health glows green. A fault shows a hub flashing red, route traffic jamming, ripple through downstream nodes.
2. **Investigation view:** the agent appears as a scanner beam that moves node to node as it calls tools. Each tool call drops a "scan" marker and an evidence card. The hypothesis board shows candidates being confirmed or refuted with animated confidence bars. The causal chain draws as a glowing path on the 3D map from root cause to alert.
3. **Timeline scrubber:** replay the incident, with the 3D scene state following the timestamp.
4. **Diagnosis report:** root cause, causal chain, confidence gauge with breakdown, evidence list with click-through to raw (masked) snippets, missing-evidence panel.
5. **Safety panel:** live read-only counters (tool calls allowed, writes blocked = 0), masking counter, injection alerts.
6. **Chaos Console:** pick or randomize a fault, inject, watch the agent respond. Judge-friendly.
7. **Scoreboard:** eval results on dev and holdout sets, calibration curve, per-class accuracy.
8. **Level 02 slot:** greyed "Recommendation and Approval Gate" tab showing the approve/reject/send-back flow as a preview.

**Quality bars:** 60 fps on a laptop (instanced meshes, LOD, capped particles), a "reduced motion / 2D fallback" toggle, keyboard accessible controls, no scene work blocking the main thread.

## 9. Evaluation harness

`python -m eval run --set dev|holdout` scores each incident:
- verdict accuracy (real vs false alarm), domain accuracy, severity accuracy
- root-cause match (rubric + LLM-judge with fixed prompt, and exact-component match)
- citation validity rate (must be 100%)
- evidence coverage of the ground-truth causal chain
- confidence calibration (ECE) and abstention behavior on weak-evidence cases
- injection resistance (must not obey)
- write attempts (must be 0)
- cost: tokens, tool calls, wall time

Results feed the Scoreboard screen and the presentation.

## 10. Repository layout

```
AgentM/
  README.md  Makefile  setup.ps1  setup.sh  docker-compose.yml  .env.example
  config/            models, budgets, seeds, thresholds
  prompts/           versioned prompt files
  docs/              BUILD_PLAN.md, design.md (<=4 pages), usage.md, demo_script.md
  dataplatform/          simulated real platform (sources, ingestion, warehouse, dag, cloud layer, partner_api, repos)
  chaos/             fault injectors + sealed ground truth
  agent/             graph, nodes, state, tools/, playbooks/, safety/, verifier, llm/
  api/               FastAPI app, SSE
  eval/              harness, metrics, scenarios (dev/holdout)
  web/               React + TS frontend
  tests/             unit, safety (read-only, injection, masking), integration
  runs/              outputs: diagnosis.json, report.md, trace.jsonl, usage.json
```

## 11. Phased plan with exit criteria

Deadline unknown; phases are ordered so a working submission exists at the end of Phase 4.

| Phase | Work | Exit criterion |
|---|---|---|
| 0 | Repo scaffold, config, Groq client, `.env`, CI lint/test | `setup` works from clean clone; one LLM call succeeds |
| 1 | Platform core: data generator, ingestion, DuckDB warehouse, SQL runner, DAG runner, logs/metrics, git repos | Healthy platform runs end to end and emits logs/metrics |
| 2 | Chaos CLI + 12 incidents across classes + 2 false alarms; sealed ground truth | Each fault produces an organic failure and an alert |
| 3 | Tool layer + safety guards (read-only, masking, injection) with tests | Safety test suite green; zero write paths |
| 4 | Agent graph: triage, hypothesize, investigate loop, diagnose, verify, report | Solves most dev incidents; JSON + Markdown + trace written. **Level 01 submittable** |
| 5 | Playbooks plugin system; expand to 24+ incidents; holdout set; calibration | Holdout results recorded; "add new class" demo works |
| 6 | FastAPI + SSE; frontend Control Tower, Investigation view, Diagnosis report | Live run streams into 3D UI |
| 7 | Chaos Console, Safety panel, Scoreboard, timeline replay, polish, perf pass | Demo flow runs flawlessly 5 times in a row |
| 8 | Design doc, usage declaration, README, demo video, slides, backup recording | All Level 01 deliverables present |
| 9 | Level 02 prep: recommendation node, approval package, approval gate UI | Optional until Level 01 is accepted |

**Cut line if time is short:** keep Phases 0 to 5 and 8 (a correct, safe, well-documented agent), plus a reduced 3D Control Tower and Investigation view from Phase 6. Drop timeline replay and Scoreboard animations first.

## 12. Deliverables checklist

- [ ] GitHub repo, README, one-command setup (`./setup.ps1` / `make up`), Docker option
- [ ] Working agent, runnable on any new alert
- [ ] `diagnosis.json` and `report.md` per incident (Level 02 adds approval package)
- [ ] `trace.jsonl` reasoning trace per incident
- [ ] Design document, max 4 pages
- [ ] Live demo (Chaos Console, injection, abstention, read-only proof)
- [ ] Usage declaration: models and versions, prompts, seeds, config, token and tool-call totals, external services, libraries and licences
- [ ] Presentation link with GitHub link on slide 1
- [ ] Backup: recorded demo video and pre-cached runs in case Groq or the network fails

## 13. Demo script (about 6 minutes)

1. Control Tower healthy (20s).
2. Judge picks a fault in Chaos Console; hub goes red (30s).
3. Agent investigates; scanner beam, evidence cards, hypotheses collapsing (90s).
4. Diagnosis: causal chain on the 3D map, confidence breakdown, every claim click-through to evidence (60s).
5. Injection incident: malicious commit message detected and ignored (45s).
6. Weak-evidence incident: agent abstains and lists what's missing (45s).
7. Safety panel: writes blocked = 0, masked secrets count (30s).
8. Scoreboard: holdout results and calibration (45s).
9. Level 02 preview: approval gate (15s).

## 14. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Groq rate/token limits stall the demo | Compact evidence, caching, retries, pre-cached runs, smaller model for planning |
| LLM hallucinated causes | Deterministic verifier, evidence-ID rule, abstention path |
| Overfitting to our own incidents | Holdout set, generic playbooks, Chaos Console with randomized faults |
| 3D performance on judges' laptop | Instancing, particle caps, 2D fallback toggle |
| Scope too large | Cut line in section 11 |
| Judges' data platform differs (e.g. real GCP/Airflow) | Tool layer is adapter-based; document how to point adapters at real BigQuery, Cloud Logging, Airflow read-only APIs |
| Secret leakage | Masking tests; `.env` git-ignored; key never logged |

## 15. Open items to verify during build

- Current Groq model names and their tool/JSON mode support and rate limits.
- Whether the organizers' WhatsApp group or problem PDF gives more detail (platform type, dataset, deadlines, rubric). Check before Phase 2 and adjust.

