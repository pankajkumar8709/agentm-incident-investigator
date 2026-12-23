"""CLI: python -m dataplatform {up,down,status,reset,run-once}"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time

from .config import DEFAULT_CYCLE_SECONDS, STEP_SECONDS
from .runtime import Platform


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running_pid(p: Platform) -> int | None:
    f = p.env.paths.p("state", "platform.pid")
    try:
        pid = int(f.read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if pid_alive(pid) else None


def cmd_up(args) -> int:
    p = Platform(seed=args.seed)
    if (pid := running_pid(p)):
        print(f"platform already running (pid {pid})")
        return 1
    if not p.initialized:
        print("initializing platform (git repos, warehouse, bootstrap cycle)...", flush=True)
        p.reset(args.seed)
    p.env.clock.set_accel(STEP_SECONDS / args.cycle_seconds)
    pidf, stopf = p.env.paths.p("state", "platform.pid"), p.env.paths.p("state", "stop.flag")
    stopf.unlink(missing_ok=True)
    pidf.write_text(str(os.getpid()))
    stop = {"flag": False}

    def handler(*_):
        stop["flag"] = True
    for sig in (signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGBREAK", signal.SIGTERM)):
        signal.signal(sig, handler)
    print(f"platform up: data_dir={p.env.paths.root} cycle={args.cycle_seconds}s (Ctrl+C or `down` to stop)", flush=True)
    try:
        while not stop["flag"] and not stopf.exists():
            t0 = time.time()
            try:
                r = p.run_cycle()
                print(f"[{p.env.now_iso()}] {r['run_id']} {r['state']} alerts={r['alerts']}", flush=True)
            except Exception as e:  # keep the platform alive whatever chaos does
                p.tel.log("orchestrator", "ERROR", f"cycle crashed: {type(e).__name__}: {e}", error_type=type(e).__name__)
                print(f"cycle error: {type(e).__name__}: {e}", flush=True)
            while time.time() - t0 < args.cycle_seconds and not stop["flag"] and not stopf.exists():
                time.sleep(0.2)
    finally:
        p.stop_api()
        pidf.unlink(missing_ok=True)
        stopf.unlink(missing_ok=True)
        print("platform stopped", flush=True)
    return 0


def cmd_down(args) -> int:
    p = Platform()
    pid = running_pid(p)
    if not pid:
        print("platform not running")
        return 0
    p.env.paths.p("state", "stop.flag").write_text("stop")
    for _ in range(100):
        if not pid_alive(pid):
            print("platform stopped")
            return 0
        time.sleep(0.2)
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True) if os.name == "nt" else os.kill(pid, signal.SIGKILL)
    p.env.paths.p("state", "platform.pid").unlink(missing_ok=True)
    print("platform killed")
    return 0


def cmd_status(args) -> int:
    p = Platform()
    st = p.status()
    st["running_pid"] = running_pid(p)
    print(json.dumps(st, indent=2))
    return 0


def cmd_reset(args) -> int:
    p = Platform()
    if running_pid(p):
        print("platform is running; run `down` first")
        return 1
    p.reset(args.seed)
    print(f"platform reset (seed={args.seed})")
    return 0


def cmd_run_once(args) -> int:
    p = Platform(seed=args.seed)
    if running_pid(p):
        print("platform is running; run-once refused")
        return 1
    if not p.initialized:
        p.reset(args.seed)
    try:
        r = p.run_cycle(advance_seconds=STEP_SECONDS)
    finally:
        p.stop_api()
    print(json.dumps({k: r[k] for k in ("run_id", "state", "alerts", "generated")}))
    return 0 if r["state"] == "success" else 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="dataplatform")
    sub = ap.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("up")
    up.add_argument("--seed", type=int, default=None)
    up.add_argument("--cycle-seconds", type=float, default=DEFAULT_CYCLE_SECONDS)
    sub.add_parser("down")
    sub.add_parser("status")
    rs = sub.add_parser("reset")
    rs.add_argument("--seed", type=int, default=None)
    ro = sub.add_parser("run-once")
    ro.add_argument("--seed", type=int, default=None)
    args = ap.parse_args(argv)
    return {"up": cmd_up, "down": cmd_down, "status": cmd_status, "reset": cmd_reset, "run-once": cmd_run_once}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
