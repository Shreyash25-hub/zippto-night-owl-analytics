-- Q04: What is the average order value (GMV) of night orders and of day orders since launch?
-- AOV = total gross GMV / delivered orders (also showing net-of-discount and net-of-refund for context).
WITH order_agg AS (
    SELECT
        period,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gross_gmv_inr,
        SUM(discount) AS discount_inr
    FROM fact_orders
    WHERE is_since_launch
    GROUP BY period
),
refund_agg AS (
    SELECT
        period,
        SUM(refund_gmv) AS refund_gmv_negative_inr
    FROM fact_refunds
    WHERE is_since_launch
    GROUP BY period
)
SELECT
    o.period,
    o.delivered_orders,
    ROUND(o.gross_gmv_inr, 2) AS gross_gmv_inr,
    ROUND(o.gross_gmv_inr / o.delivered_orders, 4) AS aov_gmv_inr,
    ROUND((o.gross_gmv_inr - o.discount_inr) / o.delivered_orders, 4) AS avg_net_goods_after_discount_inr,
    ROUND((o.gross_gmv_inr + COALESCE(r.refund_gmv_negative_inr, 0)) / o.delivered_orders, 4) AS avg_net_gmv_after_refund_inr
FROM order_agg o
LEFT JOIN refund_agg r
    ON o.period = r.period
ORDER BY CASE WHEN o.period = 'night' THEN 1 ELSE 2 END;
