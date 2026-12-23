"""Python API over the live platform: Platform.run_cycle(), health(), topology(), reset()."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import stat
from datetime import timedelta

from . import kb, repos, transform
from .cloud import Cloud
from .config import (DEFAULT_CYCLE_SECONDS, DEFAULT_SEED, STEP_SECONDS, Env, parse_ts, read_json, write_json_atomic)
from .logging_utils import COMPONENTS, Telemetry
from .monitor import Monitor, tail_jsonl
from .orchestrator import Orchestrator
from .partner_api import PartnerApiServer
from .sources import SourceGenerator
from .warehouse import Warehouse

TASK_OF_TABLE = {"raw.shipments": "ingest_shipments", "raw.hubs": "ingest_shipments", "raw.scan_events": "ingest_scans",
                 "raw.rates": "ingest_rates", "staging.shipments": "stg_shipments", "staging.scan_events": "stg_scan_events",
                 "staging.hub_status": "stg_hub_status", "marts.delivery_sla": "mart_delivery_sla",
                 "marts.hub_throughput": "mart_hub_throughput", "marts.revenue_daily": "mart_revenue_daily"}
LABELS = {"raw.shipments": "Shipments", "raw.scan_events": "Scan Events", "raw.hubs": "Hubs", "raw.rates": "Rates",
          "staging.shipments": "Staging Shipments", "staging.scan_events": "Staging Scans", "staging.hub_status": "Hub Status",
          "marts.delivery_sla": "Delivery SLA", "marts.hub_throughput": "Hub Throughput", "marts.revenue_daily": "Revenue Daily"}
WORST = {"healthy": 0, "degraded": 1, "failing": 2}


def _rmtree(path):
    def onerr(f, p, e):
        os.chmod(p, stat.S_IWRITE)
        f(p)
    shutil.rmtree(path, onerror=onerr)


class Platform:
    def __init__(self, data_dir=None, seed: int | None = None):
        self.env = Env(data_dir, seed)
        self.tel = Telemetry(self.env)
        self.cloud = Cloud(self.env, self.tel)
        self.wh = Warehouse(self.env, self.cloud)
        self.orch = Orchestrator(self.env, self.tel, self.cloud, self.wh)
        self.monitor = Monitor(self.env, self.tel, self.cloud, self.wh)
        self.source = SourceGenerator(self.env, self.tel)
        self.api: PartnerApiServer | None = None

    # ---- lifecycle ----------------------------------------------------
    @property
    def initialized(self) -> bool:
        return self.env.paths.duckdb.exists() and (self.env.paths.code_repo / ".git").exists()

    def reset(self, seed: int | None = None) -> None:
        """Wipe PLATFORM_DATA_DIR and rebuild a healthy platform (new git repos, bootstrap cycle)."""
        seed = DEFAULT_SEED if seed is None else seed
        stop_api = self.api is not None
        if stop_api:
            self.stop_api()
        root = self.env.paths.root
        if root.exists():
            _rmtree(root)
        root.mkdir(parents=True)
        self.env._seed = None
        write_json_atomic(self.env.paths.p("state", "platform.json"), {"seed": seed})
        self.env.clock.reset(accel=STEP_SECONDS / DEFAULT_CYCLE_SECONDS)
        for c in COMPONENTS:
            self.env.paths.log(c).parent.mkdir(parents=True, exist_ok=True)
            self.env.paths.log(c).touch()
        for p in (self.env.paths.metrics, self.env.paths.audit, self.env.paths.quotas, self.env.paths.alerts):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.touch()
        repos.init_repos(self.env)
        self.cloud.reset()
        self.wh.reset()
        self.orch.reset()
        self.monitor.reset()
        self.source.reset()
        kb.build_kb(self.env)
        write_json_atomic(self.env.paths.p("state", "cycle.json"), {"cycle": -1})
        self.run_cycle(advance_seconds=STEP_SECONDS, history_hours=6, monitor=False)  # bootstrap run_0000
        self.monitor.reset()
        self.env.paths.alerts.write_text("", encoding="utf-8")
        if stop_api:
            self.start_api()

    def ensure_initialized(self) -> None:
        if not self.initialized:
            self.reset(self.env._seed)

    def start_api(self) -> str:
        if self.api is None:
            self.api = PartnerApiServer(self.env)
            return self.api.start()
        return f"http://127.0.0.1:{self.api.port}"

    def stop_api(self) -> None:
        if self.api:
            self.api.stop()
            self.api = None

    # ---- one pipeline cycle -------------------------------------------
    def run_cycle(self, advance_seconds: float = 0, history_hours: float = 0, monitor: bool = True) -> dict:
        self.start_api()
        if advance_seconds:
            self.env.clock.advance(advance_seconds)
        cs = read_json(self.env.paths.p("state", "cycle.json"), {"cycle": -1})
        cycle = cs["cycle"] + 1
        run_id = f"run_{cycle:04d}"
        gen = self.source.generate_cycle(cycle, run_id, history_hours=history_hours)
        kb.plant_sensitive(self.env, self.tel, cycle, run_id)
        result = self.orch.run_dag(run_id)
        try:
            transform.write_lineage(self.env)
        except Exception as e:  # lineage must not break the cycle
            self.tel.log("transform", "WARN", f"lineage generation failed: {e}", run_id=run_id)
        self.tel.metric("events_ingested", gen["shipments"] + gen["scans"], table="source_total")
        self.cloud.sample_quotas()
        alerts = self.monitor.run(run_id, cycle) if monitor else []
        write_json_atomic(self.env.paths.p("state", "cycle.json"),
                          {"cycle": cycle, "run_id": run_id, "ts": self.env.now_iso(), "state": result["state"]})
        return {"cycle": cycle, "run_id": run_id, "state": result["state"], "tasks": result["tasks"],
                "alerts": [a["alert_id"] for a in alerts], "generated": gen}

    # ---- health & topology ---------------------------------------------
    def _last_tasks(self) -> dict[str, dict]:
        try:
            con = sqlite3.connect(self.env.paths.orch_db, timeout=10)
            row = con.execute("SELECT run_id FROM dag_runs ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
            rows = con.execute("SELECT task_id, state, try_number FROM task_runs WHERE run_id=?", (row[0],)).fetchall() if row else []
            con.close()
        except sqlite3.Error:
            return {}
        return {t: {"state": s, "try": n} for t, s, n in rows}

    def _active_alerts(self) -> list[dict]:
        st = read_json(self.env.paths.p("state", "monitor_state.json"), {}) or {}
        out = []
        for key in (st.get("active") or {}):
            check, labels = key.split("|", 1)
            out.append({"check": check, "labels": json.loads(labels)})
        return out

    def health(self) -> dict:
        nodes: dict[str, str] = {}
        tasks = self._last_tasks()
        alerts = self._active_alerts()
        now = self.env.now()

        def from_task(t):
            r = tasks.get(t)
            if not r:
                return "healthy"
            return {"failed": "failing", "upstream_failed": "degraded"}.get(r["state"], "degraded" if r["try"] > 1 else "healthy")

        def bump(cur, new):
            return new if WORST[new] > WORST[cur] else cur

        for tbl, task in TASK_OF_TABLE.items():
            s = from_task(task)
            for a in alerts:
                if a["labels"].get("table") == tbl and a["check"] in ("freshness", "row_count", "dq_null_rate"):
                    s = bump(s, "failing" if a["check"] == "freshness" else "degraded")
            nodes[tbl] = s
        for t in ("ingest_shipments", "ingest_scans", "ingest_rates"):
            nodes[t] = from_task(t)
        nodes["src.shipment_feed"] = nodes["src.scan_feed"] = "healthy"
        api = "healthy"
        errs = [m for m in tail_jsonl(self.env.paths.metrics, 150_000) if m.get("name") == "api_error_rate"]
        if errs and errs[-1]["value"] > 0:
            api = "failing" if errs[-1]["value"] >= 0.5 else "degraded"
        nodes["partner_api"] = api
        recent = [a for a in tail_jsonl(self.env.paths.audit, 150_000)
                  if a.get("status") != "OK" and parse_ts(a["ts"]) > now - timedelta(seconds=STEP_SECONDS * 2)]
        nodes["cloud.iam"] = "failing" if any(a["status"] == "PERMISSION_DENIED" for a in recent) else "healthy"
        svc = self.cloud.service_status()
        bq = svc.get("bigquery", {}).get("status", "OK")
        nodes["cloud.bigquery"] = "failing" if bq in ("UNAVAILABLE", "OUTAGE") else (
            "degraded" if bq != "OK" or any(a["status"] in ("UNAVAILABLE", "RESOURCE_EXHAUSTED") for a in recent) else "healthy")
        pct = max(self.cloud.quota_pcts().values(), default=0)
        nodes["cloud.quotas"] = "failing" if pct >= 100 else "degraded" if pct >= 85 else "healthy"
        return {"ts": self.env.now_iso(), "nodes": nodes, "live": True}

    def topology(self) -> dict:
        h = self.health()["nodes"]
        spec = [("src.shipment_feed", "Shipment Feed", "source"), ("src.scan_feed", "Scan Feed", "source"),
                ("partner_api", "Partner Rates API", "api"),
                ("ingest_shipments", "Ingest Shipments", "ingest"), ("ingest_scans", "Ingest Scans", "ingest"),
                ("ingest_rates", "Ingest Rates", "ingest")]
        spec += [(t, LABELS[t], t.split(".")[0].replace("marts", "mart")) for t in TASK_OF_TABLE]
        spec += [("cloud.iam", "IAM", "cloud"), ("cloud.bigquery", "Warehouse (BigQuery)", "cloud"), ("cloud.quotas", "Quotas", "cloud")]
        nodes = [{"id": i, "label": lb, "layer": ly, "status": h.get(i, "healthy")} for i, lb, ly in spec]
        edges = [{"from": "src.shipment_feed", "to": "ingest_shipments", "kind": "data"},
                 {"from": "src.scan_feed", "to": "ingest_scans", "kind": "data"},
                 {"from": "partner_api", "to": "ingest_rates", "kind": "data"}]
        for t, task in TASK_OF_TABLE.items():
            if t.startswith("raw."):
                edges.append({"from": task, "to": t, "kind": "data"})
        lin = read_json(self.env.paths.lineage, {}) or {}
        for e in lin.get("edges", []):
            if e["from"].startswith(("raw.", "staging.")) and e["to"].startswith(("staging.", "marts.")):
                edges.append({"from": e["from"], "to": e["to"], "kind": "data"})
        edges += [{"from": "cloud.iam", "to": t, "kind": "dependency"} for t in ("ingest_shipments", "ingest_scans", "ingest_rates")]
        edges += [{"from": "cloud.bigquery", "to": "raw.shipments", "kind": "dependency"},
                  {"from": "cloud.bigquery", "to": "raw.scan_events", "kind": "dependency"},
                  {"from": "cloud.quotas", "to": "cloud.bigquery", "kind": "dependency"}]
        return {"nodes": nodes, "edges": edges}

    def status(self) -> dict:
        cs = read_json(self.env.paths.p("state", "cycle.json"), {}) or {}
        h = self.health()["nodes"] if self.initialized else {}
        return {"data_dir": str(self.env.paths.root), "initialized": self.initialized, "last_cycle": cs,
                "sim_now": self.env.now_iso(), "unhealthy": {k: v for k, v in h.items() if v != "healthy"}}
