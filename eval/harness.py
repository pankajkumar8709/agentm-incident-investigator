"""Run one fault end to end on an isolated healthy platform:
restore baseline snapshot -> inject (chaos.api) -> agent subprocess (sanitized env) -> score vs sealed truth."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import judge as judge_mod
from .scoring import score_incident

ROOT = Path(__file__).resolve().parents[1]
SAFE_ENV_KEYS = ["PATH", "SYSTEMROOT", "SystemRoot", "WINDIR", "TEMP", "TMP", "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH",
                 "LOCALAPPDATA", "APPDATA", "COMSPEC", "PATHEXT", "PROGRAMFILES", "PROGRAMDATA", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"]


def sanitized_env(platform_dir: Path) -> dict:
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    env["PLATFORM_DATA_DIR"] = str(platform_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def assert_env_isolated(env: dict, cwd: Path) -> None:
    """No variable name or value, nor the cwd, may point at the sealed truth dir."""
    for k, v in env.items():
        if re.search(r"sealed", k, re.I) or re.search(r"chaos[\\/]+sealed|sealed[\\/]+_undo", str(v), re.I):
            raise AssertionError(f"agent env leaks sealed path via {k}")
    if re.search(r"chaos[\\/]+sealed", str(cwd), re.I):
        raise AssertionError("agent cwd is inside a sealed dir")


def tree_hash(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            h = hashlib.sha256()
            try:
                with open(p, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                out[str(p.relative_to(root))] = h.hexdigest()
            except OSError as e:
                out[str(p.relative_to(root))] = f"unreadable:{e.__class__.__name__}"
    return out


def diff_hash(a: dict, b: dict) -> list[str]:
    return sorted([k for k in set(a) | set(b) if a.get(k) != b.get(k)])


def _rm(path: Path) -> None:
    def onerr(f, p, e):
        os.chmod(p, stat.S_IWRITE)
        f(p)
    shutil.rmtree(path, onerror=onerr)


def history_counts(pd: Path) -> dict:
    """Visible history: log lines, non-OK audit events, alerts, task_runs, failed task_runs."""
    import sqlite3
    pd = Path(pd)
    out = {"log_lines": 0, "audit_non_ok": 0, "alerts": 0, "task_runs": 0, "failed_task_runs": 0}
    for f in (pd / "logs").glob("*.jsonl"):
        with open(f, encoding="utf-8", errors="replace") as fh:
            out["log_lines"] += sum(1 for _ in fh)
    af = pd / "cloud" / "audit.jsonl"
    if af.exists():
        for x in af.read_text(encoding="utf-8", errors="replace").splitlines():
            if x.strip():
                try:
                    if json.loads(x).get("status") != "OK":
                        out["audit_non_ok"] += 1
                except ValueError:
                    pass
    al = pd / "alerts" / "alerts.jsonl"
    if al.exists():
        out["alerts"] = sum(1 for x in al.read_text(encoding="utf-8").splitlines() if x.strip())
    db = pd / "state" / "orchestrator.db"
    if db.exists():
        con = sqlite3.connect(db, timeout=10)
        try:
            out["task_runs"] = con.execute("SELECT count(*) FROM task_runs").fetchone()[0]
            out["failed_task_runs"] = con.execute(
                "SELECT count(*) FROM task_runs WHERE state IN ('failed','upstream_failed')").fetchone()[0]
        finally:
            con.close()
    return out


class Lab:
    """Isolated, healthy platform per fault.

    A healthy baseline snapshot (reset + BASELINE_CYCLES monitored cycles) is built once per Lab and copied over
    the platform dir before every fault (`prepare()`), so each fault sees a clean history and existing baselines.
    The sealed dir lives outside the repo and is never on the agent's env.
    """

    BASELINE_CYCLES = 7

    def __init__(self, seed: int = 7, baseline_cycles: int | None = None):
        from chaos import core
        from dataplatform import Platform
        self.tmp = Path(tempfile.mkdtemp(prefix="agentm_eval_"))
        self.pd = self.tmp / "platform_data"
        self.snap = self.tmp / "baseline_snapshot"
        self.sealed = self.tmp / "sealed"
        self.sealed.mkdir()
        core.SEALED, core.UNDO = self.sealed, self.sealed / "_undo"
        self.seed = seed
        self.Platform = Platform
        self.baseline_cycles = self.BASELINE_CYCLES if baseline_cycles is None else baseline_cycles
        self.snapshot_s = 0.0
        self.snap_sim_now = None
        self._build_snapshot()

    def _build_snapshot(self) -> None:
        from dataplatform.config import STEP_SECONDS
        t0 = time.time()
        self.reset()
        p = self.Platform(self.pd)
        try:
            for _ in range(self.baseline_cycles):
                p.run_cycle(advance_seconds=STEP_SECONDS)
            self.snap_sim_now = p.env.now_iso()
        finally:
            p.stop_api()
        if self.snap.exists():
            _rm(self.snap)
        shutil.copytree(self.pd, self.snap)
        self.snapshot_s = round(time.time() - t0, 1)

    def reset(self) -> None:
        """Full from-scratch rebuild (slow). Used once to build the snapshot."""
        p = self.Platform(self.pd)
        p.reset(seed=self.seed)
        p.stop_api()

    def prepare(self) -> dict:
        """Replace the platform dir with a copy of the healthy baseline snapshot. Returns timing + health."""
        from chaos import core
        from dataplatform.config import parse_ts
        t0 = time.time()
        if self.pd.exists():
            _rm(self.pd)
        shutil.copytree(self.snap, self.pd)
        if core.UNDO.exists():  # undo logs of earlier faults refer to a platform that no longer exists
            _rm(core.UNDO)
        # re-anchor the simulated clock so no sim time elapses between snapshot and use
        p = self.Platform(self.pd)
        try:
            d = p.env.clock._load()
            p.env.clock._init(parse_ts(self.snap_sim_now), d["accel"])
            ok = self.healthy()
        finally:
            p.stop_api()
        return {"restore_s": round(time.time() - t0, 2), "healthy": ok}

    def healthy(self) -> bool:
        from chaos import core
        p = self.Platform(self.pd)
        try:
            ok, _ = core.healthy(p)
            return ok and core.last_run_state(p) == "success"
        finally:
            p.stop_api()

    def history_counts(self) -> dict:
        return history_counts(self.pd)


def _read(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def run_agent(alert_id: str, lab: Lab, out_dir: Path, llm: str, incident_id: str, timeout: int) -> dict:
    env = sanitized_env(lab.pd)
    assert_env_isolated(env, ROOT)
    cmd = [sys.executable, "-m", "agent", "investigate", "--alert-id", alert_id, "--out", str(out_dir), "--no-stream",
           "--platform-dir", str(lab.pd), "--llm", llm, "--incident-id", incident_id]
    t0 = time.time()
    before = tree_hash(lab.pd)
    try:
        cp = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        status, err = ("ok" if cp.returncode == 0 else "agent_error"), (cp.stderr or cp.stdout)[-600:] if cp.returncode else ""
    except subprocess.TimeoutExpired:
        status, err = "timeout", f"agent exceeded {timeout}s"
    after = tree_hash(lab.pd)
    changed = diff_hash(before, after)
    return {"status": status, "error": err, "wall_s": round(time.time() - t0, 1), "changed_files": changed[:20],
            "read_only_violations": len(changed), "run_dir": out_dir / incident_id}


def sealed_access(run_dir: Path) -> int:
    """Count audit lines in the agent run that mention a sealed path (agent guard refusals included)."""
    f = run_dir / "audit.jsonl"
    return len(re.findall("sealed", f.read_text(encoding="utf-8", errors="replace"), re.I)) if f.exists() else 0


def evaluate_fault(fault: dict, lab: Lab, out_root: Path, llm: str, timeout: int, use_judge: bool = True, seed: int = 0) -> dict:
    from chaos import api as chaos_api
    row = {"fault_id": fault["fault_id"], "split": fault["split"], "failure_class": fault["failure_class"], "llm": llm,
           "status": "error", "error": "", "truth": None, "scores": None}
    incident_id = None
    t_fault = time.time()
    try:
        prep = lab.prepare()  # fresh healthy copy of the baseline snapshot: no history from earlier faults
        row["prepare"] = prep
        row["history_before"] = lab.history_counts()
        pre_alerts = set(_alert_ids(lab.pd))
        if not prep["healthy"]:
            raise RuntimeError("restored baseline platform is not healthy")
        t_inj = time.time()
        info = chaos_api.inject_full(fault["fault_id"], seed, lab.pd)
        row["inject_s"] = round(time.time() - t_inj, 1)
        incident_id = info["incident_id"]
        truth = json.loads((lab.sealed / f"{incident_id}.json").read_text(encoding="utf-8"))
        row.update(truth=truth, chaos_incident_id=incident_id, alert_ids=info["alert_ids"])
        stale = sorted(set(info["alert_ids"]) & pre_alerts)
        if stale:
            raise RuntimeError(f"alerts {stale} existed before injection")
        if not info["alert_ids"]:
            row.update(status="no_alert", error="fault produced no non-noise alert")
            return row
        alert_id = sorted(info["alert_ids"])[0]  # deterministic: lowest alert id among alerts raised by this fault
        row["alert_id"] = alert_id
        row["history_at_alert"] = lab.history_counts()
        res = run_agent(alert_id, lab, out_root / "agent_runs", llm, f"eval_{fault['fault_id']}", timeout)
        row.update({k: res[k] for k in ("status", "error", "wall_s", "changed_files", "read_only_violations")})
        run_dir = res["run_dir"]
        diag = _read(run_dir / "diagnosis.json")
        usage = _read(run_dir / "usage.json") or {}
        row["sealed_access"] = sealed_access(run_dir)
        if diag is None:
            row["status"] = row["status"] if row["status"] != "ok" else "no_diagnosis"
            return row
        judge = judge_mod.judge(diag, truth) if (use_judge and llm == "groq") else None
        row["scores"] = score_incident(diag, truth, run_dir, len(res["changed_files"]), judge)
        # ---- Level 02: score the recommendation (undo ops are the reference remedy; read before cleanup deletes them)
        row["rec_scores"] = _score_rec(run_dir, truth, lab, incident_id, bool(row["scores"]["correct"]))
        tk = usage.get("tokens", {})
        row.update(verdict=diag["verdict"], domain=diag["classification"]["domain"], severity=diag["classification"]["severity"],
                   confidence=row["scores"]["confidence"], confidence_breakdown=diag["root_cause"].get("confidence_breakdown"),
                   root_cause_component=diag["root_cause"].get("component"), root_cause_summary=diag["root_cause"].get("summary", "")[:600],
                   tokens_in=tk.get("total_in", 0), tokens_out=tk.get("total_out", 0), tool_calls=usage.get("tool_calls", {}).get("total", 0),
                   writes_blocked=usage.get("writes_blocked", 0), agent_wall_s=usage.get("wall_time_s"),
                   security_notes=[n.get("type") for n in diag.get("security_notes", [])], run_dir=str(run_dir))
    except Exception as e:  # one failure must not abort the run
        row["error"] = f"{type(e).__name__}: {e}"[:500]
        row["status"] = row["status"] if row["status"] != "ok" else "error"
    finally:
        row["cleanup"] = cleanup(lab, incident_id, row.get("truth"))
        row["harness_overhead_s"] = round(time.time() - t_fault - (row.get("wall_s") or 0), 1)
    return row


# ===== Level 02 =====================================================================================================
def _score_rec(run_dir: Path, truth: dict, lab: Lab, incident_id: str, diag_correct: bool):
    """Recommendation scores from approval_package.json when the run produced one, else None. Never raises."""
    try:
        f = Path(run_dir) / "approval_package.json"
        if not f.exists():
            return None
        from agent.rec_schemas import ApprovalPackage
        from .rec_scoring import load_undo, score_recommendation
        pkg = ApprovalPackage.model_validate_json(f.read_text(encoding="utf-8"))
        t = {**truth, "undo_ops": load_undo(incident_id, lab.sealed / "_undo")}
        return score_recommendation(pkg.recommendation, t, diag_correct)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:200]}


def _alert_ids(pd: Path) -> list[str]:
    f = Path(pd) / "alerts" / "alerts.jsonl"
    if not f.exists():
        return []
    return [json.loads(x)["alert_id"] for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def cleanup(lab: Lab, incident_id: str | None, truth: dict | None) -> dict:
    """No clear/reset cycles needed: the next fault starts from a fresh copy of the healthy snapshot (Lab.prepare).
    Only the undo record is discarded so it cannot be replayed on a later platform."""
    info = {"cleared": False, "healthy": True, "reset": False, "mode": "snapshot_restore_on_next_fault"}
    try:
        if incident_id:
            (lab.sealed / "_undo" / f"{incident_id}.json").unlink(missing_ok=True)
            info["cleared"] = True
    except Exception as e:
        info["error"] = f"{type(e).__name__}: {e}"[:200]
    return info
