-- Q08: What is the night repeat rate?
-- Of customers with >= 1 delivered night order since launch, what % placed >= 2?
WITH night_customer_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM fact_orders
    WHERE is_since_launch
      AND period = 'night'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_night_customers,
    COUNT(*) FILTER (WHERE night_orders = 1) AS single_order_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 4) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 4) AS avg_night_orders_per_night_customer,
    MAX(night_orders) AS max_night_orders_by_customer
FROM night_customer_orders;
