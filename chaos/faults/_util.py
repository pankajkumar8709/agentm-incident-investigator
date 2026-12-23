"""Helpers shared by fault modules."""
from __future__ import annotations

import json
from datetime import timedelta

from dataplatform.sources import HUBS, SERVICES, zone_for


def batch_name(ctx, kind: str, rng) -> str:
    return str(ctx.env.paths.source_dir / kind / f"{kind}_run_9{rng.randint(100, 999)}.jsonl")


def shipment_rows(ctx, rng, n: int, prefix: str = "FX9") -> list[dict]:
    hubs = [h[0] for h in HUBS]
    now = ctx.env.now()
    out = []
    for i in range(n):
        o, d = rng.sample(hubs, 2)
        lvl = rng.choice(list(SERVICES))
        created = now - timedelta(minutes=rng.uniform(1, 20))
        out.append({"shipment_id": f"{prefix}{rng.randint(10**6, 10**7 - 1)}", "customer_id": f"C{rng.randint(1000, 1400)}",
                    "service_level": lvl, "origin_hub": o, "dest_hub": d, "weight_kg": round(rng.uniform(0.3, 45), 2),
                    "declared_value_usd": round(rng.uniform(15, 2500), 2), "zone": zone_for(o, d),
                    "created_at": created.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "promised_at": (created + timedelta(hours=SERVICES[lvl][0])).strftime("%Y-%m-%dT%H:%M:%S.000Z")})
    return out


def scan_rows(ctx, rng, n: int, event_type: str = "ARRIVED_HUB") -> list[dict]:
    hubs = [h[0] for h in HUBS]
    now = ctx.env.now()
    return [{"event_id": f"FX9{rng.randint(10**6, 10**7 - 1)}-{i:02d}", "shipment_id": f"FX9{rng.randint(10**6, 10**7 - 1)}",
             "hub_id": rng.choice(hubs), "event_type": event_type,
             "event_ts": (now - timedelta(minutes=rng.uniform(0, 14))).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
             "scan_source": "SORTER", "exception_code": None} for i in range(n)]


def jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(r) + "\n" for r in rows)


def in_list(vals) -> str:
    return ",".join("'" + str(v).replace("'", "''") + "'" for v in vals)
