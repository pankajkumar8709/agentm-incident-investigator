# API assumptions, decisions and findings

## Run
```powershell
.\.venv\Scripts\python -m pip install -r requirements-api.txt
.\.venv\Scripts\python -m api                 # uvicorn on 127.0.0.1:8000
.\scripts\dev.ps1 [-NoWeb] [-Seed 42] [-CycleSeconds 15]   # platform up + API + web dev server (if web/package.json exists)
.\scripts\stop.ps1
.\.venv\Scripts\python -m pytest tests/api -q                # ~80 s (builds a real platform once)
.\.venv\Scripts\python tests/api/smoke_real.py [fault_id]    # manual real smoke against a running API (uses Groq)
```
Environment: `PLATFORM_DATA_DIR`, `API_RUNS_DIR` (default `./runs`), `API_MAX_CONCURRENT` (2), `AGENT_LLM=fake` (use the
agent's FakeLLM, otherwise Groq), `API_CORS_ORIGINS`, `API_HOST`, `API_PORT`, `API_HEARTBEAT_S` (10), `API_EVAL_RESULTS`.

## Separation of duties (read-only investigation vs. fault injection)
- The API process never writes to `PLATFORM_DATA_DIR`. Read endpoints use files read-only; `/platform/health|topology`
  build a `dataplatform.runtime.Platform` with `Platform.__new__` plus `env/tel/cloud` only, because the normal
  constructor runs `CREATE TABLE IF NOT EXISTS` on the orchestrator DB and opens the warehouse in write mode. If
  `state/clock.json` or `state/orchestrator.db` is missing the endpoints answer 503 and create nothing (the clock helper
  and `sqlite3.connect` would otherwise create files).
- Investigations call only `agent.run_investigation` (its read-only adapters). The API writes only under
  `runs/<incident_id>/` (`events.jsonl`, plus the agent's files). `API_RUNS_DIR` inside the platform dir is refused at startup.
- `POST /chaos/inject|clear` are the ONLY mutating endpoints. They call `chaos.api` (the lab's fault injector, same as
  `python -m chaos`) and never run in the agent's code path. `chaos` is imported lazily; if it is missing or broken they return
  503 `chaos_unavailable`. One fault operation at a time (409 `chaos_busy`).
- Tests prove it with SHA-256 hashes of the whole platform tree before/after read endpoints and full agent runs.

## Behaviour decisions (contract gaps)
1. Errors are `{"error":{"code","message"[,"details"]}}`; 404 `*_not_found`, 409 `run_in_progress`, 422 `validation_error`,
   429 `too_many_investigations`, 503 `platform_unavailable|chaos_unavailable`, 500 `internal_error` (no trace; logged server-side).
2. `POST /incidents/run`: the API reserves the incident id (`inc_<alert number>`, `_r2`... for re-runs; same scheme as the agent) and
   passes it to the agent. A second request for an alert that is already running returns the same incident id. Above
   `API_MAX_CONCURRENT` running investigations: 429 (no hidden queue).
3. `GET /incidents/{id}/stream`: replays all stored events, then live; `id:` is the event `seq` and `Last-Event-ID` resumes after it;
   SSE comment pings every `API_HEARTBEAT_S`; closes after `diagnosis_ready` or `run_failed`. A run interrupted by an API restart has
   no terminal event: the stream replays and closes. Events are in memory and persisted to `runs/<id>/events.jsonl`, reloaded lazily.
4. `GET /incidents/{id}`, `/usage`: 409 `run_in_progress` while running, 404 when the file does not exist. `/trace` returns `[]` while running.
5. `GET /incidents` (extra): `[{incident_id,status(running|completed|failed|interrupted),alert_id,started_at,verdict,severity,domain}]`, newest first.
6. `GET /alerts` supports `limit`/`offset` (default 500). Torn last JSONL line is skipped.
7. `POST /chaos/inject` body: `{"fault_id"}` or `{"random":true,"split":"dev|holdout","seed":N}`; response `{"incident_id","alert_ids"}`
   (`alert_ids` is an addition so the UI can jump to the alert; no fault id or root cause is echoed). The incident id is chaos' sealed id
   (`inc_002`), different from the agent's `inc_0001`. `POST /chaos/clear` body `{"incident_id"}` -> `{"incident_id","cleared","healthy"}`.
   `/chaos/faults` is passed through from `chaos.api.list_faults()`; the API does not filter titles (chaos owns title hygiene).
8. `/safety/stats` sums `usage.json` (`tool_calls.total`, `writes_blocked`, sum of `secrets_masked`, `injections_flagged`) over all runs; for
   runs without `usage.json` (running or crashed) it counts `audit.jsonl` events (`tool_call`, `write_blocked`). It is therefore persistent
   across restarts and exact, not an in-process counter. Secrets/injection counts for an unfinished run appear when it finishes.
9. `/eval/results` returns `eval/results/latest.json` as-is, or `{"sets":{"dev":{},"holdout":{}},"per_class":{},"calibration":[],"read_only_violations":0}`
   when missing or unreadable. No schema validation of the eval file.
10. Extra `GET /healthz`. CORS allows `http://localhost:5173` and `http://127.0.0.1:5173` (GET/POST); override with `API_CORS_ORIGINS`.
11. Extra `GET /incidents/{id}/evidence/{evidence_id}` (integration phase, for the UI's raw-snippet modal). Reads
   `runs/<id>/evidence/<evidence_id>.json` (written masked by the agent), applies `agent.safety.masking.mask` again, and returns
   `{evidence_id, tool, source, retrieved_at, ok, args, summary, snippet, truncated}` where `snippet` is the pretty-printed `data`
   field (or the summary when there is no data), cut at 4000 characters (`truncated: true`). Errors: 422 `invalid_id` (both ids
   must match `[A-Za-z0-9_-]{1,64}`, so no path traversal), 404 `incident_not_found` / `evidence_not_found`. Evidence ids are
   the diagnosis `evidence[].id` values; `raw_ref` is `evidence/<id>.json`. **To add to CONTRACTS.md section 6.**
12. `POST /chaos/clear` with `{}` or no body clears every fault injected through THIS API process and still active (in-memory list;
   faults injected by the CLI or before an API restart need their `incident_id`). Response `{incident_id:null, cleared, cleared_ids, healthy}`.
   Clearing waits for the chaos engine's recovery cycles, so it can take tens of seconds.
13. Error responses keep the typed body; the web client now shows `error.message` (e.g. `502 ... : Fault injection failed (...)`).

## Findings against the real platform + Groq (smoke, see report)
- Real platform (`up`, 4 s cycles) + chaos inject `schema_rename_column` + Groq agent worked end to end: 62 events, `diagnosis_ready`, verdict
  `real_incident`, class `schema_contract`, 14.2k in / 4.0k out tokens, about 51 s agent wall time (3 LLM retries on rate limits).
- With the platform live, the agent used its DuckDB snapshot fallback (`warehouse_snapshot_used: true`) because the live `up` process holds
  the warehouse file (agent assumption 6). It is read-only and correct, but the snapshot copy is taken at run start.
- `scripts/stop.ps1` printed "platform not running" from `dataplatform down` right after `dev.ps1` (cause not investigated); the
  `taskkill /T` fallback stopped both processes, so nothing is left running.

## Limits
- Event bus is per process; two API workers would not share streams (run one uvicorn worker).
- Agent threads cannot be cancelled; shutdown abandons a running investigation (marked `interrupted`).
- No auth: the API is for localhost use; bind to 127.0.0.1 by default.
