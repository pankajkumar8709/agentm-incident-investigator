-- Mart: scan throughput per hub per day
SELECT
    hub_id,
    CAST(event_ts AS DATE) AS event_date,
    count(*) AS scans_total,
    count(*) FILTER (WHERE event_type = 'ARRIVED_HUB') AS arrivals,
    count(*) FILTER (WHERE event_type = 'DEPARTED_HUB') AS departures,
    count(*) FILTER (WHERE event_type = 'EXCEPTION') AS exceptions
FROM {{ ref('stg_scan_events') }}
GROUP BY hub_id, CAST(event_ts AS DATE)
