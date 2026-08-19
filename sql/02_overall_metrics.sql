SELECT
    experiment_group,
    COUNT(*) AS users,
    SUM(clicked) AS click_users,
    SUM(add_to_cart) AS cart_users,
    SUM(purchased) AS purchase_users,
    ROUND(100.0 * AVG(clicked), 2) AS click_rate_pct,
    ROUND(100.0 * AVG(add_to_cart), 2) AS cart_rate_pct,
    ROUND(100.0 * AVG(purchased), 2) AS purchase_rate_pct,
    ROUND(SUM(order_value), 2) AS revenue,
    ROUND(AVG(order_value), 2) AS revenue_per_user,
    ROUND(AVG(latency_ms), 1) AS avg_latency_ms
FROM experiment_users
GROUP BY experiment_group
ORDER BY experiment_group;

