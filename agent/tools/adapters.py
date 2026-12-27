"""Read-only platform adapters. The ONLY platform-specific code in the agent.

To target a real stack, implement the same method signatures on top of:
  LogAdapter        -> Cloud Logging entries.list      MetricAdapter  -> Cloud Monitoring timeSeries.list
  WarehouseAdapter  -> BigQuery jobs.query (dry-run + SELECT only, read-only SA)
  OrchestratorAdapter -> Airflow REST API (GET dagRuns / taskInstances)
  GitAdapter        -> GitHub/GitLab read-only REST
  CloudAdapter      -> Cloud Audit Logs / IAM policy get / Service Health / quota metrics
and pass the new PlatformAdapters to the tool registry. Nothing else changes.
Every file is opened through guard.open_read; every DB handle is opened read-only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import sqlite3
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterator, Optional

import duckdb

from ..safety.guard import AuditLog, SqlGuard, WriteBlocked, check_git_args, open_read, resolve_inside
from ..timeutil import iso, parse_ts

LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "WARNING": 30, "ERROR": 40, "CRITICAL": 50, "FATAL": 50}


def iter_jsonl(path: Path, max_lines: int = 2_000_000) -> Iterator[dict]:
    if not path.exists():
        return
    with open_read(path) as f:
        for i, line in enumerate(f):
            if i >= max_lines:
                break
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                obj = {"message": line[:500], "_unparsed": True}
            if isinstance(obj, dict):
                yield obj


def read_json(path: Path) -> Any:
    if not path.exists():
        return None
    with open_read(path) as f:
        try:
            return json.load(f)
        except ValueError:
            return None


def in_window(ts: Any, since: Optional[str], until: Optional[str]) -> bool:
    if not since and not until:
        return True
    d = parse_ts(ts)
    if d is None:
        return False
    s, u = parse_ts(since), parse_ts(until)
    return not ((s and d < s) or (u and d > u))


def _matcher(pattern: Optional[str]):
    if not pattern:
        return lambda s: True
    try:
        rx = re.compile(pattern, re.I)
        return lambda s: bool(rx.search(s))
    except re.error:
        low = pattern.lower()
        return lambda s: low in s.lower()


# ------------------------------------------------------------------ logs
class LogAdapter:
    def __init__(self, root: Path, audit: AuditLog):
        self.dir = root / "logs"
        self.audit = audit

    def components(self) -> list[str]:
        return sorted(p.stem for p in self.dir.glob("*.jsonl")) if self.dir.exists() else []

    def query(self, component=None, level=None, contains=None, task_id=None, run_id=None, since=None, until=None,
              limit=30, order="asc", max_scan=None) -> dict:
        avail = self.components()
        ignored = bool(component) and component not in avail
        comps = [component] if component and not ignored else avail
        match = _matcher(contains)
        minlvl = LEVELS.get(str(level).upper(), 0) if level else 0
        rows, by_level, total = [], {}, 0
        for c in comps:
            safe = re.sub(r"[^A-Za-z0-9_.-]", "", c)
            path = resolve_inside(self.dir.parent, Path("logs") / f"{safe}.jsonl", self.audit)
            for r in iter_jsonl(path):
                if not in_window(r.get("ts"), since, until):
                    continue
                if task_id and str(r.get("task_id", "")) != task_id:
                    continue
                if run_id and str(r.get("run_id", "")) != run_id:
                    continue
                lv = LEVELS.get(str(r.get("level", "")).upper(), 20)
                if lv < minlvl:
                    continue
                if not match(json.dumps(r, default=str)):
                    continue
                r.setdefault("component", c)
                total += 1
                by_level[r.get("level", "?")] = by_level.get(r.get("level", "?"), 0) + 1
                rows.append(r)
        rows.sort(key=lambda r: str(r.get("ts", "")))
        # When too many, keep the most severe + earliest context rather than an arbitrary slice.
        if len(rows) > limit:
            sev = [r for r in rows if LEVELS.get(str(r.get("level", "")).upper(), 20) >= 30]
            pool = sev if sev and minlvl == 0 and len(sev) >= min(limit, 5) else rows
            rows = pool[:limit] if order == "asc" else pool[-limit:]
        return {"rows": rows, "matched": total, "by_level": by_level,
                "first_ts": rows[0].get("ts") if rows else None, "last_ts": rows[-1].get("ts") if rows else None,
                "components_available": avail, "component_filter_ignored": component if ignored else None}


# ------------------------------------------------------------------ metrics
class MetricAdapter:
    def __init__(self, root: Path):
        self.path = root / "metrics" / "metrics.jsonl"

    def series(self, name: str, label_contains: Optional[str] = None, since=None, until=None) -> list[dict]:
        out = []
        lc = (label_contains or "").lower()
        for r in iter_jsonl(self.path):
            if name and r.get("name") != name:
                continue
            if not in_window(r.get("ts"), since, until):
                continue
            if lc and lc not in json.dumps(r.get("labels", {}), default=str).lower():
                continue
            if isinstance(r.get("value"), (int, float)):
                out.append(r)
        out.sort(key=lambda r: str(r.get("ts", "")))
        return out

    def names(self) -> list[str]:
        return sorted({r.get("name") for r in iter_jsonl(self.path) if r.get("name")})


# ------------------------------------------------------------------ orchestrator (sqlite, read-only)
class OrchestratorAdapter:
    def __init__(self, root: Path):
        self.path = root / "state" / "orchestrator.db"

    def _connect(self) -> Optional[sqlite3.Connection]:
        if not self.path.exists():
            return None
        con = sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True, timeout=5)
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        return con

    def task_runs(self, state=None, task_id=None, run_id=None, since=None, until=None, limit=50) -> dict:
        con = self._connect()
        if con is None:
            return {"available": False, "task_runs": [], "dag_runs": [], "state_counts": {}}
        try:
            q, args = "SELECT * FROM task_runs WHERE 1=1", []
            if state:
                q += " AND state=?"; args.append(state)
            if task_id:
                q += " AND task_id=?"; args.append(task_id)
            if run_id:
                q += " AND run_id=?"; args.append(run_id)
            rows = [dict(r) for r in con.execute(q + " ORDER BY started_at", args)]
            rows = [r for r in rows if in_window(r.get("started_at") or r.get("ended_at"), since, until)]
            counts: dict[str, int] = {}
            for r in rows:
                counts[r["state"]] = counts.get(r["state"], 0) + 1
            if len(rows) > limit:  # keep failures first, then the most recent
                bad = [r for r in rows if r["state"] not in ("success", "running")]
                rest = [r for r in rows if r["state"] in ("success", "running")][-max(0, limit - len(bad)):]
                rows = (bad[:limit] + rest)[:limit]
                rows.sort(key=lambda r: str(r.get("started_at")))
            dags = [dict(r) for r in con.execute("SELECT * FROM dag_runs ORDER BY started_at DESC LIMIT 20")]
            return {"available": True, "task_runs": rows, "dag_runs": dags, "state_counts": counts}
        finally:
            con.close()


# ------------------------------------------------------------------ warehouse (duckdb read-only)
class WarehouseAdapter:
    def __init__(self, root: Path, audit: AuditLog, work_dir: Path, max_rows: int = 100, timeout_s: float = 10,
                 max_chars: int = 4000):
        self.path = root / "warehouse" / "warehouse.duckdb"
        self.audit = audit
        self.work_dir = work_dir
        self.guard = SqlGuard(max_rows=max_rows, max_chars=max_chars, audit=audit)
        self.max_rows = max_rows
        self.timeout_s = timeout_s
        self.snapshot_used = False

    OPEN_RETRIES = 8          # a live platform holds the file lock only while a cycle writes; it is released between cycles

    def _open(self) -> duckdb.DuckDBPyConnection:
        """Open the warehouse read-only. A live writer may hold the file lock (on Windows even copying fails while it
        is held), so retry with a short backoff before giving up. Nothing is ever written to the platform."""
        if not self.path.exists():
            raise FileNotFoundError("warehouse not found")
        last: Exception | None = None
        for attempt in range(self.OPEN_RETRIES):
            try:
                return self._open_once()
            except (duckdb.IOException, PermissionError) as e:
                last = e
                time.sleep(min(0.4 * (attempt + 1), 2.0))
        assert last is not None
        raise last

    def _open_once(self) -> duckdb.DuckDBPyConnection:
        cfg = {"enable_external_access": False}
        try:
            con = duckdb.connect(str(self.path), read_only=True, config=cfg)
        except duckdb.IOException:
            # Live writer holds the file lock. Take a private read-only snapshot under the RUN dir
            # (copying is a read of the platform file; nothing is written to the platform).
            self.work_dir.mkdir(parents=True, exist_ok=True)
            snap = self.work_dir / "warehouse_snapshot.duckdb"
            shutil.copyfile(self.path, snap)
            wal = self.path.with_suffix(self.path.suffix + ".wal")
            if wal.exists():
                shutil.copyfile(wal, snap.with_suffix(snap.suffix + ".wal"))
            self.snapshot_used = True
            con = duckdb.connect(str(snap), read_only=True, config=cfg)
        try:
            con.execute("SET lock_configuration=true")
        except Exception:
            pass
        return con

    def select(self, sql: str, max_rows: Optional[int] = None) -> dict:
        chk = self.guard.check(sql)
        n = min(int(max_rows or self.max_rows), self.max_rows)
        limited = chk.limited_sql.rsplit("LIMIT", 1)[0] + f"LIMIT {n + 1}"
        con = self._open()
        timer = threading.Timer(self.timeout_s, con.interrupt)
        timer.start()
        try:
            cur = con.execute(limited)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        finally:
            timer.cancel()
            con.close()
        truncated = len(rows) > n
        rows = rows[:n]
        return {"columns": cols, "rows": [[_jsonable(v) for v in r] for r in rows], "row_count": len(rows),
                "truncated": truncated, "tables": chk.tables}

    def _fetch(self, sql: str, params: list | None = None) -> list[tuple]:
        con = self._open()
        try:
            return con.execute(sql, params or []).fetchall()
        finally:
            con.close()

    def columns(self, table: Optional[str] = None, schema: Optional[str] = None) -> dict[str, list[dict]]:
        q = ("SELECT table_schema, table_name, column_name, data_type, is_nullable, ordinal_position "
             "FROM information_schema.columns WHERE table_schema NOT IN ('information_schema','pg_catalog')")
        params: list = []
        if schema:
            q += " AND table_schema=?"; params.append(schema)
        if table:
            if "." in table:
                s, t = table.split(".", 1)
                q += " AND table_schema=? AND table_name=?"; params += [s, t]
            else:
                q += " AND table_name=?"; params.append(table)
        q += " ORDER BY table_schema, table_name, ordinal_position"
        out: dict[str, list[dict]] = {}
        for s, t, c, d, n, p in self._fetch(q, params):
            out.setdefault(f"{s}.{t}", []).append({"column": c, "type": d, "nullable": n, "pos": p})
        return out

    def row_counts(self, tables: list[str]) -> dict[str, Any]:
        res = {}
        for t in tables[:12]:
            if not re.fullmatch(r"[A-Za-z0-9_.]+", t):
                continue
            try:
                res[t] = self._fetch(f"SELECT count(*) FROM {t}")[0][0]
            except Exception as e:
                res[t] = f"error: {type(e).__name__}"
        return res


def _jsonable(v: Any) -> Any:
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    return str(v)


# ------------------------------------------------------------------ git
class GitAdapter:
    def __init__(self, repo: Path, audit: AuditLog, timeout_s: float = 15, max_bytes: int = 200_000):
        self.repo = repo
        self.audit = audit
        self.timeout_s = timeout_s
        self.max_bytes = max_bytes

    def available(self) -> bool:
        return (self.repo / ".git").exists() or (self.repo / "HEAD").exists()

    def run(self, args: list[str]) -> str:
        check_git_args(args, self.audit)
        env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat",
               "GIT_EXTERNAL_DIFF": "", "GIT_CONFIG_NOSYSTEM": "1"}
        cmd = ["git", "--no-optional-locks", "-c", "safe.directory=*", "-c", "core.fsmonitor=false",
               "-c", "core.quotepath=false", "-c", "i18n.logOutputEncoding=UTF-8", "-C", str(self.repo)] + args
        p = subprocess.run(cmd, capture_output=True, timeout=self.timeout_s, env=env)
        if p.returncode != 0:
            raise RuntimeError(p.stderr.decode("utf-8", "replace")[:300].strip() or "git failed")
        return p.stdout[: self.max_bytes].decode("utf-8", "replace")

    def log(self, path=None, since=None, until=None, limit=20, grep=None) -> list[dict]:
        fmt = "--pretty=format:%x1e%H%x1f%an%x1f%aI%x1f%s%x1f%b%x1f"
        args = ["log", fmt, "--name-status", f"-n{int(limit)}", "--no-color"]
        if since:
            args.append(f"--since={since}")
        if until:
            args.append(f"--until={until}")
        if grep:
            args.append(f"--grep={grep}")
            args.append("-i")
        if path:
            args += ["--", path]
        out = self.run(args)
        commits = []
        for rec in out.split("\x1e"):
            if not rec.strip():
                continue
            parts = rec.split("\x1f")
            if len(parts) < 5:
                continue
            files = [ln for ln in parts[5].splitlines() if ln.strip()] if len(parts) > 5 else []
            commits.append({"sha": parts[0].strip()[:40], "author": parts[1], "date": parts[2], "subject": parts[3],
                            "body": parts[4].strip()[:1500], "files": files[:30]})
        return commits

    def show(self, commit: str, path=None, base=None, max_chars=12000) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_./~^@{}-]{1,100}", commit or ""):
            raise ValueError("invalid revision")
        if base:
            if not re.fullmatch(r"[A-Za-z0-9_./~^@{}-]{1,100}", base):
                raise ValueError("invalid base revision")
            args = ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "-U3", base, commit]
        else:
            args = ["show", "--no-ext-diff", "--no-textconv", "--no-color", "-U3",
                    "--pretty=format:commit %H%nAuthor: %an%nDate: %aI%nSubject: %s%n%n%b", commit]
        if path:
            args += ["--", path]
        return self.run(args)[:max_chars]

    def file_at(self, rev: str, path: str, max_chars=20000) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_./~^@{}-]{1,100}", rev):
            raise ValueError("invalid revision")
        return self.run(["show", f"{rev}:{path}"])[:max_chars]


# ------------------------------------------------------------------ cloud emulation
class CloudAdapter:
    def __init__(self, root: Path):
        self.dir = root / "cloud"

    def audit_events(self, principal=None, method=None, status=None, resource=None, since=None, until=None,
                     limit=40) -> dict:
        rows, total = [], 0
        for r in iter_jsonl(self.dir / "audit.jsonl"):
            if not in_window(r.get("ts"), since, until):
                continue
            if principal and principal.lower() not in str(r.get("principal", "")).lower():
                continue
            if method and method.lower() not in str(r.get("method", "")).lower():
                continue
            if status and status.upper() != str(r.get("status", "")).upper():
                continue
            if resource and resource.lower() not in str(r.get("resource", "")).lower():
                continue
            total += 1
            rows.append(r)
        non_ok = [r for r in rows if str(r.get("status", "OK")).upper() != "OK"]
        if len(rows) > limit:
            keep = non_ok[:limit]
            keep += rows[: max(0, limit - len(keep))] if len(keep) < limit else []
            rows = sorted(keep, key=lambda r: str(r.get("ts")))[:limit]
        counts: dict[str, int] = {}
        for r in rows:
            counts[str(r.get("status"))] = counts.get(str(r.get("status")), 0) + 1
        return {"events": rows, "matched": total, "status_counts": counts}

    def iam(self) -> Any:
        return read_json(self.dir / "iam.json")

    def service_status(self) -> Any:
        return read_json(self.dir / "service_status.json")

    def quotas(self, since=None, until=None, limit=40, contains=None) -> list[dict]:
        rows = [r for r in iter_jsonl(self.dir / "quotas.jsonl") if in_window(r.get("ts"), since, until)
                and (not contains or contains.lower() in json.dumps(r, default=str).lower())]
        return rows[-limit:]


# ------------------------------------------------------------------ lineage / kb / tickets / alerts
class LineageAdapter:
    def __init__(self, root: Path):
        self.path = root / "lineage.json"

    def edges(self) -> list[tuple[str, str]]:
        """Accepts {"edges":[{"from","to"}|[a,b]]}, {"nodes":[{"id","upstream":[..]}]} or adjacency {a:[b]}."""
        data = read_json(self.path)
        out: list[tuple[str, str]] = []
        if data is None:
            return out
        if isinstance(data, dict) and "edges" in data:
            for e in data["edges"]:
                if isinstance(e, dict):
                    a = e.get("from") or e.get("source") or e.get("upstream")
                    b = e.get("to") or e.get("target") or e.get("downstream")
                    if a and b:
                        out.append((str(a), str(b)))
                elif isinstance(e, (list, tuple)) and len(e) >= 2:
                    out.append((str(e[0]), str(e[1])))
        if isinstance(data, dict) and isinstance(data.get("nodes"), list):
            for n in data["nodes"]:
                if isinstance(n, dict):
                    nid = n.get("id") or n.get("name")
                    for u in n.get("upstream", n.get("depends_on", [])) or []:
                        out.append((str(u), str(nid)))
                    for d in n.get("downstream", []) or []:
                        out.append((str(nid), str(d)))
        if isinstance(data, dict) and not ({"edges", "nodes"} & set(data)):
            for k, v in data.items():
                if isinstance(v, list):
                    out += [(str(k), str(x)) for x in v if isinstance(x, str)]
                elif isinstance(v, dict):
                    for u in v.get("upstream", v.get("depends_on", [])) or []:
                        out.append((str(u), str(k)))
                    for d in v.get("downstream", []) or []:
                        out.append((str(k), str(d)))
        return sorted(set(out))

    def resolve(self, node: str, nodes: set[str]) -> list[str]:
        if node in nodes:
            return [node]
        low = node.lower()
        return sorted(n for n in nodes if n.lower() == low or n.lower().endswith("." + low) or low in n.lower())[:5]

    def trace(self, node: str, depth: int = 6) -> dict:
        edges = self.edges()
        nodes = {a for a, _ in edges} | {b for _, b in edges}
        matches = self.resolve(node, nodes)
        up: list[str] = []
        down: list[str] = []
        for m in matches[:1]:
            for out, direction in ((up, 0), (down, 1)):
                seen, frontier = {m}, [m]
                for _ in range(depth):
                    nxt = []
                    for cur in frontier:
                        for a, b in edges:
                            n = (b if direction else a) if (a if direction else b) == cur else None
                            if n and n not in seen:
                                seen.add(n); nxt.append(n); out.append(n)
                    frontier = nxt
        return {"node": matches[0] if matches else node, "matched": matches, "upstream": up, "downstream": down,
                "edge_count": len(edges)}


class KnowledgeAdapter:
    def __init__(self, root: Path):
        self.root = root

    def search(self, rel: str, query: str, limit: int = 5, since=None, until=None) -> list[dict]:
        from rank_bm25 import BM25Okapi
        docs = [r for r in iter_jsonl(self.root / rel) if in_window(r.get("ts") or r.get("created_at") or "", since, until)
                or not (since or until)]
        if not docs:
            return []
        tok = lambda s: re.findall(r"[a-z0-9_]+", s.lower())
        corpus = [tok(json.dumps(d, default=str)) for d in docs]
        bm = BM25Okapi(corpus)
        q = tok(query)
        scores = bm.get_scores(q) if q else [0] * len(docs)
        order = sorted(range(len(docs)), key=lambda i: -scores[i])[:limit]
        # BM25 scores are non-positive on tiny corpora; fall back to token overlap for ordering
        qs = set(q)
        order = sorted(range(len(docs)), key=lambda i: (-(len(qs & set(corpus[i]))), -scores[i]))[:limit]
        return [{"score": round(float(scores[i]), 3), "overlap": len(qs & set(corpus[i])), **docs[i]} for i in order
                if qs & set(corpus[i])]

    def alerts(self) -> list[dict]:
        return list(iter_jsonl(self.root / "alerts" / "alerts.jsonl"))


class PlatformAdapters:
    """Bundle created once per run from PLATFORM_DATA_DIR. Swap this class to retarget the agent."""

    def __init__(self, root: Path, audit: AuditLog, work_dir: Path, cfg: dict):
        self.root = root.resolve()
        self.audit = audit
        ev = cfg.get("evidence", {})
        self.logs = LogAdapter(self.root, audit)
        self.metrics = MetricAdapter(self.root)
        self.orchestrator = OrchestratorAdapter(self.root)
        self.warehouse = WarehouseAdapter(self.root, audit, work_dir, ev.get("sql_max_rows", 100),
                                          ev.get("sql_timeout_s", 10), cfg.get("safety", {}).get("max_sql_chars", 4000))
        gt = cfg.get("safety", {}).get("git_timeout_s", 15)
        self.git = {"code": GitAdapter(self.root / "repos" / "code", audit, gt),
                    "config": GitAdapter(self.root / "repos" / "config", audit, gt)}
        self.cloud = CloudAdapter(self.root)
        self.lineage = LineageAdapter(self.root)
        self.kb = KnowledgeAdapter(self.root)
