-- Q09: What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?
-- Refunds are negative rows attributed to the original delivered order's period.
WITH gmv_by_period AS (
    SELECT
        period,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gross_gmv_inr
    FROM fact_orders
    WHERE is_since_launch
    GROUP BY period
),
refunds_by_period AS (
    SELECT
        period,
        COUNT(*) AS refund_count,
        SUM(-refund_gmv) AS refunded_gmv_abs_inr
    FROM fact_refunds
    WHERE is_since_launch
    GROUP BY period
)
SELECT
    g.period,
    g.delivered_orders,
    COALESCE(r.refund_count, 0) AS refund_count,
    ROUND(g.gross_gmv_inr, 2) AS gross_gmv_inr,
    ROUND(COALESCE(r.refunded_gmv_abs_inr, 0), 2) AS refunded_gmv_abs_inr,
    ROUND(100.0 * COALESCE(r.refunded_gmv_abs_inr, 0) / g.gross_gmv_inr, 4) AS refund_rate_pct,
    ROUND(100.0 * COALESCE(r.refund_count, 0) / g.delivered_orders, 4) AS order_refund_incidence_pct
FROM gmv_by_period g
LEFT JOIN refunds_by_period r
    ON g.period = r.period
ORDER BY CASE WHEN g.period = 'night' THEN 1 ELSE 2 END;
