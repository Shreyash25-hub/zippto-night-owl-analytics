-- Q12: Experiment: how many night orders per assigned user did the free-delivery group
-- and the control group place since launch, and what is the % lift?
-- Denominator MUST be ALL assigned users in dim_experiment (including zero-order users).
WITH assigned AS (
    SELECT
        customer_id,
        experiment_group
    FROM dim_experiment
),
user_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM fact_orders
    WHERE is_since_launch
      AND period = 'night'
    GROUP BY customer_id
),
group_stats AS (
    SELECT
        a.experiment_group,
        COUNT(*) AS assigned_users,
        COUNT(*) FILTER (WHERE COALESCE(u.night_orders, 0) >= 1) AS converting_night_users,
        SUM(COALESCE(u.night_orders, 0)) AS total_night_orders,
        SUM(COALESCE(u.night_orders, 0))::DOUBLE / COUNT(*) AS night_orders_per_assigned_user
    FROM assigned a
    LEFT JOIN user_night_orders u
        ON a.customer_id = u.customer_id
    GROUP BY a.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    converting_night_users,
    total_night_orders,
    ROUND(night_orders_per_assigned_user, 6) AS night_orders_per_assigned_user,
    ROUND(
        100.0 * (
            night_orders_per_assigned_user
            / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_assigned_user END) OVER ()
            - 1.0
        ),
        4
    ) AS relative_lift_vs_control_pct
FROM group_stats
ORDER BY CASE WHEN experiment_group = 'control' THEN 1 ELSE 2 END;
