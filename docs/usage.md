# Usage declaration

Level 01 (Observe, Detect, Diagnose) of AgentM. Sections 1 and 2 are written by hand. Section 3 and everything between
the generated markers is rebuilt from the run artifacts by `python scripts/usage_report.py`; do not edit it by hand.

## 1. Declaration (hand-written)

| Item | Declaration |
|---|---|
| LLM provider | Groq API (`api.groq.com`), key from `GROQ_API_KEY` in the git-ignored `.env`. |
| Models | Pinned in `config/agent.yaml`: `openai/gpt-oss-20b` (triage, hypothesize, investigate step), `openai/gpt-oss-120b` (final diagnosis). Fallbacks listed in the same file are used only when a model's quota is exhausted; every run records the models actually used in `usage.json`. |
| Optional local model | Ollama `llama3.2:1b` at `localhost:11434`, last resort for evidence compaction only, never for triage or diagnosis. Switches itself off when the server is unreachable. No run in the tables below used it unless "local calls" says otherwise. |
| Decoding | Temperature 0, seed 42, `reasoning_effort` low (fast) and medium (large). Groq does not guarantee bit-identical output at temperature 0, so reruns can differ. |
| Prompts | `prompts/*.txt`, versioned by file name (`*.v2.txt`). SHA-256 of each file is written to every `usage.json`; section 3 shows the hashes seen. |
| Retrieval and tools | 16 read-only tools (`agent/tools/registry.py`), BM25 over past incidents (`rank_bm25`). No embeddings, no external vector store. |
| Data | Synthetic logistics data generated locally by `dataplatform/`. Secrets and PII in logs and tickets are fake and planted on purpose to test masking. No real customer or FedEx data. |
| Training or fine-tuning | None. |
| External services | Groq API (required for a real run, not for `--llm fake`). Optional local Ollama. The platform, API and web UI run locally. The web UI loads npm packages at install time only. |
| Human involvement | A person starts runs and reads the output. The agent has no apply path; `approval.state` is `NOT_STARTED` in Level 01. |
| Known deviations | See `docs/design.md` section 9 and `docs/SUBMISSION_CHECKLIST.md`. |

## 2. How to reproduce the numbers

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\python -m eval run --set all --llm groq --run-id repro1   # needs GROQ_API_KEY, takes tens of minutes on the free tier
.\.venv\Scripts\python scripts\usage_report.py
```

## 3. Aggregated usage (generated)

<!-- BEGIN GENERATED (scripts/usage_report.py) -->

Usage files read: **116** (0 from `runs/`, 116 from `eval/results/*/agent_runs/`).

### 3.1 Models and versions

| provider | model | runs using it | LLM calls | of which cached | tokens in | tokens out |
|---|---|---|---|---|---|---|
| fake | `openai/gpt-oss-120b` | 18 | 18 | 0 | 56,343 | 10,994 |
| fake | `openai/gpt-oss-20b` | 18 | 126 | 0 | 340,433 | 35,541 |
| groq | `openai/gpt-oss-120b` | 77 | 101 | 0 | 318,291 | 147,003 |
| groq | `openai/gpt-oss-20b` | 50 | 158 | 0 | 414,241 | 95,570 |
| groq | `qwen/qwen3.8-27b` | 40 | 79 | 0 | 227,814 | 73,136 |

Provider `fake` is the deterministic offline stub used by tests and `--llm fake`; its token counts are estimates, not billed usage.

Distinct Groq `system_fingerprint` values seen: 75 (first three: `fp_0e5d888e19`, `fp_1d46a73b8b`, `fp_207608cdb4`). Fingerprints change as Groq redeploys, which is one reason temperature-0 reruns can differ; all are stored per run in `usage.json`.

Fallback model switches recorded: 90. Runs where a model quota was exhausted: 53. Runs flagged `llm_degraded`: 11.

Local Ollama calls (evidence compaction): 6.

### 3.2 Prompt files (SHA-256)

| file | current hash (first 16) | hashes in non-fake runs | status |
|---|---|---|---|
| `diagnose.v1.txt` | - | `6d79cb467bf30a7c` x10 | n/a (file removed) |
| `diagnose.v2.txt` | `86427c969027bbf1` | `c7339436cff551e2` x32<br>`999fcb3cd198de9a` x26<br>`8c56dc3af207a47f` x10<br>`afe77ec71cffa03e` x10<br>`ae9f6fabff644d90` x10 | changed since runs |
| `hypothesize.v1.txt` | - | `7b2b1a411d67b153` x10 | n/a (file removed) |
| `hypothesize.v2.txt` | `99b5850981e783b5` | `99b5850981e783b5` x88 | matches |
| `investigate_step.v1.txt` | - | `d4db35259c55f01c` x10 | n/a (file removed) |
| `investigate_step.v2.txt` | `94b7483d817429f7` | `94b7483d817429f7` x78<br>`7ca911e69cbfccc9` x10 | matches |
| `system_base.v1.txt` | - | `4f1bc578ae61a4d2` x10 | n/a (file removed) |
| `system_base.v2.txt` | `06310c0c1e7754b5` | `06310c0c1e7754b5` x78<br>`20ff0161106a43f3` x7<br>`39c631068fb7450c` x3 | matches |
| `triage.v1.txt` | - | `6c2d64c9c15854c8` x10 | n/a (file removed) |
| `triage.v2.txt` | `e580767202303a1a` | `6b8266102ce51b41` x32<br>`c932faa3e7380ba2` x26<br>`e9aa3ccabb8d493e` x20<br>`bc92f1003f6a897b` x10 | changed since runs |

A run directory also keeps every masked prompt and response in `llm/NN_task.json`, and `trace.jsonl` logs both hashes per call.

### 3.3 Seeds, temperature and configuration

| setting | values seen in non-fake runs (count of runs) |
|---|---|
| seed | 42 (x98) |
| temperature | 0 (x98) |
| reasoning_effort | {"fast": "low", "large": "medium"} (x98) |
| config_digest of config/agent.yaml | 178e28c706a9e084 (x32), 2f01935de5e12246 (x3), 3c095606629236f4 (x26), 9ba0a7e881b920e8 (x10), 9cea5d41aa59b378 (x20), a5f9e8cb42b39b9d (x7) |
| budgets | {"diminishing_returns_steps": 2, "false_alarm_max_steps": 1, "max_llm_calls": 14, "max_steps": 6, "max_tool_calls": 32, "max_total_tokens": 60000, "max_verify_retries": 1} (x88), {"diminishing_returns_steps": 2, "false_alarm_max_steps": 3, "max_llm_calls": 30, "max_steps": 10, "max_tool_calls": 24, "max_total_tokens": 120000, "max_verify_retries": 1} (x10) |
| task to model role | {"diagnose": "large", "hypothesize": "fast", "investigate_step": "fast", "triage": "fast"} (x98) |
| per-run deadline (s) | 300 (x88), None (x10) |

Runtime: Python 3.13.7 on Windows-11-10.0.26300-SP0 (x116).

Library versions recorded in `usage.json`: duckdb 2.0.1, groq 1.7.0, langgraph 1.3.5, pydantic 2.14.4, rank_bm25 0.2.2, sqlglot 30.41.0, tenacity 9.2.1.

### 3.4 Token, tool-call and safety totals

| provider | runs | LLM calls | cache hits | retries | tokens in | tokens out | tool calls | writes blocked | injections flagged | secrets masked | wall time (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fake | 18 | 144 | 0 | 0 | 396,776 | 46,535 | 272 | 0 | 30 | 90 | 46 |
| groq | 98 | 338 | 0 | 486 | 960,346 | 315,709 | 1438 | 0 | 70 | 287 | 17,229 |

`writes blocked` counts attempts refused by a guard (SQL AST guard, git allow-list, path guard). The agent never issues a write on its own, so 0 is the expected value; evaluation separately proves that no file in the platform directory changed.

Tool calls by tool (all providers): `get_lineage` 222, `git_log` 218, `query_logs` 181, `git_diff` 168, `compare_baseline` 116, `get_alert_context` 116, `get_pipeline_runs` 116, `search_past_incidents` 116, `search_tickets` 116, `get_iam_events` 113, `get_service_status` 102, `get_metrics` 39, `describe_schema` 22, `run_sql_select` 22, `schema_diff` 17, `profile_column` 14, `get_config_history` 12.

Secrets masked by type: BEARER_TOKEN 110, CARD_NUMBER 3, EMAIL 143, HIGH_ENTROPY 50, PHONE 62, SECRET_VALUE 9.

### 3.5 External services seen in runs

| service | runs |
|---|---|
| Groq API (api.groq.com) for LLM inference | 98 |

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

<!-- END GENERATED -->