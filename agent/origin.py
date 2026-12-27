"""Deterministic origin hints derived from real tool data (no LLM, no incident-specific names).

Problem solved: the failing task is a symptom; the root-cause domain is the category of the earliest causal change.
A "column not found" error on a task that reads a table can mean (a) the consumer's own code/SQL was edited, or
(b) the table's schema changed while the consumer did not. This module compares the column named in the error with the
table's current columns (describe_schema data) and checks whether any recent code commit touched files related to the
failing task/table. The result is a short, citeable hint (with evidence ids) given to the LLM as trusted derived data.
"""
from __future__ import annotations

import difflib
import re
from typing import Any, Optional

from .timeutil import parse_ts

_COL = re.compile(r"column\s+(?:named|with name)\s+[\"'`]([\w.]+)[\"'`]|referenced column\s+[\"'`]([\w.]+)[\"'`]|"
                  r"no such column:?\s*[\"'`]?([\w.]+)|column\s+[\"'`]([\w.]+)[\"'`]\s+(?:not found|does not exist)|"
                  r"unknown column\s+[\"'`]?([\w.]+)|invalid identifier\s+[\"'`]?([\w.]+)", re.I)
_TBL = re.compile(r"(?:Table|relation)\s+[\"'`]([\w.]+)[\"'`]", re.I)


def parse_column_error(text: str) -> list[tuple[str, str]]:
    """[(table, column)] pairs named by column-not-found style errors; table may be '' or an alias."""
    out = []
    for chunk in re.split(r"\n\s*\n|;\s", text or ""):
        m = _COL.search(chunk)
        if not m:
            continue
        col = next(g for g in m.groups() if g).split(".")[-1]
        t = _TBL.search(chunk)
        out.append((t.group(1) if t else "", col))
    return list(dict.fromkeys(out))


def _table_columns(data: Any, table: str) -> Optional[list[str]]:
    tabs = (data or {}).get("tables") if isinstance(data, dict) else None
    if not isinstance(tabs, dict):
        return None
    t = table.lower()
    for name, cols in tabs.items():
        if name.lower() == t or name.lower().endswith("." + t):
            return [c["column"] if isinstance(c, dict) else str(c) for c in cols]
    return None


def _only_table(data: Any) -> Optional[list[str]]:
    tabs = (data or {}).get("tables") if isinstance(data, dict) else None
    if isinstance(tabs, dict) and len(tabs) == 1:
        return [c["column"] if isinstance(c, dict) else str(c) for c in next(iter(tabs.values()))]
    return None


def column_hints(error_text: str, describe: list[tuple[str, Any]], consumer_commits: list[dict],
                 failing_task: str, pipeline_ev: str) -> list[str]:
    """describe: [(evidence_id, describe_schema data)]; consumer_commits: commits touching files related to the failing task/table."""
    hints: list[str] = []
    for table, col in parse_column_error(error_text)[:2]:
        for ev_id, data in describe:
            cols = _table_columns(data, table) if table else _only_table(data)
            if cols is None or col.lower() in {c.lower() for c in cols}:
                continue
            near = difflib.get_close_matches(col, cols, n=2, cutoff=0.5)
            h = (f"[{pipeline_ev}][{ev_id}] task {failing_task or '?'} fails because column '{col}' is absent from the CURRENT table "
                 f"'{table or 'the queried table'}' (columns now: {', '.join(cols[:12])}" + (f"; nearest: {', '.join(near)}" if near else "") + ").")
            if consumer_commits:
                c = consumer_commits[0]
                h += (f" A recent commit {c.get('sha', '')[:8]} touched related files: inspect its diff; "
                      "if it edited the consumer, the origin is that code/SQL change.")
            else:
                h += (" No code commit in the lookback window touched files related to this task/table, so the consumer is unchanged and "
                      "the table's schema/contract differs from what it expects (schema-contract origin; the change itself predates the task failure).")
            hints.append(h)
    return hints


def dq_hints(ev_id: str, d: Any, related: list[tuple[str, dict, str]], log_ev: Optional[str] = None) -> list[str]:
    """Origin hint for a profiled column with offending values. related: [(repo, commit, evidence_id_of_log)] touching related files.

    Wording is fixed: 'source-data origin' only when the same values sit in an upstream table and no related commit exists;
    'introduced by the transformation' when the upstream table has the column but not the values.
    """
    out: list[str] = []
    for o in ((d or {}).get("offending", [])[:1] if isinstance(d, dict) else []):
        if not o.get("count"):
            continue
        vals = ", ".join(f"{v!r} x{n}" for v, n in (o.get("values") or [])[:4])
        h = f"[{ev_id}] {d['table']}.{d.get('column')}: {o['count']} rows violate {o['test']} (offending values {vals})"
        if o.get("first_bad_ts"):
            h += f", first seen {str(o['first_bad_ts'])[:19]}"
        h += "."
        ups = [u for u in o.get("upstream", []) if u.get("has_column")]
        carrying = [u for u in ups if u.get("offending_rows")]
        trans = next((u.get("transformed_by") for u in o.get("upstream", []) if u.get("transformed_by")), [])
        if carrying:
            u = carrying[0]
            bt = [b for b in u.get("batches", []) if b.get("bad")][:2]
            h += f" The same values exist upstream in {u['table']}"
            if bt:
                h += " in " + ", ".join(f"batch {b['batch']} ({b['bad']}/{b['rows']} rows, loaded {str(b.get('first_ts'))[:19]})" for b in bt)
            if u.get("produced_by"):
                h += f", produced by {', '.join(u['produced_by'])}"
            h += "."
            if log_ev:
                h += f" Related log lines: [{log_ev}]."
        elif ups:
            h += (f" They are NOT present upstream in {ups[0]['table']}, so the values are introduced by the transformation"
                  f"{' (' + ', '.join(trans) + ')' if trans else ''}.")
        if related:
            repo, c, lev = related[0]
            bad_t, com_t = parse_ts(str(o.get("first_bad_ts") or "")), parse_ts(str(c.get("date") or ""))
            if bad_t and com_t and (com_t - bad_t).total_seconds() > 60:
                h += (f" The offending rows were first seen at {str(o.get('first_bad_ts'))[:19]}, BEFORE the related {repo} commit "
                      f"{c.get('sha', '')[:8]} ({str(c.get('date'))[:19]}): that commit cannot have "
                      "introduced them; the values entered earlier through the source/ingestion path (offending rows predate the commit: data_quality origin).")
                out.append(h)
                continue
            h += (f" A recent {repo} commit {c.get('sha', '')[:8]} touched related files [{lev}]: inspect its diff; if it changed the producer or "
                  "transformation code, the origin is that code change.")
        elif carrying:
            h += " No code or config commit in the lookback touched files related to this table, its producers or the column: source-data origin (data_quality)."
        out.append(h)
    return out


_DIFF_FILE = re.compile(r"^diff --git a/(\S+)", re.M)


_CLOUD_LIMIT = re.compile(r"RESOURCE_EXHAUSTED|quota (?:exceeded|limit|exhausted)|rateLimitExceeded|Quota exceeded", re.I)
_LIMIT_METRIC = re.compile(r"quota", re.I)      # usage-vs-limit series of a bounded platform resource
_CEILING_PCT = 85.0                             # usage at or above this share of the limit counts as "at the ceiling"
_CRED_LINE = re.compile(r"^[+-]\s*[\w.\-]*(?:token|secret|password|passwd|api[_-]?key|credential)[\w.\-]*\s*[:=]", re.I | re.M)
_RUNTIME_TOOLS = {"query_logs", "get_pipeline_runs", "get_iam_events", "get_service_status"}
_DQ_FAIL = re.compile(r"data ?test|DataTestFailure|\bunique\b|accepted_values|not_null|row_count_min|duplicate values", re.I)


def _resource_at_ceiling(cited: list[tuple[str, Any]]) -> Optional[str]:
    """Tool whose cited data shows a bounded platform resource used up to its limit (a usage series or a status sample)."""
    for tool, d in cited:
        if tool == "get_metrics" and isinstance(d, dict) and _LIMIT_METRIC.search(str(d.get("name", ""))) and float((d.get("stats") or {}).get("max") or 0) >= _CEILING_PCT:
            return tool
        if tool == "get_service_status" and isinstance(d, dict) and any(isinstance(q, dict) and float(q.get("used_pct") or 0) >= _CEILING_PCT for q in d.get("quotas") or []):
            return tool
    return None


def _task_crash_without_violation(cited: list[tuple[str, Any]], all_ev: list[tuple[str, Any]]) -> bool:
    """Execution-vs-data tie-break: a task alert, a task that stopped with an error, and no data test or profile reporting violations.

    The class follows what stopped the work. Bad values that a test or profile reports while tasks run are a data-quality
    finding; the same values surfacing as a crashed task are an execution failure, whatever their origin."""
    chk = next((str((d.get("alert") or {}).get("check", "")) for t, d in all_ev if t == "get_alert_context" and isinstance(d, dict)), "")
    crashed = any(t == "get_pipeline_runs" and isinstance(d, dict) and any(r.get("state") == "failed" and r.get("error") for r in d.get("task_runs", []))
                  for t, d in all_ev) or any(t == "query_logs" and isinstance(d, dict) and
                                             any(str(r.get("level", "")).upper() == "ERROR" for r in d.get("rows", [])) for t, d in cited)
    violations = any((t == "profile_column" and isinstance(d, dict) and any(o.get("count") for o in d.get("offending", [])))
                     or any(_DQ_FAIL.search(x) for x in _texts(d) if t in ("get_pipeline_runs", "query_logs", "get_alert_context"))
                     for t, d in all_ev)
    return chk == "task_failure" and crashed and not violations


def _texts(data: Any) -> list[str]:
    if isinstance(data, str):
        return [data]
    if isinstance(data, dict):
        return [s for v in data.values() for s in _texts(v)]
    if isinstance(data, (list, tuple)):
        return [s for v in data for s in _texts(v)]
    return []


def mechanism_domain(domain: str, cited: list[tuple[str, Any]], all_ev: Optional[list[tuple[str, Any]]] = None) -> tuple[str, str]:
    """Classify by the mechanism that produced the failure symptom, not by what changed first.

    1. A bounded platform resource that refuses work (cloud limit error in runtime evidence) or is used up to its ceiling
       is gcp_service even when a config or workload change brought it there: the change is the trigger, the failing
       mechanism is the exhausted resource.
    2. An authentication error caused by a credential/secret VALUE changed in our own config, while no audit event shows
       a denied grant (no PERMISSION_DENIED anywhere), is infra_config; a revoked or missing grant is auth_permissions.
    """
    if domain in ("infra_config", "other", "data_pipeline", "app_code_defect"):
        hit = [tool for tool, d in cited if tool in _RUNTIME_TOOLS and any(_CLOUD_LIMIT.search(s) for s in _texts(d))]
        if hit:
            return "gcp_service", "runtime evidence shows a cloud quota/limit error (" + hit[0] + "); the config change is the trigger, not the failing mechanism"
        q = _resource_at_ceiling(cited)
        if q:
            return "gcp_service", f"a platform resource is used up to its limit ({q}); the change that lowered the limit or raised the load is the trigger, the failing mechanism is the exhausted resource"
    if domain in ("auth_permissions", "api_dependency"):
        cfg_diffs = [d for tool, d in cited if tool in ("git_diff", "get_config_history") and _CRED_LINE.search("\n".join(_texts(d)))]
        denied = any(isinstance(d, dict) and (d.get("status_counts") or {}).get("PERMISSION_DENIED")
                     for tool, d in (all_ev if all_ev is not None else cited) if tool == "get_iam_events")
        if cfg_diffs and not denied:
            return "infra_config", "a credential value was changed in our own config and no audit event shows a denied grant (grant intact)"
    return domain, ""


def reconcile_domain(domain: str, cited: list[tuple[str, Any]], hints: list[str],
                     all_ev: Optional[list[tuple[str, Any]]] = None) -> tuple[str, str]:
    """Generic, evidence-based correction of the root-cause domain; returns (domain, reason or '').

    cited: [(tool, data)] of the evidence the causal chain cites. Only the categories of the cited diffs/hints decide.
    """
    files = [f for tool, d in cited if tool == "git_diff" and isinstance(d, dict) for f in _DIFF_FILE.findall(str(d.get("diff", "")))]
    code_files = [f for f in files if not re.search(r"\.(md|rst|txt)$", f, re.I)]
    if domain in ("app_code_defect", "other", "data_pipeline") and code_files and all(f.lower().endswith(".sql") for f in code_files):
        return "sql_transformation", "cited diff changes only SQL model files"
    if domain == "data_quality" and all_ev is not None and _task_crash_without_violation(cited, all_ev):
        return "data_pipeline", "the observed failure is a task execution error and no data test or profile reports violations (execution mechanism)"
    if domain in ("data_pipeline", "other", "sql_transformation", "app_code_defect") and any("offending rows predate the commit" in h for h in hints):
        return "data_quality", "bad rows were already present before the commit the diagnosis blames; the origin is the data, not the code change"
    if domain in ("data_pipeline", "other") and any("source-data origin" in h for h in hints):
        return "data_quality", "offending values sit in an upstream source batch and no related code/config commit exists"
    if domain in ("data_pipeline", "other") and any("schema-contract origin" in h for h in hints):
        return "schema_contract", "failing consumer is unchanged while the table it reads lost the referenced column"
    if domain in ("data_pipeline", "other") and any(tool == "get_iam_events" and isinstance(d, dict) and d.get("permission_gaps")
                                                    and any("lacks" in g for g in d["permission_gaps"]) for tool, d in cited):
        return "auth_permissions", "cited audit events show a principal denied a method its current roles do not grant"
    return mechanism_domain(domain, cited, all_ev)
