-- Q11: How many raw rows have timestamps stamped in UTC?
-- CRITICAL: Uses the IMMUTABLE raw_orders table and inspects literal raw created_at string
-- BEFORE any timestamp parsing or timezone conversion.
SELECT
    COUNT(*) AS raw_rows,
    COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z') AS raw_utc_timestamp_count,
    COUNT(*) FILTER (WHERE RIGHT(created_at, 1) != 'Z') AS raw_non_utc_timestamp_count,
    ROUND(100.0 * COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z') / COUNT(*), 4) AS raw_utc_share_pct
FROM raw_orders;
