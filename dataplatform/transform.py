"""dbt-like runner: reads SQL models from repos/code/models, resolves ref()/source(), runs data tests, writes lineage."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .config import Env, parse_ts, write_json_atomic
from .logging_utils import Telemetry
from .warehouse import Session

REF = re.compile(r"\{\{\s*ref\(\s*'([^']+)'\s*\)\s*\}\}")
SRC = re.compile(r"\{\{\s*source\(\s*'(\w+)'\s*,\s*'(\w+)'\s*\)\s*\}\}")
SOURCE_TASK = {"shipments": "ingest_shipments", "hubs": "ingest_shipments",
               "scan_events": "ingest_scans", "rates": "ingest_rates"}


class TransformError(Exception):
    pass


class Model:
    def __init__(self, path: Path, root: Path):
        self.path = path
        self.name = path.stem
        self.layer = path.parent.name  # staging | marts
        self.table = f"{self.layer}.{re.sub(r'^(stg|mart)_', '', self.name)}"
        self.sql_file = str(path.relative_to(root)).replace("\\", "/")
        self.raw_sql = path.read_text(encoding="utf-8")
        self.refs = REF.findall(self.raw_sql)
        self.sources = [f"{a}.{b}" for a, b in SRC.findall(self.raw_sql)]

    def render(self, by_name: dict[str, "Model"]) -> str:
        def ref(m):
            if m.group(1) not in by_name:
                raise TransformError(f"Model '{self.name}' depends on unknown model '{m.group(1)}' ({self.sql_file})")
            return by_name[m.group(1)].table
        return SRC.sub(lambda m: f"{m.group(1)}.{m.group(2)}", REF.sub(ref, self.raw_sql))


def discover(env: Env) -> dict[str, Model]:
    root = env.paths.code_repo
    models = {}
    for p in sorted((root / "models").glob("*/*.sql")):
        m = Model(p, root)
        models[m.name] = m
    return models


def topo_order(models: dict[str, Model]) -> list[str]:
    order, state = [], {}

    def visit(n, stack):
        if state.get(n) == 2:
            return
        if state.get(n) == 1:
            raise TransformError(f"Circular dependency: {' -> '.join(stack + [n])}")
        state[n] = 1
        for r in models[n].refs:
            if r in models:
                visit(r, stack + [n])
        state[n] = 2
        order.append(n)
    for n in models:
        visit(n, [])
    return order


def task_upstream(models: dict[str, Model]) -> dict[str, list[str]]:
    """Task-level DAG: ingest tasks -> model tasks -> dq_tests."""
    up = {}
    for n, m in models.items():
        deps = {r for r in m.refs if r in models}
        deps |= {SOURCE_TASK[s.split(".")[1]] for s in m.sources if s.split(".")[1] in SOURCE_TASK}
        up[n] = sorted(deps)
    return up


def run_model(env: Env, tel: Telemetry, sess: Session, name: str, run_id: str) -> int:
    models = discover(env)
    if name not in models:
        raise TransformError(f"Model file for task '{name}' not found under models/")
    m = models[name]
    sql = m.render(models)
    try:
        sess.execute(f"CREATE OR REPLACE TABLE {m.table} AS\n{sql}", resource=f"warehouse/{m.table}",
                     permission="bigquery.tables.create")
        rows = sess.con.execute(f"SELECT count(*) FROM {m.table}").fetchone()[0]
    except Exception as e:
        tel.log("transform", "ERROR", f"Model {m.name} failed: {e}", run_id=run_id, task_id=name,
                error_type=type(e).__name__, sql_file=m.sql_file, table=m.table)
        raise
    tel.log("transform", "INFO", f"Built {m.table} ({rows} rows) from {m.sql_file}", run_id=run_id,
            task_id=name, rows=rows, table=m.table, sql_file=m.sql_file)
    tel.metric("table_row_count", rows, table=m.table, task=name)
    return rows


def load_tests(env: Env) -> dict:
    try:
        return (yaml.safe_load((env.paths.code_repo / "models" / "schema.yml").read_text(encoding="utf-8")) or {}).get("tests", {})
    except OSError:
        return {}


def run_tests(env: Env, tel: Telemetry, sess: Session, thresholds: dict, run_id: str) -> list[str]:
    """Return list of failure messages (empty = all pass). Emits dq_null_rate / freshness metrics."""
    fails: list[str] = []
    dq = thresholds.get("dq", {})
    max_null = float(dq.get("max_null_rate", 0.01))
    fresh = thresholds.get("freshness_minutes", {})
    now = env.now()
    for table, spec in load_tests(env).items():
        try:
            total = sess.query(f"SELECT count(*) FROM {table}", resource=f"warehouse/{table}")[0][0]
        except Exception as e:
            fails.append(f"{table}: cannot query ({type(e).__name__}: {str(e)[:160]})")
            continue
        for col in spec.get("not_null", []):
            try:
                nulls = sess.query(f"SELECT count(*) FROM {table} WHERE {col} IS NULL", resource=f"warehouse/{table}")[0][0]
            except Exception as e:
                fails.append(f"not_null {table}.{col}: {type(e).__name__}: {str(e)[:160]}")
                continue
            rate = nulls / total if total else 0.0
            tel.metric("dq_null_rate", rate, table=table, column=col)
            if rate > max_null:
                fails.append(f"not_null {table}.{col}: null rate {rate:.3f} > {max_null} ({nulls}/{total})")
        for col in spec.get("unique", []):
            d = sess.query(f"SELECT count(*) - count(DISTINCT {col}) FROM {table}", resource=f"warehouse/{table}")[0][0]
            if d:
                fails.append(f"unique {table}.{col}: {d} duplicate values")
        for col, vals in (spec.get("accepted_values") or {}).items():
            lst = ",".join(f"'{v}'" for v in vals)
            bad = sess.query(f"SELECT count(*) FROM {table} WHERE {col} IS NOT NULL AND {col} NOT IN ({lst})",
                             resource=f"warehouse/{table}")[0][0]
            if bad:
                fails.append(f"accepted_values {table}.{col}: {bad} rows outside expected set")
        if total < spec.get("row_count_min", 0):
            fails.append(f"row_count {table}: {total} < min {spec['row_count_min']}")
        if "freshness" in spec and table in fresh:
            mx = sess.query(f"SELECT max({spec['freshness']}) FROM {table}", resource=f"warehouse/{table}")[0][0]
            age = (now - parse_ts(str(mx).replace(" ", "T") + ("Z" if "Z" not in str(mx) else ""))).total_seconds() / 60 if mx else 1e9
            if age > float(fresh[table]):
                fails.append(f"freshness {table}: newest {spec['freshness']} is {age:.0f} min old (> {fresh[table]})")
    for f in fails:
        tel.log("transform", "ERROR", f"Data test failed: {f}", run_id=run_id, task_id="dq_tests", error_type="DataTestFailure")
    if not fails:
        tel.log("transform", "INFO", "All data tests passed", run_id=run_id, task_id="dq_tests")
    return fails


def write_lineage(env: Env) -> dict:
    models = discover(env)
    ups = task_upstream(models)
    tables, edges = {}, []
    for n, m in models.items():
        srcs = m.sources + [models[r].table for r in m.refs if r in models]
        tables[m.table] = {"task": n, "sql_file": m.sql_file, "upstream": srcs}
        edges += [{"from": s, "to": m.table, "kind": "data"} for s in srcs]
    tasks = {t: {"upstream": u} for t, u in ups.items()}
    for t in ("ingest_shipments", "ingest_scans", "ingest_rates"):
        tasks[t] = {"upstream": []}
    tasks["dq_tests"] = {"upstream": sorted(n for n, m in models.items() if m.layer == "marts")}
    for t, src in (("ingest_shipments", ["raw.shipments", "raw.hubs"]), ("ingest_scans", ["raw.scan_events"]),
                   ("ingest_rates", ["raw.rates"])):
        edges += [{"from": t, "to": s, "kind": "data"} for s in src]
    lin = {"generated_at": env.now_iso(), "dag_id": "logistics_daily", "tables": tables, "tasks": tasks, "edges": edges}
    write_json_atomic(env.paths.lineage, lin)
    return lin
