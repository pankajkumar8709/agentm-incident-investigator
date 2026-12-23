"""Monitor: threshold checks -> alerts/alerts.jsonl (contract 2.5), de-duplicated, with a little natural noise."""
from __future__ import annotations

import json
import sqlite3
from datetime import timedelta

import yaml

from . import transform
from .cloud import Cloud
from .config import Env, append_jsonl, parse_ts, read_json, read_jsonl, write_json_atomic, iso
from .logging_utils import Telemetry
from .warehouse import Warehouse

MONITOR = "sa-monitor@fedex-sim.iam"
TABLES = ["raw.shipments", "raw.scan_events", "raw.hubs", "raw.rates", "staging.shipments", "staging.scan_events",
          "staging.hub_status", "marts.delivery_sla", "marts.hub_throughput", "marts.revenue_daily"]
TABLE_TASK = {"staging.shipments": "stg_shipments", "staging.scan_events": "stg_scan_events",
              "staging.hub_status": "stg_hub_status", "marts.delivery_sla": "mart_delivery_sla",
              "marts.hub_throughput": "mart_hub_throughput", "marts.revenue_daily": "mart_revenue_daily"}


def tail_jsonl(path, nbytes: int = 400_000) -> list[dict]:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - nbytes))
            data = f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return []
    out = []
    for line in data[1:] if len(data) > 1 else data:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


class Monitor:
    def __init__(self, env: Env, tel: Telemetry, cloud: Cloud, wh: Warehouse):
        self.env, self.tel, self.cloud, self.wh = env, tel, cloud, wh
        self.state_path = env.paths.p("state", "monitor_state.json")

    def reset(self):
        write_json_atomic(self.state_path, {"next_id": 1, "active": {}, "prev_counts": {}})

    def thresholds(self) -> dict:
        try:
            return (yaml.safe_load((self.env.paths.config_repo / "thresholds.yaml").read_text(encoding="utf-8")) or {}).get("monitor", {})
        except (OSError, yaml.YAMLError):
            return {}

    def _task_last_success(self) -> dict[str, str]:
        try:
            con = sqlite3.connect(self.env.paths.orch_db, timeout=10)
            rows = con.execute("SELECT task_id, max(ended_at) FROM task_runs WHERE state='success' GROUP BY task_id").fetchall()
            con.close()
            return dict(rows)
        except sqlite3.Error:
            return {}

    def run(self, run_id: str, cycle: int) -> list[dict]:
        thr = self.thresholds()
        st = read_json(self.state_path) or {"next_id": 1, "active": {}, "prev_counts": {}}
        now = self.env.now()
        firing: dict[str, dict] = {}

        def fire(check, key_labels, title, desc, severity, **extra):
            firing[f"{check}|{json.dumps(key_labels, sort_keys=True)}"] = {
                "check": check, "title": title, "description": desc, "severity_hint": severity, "labels": key_labels}

        counts, ages = {}, {}
        try:
            with self.wh.session(MONITOR) as s:
                for t in TABLES:
                    try:
                        counts[t] = s.query(f"SELECT count(*) FROM {t}", resource=f"warehouse/{t}")[0][0]
                    except Exception:
                        continue
                for t in ("raw.shipments", "raw.scan_events"):
                    try:
                        mx = s.query(f"SELECT max(_ingested_at) FROM {t}", resource=f"warehouse/{t}")[0][0]
                        ages[t] = (now - parse_ts(mx)).total_seconds() if mx else 1e9
                    except Exception:
                        continue
                null_rates = self._null_rates(s)
        except Exception as e:
            self.tel.log("orchestrator", "WARN", f"monitor could not query warehouse: {type(e).__name__}", run_id=run_id)
            null_rates = {}
        last_ok = self._task_last_success()
        for t, task in TABLE_TASK.items():
            if task in last_ok:
                ages[t] = (now - parse_ts(last_ok[task])).total_seconds()
        fmax = float(thr.get("freshness_minutes", 60)) * 60
        for t, age in ages.items():
            self.tel.metric("freshness_seconds", age, table=t)
            if age > fmax:
                sev = "critical" if age > 4 * fmax else "high" if age > 2 * fmax else "medium"
                fire("freshness", {"table": t}, f"Stale data: {t}", f"{t} has not been refreshed for {age/60:.0f} minutes "
                     f"(threshold {fmax/60:.0f}).", sev)
        for t, n in counts.items():
            self.tel.metric("table_row_count", n, table=t)
            prev = st["prev_counts"].get(t)
            drop = float(thr.get("row_count_drop_pct", 20))
            if prev and n < prev * (1 - drop / 100):
                fire("row_count", {"table": t}, f"Row count drop: {t}",
                     f"{t} fell from {prev} to {n} rows ({100*(prev-n)/prev:.0f}% drop, threshold {drop:.0f}%).",
                     "high" if n < prev * 0.5 else "medium")
        st["prev_counts"] = {**st["prev_counts"], **counts}
        for t, (col, rate) in null_rates.items():
            if rate > float(thr.get("dq_null_rate", 0.01)):
                fire("dq_null_rate", {"table": t, "column": col}, f"High null rate: {t}.{col}",
                     f"Null rate of {t}.{col} is {rate:.1%} (threshold {float(thr.get('dq_null_rate', 0.01)):.1%}).",
                     "high" if rate > 0.2 else "medium")
        self._task_failures(run_id, fire)
        self._api_errors(fire, thr, now)
        for q, pct in self.cloud.sample_quotas().items():
            if pct >= float(thr.get("quota_used_pct", 85)):
                fire("quota", {"quota": q}, f"Quota nearly exhausted: {q}", f"Quota {q} is at {pct:.0f}% of its limit.",
                     "critical" if pct >= 100 else "high")
        return self._emit(st, firing, cycle, thr, now)

    def _null_rates(self, s) -> dict:
        out = {}
        for table, spec in transform.load_tests(self.env).items():
            cols = spec.get("not_null", [])
            if not cols or not table.startswith(("staging", "marts")):
                continue
            try:
                sel = ", ".join(f"count(*) FILTER (WHERE {c} IS NULL)" for c in cols)
                row = s.query(f"SELECT count(*), {sel} FROM {table}", resource=f"warehouse/{table}")[0]
            except Exception:
                continue
            if row[0]:
                worst = max(range(len(cols)), key=lambda i: row[i + 1])
                out[table] = (cols[worst], row[worst + 1] / row[0])
        return out

    def _task_failures(self, run_id, fire):
        try:
            con = sqlite3.connect(self.env.paths.orch_db, timeout=10)
            rows = con.execute("SELECT task_id, error FROM task_runs WHERE run_id=? AND state='failed'", (run_id,)).fetchall()
            con.close()
        except sqlite3.Error:
            return
        for task, err in rows:
            fire("task_failure", {"task": task, "dag": "logistics_daily"}, f"Task failed: {task}",
                 f"Task {task} of DAG logistics_daily failed in {run_id} after retries. Last error: {(err or '')[:300]}",
                 "high")

    def _api_errors(self, fire, thr, now):
        recent = [m for m in tail_jsonl(self.env.paths.metrics, 200_000) if m.get("name") == "api_error_rate"]
        if recent and recent[-1]["value"] > float(thr.get("api_error_rate", 0.25)):
            v = recent[-1]["value"]
            fire("api_error_rate", {"api": "partner_rates"}, "Partner API error rate elevated",
                 f"Partner rates API error rate is {v:.0%} in the last ingest (threshold {float(thr.get('api_error_rate', 0.25)):.0%}).",
                 "high" if v > 0.5 else "medium")

    def _emit(self, st, firing, cycle, thr, now) -> list[dict]:
        emitted = []
        new_active = {}
        for key, a in firing.items():
            if key in st["active"]:
                new_active[key] = st["active"][key]
                continue
            alert = {"alert_id": f"alr_{st['next_id']:04d}", "ts": iso(now), "source": "monitor", **a,
                     "window": {"start": iso(now - timedelta(minutes=30)), "end": iso(now)}}
            st["next_id"] += 1
            new_active[key] = {"alert_id": alert["alert_id"], "ts": alert["ts"]}
            append_jsonl(self.env.paths.alerts, alert)
            emitted.append(alert)
        rng = self.env.rng("noise", cycle)
        if rng.random() < float(thr.get("noise_probability", 0.04)):
            table = rng.choice(["raw.scan_events", "marts.hub_throughput", "staging.shipments"])
            check = rng.choice(["freshness", "row_count"])
            fmax = float(thr.get("freshness_minutes", 60))
            title = f"Stale data: {table}" if check == "freshness" else f"Row count drop: {table}"
            desc = (f"{table} lag {fmax * 0.9:.0f} minutes, close to threshold {fmax:.0f}." if check == "freshness"
                    else f"{table} row count flat for 2 cycles (variation within seasonal range).")
            alert = {"alert_id": f"alr_{st['next_id']:04d}", "ts": iso(now), "source": "monitor", "check": check,
                     "title": title, "description": desc, "severity_hint": "low", "labels": {"table": table},
                     "window": {"start": iso(now - timedelta(minutes=30)), "end": iso(now)}}
            st["next_id"] += 1
            append_jsonl(self.env.paths.alerts, alert)
            append_jsonl(self.env.paths.p("state", "noise_alerts.jsonl"), {"alert_id": alert["alert_id"]})
            emitted.append(alert)
        st["active"] = new_active
        write_json_atomic(self.state_path, st)
        return emitted
