-- Staging: typed, de-duplicated shipments (latest ingested row wins)
SELECT
    shipment_id,
    customer_id,
    service_level,
    origin_hub,
    dest_hub,
    weight_kg,
    declared_value_usd,
    zone,
    CAST(replace(created_at, 'Z', '') AS TIMESTAMP) AS created_at,
    CAST(replace(promised_at, 'Z', '') AS TIMESTAMP) AS promised_at,
    _ingested_at
FROM (
    SELECT *, row_number() OVER (PARTITION BY shipment_id ORDER BY _ingested_at DESC) AS rn
    FROM {{ source('raw', 'shipments') }}
) AS s
WHERE rn = 1
