# dataplatform: the live logistics (FedEx-themed) data platform

An emulated GCP-style stack that really runs: source feeds -> Python ingestion -> DuckDB (raw/staging/marts) -> SQL models
-> data tests -> monitor/alerts, orchestrated by an Airflow-style DAG, with real git repos for code and config.
Cloud services (IAM, quotas, service status, audit) are **emulated** but enforced on every warehouse, partner and
orchestrator call. Contract: `docs/CONTRACTS.md` section 2.

## Run

```powershell
.\.venv\Scripts\python -m dataplatform up [--seed 42] [--cycle-seconds 15]   # foreground loop; Ctrl+C or `down` stops it
.\.venv\Scripts\python -m dataplatform down
.\.venv\Scripts\python -m dataplatform status
.\.venv\Scripts\python -m dataplatform reset [--seed N]    # wipe and rebuild healthy state (new git repos)
.\.venv\Scripts\python -m dataplatform run-once            # one synchronous cycle (advances simulated time 15 min)
```

`PLATFORM_DATA_DIR` (default `./platform_data`) selects the data directory. The first command that needs a platform
initializes it (about 5 s: git repos, warehouse, one bootstrap cycle `run_0000` with 6 h of history).

Python API (for the API layer and chaos):

```python
from dataplatform import Platform
p = Platform()                # or Platform(data_dir, seed)
p.ensure_initialized()
p.run_cycle(advance_seconds=900)   # generate -> DAG -> lineage -> monitor; returns tasks, alerts
p.health()                    # {"ts", "nodes": {id: healthy|degraded|failing}, "live": True}
p.topology()                  # CONTRACTS.md section 6 shape
p.cloud, p.wh, p.orch, p.monitor, p.source, p.env   # components
```

## Time

Simulated clock stored in `state/clock.json` (shared by all processes). `up` runs at accel = 900 s / cycle-seconds, so a
15 s cycle is 15 simulated minutes. `run-once` and `run_cycle(advance_seconds=...)` jump the clock. All timestamps are
simulated UTC `...Z`. Git history ends before the simulated start time.
Randomness is seeded: `env.rng(*keys)` derives a stream per purpose, so source data, rates and noise are deterministic given
the seed (event release depends on simulated time, so scan counts can differ by a few events between runs).

## Directory layout (`PLATFORM_DATA_DIR`)

```
logs/<component>.jsonl  metrics/metrics.jsonl  alerts/alerts.jsonl  lineage.json
warehouse/warehouse.duckdb        schemas raw, staging, marts
state/orchestrator.db             SQLite: dag_runs, task_runs
state/*.json                      clock, cycle, quota usage, monitor state, ingest offsets, source state, partner port, pid
state/noise_alerts.jsonl          ids of synthetic noise alerts (ground truth for tests, not for the agent)
source/{shipments,scans}/*.jsonl  source batches written each cycle, source/hubs.json
cloud/{audit.jsonl,iam.json,service_status.json,quotas.jsonl}
repos/code/                       git: ingestion/, pipeline/, models/{staging,marts}/*.sql, models/schema.yml
repos/config/                     git: orchestrator.yaml, thresholds.yaml, connections.yaml, quotas.yaml, partner_api.yaml
kb/past_incidents.jsonl  tickets/tickets.jsonl
```

Source modules: `config.py` (paths, clock, rng, atomic/append writers), `logging_utils.py`, `sources.py`, `partner_api.py`,
`warehouse.py`, `transform.py`, `cloud.py`, `orchestrator.py`, `repos.py`, `monitor.py`, `kb.py`, `runtime.py`, `__main__.py`.
`templates/` holds the final content of both git repos (history is built from these files).

## Where chaos hooks in (all take effect on the next cycle)

| Fault style | Hook |
|---|---|
| Bad SQL / model change | `repos.commit_files(env.paths.code_repo, {"models/marts/x.sql": text}, msg, author=repos.AUTHORS[i])` (real commit, models are read from the working tree every run) |
| Application code defect | commit to `ingestion/*.py` or `pipeline/dag.py` in repos/code (ingestion modules are re-imported each task) |
| Schema / contract change | `ALTER TABLE raw.* ...` via `Platform.wh.raw_connection(read_only=False)` (ingest inserts use explicit column names); or change a source field in `source/` batches |
| Corrupt source batch | edit/append to `source/shipments/*.jsonl` or `source/scans/*.jsonl` not yet in `state/ingest_offsets.json` |
| Permission revoked | edit `cloud/iam.json` (`service_accounts.<sa>.roles` or `disabled`); `Cloud.check` enforces and audits |
| Quota exhausted | commit lower `limit` in `repos/config/quotas.yaml`; usage is in `state/quota_usage.json` |
| GCP service outage | `Cloud.set_service_status("bigquery", "UNAVAILABLE", msg)` or edit `cloud/service_status.json` |
| Config change (schedule, retries, thresholds, connections) | commit to `repos/config/*.yaml` |
| Partner API 429/500/401/slow/schema drift/flaky | commit `mode:` / `rate_limit_per_min` / `latency_ms` / `accepted_tokens` in `repos/config/partner_api.yaml` (re-read on every request) |
| Data quality | modify `source/` batches or `UPDATE` raw tables (null a column, duplicate rows) |
| Weak evidence | truncate `logs/*.jsonl`, drop lines from `metrics/` |
| False alarms | append to `alerts/alerts.jsonl` (use `state/monitor_state.json` `next_id` for ids) |

Helper signatures: `repos.commit_files(repo, files, message, author=None, when=None)` (value `None` deletes a file),
`repos.git(repo, *args)`, `Cloud.set_service_status`, `Platform.wh.session(principal)`.

## Notes

- DuckDB allows one writer process. The platform opens short-lived connections per task, so a chaos process can alter the
  warehouse between tasks; adapters should open with `read_only=True` and retry on lock errors.
- Windows readers can hit a transient `PermissionError` on files being replaced (`cloud/*.json`, `state/*.json`); JSONL files
  are append-only and safe to read concurrently. Retry briefly.
- Logs deliberately contain fake secrets and PII (`fxp_live_FAKE...`, `AKIAFAKE...`, emails, phones) to test masking.
- Tests: `.\.venv\Scripts\python -m pytest tests/platform -q` (about 6 minutes).
