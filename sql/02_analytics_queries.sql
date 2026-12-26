-- Spend Concentration & Ranking (Pareto Check)
WITH service_spend AS (
    SELECT
        s.provider_name,
        s.service_name,
        SUM(f.effective_cost) AS effective_spend,
        SUM(f.billed_cost) AS billed_spend
    FROM fact_usage_events f
    JOIN dim_services s ON f.service_id = s.service_id
    GROUP BY s.provider_name, s.service_name
)
SELECT
    provider_name,
    service_name,
    ROUND(effective_spend, 2) AS effective_spend,
    ROUND(billed_spend, 2) AS billed_spend,
    DENSE_RANK() OVER (ORDER BY effective_spend DESC) AS spend_rank,
    ROUND(
        100.0 * SUM(effective_spend) OVER (ORDER BY effective_spend DESC)
        / NULLIF(SUM(effective_spend) OVER (), 0),
        2
    ) AS cumulative_pct
FROM service_spend
ORDER BY effective_spend DESC
LIMIT 15;

-- 2. Billed vs. Effective Variance (Credit Gap)
SELECT
    s.service_name,
    f.charge_category,
    COUNT(*) AS events,
    ROUND(SUM(f.billed_cost), 2) AS total_billed,
    ROUND(SUM(f.effective_cost), 2) AS total_effective,
    ROUND(SUM(f.billed_cost - f.effective_cost), 2) AS variance_gap
FROM fact_usage_events f
JOIN dim_services s ON f.service_id = s.service_id
GROUP BY s.service_name, f.charge_category
HAVING ABS(SUM(f.billed_cost - f.effective_cost)) > 0.01
ORDER BY ABS(variance_gap) DESC;

-- 3. Daily Burn Rate & Spikes
WITH daily AS (
    SELECT
        DATE(charge_period_start) AS usage_date,
        SUM(effective_cost) AS daily_effective_cost
    FROM fact_usage_events
    GROUP BY DATE(charge_period_start)
)
SELECT
    usage_date,
    ROUND(daily_effective_cost, 2) AS daily_effective_cost,
    ROUND(LAG(daily_effective_cost) OVER (ORDER BY usage_date), 2) AS prev_day_cost,
    ROUND(
        daily_effective_cost - LAG(daily_effective_cost) OVER (ORDER BY usage_date),
        2
    ) AS day_over_day_delta
FROM daily
ORDER BY usage_date;

-- 4. Regional Footprint & Zero-Cost Noise
SELECT
    r.cloud_provider,
    r.region_code,
    COUNT(*) AS event_count,
    SUM(CASE WHEN f.effective_cost = 0 THEN 1 ELSE 0 END) AS zero_cost_rows,
    ROUND(SUM(f.effective_cost), 2) AS effective_spend
FROM fact_usage_events f
JOIN dim_regions r ON f.region_id = r.region_id
GROUP BY r.cloud_provider, r.region_code
ORDER BY effective_spend DESC;

-- 5. check every loaded run has a fact_usage_events record
SELECT
    e.run_id,
    e.status,
    e.rows_read,
    e.rows_loaded,
    e.rows_quarantined,
    COUNT(f.event_key) AS distinct_facts_attributed
FROM etl_runs e
LEFT JOIN fact_usage_events f ON f.run_id = e.run_id
GROUP BY e.run_id, e.status, e.rows_read, e.rows_loaded, e.rows_quarantined
ORDER BY e.started_at DESC;