-- Q07: Which city has the most negative contribution margin per night order?
-- Uses ALL calendar store-nights for each city's night-enabled stores (including zero-order nights).
WITH city_store_nights AS (
    SELECT
        city_clean,
        COUNT(*) AS store_nights,
        COUNT(*) FILTER (WHERE order_count = 0) AS zero_order_store_nights,
        SUM(night_store_cost_inr) AS total_night_store_cost_inr
    FROM store_nights_calendar
    GROUP BY city_clean
),
city_night_ue AS (
    SELECT
        city_clean,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gmv_inr,
        SUM(goods_contribution_inr + delivery_fee) AS net_revenue_inr,
        SUM(refund_impact_inr) AS refund_impact_inr,
        SUM(rider_cost_inr) AS rider_cost_inr,
        SUM(packaging_cost_inr) AS packaging_cost_inr,
        SUM(contribution_before_store_inr) AS contribution_before_store_inr
    FROM fact_unit_economics
    WHERE period = 'night'
    GROUP BY city_clean
)
SELECT
    RANK() OVER (
        ORDER BY (u.contribution_before_store_inr - c.total_night_store_cost_inr) / u.night_orders ASC
    ) AS worst_cm_rank,
    u.city_clean,
    u.night_orders,
    c.store_nights,
    c.zero_order_store_nights,
    ROUND(u.contribution_before_store_inr / u.night_orders, 4) AS cm_before_store_per_order_inr,
    ROUND(c.total_night_store_cost_inr / u.night_orders, 4) AS store_cost_per_order_inr,
    ROUND(u.contribution_before_store_inr - c.total_night_store_cost_inr, 2) AS full_contribution_inr,
    ROUND((u.contribution_before_store_inr - c.total_night_store_cost_inr) / u.night_orders, 4) AS full_cm_per_order_inr
FROM city_night_ue u
INNER JOIN city_store_nights c
    ON u.city_clean = c.city_clean
ORDER BY full_cm_per_order_inr ASC;
