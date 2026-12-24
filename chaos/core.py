"""Fault-injection engine: mutation context with undo log, symptom waiting, sealed truth, clear + health verify."""
from __future__ import annotations

import json
import os
import random
import time
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Callable

import duckdb

from dataplatform import Platform, repos
from dataplatform.__main__ import running_pid
from dataplatform.config import STEP_SECONDS, append_jsonl, read_json, read_jsonl, write_json_atomic

CHAOS_DIR = Path(__file__).resolve().parent
SEALED = Path(os.environ.get("CHAOS_SEALED_DIR") or CHAOS_DIR / "sealed")
UNDO = SEALED / "_undo"
CLASSES = ["data_pipeline", "schema_contract", "sql_transformation", "gcp_service", "auth_permissions", "infra_config",
           "api_dependency", "data_quality", "app_code_defect", "other"]


@dataclass
class Fault:
    fault_id: str
    failure_class: str
    split: str                      # dev | holdout
    title: str                      # must not leak the root cause
    apply: Callable                 # (ctx, rng) -> dict truth fields
    family: str = ""
    kind: str = "real"              # real | false_alarm
    tags: list = field(default_factory=list)   # adversarial / weak_evidence / compound / false_alarm names
    symptom: str = ""               # short expected symptom (used by tests + docs)
    min_cycles: int = 1
    max_cycles: int = 3
    post: Callable | None = None    # (ctx) run after symptoms appeared (e.g. rotate logs)


class Ctx:
    """Mutation helpers. Every mutation records an undo op (JSON-serialisable) so `clear` can restore state."""

    def __init__(self, plat: Platform):
        self.plat, self.env = plat, plat.env
        self.undo: list[dict] = []

    # ---- git ----------------------------------------------------------
    def repo(self, name: str) -> Path:
        return self.env.paths.code_repo if name == "code" else self.env.paths.config_repo

    def read(self, repo: str, rel: str) -> str:
        return (self.repo(repo) / rel).read_text(encoding="utf-8")

    def commit(self, repo: str, rel: str, new_text: str, message: str, author: int = 0, days_ago: float = 0.0,
               undo_message: str | None = None) -> str:
        p = self.repo(repo) / rel
        orig = p.read_text(encoding="utf-8") if p.exists() else None
        when = self.env.now() - timedelta(days=days_ago)
        sha = repos.commit_files(self.repo(repo), {rel: new_text}, message, repos.AUTHORS[author], when)
        self.undo.append({"op": "file", "repo": repo, "rel": rel, "text": orig, "author": (author + 1) % 5,
                          "message": undo_message or f"Revert \"{message.splitlines()[0]}\""})
        return sha

    def sub(self, repo: str, rel: str, old: str, new: str, message: str, author: int = 0, days_ago: float = 0.0) -> str:
        text = self.read(repo, rel)
        assert old in text, f"{rel}: {old!r} not found"
        return self.commit(repo, rel, text.replace(old, new, 1), message, author, days_ago)

    def yaml_set(self, rel: str, changes: dict, message: str, author: int = 0, days_ago: float = 0.0) -> str:
        """Edit top-level scalar keys of a config yaml with minimal text diffs (keeps comments)."""
        import re
        text = self.read("config", rel)
        for k, v in changes.items():
            text, n = re.subn(rf"(?m)^({re.escape(k)}:\s*)[^#\n]*?(\s*(#.*)?)$", rf"\g<1>{v}\g<2>", text, count=1)
            assert n, f"{k} not in {rel}"
        return self.commit("config", rel, text, message, author, days_ago)

    # ---- files / state ------------------------------------------------
    def add_file(self, path, text: str) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        self.undo.append({"op": "unlink", "path": str(path)})

    def add_batch(self, path, text: str, table: str) -> None:
        """Add a source batch file; undo removes it and any rows it already loaded into `table`."""
        path = Path(path)
        self.add_file(path, text)
        self.undo.append({"op": "sql", "stmts": [f"DELETE FROM {table} WHERE _batch_id = '{path.stem}'"]})

    def iam_edit(self, fn: Callable[[dict], None]) -> None:
        iam = read_json(self.env.paths.iam)
        self.undo.append({"op": "iam", "data": json.loads(json.dumps(iam))})
        fn(iam)
        write_json_atomic(self.env.paths.iam, iam)

    def service_status(self, service: str, status: str, msg: str = "") -> None:
        self.undo.append({"op": "service", "service": service, "status": "OK"})
        self.plat.cloud.set_service_status(service, status, msg)

    def sql(self, stmt: str, undo_stmts: list[str] | None = None, timeout: float = 90.0):
        """Write to the warehouse between platform tasks; retries while DuckDB is locked by the platform."""
        out = self._duck(lambda con: con.execute(stmt).fetchall(), timeout)
        if undo_stmts:
            self.undo.append({"op": "sql", "stmts": undo_stmts})
        return out

    def query(self, stmt: str, timeout: float = 90.0):
        return self._duck(lambda con: con.execute(stmt).fetchall(), timeout, read_only=True)

    def _duck(self, fn, timeout, read_only=False):
        end = time.time() + timeout
        while True:
            try:
                con = duckdb.connect(str(self.env.paths.duckdb), read_only=read_only)
                try:
                    return fn(con)
                finally:
                    con.close()
            except (duckdb.IOException, duckdb.TransactionException) as e:
                if time.time() > end:
                    raise RuntimeError(f"warehouse locked: {e}") from e
                time.sleep(0.3)

    # ---- alerts / tickets ----------------------------------------------
    def emit_alert(self, check: str, title: str, desc: str, severity: str, labels: dict) -> str:
        sp = self.env.paths.p("state", "monitor_state.json")
        st = read_json(sp) or {"next_id": 1, "active": {}, "prev_counts": {}}
        aid = f"alr_{st['next_id']:04d}"
        st["next_id"] += 1
        write_json_atomic(sp, st)
        now = self.env.now()
        iso = self.env.now_iso()
        append_jsonl(self.env.paths.alerts, {
            "alert_id": aid, "ts": iso, "source": "monitor", "check": check, "title": title, "description": desc,
            "severity_hint": severity, "labels": labels,
            "window": {"start": (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "end": iso}})
        return aid

    def add_ticket(self, author: str, title: str, body: str) -> str:
        n = 1000 + len(read_jsonl(self.env.paths.tickets)) + 1
        tid = f"TCK-{n}"
        append_jsonl(self.env.paths.tickets, {"ticket_id": tid, "ts": self.env.now_iso(), "author": author,
                                              "title": title, "body": body, "status": "open"})
        self.undo.append({"op": "ticket", "ticket_id": tid})
        return tid

    def log(self, component: str, level: str, message: str, **attrs):
        self.plat.tel.log(component, level, message, **attrs)


# ---- undo ---------------------------------------------------------------
UNDO_HANDLERS: dict = {}     # extra undo ops registered by fault modules: op name -> fn(ctx, op)


def apply_undo(ctx: Ctx, ops: list[dict]) -> None:
    for op in reversed(ops):
        k = op["op"]
        if k == "file":
            repo = ctx.repo(op["repo"])
            if op["text"] is None:
                text = None
            else:
                text = op["text"]
            repos.commit_files(repo, {op["rel"]: text}, op["message"], repos.AUTHORS[op["author"]], ctx.env.now())
        elif k == "unlink":
            Path(op["path"]).unlink(missing_ok=True)
        elif k == "iam":
            write_json_atomic(ctx.env.paths.iam, op["data"])
        elif k == "service":
            ctx.plat.cloud.set_service_status(op["service"], op["status"], "")
        elif k == "sql":
            for s in op["stmts"]:
                ctx.sql(s)
        elif k == "ticket":
            rows = [r for r in read_jsonl(ctx.env.paths.tickets) if r.get("ticket_id") != op["ticket_id"]]
            ctx.env.paths.tickets.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        elif k in UNDO_HANDLERS:
            UNDO_HANDLERS[k](ctx, op)


# ---- engine --------------------------------------------------------------
def is_live(plat: Platform) -> bool:
    return running_pid(plat) is not None


def _noise_ids(plat: Platform) -> set[str]:
    return {r["alert_id"] for r in read_jsonl(plat.env.paths.p("state", "noise_alerts.jsonl"))}


def alert_ids(plat: Platform) -> list[str]:
    return [a["alert_id"] for a in read_jsonl(plat.env.paths.alerts)]


def advance(plat: Platform, live: bool, wait_s: float = 4.0) -> dict | None:
    """One cycle: run it ourselves when standalone, otherwise wait for the live process to run one."""
    if not live:
        return plat.run_cycle(advance_seconds=STEP_SECONDS)
    cp = plat.env.paths.p("state", "cycle.json")
    c0 = (read_json(cp) or {}).get("cycle", -1)
    end = time.time() + 60
    while time.time() < end and (read_json(cp) or {}).get("cycle", -1) == c0:
        time.sleep(0.5)
    return None


def next_incident_id() -> str:
    SEALED.mkdir(parents=True, exist_ok=True)
    nums = [int(p.stem.split("_")[1]) for p in SEALED.glob("inc_*.json") if p.stem.split("_")[1].isdigit()]
    return f"inc_{(max(nums) + 1) if nums else 1:03d}"


def inject_fault(fault: Fault, seed: int = 0, data_dir=None, cycles: int | None = None) -> dict:
    plat = Platform(data_dir)
    plat.ensure_initialized()
    live = is_live(plat)
    ctx = Ctx(plat)
    rng = random.Random(f"chaos:{fault.fault_id}:{seed}")
    before = set(alert_ids(plat))
    inc = next_incident_id()
    injected_at = plat.env.now_iso()
    try:
        truth = fault.apply(ctx, rng) or {}
    except Exception:
        apply_undo(ctx, ctx.undo)
        raise
    UNDO.mkdir(parents=True, exist_ok=True)
    (UNDO / f"{inc}.json").write_text(json.dumps({"fault_id": fault.fault_id, "undo": ctx.undo, "live": live}), encoding="utf-8")
    if fault.kind == "false_alarm":
        new = [a for a in truth.pop("_alerts", [])]
        ran = 0
    else:
        new, ran = [], 0
        limit = cycles if cycles is not None else fault.max_cycles
        noise = _noise_ids(plat)
        while ran < limit:
            advance(plat, live)
            ran += 1
            new = [a for a in alert_ids(plat) if a not in before and a not in _noise_ids(plat)]
            if new and ran >= fault.min_cycles:
                break
    if fault.post:
        fault.post(ctx)
        (UNDO / f"{inc}.json").write_text(json.dumps({"fault_id": fault.fault_id, "undo": ctx.undo, "live": live}), encoding="utf-8")
    sealed = {"incident_id": inc, "fault_id": fault.fault_id, "failure_class": fault.failure_class, "split": fault.split,
              "injected_at": injected_at, "expected_verdict": truth.get("expected_verdict", "real_incident"),
              "expected_severity": truth.get("expected_severity", "high"),
              "root_cause_component": truth["root_cause_component"], "root_cause_summary": truth["root_cause_summary"],
              "causal_chain": truth["causal_chain"], "key_evidence_hints": truth["key_evidence_hints"],
              "alert_ids": new, "tags": fault.tags}
    (SEALED / f"{inc}.json").write_text(json.dumps(sealed, indent=2), encoding="utf-8")
    if not live:
        plat.stop_api()
    return {"incident_id": inc, "alert_ids": new, "fault_id": fault.fault_id, "cycles_run": ran, "live": live}


def last_run_state(plat: Platform) -> str | None:
    import sqlite3
    con = sqlite3.connect(plat.env.paths.orch_db, timeout=10)
    try:
        row = con.execute("SELECT state FROM dag_runs ORDER BY started_at DESC LIMIT 1").fetchone()
    finally:
        con.close()
    return row[0] if row else None


def healthy(plat: Platform) -> tuple[bool, dict]:
    nodes = plat.health()["nodes"]
    bad = {k: v for k, v in nodes.items() if v == "failing"}
    return not bad, bad


def clear_incident(incident_id: str, data_dir=None, max_cycles: int = 4) -> dict:
    f = UNDO / f"{incident_id}.json"
    if not f.exists():
        raise KeyError(f"unknown or already cleared incident {incident_id}")
    rec = json.loads(f.read_text(encoding="utf-8"))
    plat = Platform(data_dir)
    live = is_live(plat)
    ctx = Ctx(plat)
    apply_undo(ctx, rec["undo"])
    f.unlink()
    ok, bad = False, {}
    for _ in range(max_cycles):
        advance(plat, live)
        ok, bad = healthy(plat)
        if ok and last_run_state(plat) == "success":
            break
    ok = ok and last_run_state(plat) == "success"
    if not live:
        plat.stop_api()
    return {"incident_id": incident_id, "cleared": True, "healthy": ok, "failing_nodes": bad}



