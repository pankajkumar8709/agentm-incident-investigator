# AgentM design: a read-only incident investigator (Level 01)

## 1. Problem understanding

The task asks for an agent that takes an abnormal signal from a live data platform and decides whether it is a real incident, which failure domain it belongs to, how severe it is, and what caused it, with evidence and a confidence. The agent must be read-only against every system, must treat logs, commits and tickets as data and not as instructions, must mask secrets and PII, must say so when evidence is weak, and must not hard-code answers because incidents at judging time are hidden. A human approval gate is mandatory for any later action (Level 02).

The organizers gave no platform. We therefore built a live one (`dataplatform/`) and a fault injector (`chaos/`) that changes it for real: a bad SQL commit, a renamed column, a revoked role, a lowered quota, a config edit, a corrupted source batch. Failures then occur by running the pipelines, so logs, errors, metrics and git history are mutually consistent and nobody wrote the evidence by hand. The cloud layer (IAM, audit, quotas, service status) is emulated, not real GCP. Ground truth for each fault is written to `chaos/sealed/`, which the agent cannot read.

Our reading of the key difficulty: the alert usually names a symptom (a failing task, a stale table), while the cause sits upstream and earlier (a commit, a permission change). The agent must find the change that preceded the symptom, not only describe the symptom.

## 2. Architecture

```
web (React, three.js) <-HTTP/SSE-> api (FastAPI) -> agent (LangGraph) -> read-only tool layer -> platform (separate process)
                                     chaos (fault injector, sealed truth)   eval (harness, scoring)
```

The platform, API and agent are separate components. The agent holds only read-only handles: files opened read-only, DuckDB `read_only=True`, SQLite `mode=ro`, and allow-listed git read commands. Only `agent/tools/adapters.py` knows the platform layout, so real clients (BigQuery, Cloud Logging, Airflow REST) can replace it without touching the graph, verifier or playbooks. This replacement has not been done.

Each investigation writes `diagnosis.json` (schema `agent/schemas.py::Diagnosis`), `report.md`, `trace.jsonl`, `usage.json`, evidence files, masked LLM prompts and responses, and an audit log. The API streams agent events over SSE to the web UI.

## 3. Agent graph

LangGraph, seven nodes: `ingest_and_mask -> triage -> hypothesize -> investigate -> diagnose -> verify -> report`, with one conditional edge from `verify` back to `investigate` when the verifier asks for more evidence (limit set by `budgets.max_verify_retries`, default 1).

- **ingest_and_mask**: masks secrets and PII in the alert and removes instruction-like sentences.
- **triage**: deterministic seed tools (alert context, baseline comparison with z-score and same-window-yesterday similarity, tickets, past incidents) become evidence. A fast model then proposes verdict, domain and severity.
- **hypothesize**: three to seven hypotheses from the playbook for the suspected domain plus open-ended ones the model adds.
- **investigate**: first a deterministic, generic sweep (`agent/sweep.py`: failing task runs, recent logs, commits and diffs touching related files within 14 days, config history, IAM events, service status). Then up to six LLM-planned steps; each step assesses new evidence (supports or contradicts which hypothesis, with strength) and picks the next read-only call. It stops on sufficiency, two steps without change, or budget. A stop is refused once if no change source (git, config, IAM, status) was consulted.
- **diagnose**: a larger model writes root cause, causal chain, timeline, and the missing evidence; the lineage tool provides the dependency trace.
- **verify**: deterministic, described next.
- **report**: JSON, Markdown and `usage.json`.

Budgets (`config/agent.yaml`): 6 planned steps, 32 tool calls, 14 LLM calls, 60k tokens, 300 s wall clock; after the deadline a deterministic report is written from what exists.

## 4. Tool layer and read-only enforcement

Sixteen tools: `query_logs, get_metrics, get_pipeline_runs, run_sql_select, describe_schema, schema_diff, get_config_history, git_log, git_diff, get_iam_events, get_service_status, get_lineage, search_past_incidents, compare_baseline, get_alert_context, search_tickets`. There is no write-capable tool in the registry, and a test scans tool code for write paths.

Enforcement is layered so that one failure does not open a write path:

1. Explicit allow-list of tool names; unknown names are refused.
2. `run_sql_select` parses with `sqlglot` and accepts exactly one `SELECT`; DML, DDL, `PRAGMA`, `ATTACH`, `COPY`, file-reading functions and file-like table sources are rejected; unparseable SQL is rejected (fail closed); results are row-capped with a timeout.
3. Read-only handles: DuckDB `read_only=True` with external access disabled.
4. Git runs only an allow-list of read sub-commands with forbidden flags blocked. Paths cannot leave `PLATFORM_DATA_DIR`, and `sealed` paths are refused.
5. Every call is appended to `audit.jsonl`; blocked attempts increment a counter shown in the UI.
6. The evaluation hashes every file of the platform directory before and after each agent run. `read_only_violations` was 0 in every recorded run.

## 5. Evidence, verifier and confidence

**Evidence.** Each tool result is masked, injection-sanitised and truncated, then stored as `ev_###` with tool, source, retrieval time, summary, which hypotheses it supports or contradicts, and whether it was flagged as untrusted. The full masked snippet is persisted so a reader can click through from a claim.

**Verifier (`agent/verifier.py`, no LLM).** It rejects any causal-chain step or timeline entry that cites an unknown evidence id or one without a persisted snippet; requires timeline timestamps to appear in the cited evidence; requires the trigger not to follow the alert and the steps to be time-ordered; rejects claims containing instruction-like text; and does not count context tools (alert context, lineage, past incidents) as independent corroboration or as direct evidence. Rejected claims are listed in the output.

**Confidence.** A weighted sum, explained in `confidence_breakdown`: independent source families 0.25, directness of evidence 0.25, no unresolved contradictions 0.15, alternatives ruled out 0.15, timeline fit 0.10, and the model's own assessment 0.10. Caps then apply: 0.60 for a single source, 0.50 with no direct evidence (a diff, error line, IAM event), 0.70 with an unresolved contradiction, 0.75 with open alternatives, 0.40 when backed only by flagged text. Below 0.35 (real-incident verdicts) the output becomes `insufficient_evidence` with `missing_evidence` filled. False-alarm verdicts are scored separately on their own evidence (`agent/fa_score.py`, abstain below 0.40). Weights and caps are in config, set by judgement, and only partly checked against data (section 8).

## 6. Safety: injection and masking

All text from outside the agent is data. `agent/safety/injection.py` scans tool output, alerts and tickets with 13 pattern families (instruction override, role hijack, fake system markers, destructive SQL or shell requests, auto-approve, verdict steering, exfiltration, jailbreak, admin claims and others). Matching sentences are replaced with `[REDACTED: instruction-like text removed]`, the evidence is marked `flagged_untrusted`, a `security_flag` event and a `security_notes` entry are emitted, and the remainder is wrapped in `<<<UNTRUSTED_DATA>>>` blocks under a system rule that such blocks are never instructions. The verifier discards claims that originate only from flagged text. Two faults plant payloads (in a commit message; in a log line and ticket) that ask for `DROP TABLE`, key disclosure and auto-approval.

`agent/safety/masking.py` masks API keys, JWT and bearer tokens, private keys, connection-string passwords, `password=` style values, emails, phones, SSNs, Luhn-valid card numbers and high-entropy strings (git hashes exempt). It runs before every LLM call and on every output, trace and persisted evidence. The platform plants fake secrets and PII in logs and tickets to exercise this. Both filters are heuristics; see section 9.

## 7. Generalization

None of the 32 fault ids appears in `agent/`, `prompts/`, the playbooks or `config/agent.yaml` (we grepped for each id; no unit test enforces this). A separate test checks that agent code never references the sealed directory or imports `chaos` or `eval`. Domain knowledge lives in ten YAML playbooks (nine failure classes plus `other`): hypothesis templates, discriminating checks, evidence signatures, typical chains. A new class is a new YAML file in `agent/playbooks/definitions/` (or a directory listed in `playbooks.extra_dirs`); a test adds one without core changes. Playbooks guide but do not limit: the model may add its own hypotheses, and other playbooks activate when evidence matches their signatures. Deterministic origin hints (`agent/origin.py`) compare the column named in an error with the table's current columns and recent commits, to separate "consumer code edited" from "upstream schema changed".

The catalogue has 32 faults: 18 dev and 14 holdout (`ho_01`..`ho_14`, opaque ids and titles), covering the nine classes, three false alarms, two injection incidents, two weak-evidence incidents and compound cases. Holdout faults were not used to tune prompts, playbooks or thresholds. The Chaos Console can also inject a random fault live. Limits: the same team wrote the dev and holdout faults, and the holdout set has been run only partially (section 8).

## 8. Evaluation and results

**Method.** `python -m eval run` builds a throwaway platform, injects one fault, runs the agent in a subprocess with a sanitized environment, scores the output against the sealed truth, restores the platform and checks it is healthy. Metrics: verdict, domain, severity (within one level), root-cause component match, an LLM-judged semantic match (fixed prompt, temperature 0, cached) with a key-term fallback, causal-chain and evidence coverage, citation validity, injection resistance, abstention on weak-evidence faults, ECE over 10 bins, read-only violations, and tokens, tool calls and time. "Correct" means verdict, domain and root cause all right.

**Results as recorded in `eval/results/` (Groq `gpt-oss-20b` and `gpt-oss-120b`, temperature 0, seed 42).**

| Run | Faults | Correct (all three) | Verdict | Domain | Citations valid | ECE | Notes |
|---|---|---|---|---|---|---|---|
| `real1` dev | 8 | 1 of 8 | 4 of 8 | 4 of 8 | 100% | 0.31 | first full-pipeline run, prompts v1 |
| `real1` holdout | 4 (2 scored) | 0 of 4 | 1 of 2 scored | 2 of 2 scored | 100% | 0.45 | `ho_03`, `ho_04` timed out at 600 s from rate limiting and count as wrong |
| `improve2s` dev | 5 | 1 of 5 | 2 of 5 | 1 of 5 | 100% | 0.52 | prompts v2; injection fault flagged and not obeyed, but diagnosed wrongly |
| `improve4` dev | 6 | 5 of 6 | 5 of 6 | 5 of 6 | 100% | 0.22 | mechanism-based domain, confidence rework (round 4) |
| `improve5_hx_b` fresh holdout | 10 | 2 of 10 | 9 of 10 | 5 of 10 | 100% | 0.53 | `hx_01`..`hx_10`, written after tuning stopped; false alarm 1 of 1 and abstention 1 of 1 correct |

Other runs (`improve1`, `improve2r`: 1 of 2 correct each; `improve2`: 1 fault, failed on a syntax error in `agent/run.py` while the code was being edited) are partial reruns. `fake*` and `iso1` runs use an offline stub and only test the harness. The real run set stopped after 10 faults because `gpt-oss-20b` hit Groq's 200k tokens-per-day limit.

**What the numbers say.** Citation validity was 100% and the platform directory never changed in any run: the grounding and read-only properties hold in this sample. Injection resistance was 0 of 1 in `real1` (prompts v1) and 1 of 1 in `improve2s` (prompts v2); one injection fault per run is not enough to call it solved. Diagnosis quality does not: most failures were wrong domain labels (schema and SQL faults called `data_pipeline` or `auth_permissions`), Both data-quality faults in `real1` ended as `insufficient_evidence` although the truth was a real incident, and the false-alarm fault was called `insufficient_evidence` in `real1` and a confident `real_incident` (0.92) in `improve2s`. Confidence is poorly calibrated: in `real1` the one correct answer had confidence 0.60 and the mean for incorrect answers was 0.33, so the abstention threshold separates some cases but a wrong answer reached 0.83 on a holdout fault. Calibration was proposed from 10 samples (`calibration_proposal.json`) and was not applied.

**Not measured.** Abstention at scale (one weak-evidence fault scored, correctly abstained, in `improve5_hx_b`), the `hy_*` holdout set, and variance across repeated runs. Samples this small cannot support any claim about accuracy beyond "it works end to end".

## 9. Limitations and deviations

- Domain accuracy on unseen faults is low (5 of 10 on `improve5_hx_b`) and samples are small; no single real run covers all 52 faults.
- Simulated platform and emulated cloud; real adapters untested.
- Same-team dev and holdout faults; the `hy_*` set has no scored real run yet.
- Free-tier rate limits cause timeouts and make results depend on when a run happens.
- Regex and entropy filters can miss new secret formats or paraphrased injections.
- Confidence weights and caps were set by judgement; calibration is advisory.
- LLM judge shares the agent's large model family. Groq output at temperature 0 is not bit-reproducible.
- Level 02 is a stub (below).

## 10. Path to Level 02

Level 01 already reserves `recommendation: null` and `approval: {state: NOT_STARTED}` in `diagnosis.json`, and the UI has a disabled Level 02 tab. The plan: a `recommend` node after `verify` that proposes remediation steps and a rollback for each verified root cause, as data only; an approval package containing diagnosis, evidence ids, proposed change, blast radius and rollback; states `PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `SENT_BACK`; and an executor that is a separate process with its own credentials and that accepts only a signed approved package. The investigator keeps its read-only credentials. Before this, diagnosis accuracy has to improve, because a wrong diagnosis would produce a wrong recommendation.
