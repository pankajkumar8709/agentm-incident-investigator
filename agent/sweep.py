"""Deterministic first sweep: a fixed, generic, read-only evidence collection keyed off the alert's labels and window.

Runs before any LLM planning. Every step is a normal registry tool call (allow-listed, masked, sanitised, persisted),
so each result is real retrieved evidence. The sweep only uses entities found in the alert and in what earlier
steps returned; it knows nothing about specific incidents. The LLM planner afterwards picks discriminating extras.
"""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Any, Optional

from .digest import hidden_failures
from .origin import column_hints, dq_hints, parse_column_error
from .run import Run
from .timeutil import iso, parse_ts, shift

_BAD = ("failed", "upstream_failed")
_COLUMN_ERR = re.compile(r"does not have a column|referenced column|no such column|column [\"'`]?\w+[\"'`]? (?:not found|does not exist)|"
                         r"unknown column|invalid identifier|unrecognized name", re.I)
_QUOTED_TABLE = re.compile(r"Table \"(\w{4,})\"")
_DOC = re.compile(r"\.(md|rst|txt)$", re.I)
# file stems that are ordinary words in error text ("referenced column ...", "schema"): naming one is not evidence of relatedness
_GENERIC_STEMS = frozenset({"columns", "column", "schema", "schemas", "config", "configs", "common", "utils", "util", "helpers", "settings",
                            "models", "model", "readme", "init", "main", "base", "types", "tests", "test", "errors", "error", "table", "tables"})
_DQ_KIND = r"accepted_values|not_null|unique|range|row_count(?:_min)?|freshness|relationships"
_DQ_COL = re.compile(rf"\b({_DQ_KIND})\b[\s:]+[`\"']?(\w+\.\w+)\.(\w+)[`\"']?", re.I)       # "<test kind> schema.table.column"
_DQ_TBL = re.compile(rf"\b(row_count(?:_min)?|freshness)\b[\s:]+[`\"']?(\w+\.\w+)\b", re.I)  # table-level test, no column
_DQ_WORDS = re.compile(r"null|accepted|unique|duplicate|invalid|outside|out of range|data test|\bdq|data quality|malformed", re.I)
_QUAL = re.compile(r"\b([a-z_]\w*\.[a-z_]\w*)\.([a-z_]\w*)\b", re.I)


def dq_targets(known: dict, text: str, check: str) -> list[dict]:
    """Tables/columns named by a failed data test or a data-quality alert (labels first, then test-failure text)."""
    out: list[dict] = []

    def add(t: str, c: Optional[str], test: Optional[str]) -> None:
        if t and not any(x["table"] == t and x.get("column") == c for x in out):
            k = (test or "").lower()
            out.append({"table": t, "column": c, "test": ("row_count_min" if k.startswith("row_count") else k) or None})
    if known.get("column") and known.get("table"):
        add(str(known["table"]), str(known["column"]), None)
    for m in _DQ_COL.finditer(text):
        add(m.group(2), m.group(3), m.group(1))
    for m in _DQ_TBL.finditer(text):
        add(m.group(2), None, m.group(1))
    if not out and _DQ_WORDS.search(text + " " + check):
        for m in _QUAL.finditer(text):
            add(m.group(1), m.group(2), None)
    return out[:2]


def _forms(ent: str) -> set[str]:
    e = (ent or "").lower().strip()
    out = {e, e.replace(".", "_")}
    if "." in e:
        out.add(e.rsplit(".", 1)[-1])
    return {f for f in out if len(f) >= 4}


def _file_paths(c: dict) -> list[str]:
    return [re.sub(r"^[A-Z]\d*\t", "", f).strip() for f in c.get("files", [])]


def _related(paths: list[str], ents: list[str], blob: str) -> bool:
    forms = set().union(*[_forms(e) for e in ents]) if ents else set()
    for p in paths:
        stem = PurePosixPath(p).stem.lower()
        if len(stem) < 4:
            continue
        if any(f in stem or (stem in f and len(stem) >= 5) for f in forms):
            return True
        if stem not in _GENERIC_STEMS and re.search(r"\b" + re.escape(stem.rstrip("s")) + r"s?\b", blob):  # e.g. config file stem named in alert/error text
            return True
    return False


def _do(run: Run, tool: str, args: dict, note: str) -> Optional[Any]:
    if run.registry.total_calls() >= run.cfg["budgets"]["max_tool_calls"] or run.time_left() <= 0:
        return None   # the sweep respects the same budgets as the planner
    ev = run.call_tool(tool, args, [], "triage", note)
    if ev is not None:
        run.ev_meta[ev.id]["sweep"] = True
    return ev


def _failing(run: Run, ev: Any) -> list[dict]:
    d = run.ev_data.get(ev.id) if ev else None
    latest: dict[str, dict] = {}
    for r in (d or {}).get("task_runs", []) if isinstance(d, dict) else []:
        t = r.get("task_id")
        if t and (t not in latest or str(r.get("started_at")) > str(latest[t].get("started_at"))):
            latest[t] = r
    bad = [r for r in latest.values() if r.get("state") in _BAD]
    bad.sort(key=lambda r: str(r.get("started_at")), reverse=True)           # most recent first: stale failures must not crowd out current ones
    return sorted(bad, key=lambda r: r.get("state") != "failed")


def _pick(commits: list[dict], ents: list[str], blob: str, at, n: int, fallback_hours: float, docs_ok: bool = False) -> list[dict]:
    ok = []
    for c in commits:
        d = parse_ts(c.get("date"))
        if d is None or (at and d > at + timedelta(minutes=10)):
            continue
        ok.append((d, c))
    ok.sort(key=lambda x: x[0], reverse=True)
    rel = [c for d, c in ok if _related(_file_paths(c), ents, blob)]
    if rel:
        return rel[:n]
    out = []
    for d, c in ok:
        paths = _file_paths(c)
        if not docs_ok and paths and all(_DOC.search(p) for p in paths):
            continue
        if at is None or (at - d).total_seconds() <= fallback_hours * 3600 or fallback_hours < 0:
            out.append(c)
        break
    return out[:n]


def first_sweep(run: Run) -> dict:
    sc = run.cfg.get("sweep", {})
    info: dict = {"entities": [], "failing": [], "diffs": []}
    if not sc.get("enabled", True):
        return info
    kn = run.known()
    at = parse_ts(run.alert.ts)
    anchor = run.ctx.window_start or run.alert.ts
    wide = shift(anchor, hours=-sc.get("platform_lookback_hours", 24)) or None
    code_since = iso(at - timedelta(days=sc.get("commit_lookback_days", 14))) if at else None

    _do(run, "get_alert_context", {}, "ground the alert and find related alerts")
    if kn.get("metric"):
        args = {"metric": kn["metric"]}
        if kn.get("table") or kn.get("task"):
            args["label_contains"] = str(kn.get("table") or kn.get("task"))
        _do(run, "compare_baseline", args, "is the signal abnormal vs its own history/seasonality?")

    # failing / upstream_failed task runs (latest state per task) with error text
    pr = _do(run, "get_pipeline_runs", {"limit": 60}, "which tasks fail now, and with what error?")
    failing = _failing(run, pr)
    info["failing"] = [r.get("task_id") for r in failing]
    info["failing_not_shown"] = hidden_failures(run.ev_data.get(pr.id)) if pr else 0   # truncated away: never read as "no failing runs"
    ents = [str(x) for x in dict.fromkeys([kn.get("task"), kn.get("table"), *(r.get("task_id") for r in failing[:4])]) if x]
    info["entities"] = ents
    errors = " ".join(str(r.get("error") or "") for r in failing)

    # WARN/ERROR log lines for the failing components
    largs: dict = {"level": "WARN", "limit": sc.get("log_limit", 30)}
    if ents:
        largs["contains"] = "|".join(re.escape(e) for e in ents[:6])
    lg = _do(run, "query_logs", largs, "error/warn lines for the failing components")
    ldata = run.ev_data.get(lg.id) if lg else None
    if ents and isinstance(ldata, dict) and not ldata.get("matched"):
        lg = _do(run, "query_logs", {"level": "WARN", "limit": sc.get("log_limit", 30)}, "no entity-specific lines; any WARN/ERROR lines")
        ldata = run.ev_data.get(lg.id) if lg else None
    rows = ldata.get("rows", []) if isinstance(ldata, dict) else []
    # the alerted task itself: its own error lines must be in the evidence even when older/noisier lines fill the generic query
    if kn.get("task") and not any(r.get("task_id") == kn["task"] for r in rows):
        own = _do(run, "query_logs", {"task_id": str(kn["task"]), "level": "WARN", "limit": 10}, "error lines of the alerted task itself")
        od = run.ev_data.get(own.id) if own else None
        rows = rows + (od.get("rows", []) if isinstance(od, dict) else [])
    errors += " " + " ".join(str(r.get("message", "")) for r in rows[:10])
    sql_files = list(dict.fromkeys(str((r.get("attrs") or {}).get("sql_file")) for r in rows if (r.get("attrs") or {}).get("sql_file")))
    for r in rows:
        t = (r.get("attrs") or {}).get("table")
        if t and t not in ents:
            ents.append(str(t))
    blob = " ".join([run.alert.title, run.alert.description, run.alert.check, errors]).lower()

    # change history with a generous lookback: causes can predate the symptom
    gl = _do(run, "git_log", {"repo": "code", "since": code_since, "limit": sc.get("commit_limit", 15)}, "recent code commits (14d)")
    gc = _do(run, "git_log", {"repo": "config", "since": code_since, "limit": 10}, "recent config commits (14d)")
    picks: list[tuple[str, dict]] = []
    for tool_ev, repo, n in ((gl, "code", sc.get("max_code_diffs", 3)), (gc, "config", sc.get("max_config_diffs", 2))):
        d = run.ev_data.get(tool_ev.id) if tool_ev else None
        if isinstance(d, dict):
            picks += [(repo, c) for c in _pick(d.get("commits", []), ents + sql_files, blob, at, n,
                                               sc.get("fallback_commit_hours", 3) if repo == "code" else -1)]
    recent_h = sc.get("recent_entity_change_hours", 6)
    for repo, c in picks[: sc.get("max_diffs", 4)]:
        dev = _do(run, "git_diff", {"repo": repo, "commit": c["sha"]}, f"diff of {repo} commit touching related files/recent change")
        if dev:
            info["diffs"].append(c["sha"])
            paths = _file_paths(c)
            cd = parse_ts(c.get("date"))
            if (at and cd and timedelta(0) <= at - cd <= timedelta(hours=recent_h) and _related(paths, ents + sql_files, blob)
                    and not all(_DOC.search(x) for x in paths)):
                run.hints.append(f"[{dev.id}] {repo} commit {c['sha'][:8]} ({str(c.get('date'))[:19]}) changed {', '.join(paths[:3])}, a file of the alerted entity, "
                                 f"{int((at - cd).total_seconds() // 60)} min before the alert. Read its diff first: if it plausibly produces the symptom it is the trigger, "
                                 "and an older, closed or unrelated ticket/maintenance note does not outrank it.")
                info["hints"] = list(run.hints)

    # cloud: audit/IAM events, service status
    _do(run, "get_iam_events", {"since": wide, "limit": 30}, "IAM / audit events around the window")
    _do(run, "get_service_status", {"since": wide}, "cloud service status and quota usage")

    # contract check when the error says a column is missing; table description for quoted table names
    if _COLUMN_ERR.search(errors):
        if sql_files:
            _do(run, "schema_diff", {"file": sql_files[0]}, "missing column: resolve aliases and compare SQL with real tables")
        elif kn.get("table"):
            _do(run, "schema_diff", {"table": str(kn["table"])}, "missing column: compare consumers with real columns")
        described: list[tuple[str, Any]] = []
        tabs = [t for t, _ in parse_column_error(errors) if len(t) >= 4] or [m.group(1) for m in [_QUOTED_TABLE.search(errors)] if m] or ([str(kn["table"])] if kn.get("table") else [])
        for tb in list(dict.fromkeys(tabs))[:2]:
            d_ev = _do(run, "describe_schema", {"table": tb}, "current columns of the table named in the error")
            if d_ev is not None:
                described.append((d_ev.id, run.ev_data.get(d_ev.id)))
        root = next((r for r in failing if r.get("state") == "failed"), None)
        if root is not None and described and pr is not None:
            ok_at = max((parse_ts(r.get("started_at")) for r in (run.ev_data.get(pr.id) or {}).get("task_runs", [])
                         if r.get("task_id") == root.get("task_id") and r.get("state") == "success" and parse_ts(r.get("started_at"))),
                        default=None)          # a change that broke the consumer must postdate the consumer's last good run
            consumer = [c for c in (run.ev_data.get(gl.id, {}).get("commits", []) if gl else [])
                        if _related(_file_paths(c), [str(root.get("task_id")), *ents[:1]], blob)
                        and (ok_at is None or (parse_ts(c.get("date")) or ok_at) >= ok_at)]
            run.hints += column_hints(str(root.get("error") or errors), described, consumer, str(root.get("task_id")), pr.id)
            info["hints"] = list(run.hints)
    # data-quality investigation: a failed data test / dq alert names a table (and column): profile it, trace the offending batch upstream
    dq: list[dict] = []
    for tg in dq_targets(kn, blob, run.alert.check):
        args = {k: v for k, v in (("table", tg["table"]), ("column", tg["column"]), ("test", tg["test"])) if v}
        pev = _do(run, "profile_column", args, "profile the column/table named by the failed data test")
        pd = run.ev_data.get(pev.id) if pev else None
        if not isinstance(pd, dict) or not pd.get("table"):
            continue
        tg = {**tg, "table": pd["table"], "ev": pev.id}
        dq.append(tg)
        off = next((o for o in pd.get("offending", []) if o.get("count")), None)
        if not off:
            continue
        ups = [u for u in off.get("upstream", []) if u.get("offending_rows")]
        batches = [b["batch"] for u in ups for b in u.get("batches", []) if b.get("bad")] or [b["batch"] for b in off.get("batches", []) if b.get("bad")]
        producers = (ups[0].get("produced_by") if ups else None) or []
        iev = None
        if producers:        # the producer task's own log lines (ingestion of the batch); batch ids are rarely logged
            iev = _do(run, "query_logs", {"task_id": str(producers[0]), "limit": 10}, "producer task log lines (ingestion of the offending batch)")
        elif batches:
            iev = _do(run, "query_logs", {"contains": "|".join(re.escape(b) for b in batches[:3]), "limit": 10}, "log lines mentioning the offending batch")
            if iev is not None and not (run.ev_data.get(iev.id) or {}).get("matched"):
                iev = None
        ents2 = [str(x) for x in [pd["table"], tg.get("column"), *[u["table"] for u in off.get("upstream", []) if u.get("table")], *producers] if x]
        rel = []
        good = parse_ts(off.get("last_good_ts"))     # code that produced bad rows must have changed after the last good rows (else it made those too)
        for repo, tev in (("code", gl), ("config", gc)):
            dd = run.ev_data.get(tev.id) if tev else None
            if isinstance(dd, dict):
                rel += [(repo, c, tev.id) for c in dd.get("commits", [])
                        if _related(_file_paths(c), ents2, " ".join(ents2).lower()) and (not at or (parse_ts(c.get("date")) or at) <= at)
                        and (good is None or (parse_ts(c.get("date")) or good) >= good)]
        run.hints += dq_hints(pev.id, pd, rel, iev.id if iev else None)
        info["hints"] = list(run.hints)
    info["dq"] = dq
    # lineage of the alerted node (and the first failing task)
    for n in list(dict.fromkeys([kn.get("table") or kn.get("task"), *(info["failing"][:1])]))[:2]:
        if n:
            _do(run, "get_lineage", {"node": str(n)}, "upstream/downstream of the alerted node")

    ent = kn.get("component", "")
    _do(run, "search_tickets", {"query": f"maintenance change planned {ent}".strip()}, "maintenance/change tickets covering the window")
    _do(run, "search_past_incidents", {"query": f"{run.alert.check} {ent}".strip()}, "similar historical incidents (hints only)")
    run.trace({"kind": "sweep", **info})
    return info
