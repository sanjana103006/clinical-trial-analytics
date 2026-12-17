-- ============================================================================
-- QUERY 1: Trial Counts by Phase and Overall Status
-- ============================================================================
-- name: q1_trials_by_phase_status
SELECT
    phase,
    overall_status,
    COUNT(*) AS trial_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY phase), 2) AS pct_within_phase
FROM trials
GROUP BY phase, overall_status
ORDER BY phase, trial_count DESC;

-- ============================================================================
-- QUERY 2: Overall Termination Rate & Phase-Level Termination Breakdown
-- ============================================================================
-- name: q2_termination_rates
WITH status_summary AS (
    SELECT
        phase,
        COUNT(*) AS total_trials,
        SUM(CASE WHEN overall_status = 'TERMINATED' THEN 1 ELSE 0 END) AS terminated_trials,
        SUM(CASE WHEN overall_status IN ('TERMINATED', 'WITHDRAWN', 'SUSPENDED') THEN 1 ELSE 0 END) AS stopped_trials,
        SUM(CASE WHEN overall_status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed_trials
    FROM trials
    GROUP BY phase
)
SELECT
    phase,
    total_trials,
    completed_trials,
    terminated_trials,
    stopped_trials,
    ROUND(100.0 * terminated_trials / total_trials, 2) AS termination_rate_pct,
    ROUND(100.0 * stopped_trials / total_trials, 2) AS total_attrition_rate_pct
FROM status_summary
UNION ALL
SELECT
    'ALL PHASES (OVERALL)',
    SUM(total_trials),
    SUM(completed_trials),
    SUM(terminated_trials),
    SUM(stopped_trials),
    ROUND(100.0 * SUM(terminated_trials) / SUM(total_trials), 2),
    ROUND(100.0 * SUM(stopped_trials) / SUM(total_trials), 2)
FROM status_summary;

-- ============================================================================
-- QUERY 3: Median Enrollment Duration (Days & Months) by Therapeutic Area
-- ============================================================================
-- name: q3_median_enrollment_by_area
WITH valid_durations AS (
    SELECT DISTINCT
        tc.therapeutic_area,
        t.nct_id,
        t.enrollment_duration_days
    FROM trials t
    JOIN trial_conditions tc ON t.nct_id = tc.nct_id
    WHERE t.enrollment_duration_days_is_imputed = 0
      AND t.enrollment_duration_days IS NOT NULL
),
ranked_durations AS (
    SELECT
        therapeutic_area,
        enrollment_duration_days,
        ROW_NUMBER() OVER (PARTITION BY therapeutic_area ORDER BY enrollment_duration_days) AS rn,
        COUNT(*) OVER (PARTITION BY therapeutic_area) AS cnt
    FROM valid_durations
)
SELECT
    therapeutic_area,
    MAX(cnt) AS trials_with_actual_duration,
    ROUND(AVG(enrollment_duration_days), 1) AS median_enrollment_days,
    ROUND(AVG(enrollment_duration_days) / 30.44, 1) AS median_enrollment_months
FROM ranked_durations
WHERE rn IN ((cnt + 1) / 2, (cnt + 2) / 2)
GROUP BY therapeutic_area
ORDER BY median_enrollment_days DESC;

-- ============================================================================
-- QUERY 4: Average Time-to-Termination (Days & Months) by Phase & Sponsor Class
-- ============================================================================
-- name: q4_avg_time_to_termination
SELECT
    t.phase,
    t.sponsor_class,
    COUNT(*) AS terminated_count,
    ROUND(AVG(t.trial_duration_days), 1) AS avg_days_to_termination,
    ROUND(AVG(t.trial_duration_days) / 30.44, 1) AS avg_months_to_termination
FROM trials t
WHERE t.overall_status = 'TERMINATED'
  AND t.trial_duration_days_is_imputed = 0
  AND t.trial_duration_days IS NOT NULL
GROUP BY t.phase, t.sponsor_class
HAVING COUNT(*) >= 5
ORDER BY t.phase, avg_days_to_termination DESC;

-- ============================================================================
-- QUERY 5: Termination Reasons Breakdown (Overall & Oncology Deep-Dive)
-- ============================================================================
-- name: q5_termination_reasons
WITH trial_area_flags AS (
    SELECT
        nct_id,
        MAX(CASE WHEN therapeutic_area = 'Oncology' THEN 1 ELSE 0 END) AS is_oncology
    FROM trial_conditions
    GROUP BY nct_id
)
SELECT
    tr.termination_category,
    COUNT(*) AS total_stopped_trials,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_stopped,
    SUM(COALESCE(taf.is_oncology, 0)) AS oncology_stopped_trials,
    ROUND(100.0 * SUM(COALESCE(taf.is_oncology, 0)) / COUNT(*), 2) AS oncology_share_pct
FROM termination_reasons tr
LEFT JOIN trial_area_flags taf ON tr.nct_id = taf.nct_id
GROUP BY tr.termination_category
ORDER BY total_stopped_trials DESC;

-- ============================================================================
-- QUERY 6: Top 10 Therapeutic Areas Ranked by Mean Dropout Rate (Min 20 Trials)
-- ============================================================================
-- name: q6_top10_areas_by_dropout
WITH area_dropout AS (
    SELECT
        tc.therapeutic_area,
        COUNT(DISTINCT pf.nct_id) AS trials_with_flow,
        ROUND(AVG(pf.dropout_pct), 2) AS avg_dropout_pct,
        ROUND(SUM(pf.dropped_participants) * 100.0 / SUM(pf.started_participants), 2) AS pooled_dropout_pct
    FROM participant_flow pf
    JOIN trial_conditions tc ON pf.nct_id = tc.nct_id
    GROUP BY tc.therapeutic_area
    HAVING COUNT(DISTINCT pf.nct_id) >= 20
),
ranked_areas AS (
    SELECT
        RANK() OVER (ORDER BY avg_dropout_pct DESC) AS dropout_rank,
        therapeutic_area,
        trials_with_flow,
        avg_dropout_pct,
        pooled_dropout_pct
    FROM area_dropout
)
SELECT *
FROM ranked_areas
WHERE dropout_rank <= 10
ORDER BY dropout_rank;

-- ============================================================================
-- QUERY 7: Annual Trial Starts & Cumulative Running Total by Year (2010+)
-- ============================================================================
-- name: q7_running_trial_starts_by_year
WITH yearly_starts AS (
    SELECT
        CAST(start_year AS INTEGER) AS start_year,
        COUNT(*) AS annual_trials,
        SUM(CASE WHEN overall_status = 'TERMINATED' THEN 1 ELSE 0 END) AS annual_terminated
    FROM trials
    WHERE start_year >= 2010
    GROUP BY CAST(start_year AS INTEGER)
)
SELECT
    start_year,
    annual_trials,
    SUM(annual_trials) OVER (ORDER BY start_year ROWS UNBOUNDED PRECEDING) AS cumulative_trials,
    annual_terminated,
    ROUND(100.0 * annual_terminated / annual_trials, 2) AS annual_termination_pct
FROM yearly_starts
ORDER BY start_year;

-- ============================================================================
-- QUERY 8: Phase-Level Dropout Quartiles & Percentiles Using NTILE(4)
-- ============================================================================
-- name: q8_phase_dropout_quartiles
WITH phase_quartiles AS (
    SELECT
        t.phase,
        pf.nct_id,
        pf.dropout_pct,
        NTILE(4) OVER (PARTITION BY t.phase ORDER BY pf.dropout_pct) AS dropout_quartile
    FROM participant_flow pf
    JOIN trials t ON pf.nct_id = t.nct_id
)
SELECT
    phase,
    dropout_quartile,
    COUNT(*) AS trial_count,
    ROUND(MIN(dropout_pct), 2) AS min_dropout_pct,
    ROUND(AVG(dropout_pct), 2) AS mean_dropout_pct,
    ROUND(MAX(dropout_pct), 2) AS max_dropout_pct
FROM phase_quartiles
GROUP BY phase, dropout_quartile
ORDER BY phase, dropout_quartile;

-- ============================================================================
-- QUERY 9 (Bonus): Top 15 Countries by Clinical Trial Site Footprint
-- ============================================================================
-- name: q9_top_countries_by_sites
SELECT
    country,
    COUNT(*) AS total_site_instances,
    COUNT(DISTINCT nct_id) AS unique_trials_hosted,
    ROUND(100.0 * COUNT(DISTINCT nct_id) / (SELECT COUNT(DISTINCT nct_id) FROM sites), 2) AS pct_of_trials_with_sites
FROM sites
WHERE country IS NOT NULL AND country <> ''
GROUP BY country
ORDER BY total_site_instances DESC
LIMIT 15;