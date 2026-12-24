# AgentM agent (Level 01: Observe, Detect, Diagnose)

A LangGraph workflow that takes **one abnormal signal** from the live data platform and produces a verified diagnosis:
real incident vs false alarm vs insufficient evidence, domain, severity, root cause, causal chain, timeline,
dependency trace, confidence with breakdown, and cited evidence. Strictly read-only. The binding spec is
`docs/CONTRACTS.md`.

## Run

```powershell
.\.venv\Scripts\python -m pip install -r requirements-agent.txt
# GROQ_API_KEY goes in repo-root .env (git-ignored, never printed)
$env:PLATFORM_DATA_DIR = ".\platform_data"          # default
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/
.\.venv\Scripts\python -m agent investigate --alert-file alert.json --out runs/ [--no-stream] [--llm fake]
.\.venv\Scripts\python -m agent playbooks            # list failure-class playbooks
.\.venv\Scripts\python -m pytest tests/agent -q      # 130+ tests, no network needed (live Groq smoke test auto-skips without a key)
```

Python API for the FastAPI layer:

```python
from agent import run_investigation
diag = run_investigation("alr_0001", platform_dir="./platform_data", out_dir="runs", emit=lambda ev: ...)
# alert may be an alert_id, a dict, or schemas.Alert. emit receives schemas.AgentEvent (CONTRACTS section 5).
```

Outputs per run: `runs/<incident_id>/{diagnosis.json, report.md, trace.jsonl, usage.json, evidence/ev_###.json, llm/NN_task.json, audit.jsonl}`.
`incident_id` defaults to `inc_<alert number>` (`_r2`, `_r3` on re-runs); pass `incident_id=` to override.

## Architecture

```
ingest_and_mask -> triage -> hypothesize -> investigate (loop) -> diagnose -> verify --(needs evidence, once)--> investigate
                                                                                  \--> report
```

| Node | What it does |
|---|---|
| ingest_and_mask | masks secrets/PII in the alert, removes instruction-like sentences, records a `security_flag` |
| triage | deterministic seed tools (`get_alert_context`, `compare_baseline`, `search_tickets`, `search_past_incidents`) become evidence; fast LLM decides verdict/domain/severity |
| hypothesize | 3-7 hypotheses from playbook templates **plus open-ended ones** the LLM adds; falls back to templates if the LLM fails |
| investigate | each step: LLM assesses new evidence (supports/contradicts, strength, event time) and picks the most discriminating next read-only call. Stops on sufficiency, diminishing returns, or budget. A stop is refused once if no change source (git/config/IAM/service status) was checked. New playbook classes are activated when evidence matches their signatures |
| diagnose | large LLM writes root cause, causal chain, timeline, contradictions addressed, missing evidence. Lineage tool gives dependency trace |
| verify | **deterministic**, see below |
| report | `diagnosis.json`, `report.md`, `usage.json`; `trace.jsonl` is streamed during the run |

Graph state only carries control flow; evidence, hypotheses and budgets live in `agent/run.py::Run`.

### Verifier (`agent/verifier.py`, no LLM)
- Every claim (causal step, timeline entry) must cite evidence ids that exist and whose raw snippet was persisted in this run. Unknown ids are removed and reported in `verifier_result.rejected_claims`.
- Timeline timestamps must literally appear in the cited evidence. Trigger must not be after the alert and steps must be time-ordered.
- Claims containing instruction-like text are rejected.
- Evidence that "supports" most hypotheses, and context tools (`get_alert_context`, `get_lineage`, `search_past_incidents`), do not count as independent corroboration.
- Confidence = weighted sum of independent source families, directness (tool class x LLM-declared strength, can only be downgraded), no unresolved contradictions, alternatives ruled out, timeline fit, LLM self-assessment (weight 0.10). Credit for absence-of-problems is scaled by the amount of real support. Caps (config `verifier.caps`) apply for single source, no direct evidence, unresolved contradictions, open alternatives, flagged-only evidence, ordering violations.
- `confidence < verifier.abstain_below` (0.35) or no verified chain yields `insufficient_evidence` with `missing_evidence` filled.

### Safety (`agent/safety/`)
- **Read-only**: explicit tool allow-list (`ALLOWED_TOOL_NAMES`, 16 tools, each `read_only=True`); `sqlglot` AST guard (single SELECT, no DML/DDL/PRAGMA/ATTACH/COPY/INSTALL/SET, no file-reading table functions or file-like sources, LIMIT wrapper, timeout); DuckDB `read_only=True` with `enable_external_access=False`; SQLite `mode=ro` + `query_only`; git via an allow-list (`log, show, diff, rev-parse, cat-file, ls-tree, blame, ...`, forbidden flags like `--output`, `-c`); path guard (no escape from `PLATFORM_DATA_DIR`, `sealed` paths refused); files opened only through `open_read`. `STATS` counts blocked write attempts, `audit.jsonl` records every tool call, and the run directory is refused if it lies inside the platform dir.
- **Masking** (`masking.py`): named patterns (API keys, bearer/JWT, private keys, connection strings, `password=` style, emails, phones, SSN, account and Luhn-valid card numbers), entropy detector (git SHAs/hashes are exempt), applied before every LLM call and to every output, trace and persisted evidence.
- **Injection** (`injection.py`): tool output is scanned; instruction-like sentences are replaced by `[REDACTED: instruction-like text removed]` before the LLM sees them, the evidence is marked `flagged_untrusted`, a `security_flag` event and a `security_notes` entry are emitted, and the remaining text is wrapped in `<<<UNTRUSTED_DATA ...>>>` blocks with a system rule that such blocks are data.

### Tools (`agent/tools/`)
`query_logs, get_metrics, get_pipeline_runs, run_sql_select, describe_schema, schema_diff, get_config_history, git_log, git_diff, get_iam_events, get_service_status, get_lineage, search_past_incidents, compare_baseline, get_alert_context, search_tickets`.
Output is masked, injection-sanitised, truncated (`evidence.data_max_chars`), with the full masked snippet persisted to `evidence/ev_###.json` (`raw_ref`).
`schema_diff` checks, for SQL files in `repos/code` that touch the table, whether the columns they reference exist in the tables they read, and suggests probable renames.
`compare_baseline` gives a z-score versus the preceding window plus similarity to the same window 24 h earlier (seasonality).

**Retargeting to real GCP/Airflow:** only `agent/tools/adapters.py` is platform specific. Re-implement `LogAdapter` (Cloud Logging), `MetricAdapter` (Cloud Monitoring), `WarehouseAdapter` (BigQuery, SELECT-only SA, `dryRun` + `maximumBytesBilled`), `OrchestratorAdapter` (Airflow REST GET), `GitAdapter` (GitHub/GitLab read-only), `CloudAdapter` (Audit Logs / IAM `getIamPolicy` / Service Health) with the same method signatures and construct them in `PlatformAdapters`.

### Playbooks (`agent/playbooks/definitions/*.yaml`)
One file per failure class: hypothesis templates, discriminating checks (`tool`, `args` with `{table}`/`{task}`/`{commit}`/`{metric}` placeholders, `tests`, `confirms_if`, `refutes_if`), evidence signatures (regex + weight), typical causal chain, key evidence. Ten ship: the nine contract classes plus `other`. **To add a class: drop a YAML (or a `.py` exposing `PLAYBOOK = {...}`) into that directory or into a dir listed in `config/agent.yaml: playbooks.extra_dirs`.** No core code changes (covered by `test_new_playbook_file_needs_no_core_changes`). Playbooks only guide; the LLM may add hypotheses of its own.

## Models, prompts, config (also in `usage.json` for every run)
- Provider Groq via the `groq` SDK, `GROQ_API_KEY` from repo-root `.env`.
- Pinned in `config/agent.yaml`: **fast** `openai/gpt-oss-20b` (triage, hypothesize, investigate_step), **large** `openai/gpt-oss-120b` (diagnose). Temperature 0, seed 42, `reasoning_effort` low/medium. Selected from Groq's live `/models` list; JSON mode, strict `json_schema` and tool calling were all exercised successfully on both. The agent uses JSON mode plus Pydantic validation with one repair retry.
- Prompts: `prompts/*.v2.txt`; their SHA-256 hashes are written to `usage.json`; every LLM call stores the masked prompt and response in `llm/NN_task.json` and logs both hashes in `trace.jsonl`.
- Rate limits: `tenacity` retry (exponential backoff + jitter, honours `Retry-After`) for 429/5xx/timeouts/`json_validate_failed`; disk cache keyed by the hash of model+messages+params in `<out>/.cache`; compact evidence summaries (`evidence.llm_summary_chars`, `llm_excerpt_chars`). On the free tier the per-minute token limit of `gpt-oss-20b` is the bottleneck: a full investigation costs about 14k input and 3.5k output tokens and may spend 1-2 minutes in backoff.
- `FakeLLM` (`agent/llm/fake.py`): deterministic, scripted per task or rule-based default, used by tests and `--llm fake`.
- Budgets (`budgets`): steps, tool calls, total tokens, LLM calls, false-alarm step cap, send-back retries.

## Events
`run_started, node_started/finished, tool_called, tool_result, evidence_added, hypothesis_updated, security_flag, verifier_result, diagnosis_ready, run_failed` with the payload shapes of CONTRACTS section 5. A broken emit callback never breaks a run.

## Tests (`tests/agent/`)
Safety guards (SQL/git/path/registry, 66 cases), masking and injection detection, deterministic verifier, graph end-to-end with FakeLLM on generated fixture platforms (`tests/agent/fixtures/builder.py` builds a `platform_data` tree matching CONTRACTS section 2 in a temp dir: schema break, false alarm, injection, weak evidence), zero-write proof (full-tree hash snapshot before/after with files marked read-only), playbook plugin, live Groq smoke test.
