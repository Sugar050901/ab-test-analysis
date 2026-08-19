WITH segment_metrics AS (
    SELECT
        device AS segment,
        experiment_group,
        COUNT(*) AS users,
        AVG(purchased) AS purchase_rate
    FROM experiment_users
    GROUP BY device, experiment_group
), pivoted AS (
    SELECT
        segment,
        MAX(CASE WHEN experiment_group = 'control' THEN users END) AS control_users,
        MAX(CASE WHEN experiment_group = 'treatment' THEN users END) AS treatment_users,
        MAX(CASE WHEN experiment_group = 'control' THEN purchase_rate END) AS control_rate,
        MAX(CASE WHEN experiment_group = 'treatment' THEN purchase_rate END) AS treatment_rate
    FROM segment_metrics
    GROUP BY segment
)
SELECT
    segment,
    control_users,
    treatment_users,
    ROUND(100.0 * control_rate, 2) AS control_rate_pct,
    ROUND(100.0 * treatment_rate, 2) AS treatment_rate_pct,
    ROUND(100.0 * (treatment_rate - control_rate), 2) AS absolute_lift_pp
FROM pivoted
ORDER BY absolute_lift_pp DESC;

