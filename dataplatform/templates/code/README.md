# FedEx logistics data pipeline

Daily (simulated) ELT for shipment and scan-event data.

- `ingestion/`  Python loaders into the `raw` dataset (run by the orchestrator)
- `models/`     SQL models (`staging`, `marts`) executed by the transform runner; `schema.yml` holds data tests
- `pipeline/`   DAG definition (`logistics_daily`)

Config (schedules, thresholds, connections, quotas) lives in the separate `config` repo.
