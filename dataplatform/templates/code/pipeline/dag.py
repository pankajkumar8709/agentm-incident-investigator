"""logistics_daily DAG definition (read by the orchestrator at start of every run)."""
DAG_ID = "logistics_daily"
INGEST_TASKS = ["ingest_shipments", "ingest_scans", "ingest_rates"]
FINAL_TASK = "dq_tests"
TASK_TIMEOUT_S = 120
