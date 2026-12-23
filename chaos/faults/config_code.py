"""infra_config, api_dependency and app_code_defect faults (real commits to the config / code repos)."""
from __future__ import annotations

from ..core import Fault

OLD_TOKEN = "fxp_live_FAKE_9f3a1c7d2b"


def token_rotated(ctx, rng):
    ctx.sub("config", "connections.yaml", f"token: {OLD_TOKEN}", "token: fxp_live_FAKE_rot_5e21c0aa", "connections: rotate partner credential (SEC-412)", author=4)
    return dict(expected_severity="medium", root_cause_component="config/connections.yaml",
                root_cause_summary="A config commit rotated the partner bearer token in connections.yaml, but the partner still accepts only the old token; ingest_rates gets HTTP 401.",
                causal_chain=["connections.yaml partner token changed", "Partner API rejects the new bearer token (401)", "ingest_rates fails; raw.rates not refreshed"],
                key_evidence_hints=["ingest_rates error 'Partner API error 401'", "config commit 'connections: rotate partner credential (SEC-412)'", "partner_api.jsonl 401 entries"])


def client_timeout(ctx, rng):
    ctx.sub("config", "connections.yaml", "timeout_s: 5", "timeout_s: 0.01", "connections: tighten partner client timeout", author=0)
    return dict(expected_severity="medium", root_cause_component="config/connections.yaml",
                root_cause_summary="A config commit cut the partner client timeout to 10 ms; every call to the partner API times out and ingest_rates fails although the API is healthy.",
                causal_chain=["connections.yaml timeout_s lowered to 0.01", "Partner API calls exceed 10 ms", "ingest_rates raises Partner API unreachable (timeout)"],
                key_evidence_hints=["ingest_rates error 'Partner API unreachable: ...Timeout'", "config commit 'connections: tighten partner client timeout'", "partner_api.jsonl shows 200 responses"])


def _partner(mode: str, msg: str, extra: dict | None = None):
    def apply(ctx, rng, mode=mode, msg=msg):
        ctx.yaml_set("partner_api.yaml", {"mode": mode, **(extra or {})}, msg, author=3)
        code = {"rate_limited": "429", "server_error": "500", "slow": "timeouts"}[mode]
        return dict(expected_severity="high" if mode == "server_error" else "medium", root_cause_component="partner_api",
                    root_cause_summary=f"The partner rates API is in a degraded mode ({mode}); ingest_rates fails with {code} while the rest of the pipeline is healthy.",
                    causal_chain=[f"Partner API behaviour changed ({mode})", "ingest_rates calls fail or time out", "raw.rates not refreshed; revenue mart uses stale rates"],
                    key_evidence_hints=[f"ingest_rates error referencing {code}", "api_error_rate / api_429_count metrics", "partner_api.yaml mode commit (sandbox settings)"])
    return apply


def scan_field_rename(ctx, rng):
    ctx.sub("code", "ingestion/ingest_scans.py", 'r["event_type"]', 'r["event_kind"]', "ingest_scans: normalize event field name", author=1)
    return dict(expected_severity="high", root_cause_component="ingestion/ingest_scans.py",
                root_cause_summary="A code commit changed ingest_scans to read a nonexistent field event_kind; every scan record is rejected as invalid.",
                causal_chain=["Commit changes r['event_type'] to r['event_kind'] in ingest_scans.py", "KeyError on every record -> IngestError missing field", "Scan staging/marts stale"],
                key_evidence_hints=["error 'Invalid scan record ... missing field event_kind'", "git diff of ingestion/ingest_scans.py", "source batches still contain event_type"])


def naive_datetime(ctx, rng):
    text = ctx.read("code", "ingestion/ingest_shipments.py")
    text = text.replace("from ingestion.common import", "from datetime import datetime\nfrom ingestion.common import", 1)
    text = text.replace('                rows.append([r["shipment_id"]',
                        '                lag_s = (datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) - datetime.now()).total_seconds()\n'
                        '                rows.append([r["shipment_id"]', 1)
    ctx.commit("code", "ingestion/ingest_shipments.py", text, "ingest_shipments: compute ingest lag per record", author=2)
    return dict(expected_severity="high", root_cause_component="ingestion/ingest_shipments.py",
                root_cause_summary="A code commit mixes a timezone-aware parsed timestamp with naive datetime.now(); the TypeError is wrapped as 'Invalid shipment record' so it looks like bad data but all records fail.",
                causal_chain=["Commit adds lag computation with naive datetime.now()", "TypeError can't subtract offset-naive and offset-aware datetimes", "Wrapped as Invalid shipment record; ingest_shipments fails for every batch"],
                key_evidence_hints=["error 'Invalid shipment record ... TypeError: can't subtract offset-naive and offset-aware datetimes'", "git diff of ingestion/ingest_shipments.py", "source batches are valid"])


FAULTS = [
    Fault("cfg_token_rotated", "infra_config", "dev", "Rates ingestion rejected", token_rotated, "config", symptom="task_failure ingest_rates (401)"),
    Fault("ho_07", "infra_config", "holdout", "External call failures (scenario H07)", client_timeout, "config", symptom="task_failure ingest_rates (timeout)"),
    Fault("api_rate_limited", "api_dependency", "dev", "Rates ingestion throttled",
          _partner("rate_limited", "partner_api: align sandbox throttling with contract limits"), "config", symptom="task_failure ingest_rates (429) + api_429_count"),
    Fault("ho_08", "api_dependency", "holdout", "Rates ingestion error (scenario H08)",
          _partner("server_error", "partner_api: sandbox profile refresh"), "config", symptom="task_failure ingest_rates (500)"),
    Fault("ho_09", "api_dependency", "holdout", "Slow external dependency (scenario H09)",
          _partner("slow", "partner_api: enable latency profile for load test", {"latency_ms": 250}), "config", symptom="task_failure ingest_rates (timeout)"),
    Fault("code_scan_field_rename", "app_code_defect", "dev", "Scan ingestion rejecting records", scan_field_rename, "code", symptom="task_failure ingest_scans (missing field)"),
    Fault("ho_10", "app_code_defect", "holdout", "Shipment load rejecting records (scenario H10)", naive_datetime, "code", symptom="task_failure ingest_shipments (TypeError)"),
]
