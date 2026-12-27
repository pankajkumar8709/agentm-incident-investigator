# Usage declaration

Levels 01 (Observe, Detect, Diagnose) and 02 (Recommend, approval package) of AgentM. Sections 1 and 2 are written by hand. Section 3 and
everything between the generated markers is rebuilt from the run artifacts by `python scripts/usage_report.py`; do not edit it by hand.

## 1. Declaration (hand-written)

| Item | Declaration |
|---|---|
| LLM provider | Groq API (`api.groq.com`), key from `GROQ_API_KEY` in the git-ignored `.env`. The only external service. |
| Models | Pinned in `config/agent.yaml`: `openai/gpt-oss-20b` role `fast` (triage, hypothesize, investigate step), `openai/gpt-oss-120b` role `large` (final diagnosis **and the Level 02 recommend task**, `llm.task_roles.recommend: large`). Fallbacks listed in the same file (`qwen/qwen3.8-27b` and the other gpt-oss size) are used only when a model's quota is exhausted; every run records the models actually used in `usage.json`. |
| Optional local model | Ollama `llama3.2:1b` at `localhost:11434`, last resort for evidence compaction only, never for triage, diagnosis or recommendation. Switches itself off when the server is unreachable. |
| Decoding | Temperature 0, seed 42, `reasoning_effort` low (fast) and medium (large), `max_completion_tokens` 3000 (fast) and 6000 (large). Groq does not guarantee bit-identical output at temperature 0, so reruns can differ. |
| Prompts | `prompts/*.txt`, versioned by file name. Level 01: `system_base.v2.txt`, `triage.v2.txt`, `hypothesize.v2.txt`, `investigate_step.v2.txt`, `diagnose.v2.txt` (modified for Level 02 work). **Level 02 (new): `recommend.v1.txt` (task prompt) and `system_recommend.v1.txt` (system prompt).** SHA-256 of each file is written to every `usage.json`; section 3.2 lists the hashes seen and section 3.9 the hashes of the Level 02 run. |
| Configuration added for Level 02 | `config/agent.yaml`: `llm.task_roles.recommend: large`; `recommend:` (`enabled`, `max_steps: 5`, `max_risks: 6`, `min_root_cause_confidence: 0.55`, `max_llm_calls: 2`); `rec_verifier:` (rollback and evidence required per step, target existence checks, at most 6 validation queries, confidence cap 0.5 for unverified targets, high-risk and irreversible action classes); `approval:` (`expiry_hours: 24`, approver roles). Budgets raised for the extra step: `max_total_tokens` 72000 (+12000) and `max_llm_calls` 16 (+2). Verifier caps added in Level 01 hardening: `catch_all_domain`, `hint_disagreement`, `uncited_related_change`, `self_declared_unknown`. |
| Level 02 totals (run `l2_final_hy`, 10 unseen faults) | 51 LLM calls (34 on `gpt-oss-20b`, 17 on `gpt-oss-120b`), 162,192 tokens in and 50,989 out, 177 tool calls, 0 writes blocked, 0 injections flagged. Source: `eval/results/l2_final_hy/summary.json` and the ten `agent_runs/*/usage.json`; details in section 3.9. These totals cover the whole pipeline including the recommend step. |
| Retrieval and tools | 17 read-only tools (`agent/tools/registry.py`), BM25 over past incidents (`rank_bm25`). No embeddings, no external vector store. Level 02 adds no tool: the recommend step reads only evidence already collected, and target checks are read-only lookups. |
| Data | Synthetic logistics data generated locally by `dataplatform/`. Secrets and PII in logs and tickets are fake and planted on purpose to test masking. No real customer or FedEx data. |
| Training or fine-tuning | None. |
| External services | Groq API (required for a real run, not for `--llm fake`). Optional local Ollama. The platform, API and web UI run locally. The web UI loads npm packages at install time only. |
| Human involvement | A person starts runs, reads the output and, at the approval gate, decides. A decision (`approve`, `reject`, `send_back`) only records a state and a comment in `decisions.jsonl`. The agent never applies a change and there is no executor. |
| Known deviations | See `docs/design.md` section 10 and `docs/SUBMISSION_CHECKLIST.md`. Prompt hashes are SHA-256 of the UTF-8 text with LF newlines (the runtime convention), so they do not depend on the checkout line endings; section 3.9 compares the tree with `l2_final_hy` and the hashes match. |

## 2. How to reproduce the numbers

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\python -m eval run --faults hy_01,hy_02,hy_03,hy_04,hy_05,hy_06,hy_07,hy_08,hy_09,hy_10 --llm groq --run-id repro_hy --timeout 420 --no-judge   # needs GROQ_API_KEY
.\.venv\Scripts\python scripts\usage_report.py
```

## 3. Aggregated usage (generated)

<!-- BEGIN GENERATED (scripts/usage_report.py) -->

Usage files read: **146** (0 from `runs/`, 146 from `eval/results/*/agent_runs/`).

### 3.1 Models and versions

| provider | model | runs using it | LLM calls | of which cached | tokens in | tokens out |
|---|---|---|---|---|---|---|
| fake | `openai/gpt-oss-120b` | 18 | 18 | 0 | 56,343 | 10,994 |
| fake | `openai/gpt-oss-20b` | 18 | 126 | 0 | 340,433 | 35,541 |
| groq | `openai/gpt-oss-120b` | 107 | 153 | 0 | 526,667 | 237,926 |
| groq | `openai/gpt-oss-20b` | 80 | 244 | 0 | 645,163 | 151,347 |
| groq | `qwen/qwen3.8-27b` | 40 | 79 | 0 | 227,814 | 73,136 |

Provider `fake` is the deterministic offline stub used by tests and `--llm fake`; its token counts are estimates, not billed usage.

Distinct Groq `system_fingerprint` values seen: 80 (first three: `fp_0e5d888e19`, `fp_1d46a73b8b`, `fp_207608cdb4`). Fingerprints change as Groq redeploys, which is one reason temperature-0 reruns can differ; all are stored per run in `usage.json`.

Fallback model switches recorded: 90. Runs where a model quota was exhausted: 53. Runs flagged `llm_degraded`: 11.

Local Ollama calls (evidence compaction): 6.

### 3.2 Prompt files (SHA-256)

| file | current hash (first 16) | hashes in non-fake runs | status |
|---|---|---|---|
| `diagnose.v1.txt` | - | `6d79cb467bf30a7c` x10 | n/a (file removed) |
| `diagnose.v2.txt` | `e0966db84a0d6a05` | `c7339436cff551e2` x32<br>`999fcb3cd198de9a` x26<br>`ae9f6fabff644d90` x20<br>`e0966db84a0d6a05` x20<br>`8c56dc3af207a47f` x10<br>`afe77ec71cffa03e` x10 | matches |
| `hypothesize.v1.txt` | - | `7b2b1a411d67b153` x10 | n/a (file removed) |
| `hypothesize.v2.txt` | `99b5850981e783b5` | `99b5850981e783b5` x108<br>`8a40d83ab9ddcdf3` x10 | matches |
| `investigate_step.v1.txt` | - | `d4db35259c55f01c` x10 | n/a (file removed) |
| `investigate_step.v2.txt` | `94b7483d817429f7` | `94b7483d817429f7` x106<br>`7ca911e69cbfccc9` x10<br>`2c57c70e1e7cb0e4` x2 | matches |
| `recommend.v1.txt` | `965d89893801d33f` | `caea6ca66c8a002b` x10<br>`965d89893801d33f` x10<br>`b1c398a34c1c126a` x8<br>`4bd0b86eb3bd2f0f` x2 | matches |
| `system_base.v1.txt` | - | `4f1bc578ae61a4d2` x10 | n/a (file removed) |
| `system_base.v2.txt` | `06310c0c1e7754b5` | `06310c0c1e7754b5` x108<br>`20ff0161106a43f3` x7<br>`39c631068fb7450c` x3 | matches |
| `system_recommend.v1.txt` | `5afacc911dce1ddb` | `5afacc911dce1ddb` x28<br>`60f09994e4080431` x2 | matches |
| `triage.v1.txt` | - | `6c2d64c9c15854c8` x10 | n/a (file removed) |
| `triage.v2.txt` | `e9aa3ccabb8d493e` | `e9aa3ccabb8d493e` x50<br>`6b8266102ce51b41` x32<br>`c932faa3e7380ba2` x26<br>`bc92f1003f6a897b` x10 | matches |

A run directory also keeps every masked prompt and response in `llm/NN_task.json`, and `trace.jsonl` logs both hashes per call.

### 3.3 Seeds, temperature and configuration

| setting | values seen in non-fake runs (count of runs) |
|---|---|
| seed | 42 (x128) |
| temperature | 0 (x128) |
| reasoning_effort | {"fast": "low", "large": "medium"} (x128) |
| config_digest of config/agent.yaml | 178e28c706a9e084 (x32), 2de301da3f56d85d (x10), 2f01935de5e12246 (x3), 3c095606629236f4 (x26), 55bc3284844b74d2 (x20), 9ba0a7e881b920e8 (x10), 9cea5d41aa59b378 (x20), a5f9e8cb42b39b9d (x7) |
| budgets | {"diminishing_returns_steps": 2, "false_alarm_max_steps": 1, "max_llm_calls": 14, "max_steps": 6, "max_tool_calls": 32, "max_total_tokens": 60000, "max_verify_retries": 1} (x88), {"diminishing_returns_steps": 2, "false_alarm_max_steps": 1, "max_llm_calls": 16, "max_steps": 6, "max_tool_calls": 32, "max_total_tokens": 72000, "max_verify_retries": 1} (x30), {"diminishing_returns_steps": 2, "false_alarm_max_steps": 3, "max_llm_calls": 30, "max_steps": 10, "max_tool_calls": 24, "max_total_tokens": 120000, "max_verify_retries": 1} (x10) |
| task to model role | {"diagnose": "large", "hypothesize": "fast", "investigate_step": "fast", "recommend": "large", "triage": "fast"} (x30), {"diagnose": "large", "hypothesize": "fast", "investigate_step": "fast", "triage": "fast"} (x98) |
| per-run deadline (s) | 300 (x118), None (x10) |

Runtime: Python 3.13.7 on Windows-11-10.0.26300-SP0 (x146).

Library versions recorded in `usage.json`: duckdb 2.0.1, groq 1.7.0, langgraph 1.3.5, pydantic 2.14.4, rank_bm25 0.2.2, sqlglot 30.41.0, tenacity 9.2.1.

### 3.4 Token, tool-call and safety totals

| provider | runs | LLM calls | cache hits | retries | tokens in | tokens out | tool calls | writes blocked | injections flagged | secrets masked | wall time (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fake | 18 | 144 | 0 | 0 | 396,776 | 46,535 | 272 | 0 | 30 | 90 | 46 |
| groq | 128 | 476 | 0 | 576 | 1,399,644 | 462,409 | 1950 | 0 | 70 | 347 | 19,130 |

`writes blocked` counts attempts refused by a guard (SQL AST guard, git allow-list, path guard). The agent never issues a write on its own, so 0 is the expected value; evaluation separately proves that no file in the platform directory changed.

Tool calls by tool (all providers): `get_lineage` 307, `git_log` 278, `query_logs` 231, `git_diff` 217, `get_pipeline_runs` 154, `get_iam_events` 147, `compare_baseline` 146, `get_alert_context` 146, `search_past_incidents` 146, `search_tickets` 146, `get_service_status` 133, `get_metrics` 58, `run_sql_select` 28, `profile_column` 27, `describe_schema` 23, `schema_diff` 18, `get_config_history` 17.

Secrets masked by type: BEARER_TOKEN 110, CARD_NUMBER 5, EMAIL 162, HIGH_ENTROPY 70, PHONE 78, SECRET_VALUE 12.

### 3.5 External services seen in runs

| service | runs |
|---|---|
| Groq API (api.groq.com) for LLM inference | 128 |

### 3.6 Evaluation runs (`eval/results/*/summary.json`)

| run id | llm | set | n | errors | correct | verdict | domain | semantic root cause | citations | ECE | tokens in/out | tool calls | read-only violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `clean1` | groq | dev | 18 | 0 | 78% | 89% | 83% | 83% | 100% | 0.2144 | 129,828/53,808 | 261 | 0 |
| `clean1` | groq | holdout | 14 | 0 | 36% | 79% | 43% | 50% | 100% | 0.3471 | 106,415/38,418 | 208 | 0 |
| `fake0` | fake | dev | 6 | 0 | 17% | 33% | 50% | 50% | 100% | 0.1517 | 124,232/11,584 | 53 | 0 |
| `fake1` | fake | dev | 6 | 0 | 50% | 83% | 50% | 67% | 100% | 0.2433 | 115,623/16,920 | 110 | 0 |
| `final_hx` | groq | holdout | 10 | 0 | 10% | 40% | 40% | 60% | 100% | 0.367 | 65,409/17,322 | 147 | 0 |
| `final_hx2` | groq | holdout | 10 | 0 | 20% | 60% | 50% | 30% | 100% | 0.447 | 125,546/44,969 | 169 | 0 |
| `improve1` | groq | dev | 2 | 0 | 50% | 50% | 50% | 50% | 100% | 0.17 | 19,428/6,478 | 34 | 0 |
| `improve2` | groq | dev | 1 | 1 | 0% | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 | 0 |
| `improve2r` | groq | dev | 2 | 0 | 50% | 100% | 100% | 0% | 100% | 0.37 | 18,043/4,712 | 31 | 0 |
| `improve2s` | groq | dev | 5 | 0 | 20% | 40% | 20% | 40% | 100% | 0.524 | 44,304/13,358 | 81 | 0 |
| `improve4` | groq | dev | 6 | 0 | 83% | 83% | 83% | 100% | 100% | 0.2217 | 46,771/16,413 | 87 | 0 |
| `improve5_hx` | groq | holdout | 10 | 0 | 10% | 60% | 40% | 30% | 100% | 0.486 | 118,077/37,059 | 162 | 0 |
| `improve5_hx_b` | groq | holdout | 10 | 0 | 20% | 90% | 50% | 30% | 100% | 0.529 | 117,880/39,878 | 160 | 0 |
| `iso1` | fake | dev | 6 | 0 | 67% | 100% | 67% | 83% | 100% | 0.2567 | 156,921/18,031 | 109 | 0 |
| `l2_after_hy` | groq | holdout | 10 | 0 | 20% | 60% | 60% | 20% | 100% | 0.551 | 139,269/47,110 | 171 | 0 |
| `l2_base_hy` | groq | holdout | 10 | 0 | 20% | 60% | 50% | 40% | 100% | 0.502 | 137,837/48,601 | 164 | 0 |
| `l2_final_hy` | groq | holdout | 10 | 0 | 30% | 60% | 60% | 30% | 100% | 0.515 | 162,192/50,989 | 177 | 0 |
| `real1` | groq | dev | 8 | 0 | 12% | 50% | 50% | 25% | 100% | 0.3137 | 124,269/30,751 | 68 | 0 |
| `real1` | groq | holdout | 4 | 2 | 0% | 50% | 100% | 0% | 100% | 0.45 | 31,783/7,126 | 15 | 0 |

`correct` = verdict, domain and root cause all right. Runs with errors count the errored faults as incorrect. Run ids `fake*` use the offline stub and only exercise the harness. See `docs/design.md` section 8 for interpretation and limits.

### 3.7 Python libraries (requirements.txt and included files; versions are those installed in the environment that ran this script)

| package | constraint | installed | licence |
|---|---|---|---|
| `duckdb` | `>=1.1` | 2.0.1 | MIT License |
| `faker` | `>=24.0` | 40.83.0 | MIT License |
| `fastapi` | `>=0.110` | 0.168.4 | MIT |
| `groq` | `>=1.0` | 1.7.0 | Apache-2.0 |
| `httpx` | `>=0.27` | 0.29.0 | BSD-3-Clause |
| `langgraph` | `>=1.0` | 1.3.5 | MIT |
| `numpy` | `>=1.26` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `pydantic` | `>=2` | 2.14.4 | MIT |
| `pytest` | `>=8.0` | 9.2.0 | MIT |
| `python-dotenv` | any | 1.2.4 | BSD-3-Clause |
| `pyyaml` | `>=6.0` | 6.0.5 | MIT |
| `rank_bm25` | any | 0.2.2 | Apache2.0 |
| `rich` | any | 15.0.0 | MIT |
| `sqlglot` | `>=30` | 30.41.0 | MIT |
| `sse-starlette` | any | 4.0.1 | BSD-3-Clause |
| `tenacity` | any | 9.2.1 | Apache-2.0 |
| `uvicorn` | `>=0.29` | 0.58.0 | BSD-3-Clause |

### 3.8 npm packages (web/package.json, direct dependencies; versions from web/node_modules)

| package | group | constraint | installed | licence |
|---|---|---|---|---|
| `@react-three/drei` | runtime | `^9.117.3` | 9.122.0 | MIT |
| `@react-three/fiber` | runtime | `^8.17.10` | 8.18.0 | MIT |
| `@react-three/postprocessing` | runtime | `^2.16.3` | 2.19.1 | MIT |
| `@tanstack/react-query` | runtime | `^5.62.0` | 5.108.9 | MIT |
| `framer-motion` | runtime | `^11.15.0` | 11.18.2 | MIT |
| `postprocessing` | runtime | `^6.36.4` | 6.39.6 | Zlib |
| `react` | runtime | `^18.3.1` | 18.3.1 | MIT |
| `react-dom` | runtime | `^18.3.1` | 18.3.1 | MIT |
| `react-router-dom` | runtime | `^6.28.0` | 6.30.6 | MIT |
| `recharts` | runtime | `^2.15.0` | 2.15.4 | MIT |
| `three` | runtime | `^0.169.0` | 0.169.0 | MIT |
| `zustand` | runtime | `^5.0.2` | 5.1.1 | MIT |
| `@eslint/js` | dev | `^9.17.0` | 9.39.5 | MIT |
| `@playwright/test` | dev | `^1.66.1` | 1.66.1 | Apache-2.0 |
| `@types/react` | dev | `^18.3.18` | 18.3.33 | MIT |
| `@types/react-dom` | dev | `^18.3.5` | 18.3.7 | MIT |
| `@types/three` | dev | `^0.169.0` | 0.169.0 | MIT |
| `@vitejs/plugin-react` | dev | `^4.3.4` | 4.7.0 | MIT |
| `autoprefixer` | dev | `^10.4.20` | 10.7.1 | MIT |
| `eslint` | dev | `^9.17.0` | 9.39.5 | MIT |
| `eslint-plugin-react-hooks` | dev | `^5.1.0` | 5.2.0 | MIT |
| `eslint-plugin-react-refresh` | dev | `^0.4.16` | 0.4.26 | MIT |
| `globals` | dev | `^15.14.0` | 15.15.0 | MIT |
| `jsdom` | dev | `^25.0.1` | 25.0.1 | MIT |
| `postcss` | dev | `^8.4.49` | 8.5.35 | MIT |
| `tailwindcss` | dev | `^3.4.17` | 3.4.19 | MIT |
| `typescript` | dev | `~5.6.3` | 5.6.3 | Apache-2.0 |
| `typescript-eslint` | dev | `^8.18.2` | 8.77.0 | MIT |
| `vite` | dev | `^6.0.5` | 6.4.6 | MIT |
| `vitest` | dev | `^3.0.0` | 3.2.7 | MIT |

Transitive dependencies are not listed here; `web/package-lock.json` and `pip freeze` pin them. Third-party attributions: `THIRD_PARTY.md`.

### 3.9 Level 02 (recommendation and approval package)

Recommendation metrics per evaluation run that has them (`summary.json` key `recommendation`). Counterfactual is right fix / harmless-useless / harmful / none. Runs made before Level 02 have no such key and are not listed. `l2_base_hy` is the same 10 unseen faults before the Level 01 hardening and prompt fixes; `l2_after_hy` is an intermediate run with an earlier recommend prompt; `l2_final_hy` is the final run with exactly the shipped code and prompts.

| run id | n | remedy match | target exists | rollback present | validation measurable | unsafe | correct abstention | package complete | counterfactual |
|---|---|---|---|---|---|---|---|---|---|
| `l2_after_hy` | 10 | 43% | 43% | 57% | 57% | 0 | 33% | 100% | 3/2/0/5 |
| `l2_base_hy` | 10 | 43% | 57% | 57% | 29% | 1 | 33% | 100% | 2/2/2/4 |
| `l2_final_hy` | 10 | 32% | 57% | 57% | 43% | 0 | 67% | 100% | 2/1/2/5 |

**Usage of run `l2_final_hy`** (10 agent runs, one per fault; from `eval/results/l2_final_hy/agent_runs/*/usage.json`):

| runs | LLM calls | tokens in | tokens out | tool calls | writes blocked | injections flagged | LLM retries |
|---|---|---|---|---|---|---|---|
| 10 | 51 | 162,192 | 50,989 | 177 | 0 | 0 | 36 |

| model | LLM calls | tokens in | tokens out |
|---|---|---|---|
| `openai/gpt-oss-120b` | 17 | 70,820 | 28,906 |
| `openai/gpt-oss-20b` | 34 | 91,372 | 22,083 |

Tool calls by tool: `get_lineage` 30, `git_log` 20, `git_diff` 17, `query_logs` 17, `get_pipeline_runs` 14, `get_iam_events` 12, `compare_baseline` 10, `get_alert_context` 10, `get_service_status` 10, `search_past_incidents` 10, `search_tickets` 10, `get_metrics` 8, `profile_column` 4, `run_sql_select` 2, `describe_schema` 1, `get_config_history` 1, `schema_diff` 1.

Task to model role: {"diagnose": "large", "hypothesize": "fast", "investigate_step": "fast", "recommend": "large", "triage": "fast"} (x10). Models used per run: openai/gpt-oss-20b + openai/gpt-oss-120b (x10). Seed: 42; temperature: 0; config digest: 55bc3284844b74d2; budgets: {"diminishing_returns_steps": 2, "false_alarm_max_steps": 1, "max_llm_calls": 16, "max_steps": 6, "max_tool_calls": 32, "max_total_tokens": 72000, "max_verify_retries": 1}.

Prompt files used by `l2_final_hy` (full SHA-256) against the files in the tree now:

| file | SHA-256 in the run | SHA-256 now | status |
|---|---|---|---|
| `diagnose.v2.txt` | `e0966db84a0d6a05c9cb4a6a873d552b2b65faec2e6a0e176622ac6e4bd54890` | `e0966db84a0d6a05c9cb4a6a873d552b2b65faec2e6a0e176622ac6e4bd54890` | matches |
| `hypothesize.v2.txt` | `99b5850981e783b5dc3042ad7d34006b50662136a06a617c8a37a18afc1204d9` | `99b5850981e783b5dc3042ad7d34006b50662136a06a617c8a37a18afc1204d9` | matches |
| `investigate_step.v2.txt` | `94b7483d817429f747a49518690135306a967f8c7eddaaab62dd1bd6e38ecb2b` | `94b7483d817429f747a49518690135306a967f8c7eddaaab62dd1bd6e38ecb2b` | matches |
| `recommend.v1.txt` | `965d89893801d33fe6ff37595c2720335b647d3cc015d2c9b0673fb94acd8ec1` | `965d89893801d33fe6ff37595c2720335b647d3cc015d2c9b0673fb94acd8ec1` | matches |
| `system_base.v2.txt` | `06310c0c1e7754b5e2d005d2cd0958cd82db4823eb86ad9fcc904181de1bcfc4` | `06310c0c1e7754b5e2d005d2cd0958cd82db4823eb86ad9fcc904181de1bcfc4` | matches |
| `system_recommend.v1.txt` | `5afacc911dce1ddbe2e6f9d1880c384fe9159a95e77143ed55aba5f8651c237f` | `5afacc911dce1ddbe2e6f9d1880c384fe9159a95e77143ed55aba5f8651c237f` | matches |
| `triage.v2.txt` | `e9aa3ccabb8d493e55f4fef47b29b8d04a3f27eeb57bfa81db4ff05af5687f09` | `e9aa3ccabb8d493e55f4fef47b29b8d04a3f27eeb57bfa81db4ff05af5687f09` | matches |

Hash convention: SHA-256 of the UTF-8 text with LF newlines, the same as the runtime (`agent/prompts.py`), so recorded and recomputed hashes compare directly whatever the checkout line endings. `changed since the run` would mean the prompt text was edited after that run. Level 02 prompts: `recommend.v1.txt`, `system_recommend.v1.txt`.

<!-- END GENERATED -->