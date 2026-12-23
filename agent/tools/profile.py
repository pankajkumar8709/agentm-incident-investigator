"""profile_column: generic, read-only data-quality profiling of one table (and optionally one column).

Given a table/column named by a failed data test or a data-quality alert it
  1. resolves the test definition from the YAML/SQL in repos/code (accepted values, not_null, unique, range, row-count, freshness),
  2. computes capped statistics (null rate, distinct count, min/max, top-N values) through the SELECT-only guard
     (read-only DuckDB handle or private snapshot),
  3. finds the rows that violate the test (value counts, a few sample rows) and when they first/last appeared,
     compared with the previous window and with the rows before the first violation,
  4. traces upstream tables from the lineage graph and reports which source batch / ingestion time carries the same
     offending values (batch-id and ingestion-timestamp columns are detected by name, never by table name).
No table, column, value or test is hard-coded. Every query goes through WarehouseAdapter.select (AST guard + read-only).
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

from ..safety.guard import WriteBlocked
from ..schemas import ToolResult
from ..timeutil import parse_ts
from .base import BaseTool

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TEST_KINDS = ("accepted_values", "not_null", "unique", "range", "row_count_min", "row_count", "freshness", "relationships")
_BATCH_COL = re.compile(r"batch|file|load_?id|run_?id|source_?id|partition", re.I)
_INGEST_COL = re.compile(r"ingest|loaded|load_?ts|load_?time|inserted|received|arriv", re.I)
_TS_NAME = re.compile(r"(_ts|_at|_time|_date|timestamp|date)$|^(ts|date|timestamp)$", re.I)
_TS_TYPE = re.compile(r"TIMESTAMP|DATE", re.I)


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _lit(v: Any) -> str:
    s = re.sub(r"[\x00-\x1f]", " ", str(v))[:80]
    return "'" + s.replace("'", "''") + "'"


def _tq(table: str) -> str:
    return ".".join(_q(p) for p in table.split("."))


def _short_table(t: str) -> str:
    return t.rsplit(".", 1)[-1].lower()


# ------------------------------------------------------------------ test definitions from repos/code
def _norm_kind(k: str) -> Optional[str]:
    k = str(k).lower().replace("-", "_")
    for kind in _TEST_KINDS:
        if k == kind or k.startswith(kind):
            return "row_count_min" if kind == "row_count" else kind
    if k in ("min_rows", "min_row_count", "row_min"):
        return "row_count_min"
    if k in ("range", "between", "in_range", "value_range") or k.endswith("_range"):
        return "range"
    return None


def _as_cols(v: Any) -> dict[str, Any]:
    """not_null: [a,b] | {a: x} | 'a'  ->  {col: spec}"""
    if isinstance(v, dict):
        return {str(k): s for k, s in v.items()}
    if isinstance(v, (list, tuple)):
        return {str(c): None for c in v if isinstance(c, (str, int))}
    if isinstance(v, str):
        return {v: None}
    return {}


def _from_table_block(block: dict, src: str, out: list[dict]) -> None:
    for key, val in block.items():
        kind = _norm_kind(key)
        if kind is None:
            continue
        if kind in ("row_count_min", "freshness", "relationships") and not isinstance(val, dict):
            out.append({"kind": kind, "column": str(val) if kind == "freshness" else None, "spec": val if kind == "row_count_min" else None, "source": src})
            continue
        for col, spec in _as_cols(val).items():
            d: dict = {"kind": kind, "column": col, "source": src}
            if kind == "accepted_values":
                vals = spec.get("values") if isinstance(spec, dict) else spec
                d["values"] = [v for v in (vals or []) if isinstance(v, (str, int, float, bool))][:50]
            elif kind == "range":
                lo = hi = None
                if isinstance(spec, dict):
                    lo, hi = spec.get("min", spec.get("gte", spec.get("low"))), spec.get("max", spec.get("lte", spec.get("high")))
                elif isinstance(spec, (list, tuple)) and len(spec) == 2:
                    lo, hi = spec
                d["min"], d["max"] = lo, hi
            out.append(d)


def _walk(node: Any, table: str, src: str, out: list[dict], depth: int = 0) -> None:
    if depth > 6:
        return
    full, short = table.lower(), _short_table(table)
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(k, str) and isinstance(v, dict) and k.lower() in (full, short, full.replace(".", "_")):
                _from_table_block(v, src, out)
            _walk(v, table, src, out, depth + 1)
        if str(node.get("name", "")).lower() in (full, short):           # dbt style: models: [{name, columns: [{name, tests}]}]
            for c in node.get("columns") or []:
                for t in (c.get("tests") or c.get("data_tests") or []) if isinstance(c, dict) else []:
                    name, spec = (next(iter(t.items())) if isinstance(t, dict) and t else (t, None))
                    kind = _norm_kind(name)
                    if kind:
                        d: dict = {"kind": kind, "column": c.get("name"), "source": src}
                        if kind == "accepted_values":
                            d["values"] = list((spec or {}).get("values") or [])[:50] if isinstance(spec, dict) else []
                        out.append(d)
    elif isinstance(node, list):
        for x in node:
            _walk(x, table, src, out, depth + 1)


def resolve_test_definitions(git: Any, table: str, column: Optional[str], max_files: int = 25) -> dict:
    """Read the dq test definitions for table(.column) from YAML (and mention SQL tests) in the code repo at HEAD."""
    res: dict = {"tests": [], "sql_tests": [], "files_read": []}
    if git is None or not git.available():
        return res
    try:
        files = [f for f in git.run(["ls-tree", "-r", "--name-only", "HEAD"]).splitlines() if f.strip()]
    except Exception:
        return res
    yml = [f for f in files if re.search(r"\.ya?ml$", f, re.I)][:max_files]
    sqls = [f for f in files if f.lower().endswith(".sql") and re.search(r"(^|/)(tests?|checks?|dq|assertions?)(/|_)", f.lower())][:10]
    short = _short_table(table)
    for f in yml:
        try:
            text = git.file_at("HEAD", f, 40_000)
            if short not in text.lower():
                continue
            doc = yaml.safe_load(text)
        except Exception:
            continue
        found: list[dict] = []
        _walk(doc, table, f, found)
        if found:
            res["files_read"].append(f)
            res["tests"] += found
    for f in sqls:
        try:
            text = git.file_at("HEAD", f, 4000)
        except Exception:
            continue
        if short in text.lower() and (not column or column.lower() in text.lower()):
            res["sql_tests"].append({"file": f, "text": re.sub(r"\s+", " ", text)[:300]})
    if column:
        res["tests"] = [t for t in res["tests"] if t.get("column") in (None, column) or str(t.get("column", "")).lower() == column.lower()]
    seen, uniq = set(), []
    for t in res["tests"]:
        k = repr(sorted((a, str(b)) for a, b in t.items() if a != "source"))
        if k not in seen:
            seen.add(k)
            uniq.append(t)
    res["tests"] = uniq[:12]
    return res


# ------------------------------------------------------------------ the tool
class ProfileColumnArgs(BaseModel):
    table: str = Field(..., description="schema.table (or table) named by the failed data test / dq alert")
    column: Optional[str] = Field(None, description="column named by the test; omit for table-level tests (row count, freshness)")
    test: Optional[str] = Field(None, description="accepted_values|not_null|unique|range|freshness|row_count; default: from repos/code definitions")
    top_n: int = 8
    sample_rows: int = 5
    trace_upstream: bool = True


class ProfileColumn(BaseTool):
    name = "profile_column"
    description = ("Capped, masked data-quality profile of a table/column: test definition from repos/code, null rate, distinct, min/max, "
                   "top values, offending values with sample rows, onset vs previous window, and the upstream source batch carrying them.")
    args_model = ProfileColumnArgs

    # ---- helpers
    def _sel(self, sql: str, n: int = 50) -> Optional[dict]:
        try:
            return self.ctx.adapters.warehouse.select(sql, n)
        except WriteBlocked:
            raise
        except Exception as e:                 # a failed query is information, not a crash
            self._errors.append(str(e)[:160])
            return None

    @staticmethod
    def _pick_ts(cols: list[dict], batch_col: Optional[str]) -> Optional[str]:
        names = [c["column"] for c in cols]
        for c in names:
            if _INGEST_COL.search(c) and c != batch_col:
                return c
        for c in cols:
            if _TS_TYPE.search(str(c.get("type", ""))):
                return c["column"]
        return next((c for c in names if _TS_NAME.search(c)), None)

    @staticmethod
    def _pick_batch(cols: list[dict], column: Optional[str]) -> Optional[str]:
        return next((c["column"] for c in cols if _BATCH_COL.search(c["column"]) and c["column"] != column), None)

    def _predicates(self, column: str, kinds: list[dict], table_sql: str) -> list[tuple[str, str, dict]]:
        out = []
        c = _q(column)
        for t in kinds:
            k = t["kind"]
            if k == "accepted_values" and t.get("values"):
                out.append((k, f"{c} IS NOT NULL AND CAST({c} AS VARCHAR) NOT IN ({', '.join(_lit(v) for v in t['values'])})", t))
            elif k == "not_null":
                out.append((k, f"{c} IS NULL", t))
            elif k == "unique":
                out.append((k, f"{c} IN (SELECT {c} FROM {table_sql} WHERE {c} IS NOT NULL GROUP BY {c} HAVING count(*) > 1)", t))
            elif k == "range" and (t.get("min") is not None or t.get("max") is not None):
                parts = []
                for op, v in (("<", t.get("min")), (">", t.get("max"))):
                    try:
                        parts.append(f"TRY_CAST({c} AS DOUBLE) {op} {float(v)}")
                    except (TypeError, ValueError):
                        pass
                if parts:
                    out.append((k, f"{c} IS NOT NULL AND (" + " OR ".join(parts) + ")", t))
        return out

    # ---- main
    def run(self, a: ProfileColumnArgs) -> ToolResult:
        self._errors: list[str] = []
        w = self.ctx.adapters.warehouse
        try:
            cols_by_t = w.columns(a.table)
        except FileNotFoundError:
            return self.result(False, "Warehouse not available.", None, "duckdb:warehouse")
        if not cols_by_t:
            return self.result(False, f"No such table: {a.table}", {"table": a.table}, "duckdb:information_schema")
        table, cols = next(iter(cols_by_t.items()))
        tsql = _tq(table)
        names = [c["column"] for c in cols]
        column = next((c for c in names if a.column and c.lower() == a.column.lower()), None)
        if a.column and column is None:
            return self.result(False, f"{table} has no column {a.column!r}; columns: {names[:20]}", {"table": table, "columns": names[:40]},
                               "duckdb:information_schema")
        n_top, n_samp = max(1, min(int(a.top_n), 15)), max(0, min(int(a.sample_rows), 8))
        defs = resolve_test_definitions(self.ctx.adapters.git.get("code"), table, column)
        tests = [t for t in defs["tests"] if t.get("column") in (None, column) or column is None]
        if a.test:
            want = _norm_kind(a.test)
            sel = [t for t in tests if t["kind"] == want]
            tests = sel or ([{"kind": want, "column": column, "source": "from failure text"}] if want and want != "accepted_values" else [])
        batch_col, ts_col = self._pick_batch(cols, column), self._pick_ts(cols, self._pick_batch(cols, column))
        data: dict = {"table": table, "column": column, "dtype": next((c["type"] for c in cols if c["column"] == column), None),
                      "definition": {"tests": tests, "sql_tests": defs["sql_tests"], "files": defs["files_read"]},
                      "batch_column": batch_col, "ts_column": ts_col}
        # ---- table level
        tl = self._sel(f"SELECT count(*) AS n FROM {tsql}")
        rows_total = int(tl["rows"][0][0]) if tl and tl["rows"] else None
        data["rows"] = rows_total
        for t in tests:
            if t["kind"] == "row_count_min" and rows_total is not None:
                try:
                    data["row_count_check"] = {"min": t.get("spec"), "rows": rows_total, "violated": rows_total < float(t.get("spec") or 0)}
                except (TypeError, ValueError):
                    pass
        # ---- column stats + top values
        offend_summary = ""
        if column:
            c = _q(column)
            st = self._sel(f"SELECT count({c}) AS nn, count(DISTINCT {c}) AS d, CAST(min({c}) AS VARCHAR) AS mn, CAST(max({c}) AS VARCHAR) AS mx FROM {tsql}")
            if st and st["rows"] and rows_total:
                nn, d, mn, mx = st["rows"][0]
                data["stats"] = {"rows": rows_total, "nulls": rows_total - int(nn), "null_rate": round((rows_total - int(nn)) / rows_total, 4),
                                 "distinct": int(d), "min": mn, "max": mx}
            tv = self._sel(f"SELECT CAST({c} AS VARCHAR) AS v, count(*) AS n FROM {tsql} GROUP BY 1 ORDER BY n DESC, v LIMIT {n_top}", n_top)
            if tv:
                data["top_values"] = [[(v if v is None else str(v)[:60]), int(n)] for v, n in tv["rows"]]
            # ---- offending rows per test
            off = []
            for kind, pred, t in self._predicates(column, tests, tsql):
                cnt = self._sel(f"SELECT count(*) AS n FROM {tsql} WHERE {pred}")
                n_bad = int(cnt["rows"][0][0]) if cnt and cnt["rows"] else 0
                rec: dict = {"test": kind, "count": n_bad, "rate": round(n_bad / rows_total, 4) if rows_total else None}
                if t.get("values"):
                    rec["accepted"] = [str(v)[:40] for v in t["values"][:12]]
                if n_bad:
                    vals = self._sel(f"SELECT CAST({c} AS VARCHAR) AS v, count(*) AS n FROM {tsql} WHERE {pred} GROUP BY 1 ORDER BY n DESC, v LIMIT {n_top}", n_top)
                    rec["values"] = [[(v if v is None else str(v)[:60]), int(n)] for v, n in (vals or {"rows": []})["rows"]]
                    show = list(dict.fromkeys([names[0], column, *( [batch_col] if batch_col else []), *([ts_col] if ts_col else [])]))
                    if n_samp:
                        sm = self._sel(f"SELECT {', '.join(_q(x) for x in show)} FROM {tsql} WHERE {pred} LIMIT {n_samp}", n_samp)
                        if sm:
                            rec["samples"] = [dict(zip(sm["columns"], [None if v is None else str(v)[:60] for v in r])) for r in sm["rows"]]
                    rec.update(self._timing(tsql, ts_col, pred))
                    rec["batches"] = self._batches(tsql, batch_col, ts_col, pred)
                    if a.trace_upstream:
                        rec["upstream"] = self._upstream(table, column, pred_kind=kind, test=t)
                off.append(rec)
            if off:
                data["offending"] = off
        else:
            fr = [t for t in tests if t["kind"] == "freshness"]
            fc = (fr[0].get("column") if fr else None) or ts_col
            if fc and fc in names:
                r = self._sel(f"SELECT CAST(max({_q(fc)}) AS VARCHAR) AS mx, CAST(min({_q(fc)}) AS VARCHAR) AS mn FROM {tsql}")
                if r and r["rows"]:
                    data["freshness"] = {"column": fc, "max": r["rows"][0][0], "min": r["rows"][0][1]}
                    lag = (parse_ts(self.ctx.alert_ts) - parse_ts(r["rows"][0][0])).total_seconds() if parse_ts(self.ctx.alert_ts) and parse_ts(r["rows"][0][0]) else None
                    data["freshness"]["lag_s_at_alert"] = lag
            if batch_col:
                data["batches"] = self._batches(tsql, batch_col, ts_col, None)
        if self._errors:
            data["query_errors"] = self._errors[:3]
        return self.result(True, self._summary(data), data, f"duckdb:{table}")

    # ---- timing: first/last offending ts, previous window vs current window, rows before first violation
    def _timing(self, tsql: str, ts_col: Optional[str], pred: str) -> dict:
        if not ts_col:
            return {}
        tc = f"TRY_CAST({_q(ts_col)} AS TIMESTAMP)"
        out: dict = {"ts_column": ts_col}
        r = self._sel(f"SELECT CAST(min({tc}) AS VARCHAR) AS a, CAST(max({tc}) AS VARCHAR) AS b FROM {tsql} WHERE {pred}")
        if not (r and r["rows"] and r["rows"][0][0]):
            return out
        first, last = r["rows"][0]
        out["first_bad_ts"], out["last_bad_ts"] = first, last
        q = self._sel(f"SELECT sum(CASE WHEN {tc} < TIMESTAMP '{first}' THEN 1 ELSE 0 END) AS before_n, "
                      f"sum(CASE WHEN {tc} >= TIMESTAMP '{first}' THEN 1 ELSE 0 END) AS since_n, "
                      f"sum(CASE WHEN {tc} >= TIMESTAMP '{first}' AND ({pred}) THEN 1 ELSE 0 END) AS since_bad, "
                      f"CAST(max(CASE WHEN {tc} < TIMESTAMP '{first}' THEN {tc} END) AS VARCHAR) AS last_good FROM {tsql}")
        if q and q["rows"]:
            b, s, sb, lg = q["rows"][0]
            out["before_first_bad"] = {"rows": int(b or 0), "bad": 0, "last_ts": lg}
            out["last_good_ts"] = lg
            out["since_first_bad"] = {"rows": int(s or 0), "bad": int(sb or 0), "bad_rate": round(int(sb or 0) / int(s), 4) if s else None}
        ws, we = parse_ts(self.ctx.window_start), parse_ts(self.ctx.window_end)
        if ws and we and we > ws and self.ctx.window_start != self.ctx.alert_ts:
            span = we - ws
            def f(d):
                return d.strftime("%Y-%m-%d %H:%M:%S")
            wq = self._sel("SELECT "
                           f"sum(CASE WHEN {tc} >= TIMESTAMP '{f(ws)}' AND {tc} < TIMESTAMP '{f(we)}' THEN 1 ELSE 0 END), "
                           f"sum(CASE WHEN {tc} >= TIMESTAMP '{f(ws)}' AND {tc} < TIMESTAMP '{f(we)}' AND ({pred}) THEN 1 ELSE 0 END), "
                           f"sum(CASE WHEN {tc} >= TIMESTAMP '{f(ws - span)}' AND {tc} < TIMESTAMP '{f(ws)}' THEN 1 ELSE 0 END), "
                           f"sum(CASE WHEN {tc} >= TIMESTAMP '{f(ws - span)}' AND {tc} < TIMESTAMP '{f(ws)}' AND ({pred}) THEN 1 ELSE 0 END) "
                           f"FROM {tsql}")
            if wq and wq["rows"]:
                cn, cb, pn, pb = [int(x or 0) for x in wq["rows"][0]]
                out["window_compare"] = {"alert_window": {"rows": cn, "bad": cb}, "previous_window": {"rows": pn, "bad": pb}}
        return out

    def _batches(self, tsql: str, batch_col: Optional[str], ts_col: Optional[str], pred: Optional[str]) -> list[dict]:
        if not batch_col:
            return []
        b = _q(batch_col)
        tcol = f", CAST(min({_q(ts_col)}) AS VARCHAR) AS t0, CAST(max({_q(ts_col)}) AS VARCHAR) AS t1" if ts_col else ""
        bad = f", sum(CASE WHEN {pred} THEN 1 ELSE 0 END) AS bad" if pred else ""
        order = "bad DESC, total DESC" if pred else "total DESC"
        r = self._sel(f"SELECT CAST({b} AS VARCHAR) AS batch, count(*) AS total{bad}{tcol} FROM {tsql} GROUP BY 1 ORDER BY {order} LIMIT 6", 6)
        if not r:
            return []
        out = []
        for row in r["rows"]:
            d = dict(zip(r["columns"], row))
            rec = {"batch": str(d["batch"])[:60], "rows": int(d["total"])}
            if pred:
                rec["bad"] = int(d.get("bad") or 0)
            if ts_col:
                rec["first_ts"], rec["last_ts"] = d.get("t0"), d.get("t1")
            out.append(rec)
        return [x for x in out if x.get("bad", 1)] if pred else out

    def _upstream(self, table: str, column: str, pred_kind: str, test: dict) -> list[dict]:
        """Which upstream tables carry the same offending values, in which batch / ingestion window; which tasks produce them."""
        ad = self.ctx.adapters
        if pred_kind == "unique":
            return []                              # duplicates are usually created or removed by the transformation itself; no value match upstream
        try:
            tr = ad.lineage.trace(table, 4)
        except Exception:
            return []
        ups = [n for n in tr.get("upstream", []) if "." in n][:4]
        producers = [n for n in ad.lineage.trace(table, 1).get("upstream", []) if "." not in n][:3]
        out = []
        for ut in ups:
            try:
                ucols = ad.warehouse.columns(ut)
            except Exception:
                continue
            if not ucols:
                continue
            real, ucl = next(iter(ucols.items()))
            if column.lower() not in {c["column"].lower() for c in ucl}:
                out.append({"table": real, "has_column": False})
                continue
            ucol = next(c["column"] for c in ucl if c["column"].lower() == column.lower())
            utsql = _tq(real)
            preds = self._predicates(ucol, [test], utsql)
            if not preds:
                continue
            pred = preds[0][1]
            ub, ut_col = self._pick_batch(ucl, ucol), self._pick_ts(ucl, self._pick_batch(ucl, ucol))
            cnt = self._sel(f"SELECT count(*) AS n FROM {utsql} WHERE {pred}")
            n_bad = int(cnt["rows"][0][0]) if cnt and cnt["rows"] else 0
            rec: dict = {"table": real, "has_column": True, "offending_rows": n_bad, "batch_column": ub, "ts_column": ut_col}
            try:
                rec["produced_by"] = [n for n in ad.lineage.trace(real, 1).get("upstream", []) if "." not in n][:3]
            except Exception:
                pass
            if n_bad:
                rec["batches"] = self._batches(utsql, ub, ut_col, pred)
                rec.update({k: v for k, v in self._timing(utsql, ut_col, pred).items() if k in ("first_bad_ts", "last_bad_ts")})
            out.append(rec)
        if producers:
            out.append({"transformed_by": producers})
        return out

    @staticmethod
    def _summary(d: dict) -> str:
        s = [f"{d['table']}" + (f".{d['column']}" if d.get("column") else "") + f": {d.get('rows')} rows"]
        st = d.get("stats")
        if st:
            s.append(f"null_rate={st['null_rate']} distinct={st['distinct']} min={st['min']} max={st['max']}")
        for o in d.get("offending", [])[:2]:
            vals = ", ".join(f"{v!r}x{n}" for v, n in (o.get("values") or [])[:4])
            s.append(f"{o['test']}: {o['count']} offending rows" + (f" (values {vals})" if vals else "") + (f" outside accepted set {o['accepted'][:6]}" if o.get("accepted") else ""))
            if o.get("first_bad_ts"):
                s.append(f"offending rows span {o['first_bad_ts'][:19]}..{o['last_bad_ts'][:19]} by {o.get('ts_column')}")
            bt = [x for x in o.get("batches", []) if x.get("bad")][:2]
            if bt:
                s.append("in batch " + ", ".join(f"{x['batch']} ({x['bad']}/{x['rows']} bad)" for x in bt))
            for u in o.get("upstream", [])[:2]:
                if u.get("offending_rows"):
                    ub = [x for x in u.get("batches", []) if x.get("bad")][:2]
                    s.append(f"same values upstream in {u['table']}: {u['offending_rows']} rows" + (" batch " + ", ".join(f"{x['batch']} ({x['bad']}/{x['rows']})" for x in ub) if ub else ""))
                elif u.get("has_column") and not u.get("offending_rows"):
                    s.append(f"not present upstream in {u['table']}")
        if d.get("row_count_check"):
            s.append(f"row_count {d['row_count_check']['rows']} vs min {d['row_count_check']['min']}")
        if d.get("freshness"):
            s.append(f"freshness {d['freshness']['column']} max={d['freshness']['max']} lag_s={d['freshness'].get('lag_s_at_alert')}")
        return "; ".join(s)
