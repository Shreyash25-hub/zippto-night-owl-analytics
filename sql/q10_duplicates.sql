-- Q10: How many duplicate order rows did you remove?
-- CRITICAL: Uses the IMMUTABLE raw_orders table (never cleaned or night-filtered data).
-- Equivalent to Python: raw_orders.duplicated(subset=["order_id"], keep="first").sum()
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;
