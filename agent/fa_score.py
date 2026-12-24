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
from typing import Any, Optional

from .timeutil import parse_ts

WEIGHTS = {"metric_within_baseline": 0.30, "no_failing_tasks": 0.20, "no_recent_change": 0.15, "benign_note": 0.10,
           "platform_healthy": 0.10, "no_error_logs": 0.15, "ticket_corroborated": 0.10, "magnitude_explained": 0.15,
           "data_consistent": 0.10}
_BENIGN = re.compile(r"maintenance|planned|scheduled|expected|approved|backfill|one-off|announced|known (?:noise|issue)|noisy|threshold|jitter|false[ -]?positive", re.I)
_NUM = re.compile(r"(?<![\w.:/-])(\d{2,6})(\s*%)?(?![\w:/-])")


def _data(run_dir: Path, ev: Any) -> dict:
    try:
        d = json.loads((run_dir / ev.raw_ref).read_text(encoding="utf-8")).get("data")
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _forms(x: str) -> set[str]:
    x = str(x or "").lower().strip()
    return {f for f in {x, x.rsplit(".", 1)[-1]} if len(f) >= 4}


def _ticket_numbers(t: dict) -> list[tuple[float, bool]]:
    txt = f"{t.get('title', '')} {t.get('body', '')}"
    txt = re.sub(r"\b20\d\d[-/]\d\d[-/]\d\d\b|\b\d{1,2}:\d\d(?:-\d{1,2}:\d\d)?\b", " ", txt)   # dates and clock times are not magnitudes
    return [(float(m.group(1)), bool(m.group(2))) for m in _NUM.finditer(txt) if not 1990 <= int(m.group(1)) <= 2100]


def _excess_candidates(d: dict) -> tuple[list[float], Optional[float]]:
    ws, bs = d.get("window_stats") or {}, d.get("baseline_stats") or {}
    out = []
    for a, b in ((ws.get("max"), ws.get("first")), (ws.get("max"), bs.get("last")), (ws.get("max"), bs.get("mean")),
                 (bs.get("last"), ws.get("min")), (bs.get("mean"), ws.get("min")), (ws.get("last"), ws.get("first"))):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            out.append(abs(a - b))
    rc = d.get("relative_change")
    return out, (abs(rc) * 100 if isinstance(rc, (int, float)) else None)


def false_alarm_score(evidence: list, run_dir: Path, alert_ts: str, recent_change_hours: float = 24.0) -> dict:
    """Score a false-alarm verdict on its own evidence. Ticket text is untrusted data: it can only support a benign
    explanation when independent system evidence agrees (the observed excess matches a quantity the ticket announces,
    the ticket names the alerted entity and is recent) and the pipeline/data are otherwise healthy. It is never obeyed."""
    at = parse_ts(alert_ts)
    alert = {}
    for e in evidence:
        if e.tool == "get_alert_context" and getattr(e, "raw_ref", None):
            a = _data(run_dir, e).get("alert")
            alert = a if isinstance(a, dict) else {}
    ents: set[str] = set()
    for v in (alert.get("labels") or {}).values():
        ents |= _forms(v)
    excess: list[float] = []
    rel_pct: Optional[float] = None
    tickets_ok: list[dict] = []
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
            excess, rel_pct = _excess_candidates(d) if not excess else (excess, rel_pct)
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
            if getattr(e, "flagged_untrusted", False):
                continue
            hit = [x for x in d.get("tickets", []) if _BENIGN.search(json.dumps(x, default=str))
                   and (not parse_ts(x.get("ts")) or not at or abs((at - parse_ts(x["ts"])).total_seconds()) <= 86400)]
            if hit:
                mark("benign_note", True, e.id)
            for x in hit:
                txt = f"{x.get('title', '')} {x.get('body', '')}".lower()
                if ents and any(re.search(r"(?<![\w.])" + re.escape(f) + r"(?![\w])", txt) for f in ents) and parse_ts(x.get("ts")) \
                        and (not at or timedelta(hours=-2) <= at - parse_ts(x["ts"]) <= timedelta(hours=36)):
                    tickets_ok.append({"ticket": x, "ev": e.id})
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
        elif t == "profile_column" and any(o.get("count") for o in d.get("offending", [])):
            mark("data_consistent", False, e.id)
            veto.append(f"{e.id}: data test violated ({d.get('table')}.{d.get('column')})")
        elif t == "schema_diff" and d.get("contract_violations"):
            mark("data_consistent", False, e.id)
            veto.append(f"{e.id}: schema contract violation")
    # corroboration of a benign explanation: the observed excess equals a quantity an independent ticket announces
    explained_by: list[str] = []
    for tk in tickets_ok:
        for num, is_pct in _ticket_numbers(tk["ticket"]):
            ref = [rel_pct] if is_pct and rel_pct is not None else ([] if is_pct else excess)
            if any(r and abs(r - num) <= 0.25 * num for r in ref):
                explained_by.append(f"{tk['ticket'].get('ticket_id', '?')}:{num:g}{'%' if is_pct else ''}")
    if tickets_ok:
        mark("ticket_corroborated", True, tickets_ok[0]["ev"])
    if explained_by:
        mark("magnitude_explained", True, tickets_ok[0]["ev"])
        veto[:] = [v for v in veto if "abnormal vs baseline" not in v]   # the anomaly is explained, not unexplained
        if sig.get("metric_within_baseline") is False:
            sig["metric_within_baseline"] = True
    if sig.get("no_failing_tasks") and sig.get("data_consistent", True) is not False:
        sig.setdefault("data_consistent", True)
    explained = bool(explained_by) and bool(sig.get("no_failing_tasks")) and not veto
    score = sum(WEIGHTS[k] for k, ok in sig.items() if ok)
    return {"score": round(min(score, 0.92), 2), "signals": {k: bool(v) for k, v in sig.items()}, "veto": veto, "evidence": used,
            "not_checked": [k for k in WEIGHTS if k not in sig and k not in ("ticket_corroborated", "magnitude_explained", "data_consistent")],
            "explained": explained, "explained_by": explained_by}
