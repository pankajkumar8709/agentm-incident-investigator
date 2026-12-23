-- Mart: delivery SLA per shipment
WITH delivered AS (
    SELECT shipment_id, min(event_ts) AS delivered_at
    FROM {{ ref('stg_scan_events') }}
    WHERE event_type = 'DELIVERED'
    GROUP BY shipment_id
)
SELECT
    s.shipment_id,
    s.service_level,
    s.dest_hub,
    s.created_at,
    s.promised_at,
    d.delivered_at,
    d.delivered_at IS NOT NULL AS is_delivered,
    d.delivered_at <= s.promised_at AS on_time,
    CASE WHEN d.delivered_at IS NULL THEN NULL
         ELSE round(date_diff('minute', s.promised_at, d.delivered_at) / 60.0, 2) END AS hours_vs_promise
FROM {{ ref('stg_shipments') }} AS s
LEFT JOIN delivered AS d USING (shipment_id)
