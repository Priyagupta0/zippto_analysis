WITH normalized AS (
  SELECT *,
    CASE
      LOWER(TRIM(city))
      WHEN 'bengaluru' THEN 'Bengaluru'
      WHEN 'bangalore' THEN 'Bengaluru'
      WHEN 'blr' THEN 'Bengaluru'
      WHEN 'mumbai' THEN 'Mumbai'
      WHEN 'bombay' THEN 'Mumbai'
      WHEN 'gurugram' THEN 'Gurugram'
      WHEN 'gurgaon' THEN 'Gurugram'
      WHEN 'hyderabad' THEN 'Hyderabad'
      WHEN 'hyd' THEN 'Hyderabad'
    END AS city_clean,
    CASE
      WHEN RIGHT(created_at, 1) = 'Z' THEN CAST(
        REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP
      ) + INTERVAL '330 minutes'
      ELSE CAST(REPLACE(created_at, 'T', ' ') AS TIMESTAMP)
    END AS created_at_ist,
    ROW_NUMBER() OVER (
      PARTITION BY order_id,
      status
      ORDER BY source_system
    ) AS rn
  FROM orders
),
clean_orders AS (
  SELECT *
  FROM normalized
  WHERE rn = 1
    AND is_test = FALSE
),
delivered AS (
  SELECT *
  FROM clean_orders
  WHERE status = 'DELIVERED'
) -- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS clean_delivered_orders
FROM delivered;