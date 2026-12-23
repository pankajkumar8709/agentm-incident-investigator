"""Read-only guards: SQL AST guard, git command allow-list, path guard, audit log.

Defence in depth: (1) allow-list of tools, (2) these guards, (3) read-only handles (DuckDB read_only=True,
SQLite mode=ro, files opened 'rb'), (4) tests proving zero mutation of PLATFORM_DATA_DIR.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import sqlglot
from sqlglot import exp

from .stats import STATS


class WriteBlocked(Exception):
    """Raised when something attempts (or looks like) a mutation."""

    def __init__(self, kind: str, reason: str):
        super().__init__(f"{kind}: {reason}")
        self.kind = kind
        self.reason = reason


def _block(kind: str, reason: str, audit: "AuditLog | None" = None) -> WriteBlocked:
    STATS.inc("writes_blocked")
    if audit:
        audit.record({"event": "write_blocked", "kind": kind, "reason": reason})
    return WriteBlocked(kind, reason)


# ---------------------------------------------------------------- SQL guard
_FORBIDDEN_NODE_NAMES = [
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable", "Command", "Copy", "Merge", "Set", "Use",
    "Pragma", "Attach", "Detach", "Transaction", "Commit", "Rollback", "Install", "LoadData", "TruncateTable",
    "Into", "Export", "Grant", "Revoke", "Kill", "Analyze", "Comment", "Describe", "Show", "Declare", "Call",
    "AlterColumn", "AlterRename", "AddConstraint", "RenameColumn", "Refresh", "Cache", "Uncache", "Lock",
]
_FORBIDDEN_NODES = tuple(getattr(exp, n) for n in _FORBIDDEN_NODE_NAMES if hasattr(exp, n))
_ALLOWED_TABLE_FUNCS = {"range", "generate_series", "unnest"}
_DENY_FUNC_PREFIXES = ("read_", "parquet_", "glob", "sniff_", "getenv", "current_setting", "duckdb_", "pragma_",
                       "query", "load_", "install_", "write_", "copy_", "to_parquet", "to_csv", "icu_", "httpfs",
                       "list_files", "which_secret", "list_secrets", "sqlite_", "postgres_", "mysql_", "iceberg_",
                       "delta_scan", "json_serialize_sql", "excel_", "st_read", "read")


_FILE_LIKE = re.compile(r"[/\\\\*]|://|\.(csv|tsv|parquet|json|jsonl|ndjson|txt|db|duckdb|sqlite|gz|zst|xlsx)$", re.I)


@dataclass
class SqlCheck:
    sql: str            # normalised single statement (no trailing semicolon)
    limited_sql: str    # wrapped with LIMIT
    tables: list[str]


class SqlGuard:
    def __init__(self, max_rows: int = 100, max_chars: int = 4000, audit: "AuditLog | None" = None):
        self.max_rows = max_rows
        self.max_chars = max_chars
        self.audit = audit

    def check(self, sql: str) -> SqlCheck:
        if not isinstance(sql, str) or not sql.strip():
            raise _block("sql", "empty statement", self.audit)
        if len(sql) > self.max_chars:
            raise _block("sql", "statement too long", self.audit)
        try:
            stmts = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
        except Exception as e:  # unparseable -> reject (fail closed)
            raise _block("sql", f"unparseable SQL rejected ({type(e).__name__})", self.audit)
        if len(stmts) != 1:
            raise _block("sql", "exactly one statement allowed (multi-statement rejected)", self.audit)
        root = stmts[0]
        if not isinstance(root, (exp.Select, exp.Union, exp.Subquery)) or (
                isinstance(root, exp.Subquery) and not isinstance(root.unnest(), (exp.Select, exp.Union))):
            raise _block("sql", f"only SELECT is allowed, got {type(root).__name__}", self.audit)
        for node in root.walk():
            n = node[0] if isinstance(node, tuple) else node
            if isinstance(n, _FORBIDDEN_NODES):
                raise _block("sql", f"forbidden construct {type(n).__name__}", self.audit)
            if isinstance(n, exp.Table):
                if isinstance(n.this, exp.Identifier) and _FILE_LIKE.search(n.name or ""):
                    raise _block("sql", f"file-like table source not allowed: {n.name[:60]}", self.audit)
                if not isinstance(n.this, (exp.Identifier, exp.GenerateSeries, exp.Unnest)):
                    fname = (n.this.name if hasattr(n.this, "name") else "") or type(n.this).__name__
                    if str(fname).lower() not in _ALLOWED_TABLE_FUNCS:
                        raise _block("sql", f"table function/literal source not allowed: {fname}", self.audit)
            if isinstance(n, exp.Func):
                fname = (n.name if isinstance(n, exp.Anonymous) else n.sql_name()).lower()
                if fname.startswith(_DENY_FUNC_PREFIXES) or isinstance(n, (exp.ReadCSV,)) or fname.startswith("read"):
                    raise _block("sql", f"function not allowed: {fname}", self.audit)
        tables = sorted({t.sql(dialect="duckdb") for t in root.find_all(exp.Table) if isinstance(t.this, exp.Identifier)})
        clean = root.sql(dialect="duckdb")
        limited = f"SELECT * FROM ({clean}) AS _agent_q LIMIT {int(self.max_rows) + 1}"
        return SqlCheck(sql=clean, limited_sql=limited, tables=tables)


# ---------------------------------------------------------------- git guard
GIT_ALLOWED = {"log", "show", "diff", "rev-parse", "cat-file", "ls-tree", "blame", "rev-list", "diff-tree",
               "show-ref", "shortlog", "ls-files", "name-rev", "describe"}
_GIT_FORBIDDEN_FLAGS = ("--output", "--exec", "--upload-pack", "--receive-pack", "--ext-diff", "--textconv",
                        "-c", "--config", "--git-dir", "--work-tree", "--open-files-in-pager", "-O", "--contents",
                        "--ignore-revs-file", "--format=%(", "-C", "--exec-path", "--no-index")
_GIT_FORBIDDEN_SUBCMDS = {"commit", "push", "pull", "fetch", "merge", "rebase", "reset", "checkout", "switch", "restore",
                          "add", "rm", "mv", "clean", "stash", "tag", "branch", "config", "init", "clone", "apply", "am",
                          "cherry-pick", "revert", "gc", "prune", "update-ref", "remote", "submodule", "worktree",
                          "filter-branch", "replace", "notes", "symbolic-ref", "write-tree", "commit-tree", "hash-object",
                          "update-index", "reflog", "status"}


def check_git_args(args: list[str], audit: "AuditLog | None" = None) -> list[str]:
    if not args or not isinstance(args, list):
        raise _block("git", "empty git command", audit)
    sub = args[0]
    if sub in _GIT_FORBIDDEN_SUBCMDS or sub not in GIT_ALLOWED:
        raise _block("git", f"git subcommand not allowed: {sub}", audit)
    for a in args[1:]:
        if not isinstance(a, str):
            raise _block("git", "non-string git argument", audit)
        low = a.lower()
        if any(low == f.lower() or low.startswith(f.lower() + "=") for f in _GIT_FORBIDDEN_FLAGS if f.startswith("--")):
            raise _block("git", f"git flag not allowed: {a}", audit)
        if a in ("-c", "-C", "-O"):
            raise _block("git", f"git flag not allowed: {a}", audit)
        if re.search(r"[|;&`$<>]", a) and not a.startswith("--grep") and not a.startswith("--pretty") \
                and not a.startswith("--format"):
            raise _block("git", f"shell metacharacters in git arg: {a!r}", audit)
    return args


# ---------------------------------------------------------------- path guard
def resolve_inside(root: Path, rel: str | Path, audit: "AuditLog | None" = None) -> Path:
    """Resolve a path and ensure it stays under root; refuse sealed ground truth anywhere."""
    p = (root / rel).resolve() if not Path(rel).is_absolute() else Path(rel).resolve()
    try:
        p.relative_to(root.resolve())
    except ValueError:
        raise _block("path", f"path escapes platform data dir: {rel}", audit)
    if "sealed" in {part.lower() for part in p.parts}:
        raise _block("path", "access to sealed ground truth is forbidden", audit)
    return p


def open_read(path: Path, binary: bool = False):
    """The only way adapters open platform files."""
    return open(path, "rb" if binary else "r", encoding=None if binary else "utf-8", errors="replace")


# ---------------------------------------------------------------- audit log
class AuditLog:
    """Append-only record of every tool call (written under the run dir, never the platform dir)."""

    def __init__(self, path: Optional[Path] = None):
        self.path = path
        self.records: list[dict] = []
        self._lock = threading.Lock()

    def record(self, rec: dict) -> None:
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
        with self._lock:
            self.records.append(rec)
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, default=str) + "\n")

    @property
    def blocked(self) -> int:
        return sum(1 for r in self.records if r.get("event") == "write_blocked")
