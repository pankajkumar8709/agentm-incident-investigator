# Third-party attributions

AgentM's own code is MIT licensed (see `LICENSE`). It depends on the open-source software, models and services below. Direct dependencies only; installed versions and the full table are generated into `docs/usage.md` section 3.7 and 3.8 by `scripts/usage_report.py`. Licences were read from package metadata in our environment; check the upstream project for the authoritative text.

## Python

| Package | Use | Licence |
|---|---|---|
| langgraph | agent workflow graph | MIT |
| groq (SDK) | Groq API client | Apache-2.0 |
| pydantic | schemas and validation | MIT |
| sqlglot | SQL AST guard for read-only enforcement | MIT |
| rank_bm25 | BM25 search over past incidents | Apache-2.0 |
| tenacity | retry and backoff | Apache-2.0 |
| python-dotenv | load `.env` | BSD-3-Clause |
| rich | CLI output | MIT |
| PyYAML | configs and playbooks | MIT |
| duckdb | warehouse of the simulated platform, read-only handle for the agent | MIT |
| fastapi, uvicorn, sse-starlette | API and SSE | MIT, BSD-3-Clause, BSD-3-Clause |
| httpx | HTTP client | BSD-3-Clause |
| faker | synthetic data | MIT |
| numpy | numerics | BSD-3-Clause and others (see package) |
| pandas | listed in `requirements-api.txt`; not imported by the code at the time of writing | BSD-3-Clause |
| pytest | tests | MIT |

## JavaScript (web/)

| Package | Use | Licence |
|---|---|---|
| react, react-dom | UI | MIT |
| three, @react-three/fiber, @react-three/drei | 3D scene | MIT |
| @react-three/postprocessing, postprocessing | bloom effect | MIT, Zlib |
| framer-motion | animation | MIT |
| zustand | state | MIT |
| @tanstack/react-query | data fetching | MIT |
| react-router-dom | routing | MIT |
| recharts | charts | MIT |
| tailwindcss, postcss, autoprefixer | styling | MIT |
| vite, @vitejs/plugin-react, typescript, eslint, vitest, jsdom | build and test tooling | MIT, MIT, Apache-2.0, MIT, MIT, MIT |
| @playwright/test (Playwright) | browser end-to-end tests and screenshots (`web/e2e/`); not used by the agent or API | Apache-2.0 |

## Models and services

| Item | Use | Terms |
|---|---|---|
| Groq API | hosted inference, `GROQ_API_KEY` supplied by the user | Groq terms of service |
| `openai/gpt-oss-20b`, `openai/gpt-oss-120b` | triage, planning, diagnosis (served by Groq) | open-weight models released under Apache-2.0 by OpenAI |
| Fallback models named in `config/agent.yaml` (a Qwen model and the other gpt-oss size) | used only when a pinned model's quota is exhausted | model licence set by the model's publisher; confirm before redistribution |
| Ollama and `llama3.2:1b` (optional, local) | evidence compaction only, off when the server is absent | Ollama is MIT; Llama 3.2 is under the Llama 3.2 Community License. Not required and not used in any recorded run |

## Other

- "FedEx" is used only as the hackathon's logistics theme. No FedEx logos, trademarks, data or systems are included. The UI uses a generic purple and orange palette.
- All shipment data, secrets and PII in the platform are synthetic (generated with Faker and fixed seeds). The planted "secrets" are fake.
- Fonts are system fonts (Segoe UI, Inter fallback); no font files are bundled.
