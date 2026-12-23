"""CLI: python -m chaos list|inject|clear|random"""
from __future__ import annotations

import argparse
import json
import sys

from . import api


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chaos")
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list"); l.add_argument("--split", choices=["dev", "holdout"])
    i = sub.add_parser("inject"); i.add_argument("fault_id"); i.add_argument("--seed", type=int, default=0)
    i.add_argument("--split", choices=["dev", "holdout"]); i.add_argument("--cycles", type=int)
    c = sub.add_parser("clear"); c.add_argument("incident_id")
    r = sub.add_parser("random"); r.add_argument("--split", choices=["dev", "holdout"]); r.add_argument("--seed", type=int)
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for f in api.list_faults(a.split):
            print(f"{f['fault_id']:26} {f['split']:8} {f['failure_class']:20} {f['title']}")
    elif a.cmd == "inject":
        res = api.inject_full(a.fault_id, a.seed, cycles=a.cycles)
        print(json.dumps(res))
    elif a.cmd == "clear":
        res = api.clear(a.incident_id)
        print(json.dumps(res))
        return 0 if res["healthy"] else 1
    elif a.cmd == "random":
        fid = api.random_fault(a.split, a.seed)
        print(json.dumps(api.inject_full(fid, a.seed or 0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
