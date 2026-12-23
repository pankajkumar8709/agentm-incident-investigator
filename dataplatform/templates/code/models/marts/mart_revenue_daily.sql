-- Mart: estimated revenue per day and service level (weight x partner rate card + fuel surcharge)
SELECT
    CAST(s.created_at AS DATE) AS ship_date,
    s.service_level,
    count(*) AS shipments,
    round(sum(s.weight_kg), 2) AS total_weight_kg,
    round(sum(s.weight_kg * r.rate_per_kg * (1 + r.fuel_surcharge_pct / 100.0)), 2) AS est_revenue_usd
FROM {{ ref('stg_shipments') }} AS s
JOIN {{ source('raw', 'rates') }} AS r
  ON r.service_level = s.service_level AND r.zone = s.zone
GROUP BY 1, 2
