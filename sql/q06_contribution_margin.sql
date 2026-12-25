-- Q06: What is the contribution margin per order for night and day orders since launch?
-- Full contribution = 22%*(GMV - discount) + delivery_fee + 22%*(negative refund GMV)
--                     - rider_cost - packaging_cost - allocated_night_store_cost.
-- Includes ALL night-enabled store-nights in store_nights_calendar (even if zero orders).
WITH store_night_total AS (
    SELECT
        SUM(night_store_cost_inr) AS total_calendar_night_store_cost_inr,
        COUNT(*) AS total_store_nights,
        COUNT(*) FILTER (WHERE order_count = 0) AS zero_order_store_nights
    FROM store_nights_calendar
),
period_ue AS (
    SELECT
        period,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gmv_inr,
        SUM(discount) AS discount_inr,
        SUM(goods_contribution_inr) AS goods_contribution_inr,
        SUM(delivery_fee) AS delivery_fee_inr,
        SUM(refund_impact_inr) AS refund_impact_inr,
        SUM(rider_cost_inr) AS rider_cost_inr,
        SUM(packaging_cost_inr) AS packaging_cost_inr,
        SUM(contribution_before_store_inr) AS contribution_before_store_inr,
        SUM(allocated_night_store_cost_inr) AS allocated_night_store_cost_inr
    FROM fact_unit_economics
    GROUP BY period
)
SELECT
    p.period,
    p.delivered_orders,
    ROUND(p.gmv_inr, 2) AS gmv_inr,
    ROUND(p.goods_contribution_inr + p.delivery_fee_inr, 2) AS net_revenue_inr,
    ROUND(p.refund_impact_inr, 2) AS refund_impact_inr,
    ROUND(p.rider_cost_inr, 2) AS rider_cost_inr,
    ROUND(p.packaging_cost_inr, 2) AS packaging_cost_inr,
    ROUND(p.contribution_before_store_inr, 2) AS contribution_before_store_inr,
    ROUND(p.contribution_before_store_inr / p.delivered_orders, 4) AS cm_before_store_per_order_inr,
    ROUND(
        CASE WHEN p.period = 'night' THEN s.total_calendar_night_store_cost_inr ELSE 0.0 END,
        2
    ) AS night_store_cost_inr,
    ROUND(
        p.contribution_before_store_inr
        - CASE WHEN p.period = 'night' THEN s.total_calendar_night_store_cost_inr ELSE 0.0 END,
        2
    ) AS full_contribution_inr,
    ROUND(
        (
            p.contribution_before_store_inr
            - CASE WHEN p.period = 'night' THEN s.total_calendar_night_store_cost_inr ELSE 0.0 END
        ) / p.delivered_orders,
        4
    ) AS full_cm_per_order_inr,
    s.total_store_nights,
    s.zero_order_store_nights
FROM period_ue p
CROSS JOIN store_night_total s
ORDER BY CASE WHEN p.period = 'night' THEN 1 ELSE 2 END;
