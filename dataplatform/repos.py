"""Create repos/code and repos/config as real git repos with a realistic multi-author history."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import Env

TEMPLATES = Path(__file__).parent / "templates"
AUTHORS = [
    ("Priya Raman", "priya.raman@fedex-sim.example"), ("Marcus Webb", "marcus.webb@fedex-sim.example"),
    ("Lena Hoffmann", "lena.hoffmann@fedex-sim.example"), ("Diego Alvarez", "diego.alvarez@fedex-sim.example"),
    ("Aisha Khan", "aisha.khan@fedex-sim.example"),
]
P, M, L, D, A = range(5)
_THROUGHPUT_EXC = ",\n    count(*) FILTER (WHERE event_type = 'EXCEPTION') AS exceptions"
_ACCEPTED = "    accepted_values: {event_type: [PICKED_UP, ARRIVED_HUB, DEPARTED_HUB, OUT_FOR_DELIVERY, DELIVERED, EXCEPTION]}\n"

# (author, message, [(path, [(old, new), ...]), ...])  -- the last version of every file has no substitutions.
CODE_STEPS = [
    (P, "Initial commit: pipeline repo scaffold", [("README.md", []), (".gitignore", [])]),
    (P, "Add ingestion helpers (batch discovery, offsets)", [("ingestion/__init__.py", []), ("ingestion/common.py", [])]),
    (P, "Add shipments ingestion task", [("ingestion/ingest_shipments.py", [])]),
    (P, "Add scan events ingestion task", [("ingestion/ingest_scans.py", [])]),
    (M, "Add partner rates ingestion (no retry yet)", [("ingestion/ingest_rates.py", [("MAX_ATTEMPTS = 3", "MAX_ATTEMPTS = 1"), ('"timeout_s", 5', '"timeout_s", 30')])]),
    (P, "Add DAG definition for logistics_daily", [("pipeline/__init__.py", []), ("pipeline/dag.py", [("TASK_TIMEOUT_S = 120", "TASK_TIMEOUT_S = 600")])]),
    (L, "Add staging model for shipments", [("models/staging/stg_shipments.sql", [])]),
    (L, "Add staging model for scan events", [("models/staging/stg_scan_events.sql", [])]),
    (L, "stg_hub_status: hub dimension with 12h activity window", [("models/staging/stg_hub_status.sql", [("4 HOUR", "12 HOUR"), ("4h window", "12h window"), ("scans_4h", "scans_12h")])]),
    (M, "Retry partner API on 429 (3 attempts)", [("ingestion/ingest_rates.py", [('"timeout_s", 5', '"timeout_s", 30')])]),
    (L, "Add delivery SLA mart", [("models/marts/mart_delivery_sla.sql", [("/ 60.0, 2)", "/ 60.0, 1)")])]),
    (L, "Add hub throughput mart", [("models/marts/mart_hub_throughput.sql", [(_THROUGHPUT_EXC, "")])]),
    (D, "Add revenue mart joining partner rate card", [("models/marts/mart_revenue_daily.sql", [])]),
    (L, "Add dbt-style data tests (schema.yml)", [("models/schema.yml", [(_ACCEPTED, "")])]),
    (P, "Tighten DAG task timeout to 300s", [("pipeline/dag.py", [("TASK_TIMEOUT_S = 120", "TASK_TIMEOUT_S = 300")])]),
    (M, "Tighten partner API client timeout to 5s", [("ingestion/ingest_rates.py", [])]),
    (L, "hub throughput: count exception scans per day", [("models/marts/mart_hub_throughput.sql", [])]),
    (L, "stg_hub_status: narrow activity window to 4h", [("models/staging/stg_hub_status.sql", [("4 HOUR", "6 HOUR"), ("4h window", "6h window"), ("scans_4h", "scans_6h")])]),
    (A, "Add accepted_values test for scan event_type", [("models/schema.yml", [])]),
    (L, "delivery SLA: report hours vs promise with 2 decimals", [("models/marts/mart_delivery_sla.sql", [])]),
    (D, "stg_hub_status: rename scans_6h -> scans_4h (matches window)", [("models/staging/stg_hub_status.sql", [])]),
    (P, "Tighten DAG task timeout to 120s", [("pipeline/dag.py", [])]),
    (A, "Document repo layout in README", [("README.md", [])]),
]
# Extra churn: commits that touch a file and are later undone by the final state.
CODE_CHURN = [
    (M, "ingestion: log batch file count at INFO", "ingestion/common.py", [('"""Shared helpers for ingestion tasks (batch discovery, offsets, record parsing)."""', '"""Shared helpers for ingestion tasks."""')]),
    (D, "Revert 'ingestion: log batch file count at INFO'", "ingestion/common.py", []),
    (A, "WIP: experiment with hub status ordering", "models/staging/stg_hub_status.sql", [("LEFT JOIN recent AS r USING (hub_id)", "LEFT JOIN recent AS r ON r.hub_id = h.hub_id")]),
    (A, "Revert WIP hub status join (USING is clearer)", "models/staging/stg_hub_status.sql", []),
    (P, "revenue mart: round revenue to cents (explicit)", "models/marts/mart_revenue_daily.sql", [("round(sum(s.weight_kg), 2)", "round(sum(s.weight_kg), 3)")]),
    (P, "revenue mart: weight total back to 2 decimals", "models/marts/mart_revenue_daily.sql", []),
    (M, "ingest_scans: shorter module docstring", "ingestion/ingest_scans.py", [('"""Ingest scan-event batches into raw.scan_events."""', '"""Scan ingestion."""')]),
    (M, "ingest_scans: restore descriptive docstring", "ingestion/ingest_scans.py", []),
    (D, "ingest_shipments: drop unused import (experiment)", "ingestion/ingest_shipments.py", [("from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records", "from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa")]),
    (D, "ingest_shipments: remove noqa, lint is clean", "ingestion/ingest_shipments.py", []),
    (L, "schema.yml: relax hub_id not_null on scan events", "models/schema.yml", [("not_null: [event_id, shipment_id, event_ts, event_type, hub_id]", "not_null: [event_id, shipment_id, event_ts, event_type]")]),
    (L, "schema.yml: hub_id is required, restore not_null", "models/schema.yml", []),
    (P, "dag: bump task timeout while debugging slow runs", "pipeline/dag.py", [("TASK_TIMEOUT_S = 120", "TASK_TIMEOUT_S = 240")]),
    (P, "dag: back to 120s timeout", "pipeline/dag.py", []),]
CONFIG_STEPS = [
    (P, "Initial commit: config repo", [("README.md", [])]),
    (P, "Add DAG schedule and retry settings", [("orchestrator.yaml", [('"*/15 * * * *"', '"0 * * * *"'), ("retries: 2", "retries: 1"), ("retry_delay_s: 0", "retry_delay_s: 30")])]),
    (P, "Add monitoring thresholds", [("thresholds.yaml", [("raw.shipments: 60", "raw.shipments: 240"), ("raw.scan_events: 60", "raw.scan_events: 240"), ("max_null_rate: 0.01\n", "max_null_rate: 0.10\n"), ("row_count_drop_pct: 20", "row_count_drop_pct: 50"), ("quota_used_pct: 85", "quota_used_pct: 95"), ("freshness_minutes: 60\n  dq_null_rate: 0.01", "freshness_minutes: 180\n  dq_null_rate: 0.10")])]),
    (M, "Add connections for partner API and warehouse", [("connections.yaml", [])]),
    (M, "Add BigQuery quotas", [("quotas.yaml", [("limit: 600\n", "limit: 300\n"), ("limit: 60000", "limit: 20000")])]),
    (D, "Add partner API simulation settings", [("partner_api.yaml", [("rate_limit_per_min: 120", "rate_limit_per_min: 60")])]),
    (P, "Schedule DAG every 30 minutes", [("orchestrator.yaml", [('"*/15 * * * *"', '"*/30 * * * *"'), ("retries: 2", "retries: 1"), ("retry_delay_s: 0", "retry_delay_s: 30")])]),
    (L, "Raise BigQuery query quota after throttling during backfill", [("quotas.yaml", [("limit: 60000", "limit: 20000")])]),
    (L, "Tighten null-rate threshold to 5%", [("thresholds.yaml", [("raw.shipments: 60", "raw.shipments: 240"), ("raw.scan_events: 60", "raw.scan_events: 240"), ("max_null_rate: 0.01\n", "max_null_rate: 0.05\n"), ("row_count_drop_pct: 20", "row_count_drop_pct: 30"), ("quota_used_pct: 85", "quota_used_pct: 90"), ("freshness_minutes: 60\n  dq_null_rate: 0.01", "freshness_minutes: 120\n  dq_null_rate: 0.05")])]),
    (A, "Retry tasks twice, no delay (retry storms hurt partner API)", [("orchestrator.yaml", [('"*/15 * * * *"', '"*/30 * * * *"'), ("retry_delay_s: 0", "retry_delay_s: 10")])]),
    (M, "Raise partner API rate limit to 120 rpm (new contract)", [("partner_api.yaml", [])]),
    (P, "Run pipeline every 15 minutes", [("orchestrator.yaml", [])]),
    (A, "Alerting: freshness 60 min for raw tables", [("thresholds.yaml", [("max_null_rate: 0.01\n", "max_null_rate: 0.02\n"), ("row_count_drop_pct: 20", "row_count_drop_pct: 25"), ("quota_used_pct: 85", "quota_used_pct: 90"), ("freshness_minutes: 60\n  dq_null_rate: 0.01", "freshness_minutes: 90\n  dq_null_rate: 0.02")])]),
    (D, "Quota: raise rows/day to 60k", [("quotas.yaml", [("limit: 600\n", "limit: 400\n")])]),
    (D, "Quota: raise queries/hour to 600", [("quotas.yaml", [])]),
    (L, "Alerting: final thresholds after SRE review", [("thresholds.yaml", [])]),
    (A, "README: describe config files", [("README.md", [])]),
]


def _run(cmd, cwd, env_extra=None):
    env = {**os.environ, **(env_extra or {})}
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def git(repo: Path, *args: str, env_extra: dict | None = None) -> str:
    return _run(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *args], repo, env_extra)


def commit_files(repo: Path, files: dict[str, str | None], message: str, author: tuple[str, str] | None = None,
                 when: datetime | None = None) -> str:
    """Write (or delete when value is None) files in the working tree and commit. Public hook for chaos."""
    name, email = author or AUTHORS[0]
    for rel, text in files.items():
        p = repo / rel
        if text is None:
            p.unlink(missing_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    d = (when or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S +0000")
    git(repo, "commit", "-q", "--allow-empty", "-m", message, env_extra={
        "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email, "GIT_AUTHOR_DATE": d,
        "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email, "GIT_COMMITTER_DATE": d})
    return git(repo, "rev-parse", "HEAD").strip()


def _version(kind: str, rel: str, subs) -> str:
    text = (TEMPLATES / kind / rel).read_text(encoding="utf-8")
    for old, new in subs:
        assert old in text, f"substitution target missing in {rel}: {old!r}"
        text = text.replace(old, new)
    return text


def _build(repo: Path, kind: str, steps, start: datetime, end: datetime):
    if repo.exists():
        shutil.rmtree(repo, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.autocrlf", "false")
    n = len(steps)
    span = (end - start).total_seconds()
    for i, (a, msg, edits) in enumerate(steps):
        # roughly even spacing with a deterministic working-hours jitter
        when = start + timedelta(seconds=span * i / max(1, n - 1)) + timedelta(minutes=(i * 37) % 180)
        files = {rel: _version(kind, rel, subs) for rel, subs in edits}
        commit_files(repo, files, msg, AUTHORS[a], min(when, end))


def init_repos(env: Env, now: datetime | None = None) -> None:
    now = now or env.now()
    end = now - timedelta(hours=3)
    start = now - timedelta(days=110)
    code_steps = list(CODE_STEPS)
    # interleave churn pairs after the 10th step so history looks organic
    for k, (a, msg, rel, subs) in enumerate(CODE_CHURN):
        code_steps.insert(11 + k * 3, (a, msg, [(rel, subs)]))
    _build(env.paths.code_repo, "code", code_steps, start, end)
    _build(env.paths.config_repo, "config", CONFIG_STEPS, start + timedelta(days=2), end - timedelta(days=3))
    for repo in (env.paths.code_repo, env.paths.config_repo):
        assert not git(repo, "status", "--porcelain").strip(), f"{repo} is not clean after init"
