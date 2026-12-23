"""The 17 read-only tools (CONTRACTS.md section 3). Each returns raw-but-bounded data; the registry masks,
sanitizes, truncates and persists. No tool writes anywhere."""
from __future__ import annotations

import difflib
import json
import re
import statistics
from pathlib import Path
from typing import Any, Literal, Optional

import sqlglot
from pydantic import BaseModel, Field
from sqlglot import exp

from ..schemas import ToolResult
from ..timeutil import iso, parse_ts, shift
from .adapters import in_window, iter_jsonl
from .base import BaseTool, ToolContext

Repo = Literal["code", "config"]


def _short(v: Any, n: int = 160) -> str:
    s = v if isinstance(v, str) else json.dumps(v, default=str)
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- logs
class QueryLogsArgs(BaseModel):
    component: Optional[str] = Field(None, description="log component file, e.g. transform; omit for all")
    level: Optional[str] = Field(None, description="minimum level: INFO|WARN|ERROR")
    contains: Optional[str] = Field(None, description="case-insensitive regex/substring over the whole line")
    task_id: Optional[str] = None
    run_id: Optional[str] = None
    since: Optional[str] = Field(None, description="ISO UTC; defaults to alert window start minus lookback")
    until: Optional[str] = None
    limit: int = 30


class QueryLogs(BaseTool):
    name = "query_logs"
    description = "Search structured platform logs (component, level, text, task, run, time window)."
    args_model = QueryLogsArgs

    def run(self, a: QueryLogsArgs) -> ToolResult:
        d = self.ctx.adapters.logs.query(a.component, a.level, a.contains, a.task_id, a.run_id,
                                         self.ctx.since(a.since), a.until, self.ctx.limit(a.limit))
        rows = d["rows"]
        note = f" (component filter {d['component_filter_ignored']!r} is not a log component; searched all)" if d.get("component_filter_ignored") else ""
        head = "; ".join(f"{r.get('ts','')[11:19]} {r.get('level','')} {r.get('component','')}/{r.get('task_id','')}: "
                         f"{_short(r.get('message',''), 90)}" for r in rows[:4])
        s = f"{d['matched']} log lines matched{note} (levels {d['by_level']}); {head}" if rows else \
            f"No log lines matched (components available: {d['components_available']})."
        return self.result(True, s, d, f"logs/{a.component or '*'}.jsonl")


# ---------------------------------------------------------------- metrics
class GetMetricsArgs(BaseModel):
    name: Optional[str] = Field(None, description="metric name; omit to list available names")
    label_contains: Optional[str] = None
    since: Optional[str] = None
    until: Optional[str] = None


def _stats(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "min": min(vals), "max": max(vals), "mean": round(statistics.fmean(vals), 4),
            "std": round(statistics.pstdev(vals), 4) if len(vals) > 1 else 0.0, "last": vals[-1], "first": vals[0]}


class GetMetrics(BaseTool):
    name = "get_metrics"
    description = "Time series for a metric (freshness_seconds, table_row_count, task_failure, api_error_rate, ...)."
    args_model = GetMetricsArgs

    def run(self, a: GetMetricsArgs) -> ToolResult:
        m = self.ctx.adapters.metrics
        if not a.name:
            names = m.names()
            return self.result(True, f"Available metrics: {names}", {"names": names}, "metrics/metrics.jsonl")
        pts = m.series(a.name, a.label_contains, self.ctx.since(a.since), a.until)
        vals = [float(p["value"]) for p in pts]
        step = max(1, len(pts) // 30)
        data = {"name": a.name, "stats": _stats(vals), "points": [[p["ts"], p["value"], p.get("labels")] for p in pts[::step]],
                "first_ts": pts[0]["ts"] if pts else None, "last_ts": pts[-1]["ts"] if pts else None}
        st = data["stats"]
        s = (f"{a.name}: n={st['n']} min={st.get('min')} max={st.get('max')} mean={st.get('mean')} last={st.get('last')}"
             if pts else f"No points for metric {a.name} {a.label_contains or ''} in window.")
        return self.result(True, s, data, "metrics/metrics.jsonl")


# ---------------------------------------------------------------- pipeline runs
class GetPipelineRunsArgs(BaseModel):
    state: Optional[str] = Field(None, description="success|failed|upstream_failed|skipped|running")
    task_id: Optional[str] = None
    run_id: Optional[str] = None
    since: Optional[str] = None
    until: Optional[str] = None
    limit: int = 40


class GetPipelineRuns(BaseTool):
    name = "get_pipeline_runs"
    description = "Orchestrator DAG/task run states, tries, durations and error text."
    args_model = GetPipelineRunsArgs

    def run(self, a: GetPipelineRunsArgs) -> ToolResult:
        d = self.ctx.adapters.orchestrator.task_runs(a.state, a.task_id, a.run_id, self.ctx.since(a.since), a.until,
                                                     self.ctx.limit(a.limit, 40))
        if not d["available"]:
            return self.result(False, "Orchestrator state DB not available.", d, "state/orchestrator.db")
        bad = [r for r in d["task_runs"] if r["state"] not in ("success", "running", "skipped")]
        bad.sort(key=lambda r: str(r.get("started_at")), reverse=True)    # most recent first
        first = "; ".join(f"{r['task_id']}={r['state']} ({_short(r.get('error') or '', 80)})" for r in bad[:4])
        return self.result(True, f"task_runs states {d['state_counts']}; non-success: {first or 'none'}", d,
                           "state/orchestrator.db")


# ---------------------------------------------------------------- SQL / schema
class RunSqlArgs(BaseModel):
    sql: str = Field(..., description="single read-only SELECT (DuckDB dialect)")
    max_rows: int = 50


class RunSqlSelect(BaseTool):
    name = "run_sql_select"
    description = "Run ONE SELECT against the warehouse (AST-guarded, read-only connection, row/time limited)."
    args_model = RunSqlArgs

    def run(self, a: RunSqlArgs) -> ToolResult:
        try:
            d = self.ctx.adapters.warehouse.select(a.sql, a.max_rows)
        except FileNotFoundError:
            return self.result(False, "Warehouse not available.", None, "duckdb:warehouse")
        except Exception as e:
            from ..safety.guard import WriteBlocked
            if isinstance(e, WriteBlocked):
                raise
            return self.result(False, f"SQL error: {_short(str(e), 300)}", {"error": str(e)[:600]}, "duckdb:warehouse")
        head = _short(d["rows"][:3], 240)
        return self.result(True, f"{d['row_count']} rows{'+' if d['truncated'] else ''}, columns {d['columns']}; {head}", d,
                           "duckdb:" + ",".join(d["tables"][:3]))


class DescribeSchemaArgs(BaseModel):
    table: Optional[str] = Field(None, description="schema.table or table")
    schema_name: Optional[str] = Field(None, description="raw|staging|marts")


class DescribeSchema(BaseTool):
    name = "describe_schema"
    description = "Current columns/types of warehouse tables plus row counts."
    args_model = DescribeSchemaArgs

    def run(self, a: DescribeSchemaArgs) -> ToolResult:
        w = self.ctx.adapters.warehouse
        try:
            cols = w.columns(a.table, a.schema_name)
            counts = w.row_counts(list(cols)) if a.table or a.schema_name else {}
        except FileNotFoundError:
            return self.result(False, "Warehouse not available.", None, "duckdb:warehouse")
        if not cols:
            return self.result(True, f"No such table/schema: {a.table or a.schema_name}", {"tables": {}}, "duckdb:information_schema")
        s = "; ".join(f"{t}({', '.join(c['column'] for c in cs[:10])}) rows={counts.get(t)}" for t, cs in list(cols.items())[:4])
        return self.result(True, s, {"tables": cols, "row_counts": counts}, "duckdb:information_schema")


from .schema_diff import SchemaDiff, SchemaDiffArgs, _columns_by_table  # noqa: F401
from .profile import ProfileColumn  # noqa: E402


# ---------------------------------------------------------------- git / config
class GitLogArgs(BaseModel):
    repo: Repo = "code"
    path: Optional[str] = None
    since: Optional[str] = None
    until: Optional[str] = None
    grep: Optional[str] = None
    limit: int = 15


class GitLog(BaseTool):
    name = "git_log"
    description = "Commit history (author, time, subject, body, files changed) for repos/code or repos/config."
    args_model = GitLogArgs

    def run(self, a: GitLogArgs) -> ToolResult:
        g = self.ctx.adapters.git[a.repo]
        if not g.available():
            return self.result(False, f"git repo '{a.repo}' not available.", None, f"git:repos/{a.repo}")
        commits = g.log(a.path, a.since, a.until, self.ctx.limit(a.limit, 15), a.grep)
        s = f"{len(commits)} commits in {a.repo}: " + "; ".join(
            f"{c['sha'][:8]} {c['date'][:19]} {_short(c['subject'], 70)} [{', '.join(f[2:].strip() if len(f)>1 else f for f in c['files'][:2])}]"
            for c in commits[:4])
        return self.result(True, s, {"repo": a.repo, "commits": commits}, f"git:repos/{a.repo}")


class GitDiffArgs(BaseModel):
    repo: Repo = "code"
    commit: str = Field(..., description="commit sha / ref to show")
    base: Optional[str] = Field(None, description="if set, diff base..commit instead of showing the commit")
    path: Optional[str] = None


class GitDiff(BaseTool):
    name = "git_diff"
    description = "Show the diff of one commit (or base..commit) in repos/code or repos/config."
    args_model = GitDiffArgs

    def run(self, a: GitDiffArgs) -> ToolResult:
        g = self.ctx.adapters.git[a.repo]
        if not g.available():
            return self.result(False, f"git repo '{a.repo}' not available.", None, f"git:repos/{a.repo}")
        try:
            text = g.show(a.commit, a.path, a.base)
        except Exception as e:
            return self.result(False, f"git error: {_short(str(e), 200)}", {"error": str(e)}, f"git:repos/{a.repo}")
        changed = re.findall(r"^[+-](?![+-]).*$", text, re.M)
        return self.result(True, f"diff {a.commit[:10]} ({len(changed)} changed lines): " + _short(" | ".join(changed[:6]), 360),
                           {"repo": a.repo, "commit": a.commit, "diff": text}, f"git:repos/{a.repo}")


class ConfigHistoryArgs(BaseModel):
    path: Optional[str] = Field(None, description="config file path inside repos/config, e.g. thresholds.yaml")
    since: Optional[str] = None
    limit: int = 6


class GetConfigHistory(BaseTool):
    name = "get_config_history"
    description = "Recent commits to repos/config (schedules, thresholds, connections, quotas) with their diffs."
    args_model = ConfigHistoryArgs

    def run(self, a: ConfigHistoryArgs) -> ToolResult:
        g = self.ctx.adapters.git["config"]
        if not g.available():
            return self.result(False, "config repo not available.", None, "git:repos/config")
        commits = g.log(a.path, a.since, None, min(self.ctx.limit(a.limit, 6), 10))
        for c in commits[:4]:
            try:
                c["diff"] = g.show(c["sha"], a.path, None, max_chars=2500)
            except Exception as e:
                c["diff"] = f"unavailable: {e}"
        s = f"{len(commits)} config commits: " + "; ".join(f"{c['sha'][:8]} {c['date'][:19]} {_short(c['subject'], 70)}" for c in commits[:4])
        return self.result(True, s, {"commits": commits}, "git:repos/config")


# ---------------------------------------------------------------- cloud
class IamEventsArgs(BaseModel):
    principal: Optional[str] = None
    method: Optional[str] = None
    status: Optional[str] = Field(None, description="OK|PERMISSION_DENIED|RESOURCE_EXHAUSTED|UNAVAILABLE")
    resource: Optional[str] = None
    since: Optional[str] = None
    until: Optional[str] = None
    limit: int = 30
    include_iam_state: bool = True


def permission_gaps(events: list[dict], iam: Any, limit: int = 3) -> list[str]:
    """For denied audit events: does the principal's CURRENT role set grant the method? Which roles would, and when did it last succeed?"""
    if not isinstance(iam, dict):
        return []
    roles, accts = iam.get("roles") or {}, iam.get("service_accounts") or {}
    out, seen = [], set()
    for e in events:
        if e.get("status") in (None, "OK") or (e.get("principal"), e.get("method")) in seen:
            continue
        pr, m = e.get("principal"), e.get("method")
        seen.add((pr, m))
        have = (accts.get(pr) or {}).get("roles")
        if have is None:
            continue
        if any(m in (roles.get(r) or []) for r in have):
            out.append(f"{pr} denied {m} although a current role grants it")
            continue
        grant = [r for r, perms in roles.items() if m in (perms or [])]
        ok = [x for x in events if x.get("principal") == pr and x.get("method") == m and x.get("status") == "OK"]
        last = f"; last OK at {max(x['ts'] for x in ok)[11:19]}" if ok else ""
        out.append(f"{pr} lacks {m}: current roles {have} do not grant it (granted by {grant or 'no listed role'}){last}")
    return out[:limit]


class GetIamEvents(BaseTool):
    name = "get_iam_events"
    description = "Cloud audit events (principal, method, resource, status) and current IAM roles for matching principals."
    args_model = IamEventsArgs

    def run(self, a: IamEventsArgs) -> ToolResult:
        ca = self.ctx.adapters.cloud
        d = ca.audit_events(a.principal, a.method, a.status, a.resource, self.ctx.since(a.since), a.until, self.ctx.limit(a.limit))
        iam = ca.iam() if a.include_iam_state else None
        if iam is not None and a.principal:
            p = a.principal.lower()
            if isinstance(iam, dict):
                iam = {k: v for k, v in iam.items() if p in k.lower() or p in json.dumps(v, default=str).lower()} or iam
        d["iam_state"] = iam
        ev = d["events"]
        head = "; ".join(f"{e.get('ts','')[11:19]} {e.get('principal')} {e.get('method')} {e.get('status')}" for e in
                         [x for x in ev if x.get("status") != "OK"][:4] or ev[:3])
        gaps = permission_gaps(ev, iam)
        d['permission_gaps'] = gaps
        gap_s = (' | PERMISSION GAP: ' + '; '.join(gaps)) if gaps else ''
        return self.result(True, f"{d['matched']} audit events, statuses {d['status_counts']}{gap_s}; {head}", d, "cloud/audit.jsonl+iam.json")


class ServiceStatusArgs(BaseModel):
    service: Optional[str] = None
    include_quotas: bool = True
    since: Optional[str] = None


class GetServiceStatus(BaseTool):
    name = "get_service_status"
    description = "Cloud service status and history, plus recent quota usage samples."
    args_model = ServiceStatusArgs

    def run(self, a: ServiceStatusArgs) -> ToolResult:
        ca = self.ctx.adapters.cloud
        st = ca.service_status()
        if st is not None and a.service:
            sv = a.service.lower()
            if isinstance(st, dict):
                inner = st.get("services", st)
                if isinstance(inner, dict):
                    sub = {k: v for k, v in inner.items() if sv in k.lower() or sv in json.dumps(v, default=str).lower()}
                    st = {"services": sub} if sub else st
        quotas = ca.quotas(self.ctx.since(a.since), None, 30, a.service) if a.include_quotas else []
        if st is None and not quotas:
            return self.result(False, "No service status or quota data available.", None, "cloud/service_status.json")
        return self.result(True, f"service_status: {_short(st, 300)}; quota samples: {len(quotas)}",
                           {"service_status": st, "quotas": quotas}, "cloud/service_status.json+quotas.jsonl")


# ---------------------------------------------------------------- lineage / KB
class LineageArgs(BaseModel):
    node: str = Field(..., description="table or task id")
    depth: int = 6


class GetLineage(BaseTool):
    name = "get_lineage"
    description = "Upstream and downstream dependencies of a table/task from the lineage graph."
    args_model = LineageArgs

    def run(self, a: LineageArgs) -> ToolResult:
        d = self.ctx.adapters.lineage.trace(a.node, a.depth)
        if not d["edge_count"]:
            return self.result(False, "lineage graph not available.", d, "lineage.json")
        return self.result(True, f"{d['node']}: upstream={d['upstream'][:8]} downstream={d['downstream'][:8]}", d, "lineage.json")


class PastIncidentsArgs(BaseModel):
    query: str
    limit: int = 4


class SearchPastIncidents(BaseTool):
    name = "search_past_incidents"
    description = "BM25 search over historical resolved incidents (symptoms, causes, fixes). Past cases are hints, not proof."
    args_model = PastIncidentsArgs

    def run(self, a: PastIncidentsArgs) -> ToolResult:
        hits = self.ctx.adapters.kb.search("kb/past_incidents.jsonl", a.query, min(a.limit, 8))
        s = f"{len(hits)} similar past incidents: " + "; ".join(_short(h.get("summary") or h.get("title") or h, 110) for h in hits[:3]) \
            if hits else "No similar past incidents."
        return self.result(True, s, {"hits": hits}, "kb/past_incidents.jsonl")


class TicketsArgs(BaseModel):
    query: str
    since: Optional[str] = None
    limit: int = 5


class SearchTickets(BaseTool):
    name = "search_tickets"
    description = "Search tickets (untrusted free text): maintenance windows, change requests, known issues."
    args_model = TicketsArgs

    def run(self, a: TicketsArgs) -> ToolResult:
        hits = self.ctx.adapters.kb.search("tickets/tickets.jsonl", a.query, min(a.limit, 8), a.since)
        s = f"{len(hits)} tickets: " + "; ".join(_short(h.get("title") or h.get("summary") or h, 100) for h in hits[:3]) \
            if hits else "No matching tickets."
        return self.result(True, s, {"tickets": hits}, "tickets/tickets.jsonl")


class AlertContextArgs(BaseModel):
    alert_id: Optional[str] = None
    minutes: int = 120


class GetAlertContext(BaseTool):
    name = "get_alert_context"
    description = "The alert itself plus other alerts close in time or sharing labels."
    args_model = AlertContextArgs

    def run(self, a: AlertContextArgs) -> ToolResult:
        alerts = self.ctx.adapters.kb.alerts()
        aid = a.alert_id or (self.ctx.alert or {}).get("alert_id")
        me = next((x for x in alerts if x.get("alert_id") == aid), self.ctx.alert)
        if me is None:
            return self.result(False, f"alert {aid} not found", None, "alerts/alerts.jsonl")
        t0 = parse_ts(me.get("ts"))
        near = []
        for x in alerts:
            if x.get("alert_id") == aid:
                continue
            t = parse_ts(x.get("ts"))
            shares = bool(set(map(str, (x.get("labels") or {}).values())) & set(map(str, (me.get("labels") or {}).values())))
            if (t0 and t and abs((t - t0).total_seconds()) <= a.minutes * 60) or shares:
                near.append({k: x.get(k) for k in ("alert_id", "ts", "check", "title", "severity_hint", "labels")})
        near = near[-15:]
        return self.result(True, f"alert {aid}: check={me.get('check')} labels={me.get('labels')}; {len(near)} related alerts",
                           {"alert": me, "related": near}, "alerts/alerts.jsonl")


# ---------------------------------------------------------------- baseline
class CompareBaselineArgs(BaseModel):
    metric: str
    label_contains: Optional[str] = None
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    baseline_hours: int = 24


class CompareBaseline(BaseTool):
    name = "compare_baseline"
    description = ("Is the metric in the alert window abnormal versus its own history (z-score) and versus the same "
                   "period 24h earlier (seasonality)?")
    args_model = CompareBaselineArgs

    def run(self, a: CompareBaselineArgs) -> ToolResult:
        m = self.ctx.adapters.metrics
        ws = a.window_start or self.ctx.window_start or self.ctx.alert_ts
        we = a.window_end or self.ctx.window_end or self.ctx.alert_ts
        if not ws:
            return self.result(False, "no alert window available", None, "metrics/metrics.jsonl")
        thr = self.ctx.cfg.get("triage", {}).get("zscore_abnormal", 3.0)
        pad = shift(we, seconds=1)
        win = [float(p["value"]) for p in m.series(a.metric, a.label_contains, ws, we)]
        base = [float(p["value"]) for p in m.series(a.metric, a.label_contains, shift(ws, hours=-a.baseline_hours), shift(ws, seconds=-1))]
        prev = [float(p["value"]) for p in m.series(a.metric, a.label_contains, shift(ws, hours=-24), shift(we, hours=-24))]
        data: dict = {"metric": a.metric, "window": [ws, we], "window_stats": _stats(win), "baseline_stats": _stats(base),
                      "same_window_24h_earlier": _stats(prev)}
        if not win or len(base) < 3:
            data["assessment"] = "insufficient_data"
            return self.result(True, f"{a.metric}: insufficient data (window n={len(win)}, baseline n={len(base)}); cannot judge abnormality.", data,
                               "metrics/metrics.jsonl")
        mu, sd = statistics.fmean(base), statistics.pstdev(base)
        peak = max(win, key=lambda v: abs(v - mu))
        z = (peak - mu) / sd if sd > 1e-9 else (0.0 if abs(peak - mu) < 1e-9 else float("inf"))
        rel = (peak - mu) / abs(mu) if abs(mu) > 1e-9 else (0.0 if peak == 0 else float("inf"))
        abnormal = abs(z) >= thr and (sd > 1e-9 or abs(rel) > 0.2)
        seasonal = bool(prev) and abs(statistics.fmean(win) - statistics.fmean(prev)) <= max(sd, 0.1 * abs(mu) or 1e-9)
        data.update({"z_score": None if z in (float("inf"), float("-inf")) else round(z, 2), "relative_change": None if rel == float("inf") else round(rel, 3),
                     "abnormal_vs_baseline": abnormal, "similar_to_24h_earlier": seasonal,
                     "assessment": "abnormal" if abnormal and not seasonal else ("abnormal_but_seasonal" if abnormal else "within_normal_range")})
        return self.result(True, f"{a.metric}: window peak {peak:.4g} vs baseline mean {mu:.4g} (sd {sd:.3g}), z={data['z_score']}; "
                                 f"{data['assessment']}; similar to 24h earlier: {seasonal}", data, "metrics/metrics.jsonl")


ALL_TOOL_CLASSES = [QueryLogs, GetMetrics, GetPipelineRuns, RunSqlSelect, DescribeSchema, SchemaDiff, GetConfigHistory,
                    GitLog, GitDiff, GetIamEvents, GetServiceStatus, GetLineage, SearchPastIncidents, CompareBaseline,
                    GetAlertContext, SearchTickets, ProfileColumn]
