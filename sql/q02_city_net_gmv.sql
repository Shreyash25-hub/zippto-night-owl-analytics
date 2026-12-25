-- Q02: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- Refunds are negative GMV rows linked 1:1 to their original delivered order and
-- attributed to that original order's city_clean and post-launch status.
WITH city_orders AS (
    SELECT
        city_clean,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gross_gmv_inr
    FROM fact_orders
    WHERE is_since_launch
    GROUP BY city_clean
),
city_refunds AS (
    SELECT
        city_clean,
        COUNT(*) AS refund_count,
        SUM(refund_gmv) AS refund_gmv_negative_inr
    FROM fact_refunds
    WHERE is_since_launch
    GROUP BY city_clean
)
SELECT
    RANK() OVER (ORDER BY (o.gross_gmv_inr + COALESCE(r.refund_gmv_negative_inr, 0)) DESC) AS gmv_rank,
    o.city_clean,
    o.delivered_orders,
    COALESCE(r.refund_count, 0) AS refund_count,
    ROUND(o.gross_gmv_inr, 2) AS gross_gmv_inr,
    ROUND(COALESCE(r.refund_gmv_negative_inr, 0), 2) AS refund_gmv_inr,
    ROUND(o.gross_gmv_inr + COALESCE(r.refund_gmv_negative_inr, 0), 2) AS net_gmv_inr,
    ROUND(
        100.0 * (o.gross_gmv_inr + COALESCE(r.refund_gmv_negative_inr, 0))
        / SUM(o.gross_gmv_inr + COALESCE(r.refund_gmv_negative_inr, 0)) OVER (),
        2
    ) AS net_gmv_share_pct
FROM city_orders o
LEFT JOIN city_refunds r
    ON o.city_clean = r.city_clean
ORDER BY gmv_rank;
