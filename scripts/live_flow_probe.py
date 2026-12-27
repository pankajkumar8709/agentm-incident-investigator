"""Drive a running stack (web/scripts/e2e-stack.ps1 up -Real) through one incident and print the approval package summary.

Usage: python scripts/live_flow_probe.py <fault_id> [--decide approve|reject|send_back]

Read-only toward the platform apart from the chaos injection that creates the incident. The decision (optional) only
records a human decision on the package; nothing is applied anywhere."""
from __future__ import annotations

import argparse
import sys
import time

import httpx

sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("fault_id")
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--decide", choices=["approve", "reject", "send_back"])
    ap.add_argument("--timeout", type=int, default=420)
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base, timeout=60)
    inj = c.post("/chaos/inject", json={"fault_id": a.fault_id, "seed": 1}).json()
    aid = inj["alert_ids"][0]
    inc = c.post("/incidents/run", json={"alert_id": aid}).json()["incident_id"]
    t0 = time.time()
    row = {"status": "running"}
    while time.time() - t0 < a.timeout:
        row = next(r for r in c.get("/incidents").json() if r["incident_id"] == inc)
        if row["status"] != "running":
            break
        time.sleep(4)
    print(f"{a.fault_id}: {inc} {row['status']} in {time.time() - t0:.0f}s", flush=True)
    r = c.get(f"/incidents/{inc}/package")
    if r.status_code != 200:
        print("no package:", r.status_code, r.text[:200])
        return 1
    p = r.json()
    rec, ds = p["recommendation"], p["diagnosis_summary"]
    print(f"diagnosis: {ds['verdict']} / {ds['domain']} / conf {ds['root_cause']['confidence']} | {ds['root_cause']['summary'][:170]}")
    print(f"package: {p['state']} kind={rec['kind']} tier={rec['risk_tier']} reversibility={rec['reversibility']} "
          f"conf={rec['confidence']} applied_changes={p['applied_changes']} approver={p['required_approver_role']}")
    for s in rec["steps"]:
        print(f"  step {s['n']} [{s['action_class']}] {s['target']['kind']}:{s['target']['ref']} verified={s['target']['exists_verified']}")
        print(f"     {s['proposed_change']}")
    print("  risks:", [x["description"][:90] for x in rec["risks"]])
    print("  rollback:", rec["rollback"]["steps"][:3])
    print("  post checks:", [(x["kind"], (x["query"] or "")[:90]) for x in rec["validation"]["post_checks"]])
    print("  impact downstream:", rec["impact"]["downstream"][:6])
    print("  notes:", rec["verifier_notes"][:3], "| rejected:", len(rec["rejected_claims"]))
    if rec["kind"] != "remediation":
        print("  missing:", [m[:110] for m in rec["missing_evidence"][:3]])
    if a.decide:
        d = c.post(f"/incidents/{inc}/decision", json={"decision": a.decide, "reviewer": "demo-reviewer", "comment": "probe"})
        print("decision:", d.status_code, d.json().get("state"))
    print("safety:", c.get("/safety/stats").json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
