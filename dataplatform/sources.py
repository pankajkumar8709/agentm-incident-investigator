"""Deterministic source-system event generators: hubs, shipments, scan events, rate cards.

Source batches are written as JSONL files under source/ (extension point for chaos: corrupt a batch).
"""
from __future__ import annotations

from datetime import timedelta

from .config import Env, append_jsonl, iso, parse_ts, read_json, write_json_atomic
from .logging_utils import Telemetry

HUBS = [
    ("MEM", "Memphis Superhub", "Memphis", "US", "NA", 48), ("IND", "Indianapolis Hub", "Indianapolis", "US", "NA", 30),
    ("OAK", "Oakland Hub", "Oakland", "US", "NA", 18), ("DFW", "Fort Worth Alliance", "Fort Worth", "US", "NA", 22),
    ("EWR", "Newark Hub", "Newark", "US", "NA", 24), ("ANC", "Anchorage Hub", "Anchorage", "US", "NA", 12),
    ("CDG", "Paris CDG Hub", "Paris", "FR", "EU", 26), ("CGN", "Cologne Hub", "Cologne", "DE", "EU", 20),
    ("CAN", "Guangzhou Hub", "Guangzhou", "CN", "APAC", 28), ("SIN", "Singapore Hub", "Singapore", "SG", "APAC", 16),
    ("NRT", "Tokyo Narita Hub", "Tokyo", "JP", "APAC", 14), ("DXB", "Dubai Hub", "Dubai", "AE", "MEA", 15),
]
REGION = {h[0]: h[4] for h in HUBS}
SERVICES = {  # level -> (promise hours, base rate per kg)
    "PRIORITY_OVERNIGHT": (14, 9.8), "STANDARD_OVERNIGHT": (22, 7.4),
    "EXPRESS_SAVER": (40, 5.1), "GROUND": (60, 2.9)}
NEW_SHIPMENTS_PER_CYCLE = 12
EXCEPTIONS = ["WEATHER_DELAY", "CUSTOMS_HOLD", "ADDRESS_ISSUE", "MECHANICAL_DELAY"]


def zone_for(origin: str, dest: str) -> int:
    if origin == dest:
        return 1
    return 2 if REGION[origin] == REGION[dest] else 3 + (abs(hash_str(origin + dest)) % 5)


def hash_str(s: str) -> int:  # stable across processes (unlike hash())
    h = 0
    for ch in s:
        h = (h * 131 + ord(ch)) % 1000003
    return h


def hubs_rows() -> list[dict]:
    return [{"hub_id": h[0], "name": h[1], "city": h[2], "country": h[3], "region": h[4],
             "capacity_per_hour": h[5] * 100, "lat": 0.0, "lon": 0.0} for h in HUBS]


def rate_card(env: Env) -> list[dict]:
    """Rates drift slowly with the simulated day; deterministic given seed."""
    now = env.now()
    day = now.timetuple().tm_yday
    rows = []
    for svc, (_, base) in SERVICES.items():
        for zone in range(1, 9):
            r = env.rng("rate", svc, zone, day)
            rows.append({"service_level": svc, "zone": zone,
                         "rate_per_kg": round(base * (1 + 0.18 * (zone - 1)) * (1 + r.uniform(-0.01, 0.01)), 3),
                         "fuel_surcharge_pct": round(8.5 + (day % 7) * 0.1, 2),
                         "effective_date": now.date().isoformat()})
    return rows


class SourceGenerator:
    def __init__(self, env: Env, tel: Telemetry):
        self.env, self.tel = env, tel
        self.state_path = env.paths.p("state", "source_state.json")

    def reset(self):
        write_json_atomic(self.state_path, {"next_shipment": 100000, "pending": []})
        d = self.env.paths.source_dir
        write_json_atomic(d / "hubs.json", hubs_rows())

    def _lifecycle(self, rng, sid, created, origin, dest, level):
        promise_h = SERVICES[level][0]
        late = rng.random() < 0.10
        stretch = rng.uniform(1.15, 1.6) if late else rng.uniform(0.55, 0.92)
        total = promise_h * stretch
        legs = [("PICKED_UP", 0.05, origin), ("ARRIVED_HUB", 0.25, origin), ("DEPARTED_HUB", 0.4, origin),
                ("ARRIVED_HUB", 0.65, dest), ("OUT_FOR_DELIVERY", 0.85, dest), ("DELIVERED", 1.0, dest)]
        evs = []
        for typ, frac, hub in legs:
            evs.append({"shipment_id": sid, "hub_id": hub, "event_type": typ,
                        "event_ts": iso(created + timedelta(hours=total * frac)),
                        "scan_source": rng.choice(["HANDHELD", "SORTER", "SORTER", "VEHICLE"]), "exception_code": None})
        if rng.random() < 0.07:
            evs.insert(3, {"shipment_id": sid, "hub_id": rng.choice([origin, dest]), "event_type": "EXCEPTION",
                           "event_ts": iso(created + timedelta(hours=total * 0.5)), "scan_source": "HANDHELD",
                           "exception_code": rng.choice(EXCEPTIONS)})
        return evs

    def generate_cycle(self, cycle: int, run_id: str, history_hours: float = 0) -> dict:
        """Create new shipments, release scan events due by now; write batch files."""
        now = self.env.now()
        rng = self.env.rng("gen", cycle)
        st = read_json(self.state_path) or {"next_shipment": 100000, "pending": []}
        hubs = [h[0] for h in HUBS]
        ships = []
        n_new = NEW_SHIPMENTS_PER_CYCLE + rng.randint(-2, 3)
        if history_hours:
            n_new = int(NEW_SHIPMENTS_PER_CYCLE * history_hours * 4)
        for _ in range(n_new):
            sid = f"FX{st['next_shipment']}"
            st["next_shipment"] += 1
            origin, dest = rng.sample(hubs, 2)
            level = rng.choices(list(SERVICES), weights=[2, 3, 3, 4])[0]
            created = now - timedelta(minutes=rng.uniform(0, 15 + history_hours * 60))
            ships.append({
                "shipment_id": sid, "customer_id": f"C{rng.randint(1000, 1400)}", "service_level": level,
                "origin_hub": origin, "dest_hub": dest, "weight_kg": round(rng.uniform(0.3, 45), 2),
                "declared_value_usd": round(rng.uniform(15, 2500), 2), "zone": zone_for(origin, dest),
                "created_at": iso(created), "promised_at": iso(created + timedelta(hours=SERVICES[level][0]))})
            for i, e in enumerate(self._lifecycle(rng, sid, created, origin, dest, level)):
                e["event_id"] = f"{sid}-{i:02d}"
                st["pending"].append(e)
        due = [e for e in st["pending"] if parse_ts(e["event_ts"]) <= now]
        st["pending"] = [e for e in st["pending"] if parse_ts(e["event_ts"]) > now]
        due.sort(key=lambda e: e["event_ts"])
        sdir = self.env.paths.source_dir
        (sdir / "scans").mkdir(parents=True, exist_ok=True)
        (sdir / "scans" / f"scans_{run_id}.jsonl").touch()
        for e in due:
            append_jsonl(sdir / "scans" / f"scans_{run_id}.jsonl", e)
        for s in ships:
            append_jsonl(sdir / "shipments" / f"shipments_{run_id}.jsonl", s)
        write_json_atomic(self.state_path, st)
        self.tel.log("source_gen", "INFO", f"Generated batch {run_id}: {len(ships)} shipments, {len(due)} scan events",
                     run_id=run_id, shipments=len(ships), scans=len(due), pending=len(st["pending"]))
        return {"shipments": len(ships), "scans": len(due)}
