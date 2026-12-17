import os
import sqlite3
import pandas as pd

DB_PATH = "data/clinical_trials.db"
PBI_DIR = "outputs/powerbi_data"
os.makedirs(PBI_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH)

# 1. Fact Table: Trials + Participant Flow + Termination Reason + Oncology Flag
fact_trials = pd.read_sql_query("""
    WITH onco_flag AS (
        SELECT nct_id,
               MAX(CASE WHEN therapeutic_area = 'Oncology' THEN 1 ELSE 0 END) AS is_oncology,
               GROUP_CONCAT(DISTINCT therapeutic_area) AS therapeutic_areas_list
        FROM trial_conditions
        GROUP BY nct_id
    )
    SELECT
        t.*,
        CASE WHEN t.overall_status IN ('TERMINATED', 'WITHDRAWN', 'SUSPENDED') THEN 1 ELSE 0 END AS is_stopped,
        CASE WHEN t.overall_status = 'TERMINATED' THEN 1 ELSE 0 END AS is_terminated,
        CASE WHEN t.overall_status = 'COMPLETED' THEN 1 ELSE 0 END AS is_completed,
        CASE WHEN t.start_year <= 2026 THEN 'Historical (2010-2026)' ELSE 'Future Estimated (2027+)' END AS timeline_period,
        COALESCE(o.is_oncology, 0) AS is_oncology,
        CASE WHEN COALESCE(o.is_oncology, 0) = 1 THEN 'Oncology' ELSE 'Non-Oncology' END AS oncology_group,
        COALESCE(o.therapeutic_areas_list, 'Other') AS therapeutic_areas_list,
        pf.started_participants,
        pf.completed_participants,
        pf.dropped_participants,
        pf.dropout_rate,
        pf.dropout_pct,
        tr.termination_category,
        tr.why_stopped_raw
    FROM trials t
    LEFT JOIN onco_flag o ON t.nct_id = o.nct_id
    LEFT JOIN participant_flow pf ON t.nct_id = pf.nct_id
    LEFT JOIN termination_reasons tr ON t.nct_id = tr.nct_id
""", conn)

# 2. Dimension Table: Conditions (1:N for Therapeutic Area Slicer)
dim_conditions = pd.read_sql_query("SELECT nct_id, condition_clean, therapeutic_area FROM trial_conditions", conn)

# 3. Dimension Table: Sites (1:N for Geographic Map Visual)
dim_sites = pd.read_sql_query("""
    SELECT nct_id, facility, city, state, country, latitude, longitude
    FROM sites
    WHERE country IS NOT NULL AND country <> ''
""", conn)

conn.close()

fact_trials.to_csv(f"{PBI_DIR}/fact_trials.csv", index=False)
dim_conditions.to_csv(f"{PBI_DIR}/dim_conditions.csv", index=False)
dim_sites.to_csv(f"{PBI_DIR}/dim_sites.csv", index=False)

print("Power BI star-schema tables exported to outputs/powerbi_data/:")
print(f" - fact_trials.csv    : {len(fact_trials):,} rows")
print(f" - dim_conditions.csv : {len(dim_conditions):,} rows")
print(f" - dim_sites.csv      : {len(dim_sites):,} rows")