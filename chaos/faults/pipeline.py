"""data_pipeline and data_quality faults: bad or corrupt source batches and warehouse data edits."""
from __future__ import annotations

from collections import defaultdict

from ..core import Fault
from ._util import batch_name, in_list, jsonl, scan_rows, shipment_rows


def corrupt_scan_batch(ctx, rng):
    rows = scan_rows(ctx, rng, 8)
    text = jsonl(rows[:-1]) + '{"event_id": "' + rows[-1]["event_id"] + '", "shipment_id": "FX94'  # truncated write
    ctx.add_batch(batch_name(ctx, "scans", rng), text, "raw.scan_events")
    return dict(expected_severity="high", root_cause_component="source/scans",
                root_cause_summary="An upstream scan export wrote a truncated JSON line into a source batch; ingest_scans cannot parse it and fails every cycle until the batch is removed.",
                causal_chain=["Upstream scan exporter wrote a partial batch file", "ingest_scans raises Malformed JSON on that file",
                              "Offsets are not advanced so the failure repeats", "stg_scan_events and downstream marts are upstream_failed"],
                key_evidence_hints=["ingest_scans task error 'Malformed JSON' in task_runs / ingest.jsonl", "batch file source/scans/scans_run_9*.jsonl with a truncated last line"])


def bad_weight_shipment_batch(ctx, rng):
    rows = shipment_rows(ctx, rng, 10)
    rows[4]["weight_kg"] = "N/A"
    ctx.add_batch(batch_name(ctx, "shipments", rng), jsonl(rows), "raw.shipments")
    return dict(expected_severity="high", root_cause_component="source/shipments",
                root_cause_summary="A source shipment batch contains a non-numeric weight_kg value ('N/A'); ingest_shipments aborts the whole load and staging/marts go stale.",
                causal_chain=["Source system exported weight_kg='N/A' for one shipment", "ingest_shipments float() conversion fails",
                              "Load aborts, offsets not advanced", "stg_shipments and marts upstream_failed"],
                key_evidence_hints=["Invalid shipment record ... ValueError could not convert string to float: 'N/A'", "source/shipments/shipments_run_9*.jsonl"])


def null_service_level(ctx, rng):
    rows = shipment_rows(ctx, rng, 90)
    for r in rows:
        r["service_level"] = None
    ctx.add_batch(batch_name(ctx, "shipments", rng), jsonl(rows), "raw.shipments")
    return dict(expected_severity="high", root_cause_component="source/shipments",
                root_cause_summary="A source batch carries 90 shipments with a null service_level; raw loads accept it but staging not_null tests fail and revenue joins silently drop those rows.",
                causal_chain=["Source system emitted shipments without service_level", "raw.shipments accepts the nulls",
                              "staging.shipments not_null test fails in dq_tests", "mart_revenue_daily inner join drops the rows"],
                key_evidence_hints=["dq_tests failure on staging.shipments.service_level", "dq_null_rate metric above threshold", "raw.shipments rows with NULL service_level in one _batch_id"])


def bad_event_types(ctx, rng):
    rows = scan_rows(ctx, rng, 70, event_type="scan_ok")
    ctx.add_batch(batch_name(ctx, "scans", rng), jsonl(rows), "raw.scan_events")
    return dict(expected_severity="medium", root_cause_component="raw.scan_events",
                root_cause_summary="A scanner firmware batch uses an undocumented lowercase event_type ('scan_ok'); the accepted_values data test fails in dq_tests while ingest itself succeeds.",
                causal_chain=["Scanner firmware emitted new event_type value", "Rows load into raw.scan_events unchanged",
                              "accepted_values test on staging.scan_events fails", "dq_tests task fails"],
                key_evidence_hints=["dq_tests error mentioning accepted_values / event_type", "raw.scan_events rows with event_type='scan_ok' sharing one _batch_id"])


def null_hub_update(ctx, rng):
    ids = [r[0] for r in ctx.query("SELECT event_id FROM raw.scan_events ORDER BY _ingested_at DESC LIMIT 200")]
    vals = ctx.query(f"SELECT event_id, hub_id FROM raw.scan_events WHERE event_id IN ({in_list(ids)})")
    by_hub = defaultdict(list)
    for eid, hub in vals:
        by_hub[hub].append(eid)
    undo = [f"UPDATE raw.scan_events SET hub_id={'NULL' if h is None else repr(h)} WHERE event_id IN ({in_list(v)})" for h, v in by_hub.items()]
    ctx.sql(f"UPDATE raw.scan_events SET hub_id = NULL WHERE event_id IN ({in_list(ids)})", undo)
    ctx.log("ingest", "INFO", "Backfill job reconcile_scan_hubs finished: 200 rows updated in raw.scan_events", table="raw.scan_events")
    return dict(expected_severity="high", root_cause_component="raw.scan_events",
                root_cause_summary="A manual UPDATE on raw.scan_events nulled hub_id for 200 recent rows; staging not_null checks fail and hub throughput under-counts.",
                causal_chain=["Out-of-band UPDATE on raw.scan_events set hub_id NULL", "staging.scan_events inherits nulls",
                              "dq_tests not_null(hub_id) fails", "mart_hub_throughput under-reports"],
                key_evidence_hints=["dq_tests not_null failure on staging.scan_events.hub_id", "no code/config commit explains it; raw rows from older batches have NULL hub_id", "audit event bigquery.tables.updateData"])


FAULTS = [
    Fault("dp_corrupt_scan_batch", "data_pipeline", "dev", "Scan ingestion failing", corrupt_scan_batch, "pipeline",
          symptom="task_failure ingest_scans (Malformed JSON)"),
    Fault("ho_01", "data_pipeline", "holdout", "Ingestion task failing (scenario H01)", bad_weight_shipment_batch, "pipeline",
          symptom="task_failure ingest_shipments (ValueError)"),
    Fault("dq_null_service_level", "data_quality", "dev", "Data quality alert on shipments", null_service_level, "pipeline",
          symptom="dq_tests failure + dq_null_rate alert", max_cycles=3),
    Fault("dq_bad_event_types", "data_quality", "dev", "Data test failing", bad_event_types, "pipeline",
          symptom="dq_tests failure (accepted_values)"),
    Fault("ho_02", "data_quality", "holdout", "Data test failing (scenario H02)", null_hub_update, "pipeline",
          symptom="dq_tests failure (not_null hub_id)"),
]

