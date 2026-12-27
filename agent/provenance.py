"""Deterministic provenance and telemetry-coverage checks (no LLM, no incident-specific names).

A diagnosis is only as good as the artifacts behind it. Two questions are answered from the retrieved evidence:

* TRIGGER provenance (taken from the first causal step only): does a retrieved artifact (a diff with changed lines, an audit event, a failed task/log line with
  error text, a data profile with offending rows, a schema difference) show the change/event the chain names as its
  first step? A commit listing alone (message and file names, no diff) is partial proof; a ticket, a baseline number,
  lineage or a past incident is no proof of a trigger. Ticket text is untrusted data and never proves anything alone.
* MECHANISM link: does a retrieved runtime artifact (error log line, failed task with error, denied audit event,
  non-OK service status, offending rows, schema contract violation) show how the failure arises?

Telemetry coverage flags where the data a diagnosis would normally rest on is absent (no error log lines for a failing
task, metric queries without points, an empty change history), so that missing evidence can be named explicitly.
"""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any, Iterable, Optional

from .timeutil import parse_ts

_ERR_WORDS = re.compile(r"error|exception|failed|failure|denied|exhausted|timeout|timed out|not found|invalid|unavailable|refused|"
                        r"traceback|cannot|conversion", re.I)
_DIFF_BODY = re.compile(r"^[+-](?![+-]{2})\s*\S", re.M)
_TRIGGER_TOOLS = {"git_diff", "get_config_history", "get_iam_events", "get_service_status", "schema_diff", "describe_schema",
                  "profile_column", "run_sql_select", "query_logs", "get_pipeline_runs", "git_log"}
# artifacts that can show a CHANGE (diff, config history, audit event, status history, schema difference, offending data)
CHANGE_ARTIFACT_TOOLS = {"git_diff", "get_config_history", "get_iam_events", "get_service_status", "schema_diff", "profile_column"}
# a causal step that names a change event (as opposed to a symptom such as an error or a failed task)
_NAMES_CHANGE = re.compile(r"\b(commits?|committed|config(?:uration)?s?|permissions?|roles?|iam|grant(?:ed|s)?|revok\w+|schema|renam\w+|"
                           r"migrat\w+|deploy\w*|merged?|chang(?:e|es|ed)|modif\w+|updated?|edit(?:ed|s)?)\b", re.I)
_MECH_TOOLS = {"get_iam_events", "get_service_status", "schema_diff", "profile_column", "run_sql_select", "query_logs",
               "get_pipeline_runs", "describe_schema"}


def evidence_data(run_dir: Path, ev: Any) -> dict:
    try:
        d = json.loads((run_dir / ev.raw_ref).read_text(encoding="utf-8")).get("data")
        if isinstance(d, str) and d.strip():
            return {"_text": d}      # unstructured snippet (non-platform adapters): judged by its text only
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def proof_level(tool: str, d: dict, ok: bool = True) -> int:
    """2 = the artifact itself shows a change/failure, 1 = partial (commit listing, metric deviation), 0 = no proof."""
    if not ok or not isinstance(d, dict):
        return 0
    if "_text" in d:
        txt = str(d["_text"])
        if tool in ("git_diff", "get_config_history"):
            return 2
        if tool in ("query_logs", "get_pipeline_runs", "get_iam_events", "get_service_status", "schema_diff", "profile_column", "run_sql_select"):
            return 2 if _ERR_WORDS.search(txt) else 0
        return 1 if tool in ("git_log", "describe_schema", "compare_baseline", "get_metrics") else 0
    if tool in ("git_diff", "get_config_history"):
        diff = str(d.get("diff") or "")
        if _DIFF_BODY.search(diff):
            return 2
        return 1 if d.get("commits") else 0
    if tool == "git_log":
        return 1 if d.get("commits") else 0
    if tool == "query_logs":
        rows = d.get("rows") or []
        hard = [r for r in rows if str(r.get("level", "")).upper() in ("ERROR", "CRITICAL", "FATAL")]
        soft = [r for r in rows if str(r.get("level", "")).upper() == "WARN" and _ERR_WORDS.search(json.dumps(r, default=str))]
        return 2 if hard or soft else 0
    if tool == "get_pipeline_runs":
        bad = [r for r in d.get("task_runs", []) if r.get("state") in ("failed", "upstream_failed")]
        return 2 if any(r.get("error") for r in bad) else (1 if bad else 0)
    if tool == "get_iam_events":
        non_ok = {k: v for k, v in (d.get("status_counts") or {}).items() if str(k).upper() != "OK"}
        gaps = d.get("permission_gaps") or []
        return 2 if non_ok or gaps else 0
    if tool == "get_service_status":
        txt = json.dumps(d.get("service_status"), default=str).lower()
        quota_hi = any(float(q.get("used_pct", q.get("pct", 0)) or 0) >= 85 for q in (d.get("quotas") or []) if isinstance(q, dict))
        bad = re.search(r'"status": "(?!ok)', txt) is not None
        return 2 if bad or quota_hi else 0
    if tool == "schema_diff":
        return 2 if d.get("contract_violations") else 0
    if tool == "profile_column":
        return 2 if any(o.get("count") for o in d.get("offending", [])) else 0
    if tool == "run_sql_select":
        cols = [str(c) for c in d.get("columns", [])]
        return 2 if (d.get("row_count") and cols and cols != ["1"] and not d.get("error")) else 0
    if tool == "describe_schema":
        return 1 if d.get("tables") else 0
    if tool == "get_metrics" and "quota" in str(d.get("name", "")).lower() and float((d.get("stats") or {}).get("max") or 0) >= 85:
        return 2     # quota usage at its limit is itself the failing mechanism
    if tool in ("compare_baseline", "get_metrics"):
        return 1 if (d.get("assessment") == "abnormal" or (d.get("points"))) else 0
    return 0


def trigger_provenance(chain: list, by_id: dict, ev_data: dict[str, dict], ev_meta: dict[str, dict]) -> dict:
    """Levels for the first causal step (trigger) and the chain as a whole (mechanism link).

    The trigger is proven by the evidence of chain[0] only. When that step names a change (commit, config, permission,
    schema ...), only a change-type artifact counts (CHANGE_ARTIFACT_TOOLS): symptom logs or run states alone prove the
    symptom, not the change. ``trigger_has_change_artifact`` tells whether chain[0] cites such an artifact with proof."""
    def lvl(eids: Iterable[str], allowed: set) -> int:
        best = 0
        for i in eids:
            e = by_id.get(i)
            if e is None or e.tool not in allowed or e.flagged_untrusted:
                continue
            best = max(best, proof_level(e.tool, ev_data.get(i, {}), ev_meta.get(i, {}).get("ok", True)))
        return best
    first = chain[0].evidence_ids if chain else []
    every = [i for c in chain for i in c.evidence_ids]
    names_change = bool(chain) and bool(_NAMES_CHANGE.search(chain[0].statement or ""))
    has_change_artifact = lvl(first, CHANGE_ARTIFACT_TOOLS) >= 2
    trig = lvl(first, CHANGE_ARTIFACT_TOOLS if names_change else _TRIGGER_TOOLS)
    # a trigger that is only a ticket / baseline / lineage / past incident is unproven
    only_context = bool(first) and all(by_id[i].tool in ("search_tickets", "search_past_incidents", "get_alert_context", "get_lineage",
                                                         "compare_baseline", "get_metrics") for i in first if i in by_id)
    mech = lvl(every, _MECH_TOOLS)
    # weak mechanism link: only metric deviations show the symptom
    if mech == 0 and lvl(every, {"compare_baseline", "get_metrics"}) >= 1:
        mech = 1
    trig_ts = any(ev_meta.get(i, {}).get("event_ts") for i in first)
    return {"trigger_level": trig, "mechanism_level": mech, "trigger_only_context": only_context, "trigger_has_timestamp": trig_ts,
            "trigger_names_change": names_change, "trigger_has_change_artifact": has_change_artifact}


def telemetry_gaps(evidence: list, ev_data: dict[str, dict], alert_check: str = "") -> list[str]:
    """Where the telemetry a failure diagnosis normally rests on is absent from the retrieved evidence."""
    gaps: list[str] = []
    logs = [e for e in evidence if e.tool == "query_logs"]
    if logs:
        rows = [r for e in logs for r in (ev_data.get(e.id, {}).get("rows") or [])]
        hard = [r for r in rows if str(r.get("level", "")).upper() in ("ERROR", "CRITICAL", "FATAL")]
        if not rows:
            gaps.append("no log lines at all were retrieved for the alert window (logs rotated, missing or filtered too narrowly)")
        elif not hard and ("task_failure" in alert_check or "fail" in alert_check):
            gaps.append("failure alert but no ERROR log line was retrieved for it (logs rotated or incomplete)")
    mets = [e for e in evidence if e.tool in ("get_metrics",)]
    empty = [e for e in mets if not (ev_data.get(e.id, {}).get("points"))]
    if mets and len(empty) * 2 >= len(mets):
        gaps.append("metric queries returned no points for the window (gap in metric history)")
    hist = [e for e in evidence if e.tool in ("git_log", "get_config_history")]
    if hist and not any(ev_data.get(e.id, {}).get("commits") for e in hist):
        gaps.append("no commits/config history in the lookback window (a change may exist outside version control)")
    return gaps


def alert_info(evidence: list, ev_data: dict[str, dict]) -> dict:
    for e in evidence:
        if e.tool == "get_alert_context":
            a = ev_data.get(e.id, {}).get("alert")
            if isinstance(a, dict):
                return a
    return {}


def stale_ticket(ticket: dict, alert_ts: str, hours: float = 48.0) -> bool:
    t, a = parse_ts(ticket.get("ts")), parse_ts(alert_ts)
    return bool(t and a and (a - t) > timedelta(hours=hours))
