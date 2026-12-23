"""Confidence for a `false_alarm` verdict, scored on its own evidence (not the real-incident formula).

A false alarm is supported by the ABSENCE of a problem across independent checks, so the score is a weighted
count of checks that were actually run and came back clean:
  metric within baseline/seasonal range, no failing task (latest state), no recent change near the alert,
  maintenance/ticket note covering the window, platform healthy (audit/service status), no ERROR lines near the alert.
A check that was not run earns nothing. Hard contradictions (a task failing now with an error, ERROR log lines or
denied audit events near the alert, an abnormal non-seasonal metric) veto the verdict.
"""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

from .timeutil import parse_ts

WEIGHTS = {"metric_within_baseline": 0.30, "no_failing_tasks": 0.20, "no_recent_change": 0.15, "benign_note": 0.10,
           "platform_healthy": 0.10, "no_error_logs": 0.15}
_BENIGN = re.compile(r"maintenance|planned|scheduled|expected|known (?:noise|issue)|noisy|threshold|jitter|false[ -]?positive", re.I)


def _data(run_dir: Path, ev: Any) -> dict:
    try:
        d = json.loads((run_dir / ev.raw_ref).read_text(encoding="utf-8")).get("data")
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def false_alarm_score(evidence: list, run_dir: Path, alert_ts: str, recent_change_hours: float = 24.0) -> dict:
    at = parse_ts(alert_ts)
    sig: dict[str, bool] = {}
    veto: list[str] = []
    used: dict[str, list[str]] = {}

    def mark(name: str, ok: bool, ev_id: str) -> None:
        sig[name] = sig.get(name, True) and ok if name in sig else ok
        used.setdefault(name, []).append(ev_id)

    for e in evidence:
        if not getattr(e, "raw_ref", None):
            continue
        d = _data(run_dir, e)
        t = e.tool
        if t == "compare_baseline" and d.get("assessment"):
            a = d["assessment"]
            if a in ("within_normal_range", "abnormal_but_seasonal"):
                mark("metric_within_baseline", True, e.id)
            elif a == "abnormal":
                mark("metric_within_baseline", False, e.id)
                veto.append(f"{e.id}: metric abnormal vs baseline and not seasonal")
        elif t == "get_pipeline_runs" and "task_runs" in d:
            latest: dict[str, dict] = {}
            for r in d["task_runs"]:
                k = r.get("task_id")
                if k and (k not in latest or str(r.get("started_at")) > str(latest[k].get("started_at"))):
                    latest[k] = r
            bad = [k for k, r in latest.items() if r.get("state") in ("failed", "upstream_failed")]
            mark("no_failing_tasks", not bad, e.id)
            if bad:
                veto.append(f"{e.id}: task(s) failing now: {bad[:4]}")
        elif t in ("git_log", "get_config_history") and "commits" in d:
            recent = [c for c in d["commits"] if (parse_ts(c.get("date")) and at and
                                                   timedelta(0) <= at - parse_ts(c["date"]) <= timedelta(hours=recent_change_hours))]
            mark("no_recent_change", not recent, e.id)
        elif t == "search_tickets":
            hit = [x for x in d.get("tickets", []) if _BENIGN.search(json.dumps(x, default=str))
                   and (not parse_ts(x.get("ts")) or not at or abs((at - parse_ts(x["ts"])).total_seconds()) <= 86400)]
            if hit:
                mark("benign_note", True, e.id)
        elif t in ("get_iam_events", "get_service_status"):
            lo = (at - timedelta(hours=2)) if at else None
            denied: dict = {}
            for x in d.get("events", []):
                if str(x.get("status", "OK")).upper() != "OK" and (lo is None or (parse_ts(x.get("ts")) or lo) >= lo):
                    denied[x["status"]] = denied.get(x["status"], 0) + 1
            if t == "get_iam_events":
                mark("platform_healthy", not denied, e.id)
                if denied:
                    veto.append(f"{e.id}: non-OK audit events {denied}")
            else:
                txt = json.dumps(d.get("service_status"), default=str).lower()
                mark("platform_healthy", not re.search(r"degraded|outage|incident|unavailable|down\b", txt), e.id)
        elif t == "query_logs" and "rows" in d:
            lo = (at - timedelta(hours=1)) if at else None
            errs = [r for r in d["rows"] if str(r.get("level", "")).upper() == "ERROR" and (lo is None or (parse_ts(r.get("ts")) or lo) >= lo)]
            mark("no_error_logs", not errs, e.id)
            if errs:
                veto.append(f"{e.id}: {len(errs)} ERROR log line(s) near the alert")
    score = sum(WEIGHTS[k] for k, ok in sig.items() if ok)
    return {"score": round(min(score, 0.92), 2), "signals": {k: bool(v) for k, v in sig.items()}, "veto": veto, "evidence": used,
            "not_checked": [k for k in WEIGHTS if k not in sig]}
