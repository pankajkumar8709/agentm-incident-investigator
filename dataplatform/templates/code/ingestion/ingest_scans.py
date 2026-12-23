"""Ingest scan-event batches into raw.scan_events."""
from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records

COLUMNS = ["event_id", "shipment_id", "hub_id", "event_type", "event_ts", "scan_source", "exception_code",
           "_ingested_at", "_batch_id"]


def run(ctx):
    files = pending_batches(ctx, "scans")
    ingested_at = ctx.env.now_iso()
    rows = []
    for f in files:
        for n, r in read_records(f):
            try:
                rows.append([r["event_id"], r["shipment_id"], r["hub_id"], r["event_type"], r["event_ts"],
                             r.get("scan_source"), r.get("exception_code"), ingested_at, f.stem])
            except KeyError as e:
                raise IngestError(f"Invalid scan record {f.name}:{n}: missing field {e}") from e
    with ctx.wh.session(PRINCIPAL) as s:
        n = s.insert_rows("raw.scan_events", COLUMNS, rows)
    mark_done(ctx, "scans", files)
    ctx.tel.log("ingest", "INFO", f"Loaded {n} rows into raw.scan_events from {len(files)} batch file(s)",
                run_id=ctx.run_id, task_id=ctx.task_id, rows=n, table="raw.scan_events")
    ctx.tel.metric("events_ingested", n, table="raw.scan_events", task=ctx.task_id)
    return n
