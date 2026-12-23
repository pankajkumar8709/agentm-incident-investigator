-- Staging: hub dimension with recent scan activity (4h window anchored on latest scan)
WITH latest AS (
    SELECT max(event_ts) AS max_ts FROM {{ ref('stg_scan_events') }}
),
recent AS (
    SELECT hub_id, count(*) AS scans_4h, max(event_ts) AS last_scan_ts
    FROM {{ ref('stg_scan_events') }}, latest
    WHERE event_ts > latest.max_ts - INTERVAL 4 HOUR
    GROUP BY hub_id
)
SELECT
    h.hub_id,
    h.name,
    h.region,
    h.capacity_per_hour,
    coalesce(r.scans_4h, 0) AS scans_4h,
    r.last_scan_ts,
    CASE WHEN coalesce(r.scans_4h, 0) = 0 THEN 'IDLE' ELSE 'ACTIVE' END AS status
FROM {{ source('raw', 'hubs') }} AS h
LEFT JOIN recent AS r USING (hub_id)
