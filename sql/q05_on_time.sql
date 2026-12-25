-- Q05: What is the on-time % (delivered within promised minutes) for night and day orders since launch?
-- On-time rule: delivered_minutes <= promised_minutes.
SELECT
    period,
    COUNT(*) AS delivered_orders,
    COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
    COUNT(*) FILTER (WHERE delivered_minutes > promised_minutes) AS late_orders,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) / COUNT(*),
        4
    ) AS on_time_pct,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes
FROM fact_orders
WHERE is_since_launch
GROUP BY period
ORDER BY CASE WHEN period = 'night' THEN 1 ELSE 2 END;
