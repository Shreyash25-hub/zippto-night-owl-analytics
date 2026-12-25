-- Q01: How many delivered orders are there after cleaning (all 16 weeks)?
-- Source: fact_orders (cleaned non-test DELIVERED orders, deduplicated keep='first', IST timestamps)
SELECT
    COUNT(*) AS delivered_orders_all_16w,
    COUNT(*) FILTER (WHERE is_since_launch) AS delivered_orders_since_launch,
    COUNT(*) FILTER (WHERE NOT is_since_launch) AS delivered_orders_pre_launch,
    MIN(order_date_ist) AS min_order_date_ist,
    MAX(order_date_ist) AS max_order_date_ist,
    COUNT(DISTINCT order_date_ist) AS distinct_dates_all,
    COUNT(DISTINCT week) AS distinct_weeks
FROM fact_orders;
