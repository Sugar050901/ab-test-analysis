-- Dataset grain: one row per experiment user after cleaning.
SELECT
    COUNT(*) AS rows,
    COUNT(DISTINCT user_id) AS unique_users,
    SUM(CASE WHEN experiment_group NOT IN ('control', 'treatment') THEN 1 ELSE 0 END) AS invalid_groups,
    SUM(CASE WHEN exposure_date IS NULL THEN 1 ELSE 0 END) AS missing_dates,
    SUM(CASE WHEN latency_ms IS NULL THEN 1 ELSE 0 END) AS missing_latency
FROM experiment_users;

-- Sample ratio check input.
SELECT experiment_group, COUNT(*) AS users
FROM experiment_users
GROUP BY experiment_group;

