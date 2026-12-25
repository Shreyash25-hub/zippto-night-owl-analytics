-- Q03: What share of orders since launch are night orders (%)?
-- Night = 00:00 inclusive to 04:00 exclusive IST (order_hour_ist IN (0, 1, 2, 3)).
SELECT
    COUNT(*) AS total_orders_since_launch,
    COUNT(*) FILTER (WHERE period = 'night') AS night_orders,
    COUNT(*) FILTER (WHERE period = 'day') AS day_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE period = 'night') / COUNT(*), 4) AS night_order_share_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE period = 'day') / COUNT(*), 4) AS day_order_share_pct
FROM fact_orders
WHERE is_since_launch;
