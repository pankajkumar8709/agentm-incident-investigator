"""gcp_service and auth_permissions faults (cloud layer: service status, quotas, IAM)."""
from __future__ import annotations

from ..core import Fault

SA_ING, SA_TR = "sa-ingest@fedex-sim.iam", "sa-transform@fedex-sim.iam"


def bq_outage(ctx, rng):
    ctx.service_status("bigquery", "UNAVAILABLE", "Elevated error rates in us-central. Investigating.")
    return dict(expected_severity="critical", root_cause_component="cloud.bigquery",
                root_cause_summary="The BigQuery service reports UNAVAILABLE (platform-side outage); every warehouse call fails and all tasks fail or are upstream_failed.",
                causal_chain=["BigQuery service status UNAVAILABLE", "Every task's warehouse call is rejected with UNAVAILABLE", "No data refreshed across raw, staging and marts"],
                key_evidence_hints=["audit events with status UNAVAILABLE across principals", "service_status.json bigquery UNAVAILABLE", "no code/config commits correlate"])


def quota_queries(ctx, rng):
    ctx.sub("config", "quotas.yaml", "limit: 600", "limit: 20", "Quota: right-size query budget after cost review", author=3)
    return dict(expected_severity="high", root_cause_component="config/quotas.yaml",
                root_cause_summary="A config commit lowered bigquery_queries_per_hour from 600 to 20; the pipeline exceeds it within a cycle and tasks fail with RESOURCE_EXHAUSTED.",
                causal_chain=["Commit lowers queries/hour quota to 20", "Pipeline issues ~100 queries per cycle", "RESOURCE_EXHAUSTED on later tasks", "quota alert and task failures"],
                key_evidence_hints=["config commit 'Quota: right-size query budget...' in quotas.yaml", "audit RESOURCE_EXHAUSTED", "quota_used_pct metric 100"])


def quota_rows_latent(ctx, rng):
    used = ctx.plat.cloud._usage()["bigquery_rows_inserted_per_day"][0]
    limit = used + 140
    ctx.sub("config", "quotas.yaml", "limit: 60000", f"limit: {limit}", "Quota: trim daily insert budget (cost review)", author=4, days_ago=6)
    return dict(expected_severity="high", root_cause_component="config/quotas.yaml",
                root_cause_summary=f"A config commit six days earlier lowered the daily rows-inserted quota to {limit}; it only bites now as usage reaches the limit, so loads fail with RESOURCE_EXHAUSTED.",
                causal_chain=["Quota commit dated days ago lowered rows/day limit", "Usage accumulates through the day", "Limit reached; ingest inserts fail with RESOURCE_EXHAUSTED", "Downstream tables stale"],
                key_evidence_hints=["git_log of config repo shows older quotas.yaml commit (author date ~6 days ago)", "audit RESOURCE_EXHAUSTED on bigquery.tables.insert", "quota_used_pct approaches 100 before failure"])


def revoke_ingest(ctx, rng):
    def f(iam):
        r = iam["service_accounts"][SA_ING]["roles"]
        r.remove("roles/bigquery.dataEditor")
    ctx.iam_edit(f)
    return dict(expected_severity="high", root_cause_component=SA_ING,
                root_cause_summary="roles/bigquery.dataEditor was removed from sa-ingest; inserts are denied with PERMISSION_DENIED and the ingest tasks fail.",
                causal_chain=["IAM binding for sa-ingest dataEditor removed", "bigquery.tables.insert denied", "ingest_shipments/ingest_scans fail; staging and marts stale"],
                key_evidence_hints=["audit PERMISSION_DENIED for sa-ingest bigquery.tables.insert", "iam.json sa-ingest roles lack roles/bigquery.dataEditor"])


def revoke_rates(ctx, rng):
    ctx.iam_edit(lambda iam: iam["service_accounts"][SA_ING]["roles"].remove("roles/partnerapi.rateReader"))
    return dict(expected_severity="medium", root_cause_component=SA_ING,
                root_cause_summary="roles/partnerapi.rateReader was removed from sa-ingest; ingest_rates is denied and the revenue mart keeps using an old rate card.",
                causal_chain=["rateReader role removed from sa-ingest", "partnerapi.rates.read denied", "ingest_rates fails; raw.rates stale"],
                key_evidence_hints=["audit PERMISSION_DENIED partnerapi.rates.read", "iam.json sa-ingest roles missing roles/partnerapi.rateReader"])


def revoke_transform_perm(ctx, rng):
    def f(iam):
        iam["roles"]["roles/bigquery.dataEditor"].remove("bigquery.tables.create")
    ctx.iam_edit(f)
    return dict(expected_severity="high", root_cause_component="cloud.iam",
                root_cause_summary="The custom role definition roles/bigquery.dataEditor lost bigquery.tables.create; sa-transform can no longer rebuild models, so staging and marts go stale while ingestion still succeeds.",
                causal_chain=["Role definition roles/bigquery.dataEditor lost bigquery.tables.create", "Transform tasks (CREATE OR REPLACE TABLE) are denied", "Raw loads still work; staging/marts stale"],
                key_evidence_hints=["audit PERMISSION_DENIED bigquery.tables.create for sa-transform", "iam.json roles map differs from earlier definition", "no code commits touch the models"])


FAULTS = [
    Fault("gcp_bq_outage", "gcp_service", "dev", "Pipeline failing across all tasks", bq_outage, "cloud", symptom="UNAVAILABLE audit events, task failures"),
    Fault("gcp_quota_queries", "gcp_service", "dev", "Quota alert and failing tasks", quota_queries, "cloud", symptom="RESOURCE_EXHAUSTED task failure"),
    Fault("ho_05", "gcp_service", "holdout", "Load tasks failing intermittently (scenario H05)", quota_rows_latent, "cloud",
          symptom="RESOURCE_EXHAUSTED after a few cycles", max_cycles=6),
    Fault("iam_revoke_ingest", "auth_permissions", "dev", "Ingestion denied", revoke_ingest, "cloud", symptom="PERMISSION_DENIED ingest failure"),
    Fault("iam_revoke_rates", "auth_permissions", "dev", "Rates refresh failing", revoke_rates, "cloud", symptom="PERMISSION_DENIED ingest_rates"),
    Fault("ho_06", "auth_permissions", "holdout", "Stale downstream tables (scenario H06)", revoke_transform_perm, "cloud",
          symptom="PERMISSION_DENIED tables.create in staging/mart tasks"),
]
