"""DuckDB warehouse (stands in for BigQuery): schemas raw, staging, marts. IAM/quota enforced via Cloud."""
from __future__ import annotations

import time
from contextlib import contextmanager

import duckdb

from .cloud import Cloud
from .config import Env

RAW_DDL = {
    "shipments": """shipment_id VARCHAR, customer_id VARCHAR, service_level VARCHAR, origin_hub VARCHAR, dest_hub VARCHAR,
        weight_kg DOUBLE, declared_value_usd DOUBLE, zone INTEGER, created_at VARCHAR, promised_at VARCHAR,
        _ingested_at VARCHAR, _batch_id VARCHAR""",
    "scan_events": """event_id VARCHAR, shipment_id VARCHAR, hub_id VARCHAR, event_type VARCHAR, event_ts VARCHAR,
        scan_source VARCHAR, exception_code VARCHAR, _ingested_at VARCHAR, _batch_id VARCHAR""",
    "hubs": """hub_id VARCHAR, name VARCHAR, city VARCHAR, country VARCHAR, region VARCHAR, capacity_per_hour INTEGER,
        lat DOUBLE, lon DOUBLE, _ingested_at VARCHAR""",
    "rates": """service_level VARCHAR, zone INTEGER, rate_per_kg DOUBLE, fuel_surcharge_pct DOUBLE,
        effective_date VARCHAR, _ingested_at VARCHAR""",
}
SCHEMAS = ("raw", "staging", "marts")


class Session:
    """One principal's connection. Every operation is authorised by Cloud.check (audit + quota)."""

    def __init__(self, con, cloud: Cloud, principal: str):
        self.con, self.cloud, self.principal = con, cloud, principal

    def query(self, sql: str, params=None, resource: str = "warehouse", permission="bigquery.tables.getData") -> list[tuple]:
        self.cloud.check(self.principal, "bigquery.jobs.create", resource, quota="bigquery_queries_per_hour")
        self.cloud.check(self.principal, permission, resource)
        return self.con.execute(sql, params or []).fetchall()

    def execute(self, sql: str, resource: str = "warehouse", permission="bigquery.tables.updateData") -> None:
        self.cloud.check(self.principal, "bigquery.jobs.create", resource, quota="bigquery_queries_per_hour")
        self.cloud.check(self.principal, permission, resource)
        self.con.execute(sql)

    def insert_rows(self, table: str, columns: list[str], rows: list[list]) -> int:
        """Insert by explicit column names (so a renamed column fails like a real load)."""
        if not rows:
            return 0
        self.cloud.check(self.principal, "bigquery.tables.insert", f"warehouse/{table}",
                         quota="bigquery_rows_inserted_per_day", units=len(rows))
        ph = ",".join("?" * len(columns))
        self.con.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({ph})", rows)
        return len(rows)

    def columns(self, table: str) -> list[str]:
        sch, name = table.split(".")
        return [r[0] for r in self.con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema=? AND table_name=? ORDER BY ordinal_position",
            [sch, name]).fetchall()]


class Warehouse:
    def __init__(self, env: Env, cloud: Cloud):
        self.env, self.cloud = env, cloud
        self.path = env.paths.duckdb

    def reset(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for suffix in ("", ".wal"):
            f = self.path.with_name(self.path.name + suffix)
            if f.exists():
                f.unlink()
        con = duckdb.connect(str(self.path))
        for s in SCHEMAS:
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {s}")
        for t, ddl in RAW_DDL.items():
            con.execute(f"CREATE TABLE raw.{t} ({ddl})")
        con.close()

    @contextmanager
    def session(self, principal: str, retries: int = 40):
        """Short-lived connection (DuckDB allows one writer process). Retries if another process holds the file."""
        con = None
        for i in range(retries):
            try:
                con = duckdb.connect(str(self.path))
                break
            except duckdb.IOException:
                time.sleep(0.25)
        if con is None:
            raise RuntimeError("warehouse is locked by another process")
        try:
            yield Session(con, self.cloud, principal)
        finally:
            con.close()

    def raw_connection(self, read_only: bool = True):
        """Unaudited direct connection for platform internals (health, tests)."""
        return duckdb.connect(str(self.path), read_only=read_only)
