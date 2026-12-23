"""CLI: python -m agent investigate --alert-id alr_0001 [--out runs/] [--no-stream]"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from rich.console import Console

from .runner import run_investigation


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent", description="Read-only incident investigation agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("investigate", help="investigate one alert")
    g = inv.add_mutually_exclusive_group(required=True)
    g.add_argument("--alert-id")
    g.add_argument("--alert-file", help="JSON file containing one alert object")
    inv.add_argument("--out", default="runs")
    inv.add_argument("--platform-dir", default=None, help="defaults to $PLATFORM_DATA_DIR or ./platform_data")
    inv.add_argument("--no-stream", action="store_true", help="do not print live events")
    inv.add_argument("--llm", choices=["groq", "fake"], default=None, help="override llm.provider")
    inv.add_argument("--incident-id", default=None)
    sub.add_parser("playbooks", help="list registered playbooks")
    a = ap.parse_args(argv)
    con = Console(stderr=True)

    if a.cmd == "playbooks":
        from .playbooks import PlaybookRegistry
        for c, pb in PlaybookRegistry().playbooks.items():
            print(f"{c:20s} {pb.title}")
        return 0

    alert = a.alert_id
    if a.alert_file:
        alert = json.loads(Path(a.alert_file).read_text(encoding="utf-8"))

    def emit(ev):
        if a.no_stream:
            return
        p = ev.payload
        brief = p.get("tool") or p.get("node") or ""
        extra = ""
        if ev.type == "tool_result":
            extra = f" {p.get('evidence_id')} {str(p.get('summary', ''))[:90]}"
        elif ev.type == "hypothesis_updated":
            extra = f" {p.get('id')} {p.get('status')} {p.get('confidence')}: {str(p.get('statement', ''))[:70]}"
        elif ev.type == "security_flag":
            extra = f" {p.get('type')} @ {p.get('where')}"
        elif ev.type == "verifier_result":
            extra = f" passed={p.get('passed')} conf={p.get('confidence')} rejected={len(p.get('rejected_claims', []))}"
        con.print(f"[dim]{ev.seq:03d}[/dim] [cyan]{ev.type}[/cyan] {brief}{extra}", highlight=False, markup=True)

    overrides = {"llm": {"provider": a.llm}} if a.llm else None
    diag = run_investigation(alert, a.platform_dir, emit=emit, out_dir=a.out, overrides=overrides, incident_id=a.incident_id)
    rc = diag.root_cause
    print(f"incident {diag.incident_id}: verdict={diag.verdict} domain={diag.classification.domain} "
          f"severity={diag.classification.severity} confidence={rc.confidence:.2f}")
    print(f"root cause: {rc.summary}")
    print(f"outputs: {Path(a.out) / diag.incident_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
