"""Manual real smoke (not collected by pytest): live API on :8000 -> inject a fault -> investigate with Groq -> stream.

Usage: python tests/api/smoke_real.py [fault_id] [--alert alr_0001] [--base http://127.0.0.1:8000]
"""
import json
import sys
import time

import httpx

base = "http://127.0.0.1:8000"
args = sys.argv[1:]
if "--base" in args:
    base = args[args.index("--base") + 1]
alert_id = args[args.index("--alert") + 1] if "--alert" in args else None
fault = next((a for a in args if not a.startswith("--") and a not in (base, alert_id)), None)

c = httpx.Client(base_url=base, timeout=30)
print("health:", {k: v for k, v in c.get("/platform/health").json()["nodes"].items() if v != "healthy"} or "all healthy")
if not alert_id:
    body = {"fault_id": fault} if fault else {"random": True, "split": "dev"}
    r = httpx.post(base + "/chaos/inject", json=body, timeout=300)
    print("inject:", r.status_code, r.json())
    ids = r.json().get("alert_ids") or []
    alert_id = ids[0] if ids else c.get("/alerts").json()[-1]["alert_id"]
print("alert:", c.get(f"/alerts/{alert_id}").json()["title"])
t0 = time.time()
iid = c.post("/incidents/run", json={"alert_id": alert_id}).json()["incident_id"]
print("incident:", iid, "returned in", round(time.time() - t0, 2), "s")
n = 0
with httpx.stream("GET", f"{base}/incidents/{iid}/stream", timeout=None) as r:
    for line in r.iter_lines():
        if not line.startswith("data:"):
            continue
        e = json.loads(line[5:])
        n += 1
        p = e["payload"]
        print(f"  {e['seq']:03d} {e['type']:<18} {p.get('tool') or p.get('node') or p.get('error') or ''}")
        if e["type"] in ("diagnosis_ready", "run_failed"):
            last = e
            break
wall = time.time() - t0
print("events:", n, "wall:", round(wall, 1), "s")
if last["type"] == "run_failed":
    print("FAILED:", last["payload"])
    sys.exit(1)
d = c.get(f"/incidents/{iid}").json()
u = c.get(f"/incidents/{iid}/usage").json()
print("verdict:", d["verdict"], "| class:", d["classification"]["domain"], "| severity:", d["classification"]["severity"])
print("root cause:", d["root_cause"]["summary"], "| component:", d["root_cause"]["component"],
      "| confidence:", d["root_cause"]["confidence"])
print("tokens:", u["tokens"]["total_in"], "in /", u["tokens"]["total_out"], "out | tool calls:", u["tool_calls"]["total"],
      "| agent wall:", u["wall_time_s"], "s | writes_blocked:", u["writes_blocked"])
print("safety:", c.get("/safety/stats").json())
