"""schema_diff: contract check between the warehouse and the SQL in repos/code (read-only).

Aliases are resolved with sqlglot to the real tables they point at, so an error such as
'Table "s" does not have a column named x' is attributed to the table behind alias s, not to a table called s.
For every violation the model file's own recent commits (with changed lines) are attached, because a column that is
missing in a model query is most often introduced by that model's own change.
"""
from __future__ import annotations

import difflib
import re
from typing import Optional

import sqlglot
from pydantic import BaseModel, Field
from sqlglot import exp

from ..schemas import ToolResult
from .base import BaseTool


class SchemaDiffArgs(BaseModel):
    table: Optional[str] = Field(None, description="schema.table to check (SQL files touching it are examined)")
    file: Optional[str] = Field(None, description="path of one SQL file in repos/code (all tables it reads are checked)")
    base_ref: Optional[str] = Field(None, description="optional git rev in repos/code to compare consumers against")


_REF = re.compile(r"\{\{\s*ref\(\s*['\"]([\w.]+)['\"]\s*\)\s*\}\}")
_SRC = re.compile(r"\{\{\s*source\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]\s*\)\s*\}\}")


def _subseq(a: str, b: str) -> bool:
    it = iter(b)
    return all(ch in it for ch in a)


def resolve_model(name: str, known: Optional[set[str]]) -> str:
    """Map a model name ('stg_orders') to the real warehouse table ('staging.orders') when unambiguous (naming convention only)."""
    if not known:
        return name
    n = name.lower()
    if n in known:
        return n
    cands = [t for t in known if t.split(".")[-1] == n]
    if not cands:
        prefix = n.split("_")[0]
        cands = [t for t in known if n.endswith("_" + t.split(".")[-1]) and _subseq(prefix, t.split(".")[0])]
    return cands[0] if len(cands) == 1 else name


def render_sql(text: str, known: Optional[set[str]] = None) -> str:
    """Make templated (dbt/jinja style) SQL parseable: ref()/source() become real table names, other templating is dropped."""
    t = _REF.sub(lambda m: resolve_model(m.group(1), known), text)
    t = _SRC.sub(lambda m: f"{m.group(1)}.{m.group(2)}", t)
    t = re.sub(r"\{%.*?%\}|\{#.*?#\}", " ", t, flags=re.S)
    return re.sub(r"\{\{.*?\}\}", "NULL", t, flags=re.S)


def alias_map(sql_text: str, known_tables: Optional[set[str]] = None) -> dict[str, str]:
    """{alias_or_name (lower): real table 'schema.table'} for every table reference in the SQL (CTE names map to 'cte:name')."""
    out: dict[str, str] = {}
    try:
        trees = [t for t in sqlglot.parse(render_sql(sql_text, known_tables), read="duckdb") if t is not None]
    except Exception:
        return out
    for tree in trees:
        ctes = {c.alias.lower() for c in tree.find_all(exp.CTE)}
        for t in tree.find_all(exp.Table):
            if not isinstance(t.this, exp.Identifier):
                continue
            name = t.name.lower()
            full = f"{t.db.lower()}.{name}" if t.db else name
            if not t.db and name in ctes:
                full = f"cte:{name}"
            elif known_tables and "." not in full:
                full = next((k for k in known_tables if k.endswith("." + name)), full)
            out[(t.alias or t.name).lower()] = full
    return out


def _columns_by_table(sql_text: str, table: str, known: Optional[set[str]] = None) -> set[str]:
    """Columns referenced by queries that read `table` (qualifier-aware)."""
    sch, _, name = table.rpartition(".")
    name_l = name.lower()
    cols: set[str] = set()
    try:
        trees = [t for t in sqlglot.parse(render_sql(sql_text, known), read="duckdb") if t is not None]
    except Exception:
        return cols
    for tree in trees:
        for sel in tree.find_all(exp.Select):
            tbls = [t for t in sel.find_all(exp.Table) if t.find_ancestor(exp.Select) is sel and isinstance(t.this, exp.Identifier)]
            mine = [t for t in tbls if t.name.lower() == name_l and (not sch or not t.db or t.db.lower() == sch.lower())]
            if not mine:
                continue
            quals = {name_l} | {t.alias.lower() for t in mine if t.alias}
            aliases = {a.alias.lower() for a in sel.find_all(exp.Alias) if a.find_ancestor(exp.Select) is sel}
            for c in sel.find_all(exp.Column):
                if c.find_ancestor(exp.Select) is not sel or isinstance(c.this, exp.Star):
                    continue
                q = c.table.lower()
                if (q and q in quals) or (not q and len(tbls) == 1 and c.name.lower() not in aliases):
                    cols.add(c.name.lower())
    return cols


class SchemaDiff(BaseTool):
    name = "schema_diff"
    description = ("Contract check between the warehouse and the SQL in repos/code: lists columns a SQL file references that do "
                   "not exist in the real table behind each alias, with probable renames and the file's own recent commits. "
                   "Give table (files touching it) or file (one SQL file).")
    args_model = SchemaDiffArgs

    def _own_commits(self, rel: str) -> list[dict]:
        from ..digest import changed_lines
        g = self.ctx.adapters.git["code"]
        out: list[dict] = []
        if not g.available():
            return out
        try:
            for c in g.log(rel, None, None, 3)[:2]:
                rec = {"sha": c["sha"], "date": c["date"], "author": c.get("author"), "subject": c["subject"]}
                try:
                    rec["changed_lines"] = changed_lines(g.show(c["sha"], rel, None, 4000), 6)
                except Exception:
                    pass
                out.append(rec)
        except Exception:
            pass
        return out

    def run(self, a: SchemaDiffArgs) -> ToolResult:
        from ..safety.guard import open_read
        if not a.table and not a.file:
            return self.result(False, "schema_diff needs table or file", None, "duckdb:information_schema+git:repos/code")
        ad = self.ctx.adapters
        try:
            all_cols = ad.warehouse.columns()
        except FileNotFoundError:
            return self.result(False, "Warehouse not available.", None, "duckdb:information_schema")
        actual = {t: {c["column"].lower(): c["type"] for c in cs} for t, cs in all_cols.items()}
        target = next((t for t in actual if a.table and (t == a.table or t.endswith("." + a.table))), a.table)
        root = ad.git["code"].repo
        files = sorted(p for p in root.rglob("*.sql") if ".git" not in p.parts) if root.exists() else []
        if a.file:
            want = a.file.replace("\\", "/").lower()
            files = [p for p in files if str(p.relative_to(root)).replace("\\", "/").lower().endswith(want)
                     or p.stem.lower() == want.rsplit("/", 1)[-1].rsplit(".", 1)[0]]
        short = (target or "").split(".")[-1].lower()
        findings: list[dict] = []
        for p in files:
            with open_read(p) as f:
                text = f.read()
            rel = str(p.relative_to(root)).replace("\\", "/")
            if not a.file and short not in render_sql(text, set(actual)).lower():
                continue
            amap = alias_map(text, set(actual))
            for tname, cols in actual.items():
                refs = _columns_by_table(text, tname, set(actual))
                if not refs:
                    continue
                missing = sorted(c for c in refs if c not in cols)
                extra = [c for c in cols if c not in refs]
                if missing:
                    rec = {"file": rel, "table": tname, "missing_in_table": missing,
                           "alias_map": {k: v for k, v in amap.items() if v == tname or k == v},
                           "probable_renames": {m: difflib.get_close_matches(m, extra, n=2, cutoff=0.4) for m in missing},
                           "referenced": sorted(refs), "own_recent_commits": self._own_commits(rel)}
                    if a.base_ref and ad.git["code"].available():
                        try:
                            rec["referenced_at_base_ref"] = sorted(_columns_by_table(ad.git["code"].file_at(a.base_ref, rel), tname))
                        except Exception:
                            pass
                    findings.append(rec)
        data = {"table": target, "actual_columns": actual.get(target) if target else None, "sql_files_checked": len(files),
                "contract_violations": findings}
        src = "duckdb:information_schema+git:repos/code"
        if a.table and not a.file and target not in actual:
            return self.result(True, f"Table {a.table} not found in warehouse.", data, src)
        label = target or a.file
        if not findings:
            return self.result(True, f"{label}: all columns referenced by {len(files)} SQL file(s) exist in the real tables they read.", data, src)
        s = "; ".join(f"{f['file']} reads real table {f['table']} (aliases {f['alias_map']}) but references missing {f['missing_in_table']} "
                      f"(probable renames {f['probable_renames']}; file's own last commit: "
                      f"{(f['own_recent_commits'] or [{}])[0].get('sha', 'n/a')[:8]} {(f['own_recent_commits'] or [{}])[0].get('date', '')[:19]})"
                      for f in findings[:3])
        return self.result(True, s, data, src)
