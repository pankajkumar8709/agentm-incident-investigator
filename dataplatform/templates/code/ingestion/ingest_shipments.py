"""Ingest shipment batches (and the hub dimension) into raw.shipments / raw.hubs."""
from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records

COLUMNS = ["shipment_id", "customer_id", "service_level", "origin_hub", "dest_hub", "weight_kg",
           "declared_value_usd", "zone", "created_at", "promised_at", "_ingested_at", "_batch_id"]


def run(ctx):
    files = pending_batches(ctx, "shipments")
    ingested_at = ctx.env.now_iso()
    rows = []
    for f in files:
        for n, r in read_records(f):
            try:
                rows.append([r["shipment_id"], r["customer_id"], r["service_level"], r["origin_hub"], r["dest_hub"],
                             float(r["weight_kg"]), float(r["declared_value_usd"]), int(r["zone"]),
                             r["created_at"], r["promised_at"], ingested_at, f.stem])
            except (KeyError, ValueError, TypeError) as e:
                raise IngestError(f"Invalid shipment record {f.name}:{n}: {type(e).__name__}: {e}") from e
    with ctx.wh.session(PRINCIPAL) as s:
        if s.query("SELECT count(*) FROM raw.hubs", resource="warehouse/raw.hubs")[0][0] == 0:
            hubs = ctx.read_json(ctx.env.paths.source_dir / "hubs.json", [])
            s.insert_rows("raw.hubs", ["hub_id", "name", "city", "country", "region", "capacity_per_hour", "lat", "lon",
                                       "_ingested_at"],
                          [[h["hub_id"], h["name"], h["city"], h["country"], h["region"], h["capacity_per_hour"],
                            h["lat"], h["lon"], ingested_at] for h in hubs])
        n = s.insert_rows("raw.shipments", COLUMNS, rows)
    mark_done(ctx, "shipments", files)
    ctx.tel.log("ingest", "INFO", f"Loaded {n} rows into raw.shipments from {len(files)} batch file(s)",
                run_id=ctx.run_id, task_id=ctx.task_id, rows=n, table="raw.shipments")
    ctx.tel.metric("events_ingested", n, table="raw.shipments", task=ctx.task_id)
    return n
