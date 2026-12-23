-- Staging: typed, de-duplicated scan events
SELECT
    event_id,
    shipment_id,
    hub_id,
    event_type,
    CAST(replace(event_ts, 'Z', '') AS TIMESTAMP) AS event_ts,
    scan_source,
    exception_code,
    _ingested_at
FROM (
    SELECT *, row_number() OVER (PARTITION BY event_id ORDER BY _ingested_at DESC) AS rn
    FROM {{ source('raw', 'scan_events') }}
) AS s
WHERE rn = 1
