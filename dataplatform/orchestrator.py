"""Airflow-style DAG runner for `logistics_daily`: retries, upstream_failed, state in SQLite (contract 2.3)."""
from __future__ import annotations

import importlib
import sqlite3
import sys
import time
import traceback
from types import SimpleNamespace

import yaml

from . import transform
from .cloud import Cloud
from .config import Env, read_json, write_json_atomic
from .logging_utils import Telemetry
from .partner_api import partner_url
from .warehouse import Warehouse

sys.dont_write_bytecode = True  # never write __pycache__ into the git working tree
DAG_ID = "logistics_daily"
ORCH = "sa-orchestrator@fedex-sim.iam"
TRANSFORM = "sa-transform@fedex-sim.iam"
SCHEMA = """
CREATE TABLE IF NOT EXISTS dag_runs (run_id TEXT PRIMARY KEY, dag_id TEXT, started_at TEXT, ended_at TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS task_runs (run_id TEXT, task_id TEXT, state TEXT, try_number INT, started_at TEXT,
  ended_at TEXT, error TEXT, upstream TEXT, PRIMARY KEY (run_id, task_id));
"""


def load_yaml(path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}


class Orchestrator:
    def __init__(self, env: Env, tel: Telemetry, cloud: Cloud, wh: Warehouse):
        self.env, self.tel, self.cloud, self.wh = env, tel, cloud, wh

    # ---- storage ------------------------------------------------------
    def _db(self):
        con = sqlite3.connect(self.env.paths.orch_db, timeout=10)
        con.executescript(SCHEMA)
        return con

    def reset(self):
        p = self.env.paths.orch_db
        p.parent.mkdir(parents=True, exist_ok=True)
        for s in ("", "-wal", "-journal", "-shm"):
            f = p.with_name(p.name + s)
            if f.exists():
                f.unlink()
        self._db().close()

    def _airflow(self, level, msg, run_id, task_id=None, **attrs):
        ts = self.env.now_iso()
        self.tel.log("orchestrator", level, f"[{ts}] {{taskinstance.py:1946}} {level} - {msg}", run_id=run_id,
                     task_id=task_id, dag_id=DAG_ID, **attrs)

    # ---- DAG ----------------------------------------------------------
    def build_dag(self) -> dict[str, list[str]]:
        """task -> upstream tasks, derived from the code repo (ingest tasks, SQL refs, dq_tests)."""
        code = self.env.paths.code_repo
        sys.path.insert(0, str(code))
        try:
            for m in [m for m in sys.modules if m == "pipeline" or m.startswith("pipeline.")]:
                del sys.modules[m]
            dagmod = importlib.import_module("pipeline.dag")
        finally:
            sys.path.remove(str(code))
        models = transform.discover(self.env)
        dag = {t: [] for t in dagmod.INGEST_TASKS}
        dag.update(transform.task_upstream(models))
        dag[dagmod.FINAL_TASK] = sorted(n for n, m in models.items() if m.layer == "marts")
        return dag

    def _ctx(self, run_id, task_id):
        conns = load_yaml(self.env.paths.config_repo / "connections.yaml").get("connections", {})
        return SimpleNamespace(env=self.env, tel=self.tel, wh=self.wh, cloud=self.cloud, run_id=run_id, task_id=task_id,
                               partner_url=partner_url(self.env), connections=conns,
                               read_json=read_json, write_json=write_json_atomic)

    def _execute(self, task_id: str, run_id: str, ctx):
        self.cloud.check(ORCH, "composer.environments.executeAirflowCommand", f"composer/{DAG_ID}/{task_id}",
                         service="composer")
        if task_id.startswith("ingest_"):
            code = str(self.env.paths.code_repo)
            sys.path.insert(0, code)
            try:
                for m in [m for m in sys.modules if m == "ingestion" or m.startswith("ingestion.")]:
                    del sys.modules[m]
                mod = importlib.import_module(f"ingestion.{task_id}")
                return mod.run(ctx)
            finally:
                sys.path.remove(code)
        if task_id == "dq_tests":
            thr = load_yaml(self.env.paths.config_repo / "thresholds.yaml")
            with self.wh.session(TRANSFORM) as s:
                fails = transform.run_tests(self.env, self.tel, s, thr, run_id)
            if fails:
                raise RuntimeError(f"DataTestFailure: {len(fails)} test(s) failed: " + "; ".join(fails[:3]))
            return 0
        with self.wh.session(TRANSFORM) as s:
            return transform.run_model(self.env, self.tel, s, task_id, run_id)

    def run_dag(self, run_id: str) -> dict:
        cfg = load_yaml(self.env.paths.config_repo / "orchestrator.yaml")
        retries, delay = int(cfg.get("retries", 2)), float(cfg.get("retry_delay_s", 0))
        db = self._db()
        started = self.env.now_iso()
        db.execute("INSERT OR REPLACE INTO dag_runs VALUES (?,?,?,?,?)", (run_id, DAG_ID, started, None, "running"))
        db.commit()
        self._airflow("INFO", f"DAG run created. dag_id={DAG_ID} run_id={run_id} state=running", run_id)
        try:
            dag = self.build_dag()
            order = self._order(dag)
        except Exception as e:  # broken DAG definition: whole run fails
            self._airflow("ERROR", f"Broken DAG [{DAG_ID}]: {type(e).__name__}: {e}", run_id, error_type=type(e).__name__)
            db.execute("UPDATE dag_runs SET ended_at=?, state='failed' WHERE run_id=?", (self.env.now_iso(), run_id))
            db.commit()
            db.close()
            return {"run_id": run_id, "state": "failed", "tasks": {}}
        results: dict[str, dict] = {}
        for task_id in order:
            up = dag[task_id]
            bad = [u for u in up if results[u]["state"] in ("failed", "upstream_failed")]
            t0 = self.env.now_iso()
            if bad:
                results[task_id] = {"state": "upstream_failed", "try": 0, "error": f"upstream failed: {', '.join(bad)}"}
                self._airflow("WARN", f"Marking task as UPSTREAM_FAILED. dag_id={DAG_ID}, "
                              f"task_id={task_id}, upstream={bad}", run_id, task_id, state="upstream_failed")
                self.tel.metric("task_failure", 1, task=task_id, state="upstream_failed")
            else:
                results[task_id] = self._run_task(task_id, run_id, retries, delay)
            r = results[task_id]
            db.execute("INSERT OR REPLACE INTO task_runs VALUES (?,?,?,?,?,?,?,?)",
                       (run_id, task_id, r["state"], r["try"], t0, self.env.now_iso(), r.get("error"), ",".join(up)))
            db.commit()
        failed = any(r["state"] in ("failed", "upstream_failed") for r in results.values())
        state = "failed" if failed else "success"
        db.execute("UPDATE dag_runs SET ended_at=?, state=? WHERE run_id=?", (self.env.now_iso(), state, run_id))
        db.commit()
        db.close()
        self._airflow("INFO" if not failed else "ERROR", f"DagRun Finished: dag_id={DAG_ID}, run_id={run_id}, state={state}", run_id)
        return {"run_id": run_id, "state": state, "tasks": results}

    @staticmethod
    def _order(dag):
        order, seen = [], set()

        def visit(n):
            if n in seen:
                return
            seen.add(n)
            for u in dag.get(n, []):
                if u in dag:
                    visit(u)
            order.append(n)
        for n in dag:
            visit(n)
        return order

    def _run_task(self, task_id, run_id, retries, delay) -> dict:
        ctx = self._ctx(run_id, task_id)
        err = None
        for attempt in range(1, retries + 2):
            self._airflow("INFO", f"Starting attempt {attempt} of {retries + 1}. dag_id={DAG_ID} task_id={task_id}",
                          run_id, task_id, try_number=attempt)
            t0 = time.time()
            try:
                self._execute(task_id, run_id, ctx)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"[:1000]
                tb = "".join(traceback.format_exception_only(type(e), e))[-500:]
                last = attempt > retries
                self._airflow("ERROR", f"Task failed with exception: {err}", run_id, task_id, error_type=type(e).__name__,
                              try_number=attempt, traceback=traceback.format_exc()[-900:], tb_summary=tb)
                if not last:
                    self._airflow("INFO", f"Marking task as UP_FOR_RETRY. dag_id={DAG_ID}, task_id={task_id}", run_id, task_id)
                    time.sleep(delay)
                    continue
                self._airflow("ERROR", f"Marking task as FAILED. dag_id={DAG_ID}, task_id={task_id}", run_id, task_id, state="failed")
                self.tel.metric("task_failure", 1, task=task_id, state="failed")
                self.tel.metric("task_duration_s", time.time() - t0, task=task_id)
                return {"state": "failed", "try": attempt, "error": err}
            dur = time.time() - t0
            self._airflow("INFO", f"Marking task as SUCCESS. dag_id={DAG_ID}, task_id={task_id}, run_id={run_id}, "
                          f"duration={dur:.2f}", run_id, task_id, state="success", try_number=attempt)
            self.tel.metric("task_failure", 0, task=task_id, state="success")
            self.tel.metric("task_duration_s", dur, task=task_id)
            return {"state": "success", "try": attempt, "error": None}
        return {"state": "failed", "try": retries + 1, "error": err}
