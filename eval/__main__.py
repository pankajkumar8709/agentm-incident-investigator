"""python -m eval run|calibrate|report|replay"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from .aggregate import report_md, summarize  # noqa: E402
from .calibration import calibrate_cmd  # noqa: E402

DEFAULT_OUT = Path(__file__).parent / "results"


def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def write_outputs(run_dir: Path, rows: list[dict], meta: dict, results_root: Path) -> dict:
    summ = summarize(rows, meta)
    (run_dir / "summary.json").write_text(json.dumps(summ, indent=2), encoding="utf-8")
    (run_dir / "report.md").write_text(report_md(rows, summ), encoding="utf-8")
    shutil.copyfile(run_dir / "summary.json", results_root / "latest.json")
    return summ


def select_faults(split: str, ids: list[str] | None, limit: int | None) -> list[dict]:
    from chaos import api as chaos_api
    faults = chaos_api.list_faults(None if split == "all" else split)
    if ids:
        known = {f["fault_id"]: f for f in chaos_api.list_faults()}
        missing = [i for i in ids if i not in known]
        if missing:
            raise SystemExit(f"unknown faults: {missing}")
        faults = [known[i] for i in ids]
    return faults[:limit] if limit else faults


def cmd_run(a) -> int:
    from .harness import Lab, evaluate_fault
    results_root = Path(a.out).resolve()
    results_root.mkdir(parents=True, exist_ok=True)
    run_id = a.run_id or datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = results_root / run_id
    run_dir.mkdir(exist_ok=True)
    pi = run_dir / "per_incident.jsonl"
    rows = load_rows(pi)
    done = {r["fault_id"] for r in rows if r.get("scores") and r.get("llm") == a.llm}
    faults = select_faults(a.set, [x for x in a.faults.split(",") if x] if a.faults else None, a.limit)
    todo = [f for f in faults if f["fault_id"] not in done]
    print(f"run {run_id}: {len(faults)} faults, {len(done & {f['fault_id'] for f in faults})} already scored, {len(todo)} to run", flush=True)
    meta = {"run_id": run_id, "llm": a.llm, "set": a.set, "started": datetime.now().isoformat(timespec="seconds"),
            "timeout_s": a.timeout, "judge": a.llm == "groq" and not a.no_judge}
    lab = Lab(seed=a.seed) if todo else None
    if lab:
        print(f"baseline snapshot built in {lab.snapshot_s}s ({lab.baseline_cycles} healthy cycles)", flush=True)
    for i, f in enumerate(todo, 1):
        t0 = time.time()
        row = evaluate_fault(f, lab, run_dir, a.llm, a.timeout, use_judge=not a.no_judge)
        rows = [r for r in rows if r["fault_id"] != f["fault_id"]] + [row]
        with open(pi, "w", encoding="utf-8") as fh:  # rewrite: replaces retried faults, keeps resumed ones
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        s = row.get("scores") or {}
        print(f"[{i}/{len(todo)}] {f['fault_id']}: {row['status']} verdict={row.get('verdict')} domain={row.get('domain')} "
              f"correct={s.get('correct')} conf={row.get('confidence')} tok={row.get('tokens_in')}/{row.get('tokens_out')} "
              f"{time.time() - t0:.0f}s overhead={row.get('harness_overhead_s')}s {row.get('error', '')[:120]}", flush=True)
        write_outputs(run_dir, rows, meta, results_root)
    if not todo:
        write_outputs(run_dir, rows, meta, results_root)
    print(f"done: {run_dir}", flush=True)
    return 0


def cmd_report(a) -> int:
    results_root = Path(a.out).resolve()
    run_dir = results_root / a.run_id
    rows = load_rows(run_dir / "per_incident.jsonl")
    write_outputs(run_dir, rows, {"run_id": a.run_id, "llm": ",".join(sorted({r.get("llm", "") for r in rows}))}, results_root)
    print(f"rewrote {run_dir / 'report.md'}")
    return 0


def cmd_replay(a) -> int:
    from .replay import cmd_replay as run_replay
    return run_replay(a)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--set", choices=["dev", "holdout", "all"], default="dev")
    r.add_argument("--faults", default="")
    r.add_argument("--llm", choices=["groq", "fake"], default="groq")
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--out", default=str(DEFAULT_OUT))
    r.add_argument("--run-id", default=None, help="reuse an existing run id to resume (already scored faults are skipped)")
    r.add_argument("--timeout", type=int, default=1500, help="per-fault agent timeout, seconds")
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--no-judge", action="store_true")
    c = sub.add_parser("calibrate")
    c.add_argument("--out", default=str(DEFAULT_OUT))
    c.add_argument("--run-id", default=None)
    p = sub.add_parser("report")
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--run-id", required=True)
    q = sub.add_parser("replay", help="re-run the current verifier on a saved run's evidence and diagnose draft (no LLM)")
    q.add_argument("--out", default=str(DEFAULT_OUT))
    q.add_argument("--run-id", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "replay":
        return cmd_replay(a)
    if a.cmd == "run":
        return cmd_run(a)
    if a.cmd == "report":
        return cmd_report(a)
    print(f"wrote {calibrate_cmd(Path(a.out), a.run_id)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

