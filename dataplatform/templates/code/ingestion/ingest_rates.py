"""Pull the partner rate card over HTTP (bearer auth, retry on 429) and replace raw.rates."""
import time

import httpx

from ingestion.common import PRINCIPAL, IngestError

COLUMNS = ["service_level", "zone", "rate_per_kg", "fuel_surcharge_pct", "effective_date", "_ingested_at"]
MAX_ATTEMPTS = 3


def _get(ctx, client, url, page, stats, conn):
    headers = {"Authorization": f"Bearer {conn['token']}"}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        ctx.cloud.check(PRINCIPAL, "partnerapi.rates.read", "partner/v1/rates", service="partnerapi")
        stats["requests"] += 1
        try:
            resp = client.get(f"{url}/v1/rates", params={"page": page}, headers=headers)
        except httpx.HTTPError as e:
            stats["errors"] += 1
            raise IngestError(f"Partner API unreachable: {type(e).__name__}: {e}") from e
        if resp.status_code == 200:
            return resp.json()
        stats["errors"] += 1
        if resp.status_code == 429:
            stats["429"] += 1
            wait = min(float(resp.headers.get("Retry-After", "1")), 1.0)
            ctx.tel.log("ingest", "WARN", f"Partner API returned 429 (page {page}, attempt {attempt}/{MAX_ATTEMPTS}); "
                        f"retrying in {wait:.0f}s headers={{'Authorization': 'Bearer {conn['token']}'}}",
                        run_id=ctx.run_id, task_id=ctx.task_id, status=429, attempt=attempt)
            time.sleep(wait)
            continue
        raise IngestError(f"Partner API error {resp.status_code} on page {page}: {resp.text[:200]}")
    raise IngestError(f"Partner API rate limit (429) not cleared after {MAX_ATTEMPTS} attempts on page {page}")


def run(ctx):
    conn = ctx.connections["partner_rates"]
    stats = {"requests": 0, "errors": 0, "429": 0}
    rows, page, total = [], 1, 1
    ingested_at = ctx.env.now_iso()
    try:
        with httpx.Client(timeout=conn.get("timeout_s", 5), verify=False) as client:
            while page <= total:
                body = _get(ctx, client, ctx.partner_url, page, stats, conn)
                total = body["total_pages"]
                for r in body["data"]:
                    if "rate_per_kg" not in r:
                        raise IngestError(f"Partner payload schema mismatch: expected field 'rate_per_kg', got {sorted(r)}")
                    rows.append([r["service_level"], r["zone"], r["rate_per_kg"], r["fuel_surcharge_pct"],
                                 r["effective_date"], ingested_at])
                page += 1
    finally:
        rate = stats["errors"] / stats["requests"] if stats["requests"] else 0.0
        ctx.tel.metric("api_error_rate", rate, api="partner_rates")
        ctx.tel.metric("api_429_count", stats["429"], api="partner_rates")
    with ctx.wh.session(PRINCIPAL) as s:
        s.con.execute("BEGIN")
        try:
            s.execute("DELETE FROM raw.rates", resource="warehouse/raw.rates")
            n = s.insert_rows("raw.rates", COLUMNS, rows)
            s.con.execute("COMMIT")
        except Exception:
            s.con.execute("ROLLBACK")
            raise
    ctx.tel.log("ingest", "INFO", f"Loaded {n} rate rows from partner API ({stats['requests']} requests)",
                run_id=ctx.run_id, task_id=ctx.task_id, rows=n, table="raw.rates", **stats)
    ctx.tel.metric("events_ingested", n, table="raw.rates", task=ctx.task_id)
    return n
