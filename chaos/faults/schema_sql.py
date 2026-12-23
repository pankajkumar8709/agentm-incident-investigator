"""schema_contract and sql_transformation faults."""
from __future__ import annotations

from ..core import Fault


def rename_column(ctx, rng):
    ctx.sql("ALTER TABLE raw.scan_events RENAME COLUMN event_type TO event_kind",
            ["ALTER TABLE raw.scan_events RENAME COLUMN event_kind TO event_type"])
    ctx.log("ingest", "INFO", "Applied schema migration 2026_scan_events_event_kind to raw.scan_events", table="raw.scan_events")
    return dict(expected_severity="high", root_cause_component="raw.scan_events",
                root_cause_summary="raw.scan_events.event_type was renamed to event_kind in the warehouse; ingest_scans inserts by column name and fails, staging and marts go stale.",
                causal_chain=["ALTER TABLE raw.scan_events RENAME COLUMN event_type TO event_kind", "ingest_scans INSERT references event_type and fails (Binder Error)",
                              "stg_scan_events and mart_hub_throughput stop refreshing"],
                key_evidence_hints=["Binder Error / column event_type not found in ingest_scans error", "describe_schema shows event_kind instead of event_type", "no git commit explains the change"])


def partner_schema_drift(ctx, rng):
    ctx.yaml_set("partner_api.yaml", {"mode": "schema_drift"}, "partner_api: switch sandbox profile to v2 payload preview", author=3)
    return dict(expected_severity="medium", root_cause_component="partner_api",
                root_cause_summary="The partner rates API now returns a changed payload (rate_per_kg renamed); ingest_rates validation fails with a schema mismatch while other ingestion keeps working.",
                causal_chain=["Partner API payload contract changed (field rename)", "ingest_rates rejects payload: expected field rate_per_kg",
                              "raw.rates not refreshed; mart_revenue_daily uses stale rates"],
                key_evidence_hints=["ingest_rates error 'Partner payload schema mismatch: expected field rate_per_kg'", "config commit to partner_api.yaml mode: schema_drift", "api_error_rate stays low (HTTP 200s)"])


def sql_typo(ctx, rng):
    ctx.sub("code", "models/marts/mart_delivery_sla.sql", "s.service_level", "s.service_levl", "refactor: tidy sla mart column aliases", author=2)
    return dict(expected_severity="high", root_cause_component="marts.delivery_sla",
                root_cause_summary="A refactor commit to mart_delivery_sla.sql misspelled service_level; the model fails with a Binder Error and the SLA mart stops refreshing.",
                causal_chain=["Commit edits models/marts/mart_delivery_sla.sql (column typo)", "mart_delivery_sla fails with Binder Error", "dq_tests upstream_failed; delivery SLA data goes stale"],
                key_evidence_hints=["git commit 'refactor: tidy sla mart column aliases' touching mart_delivery_sla.sql", "Binder Error: column service_levl not found in transform.jsonl"])


def sql_bad_cast(ctx, rng):
    ctx.sub("code", "models/staging/stg_shipments.sql", "    service_level,\n", "    CAST(service_level AS INTEGER) AS service_level,\n",
            "stg_shipments: store service level as numeric code", author=1)
    return dict(expected_severity="high", root_cause_component="staging.shipments",
                root_cause_summary="A staging model change casts the textual service_level to INTEGER; the Conversion Error fails stg_shipments and every shipment-based mart behind it.",
                causal_chain=["Commit changes stg_shipments.sql to CAST(service_level AS INTEGER)", "stg_shipments raises Conversion Error on 'GROUND' etc.",
                              "mart_delivery_sla and mart_revenue_daily are upstream_failed"],
                key_evidence_hints=["git commit 'stg_shipments: store service level as numeric code'", "Conversion Error: Could not convert string to INT32 in transform.jsonl"])


def sql_overfilter(ctx, rng):
    ctx.sub("code", "models/staging/stg_shipments.sql", "WHERE rn = 1", "WHERE rn = 1 AND weight_kg >= 20",
            "stg_shipments: drop parcel-sized rows to cut warehouse scan cost", author=3)
    return dict(expected_severity="medium", root_cause_component="staging.shipments",
                root_cause_summary="A cost-saving commit filters stg_shipments to weight_kg >= 20; staging and mart row counts collapse with no task failure.",
                causal_chain=["Commit adds weight_kg >= 20 filter to stg_shipments.sql", "staging.shipments loses about half its rows", "mart_delivery_sla / mart_revenue_daily shrink; row_count alert"],
                key_evidence_hints=["git diff of stg_shipments.sql adding a WHERE filter", "row_count drop on staging.shipments with all tasks successful"])


FAULTS = [
    Fault("schema_rename_column", "schema_contract", "dev", "Scan pipeline error after warehouse change", rename_column, "schema",
          symptom="task_failure ingest_scans (Binder Error)"),
    Fault("ho_03", "schema_contract", "holdout", "Rates ingestion failing (scenario H03)", partner_schema_drift, "schema",
          symptom="task_failure ingest_rates (schema mismatch)"),
    Fault("sql_typo_column", "sql_transformation", "dev", "Mart model failing", sql_typo, "sql", symptom="task_failure mart_delivery_sla (Binder Error)"),
    Fault("ho_04", "sql_transformation", "holdout", "Staging model failing (scenario H04)", sql_bad_cast, "sql", symptom="task_failure stg_shipments (Conversion Error)"),
    Fault("sql_overfilter", "sql_transformation", "dev", "Row count anomaly", sql_overfilter, "sql", symptom="row_count alert, no failure"),
]
