import os
import sqlite3
import numpy as np
import pandas as pd
from scipy import stats

DB_PATH = "data/clinical_trials.db"
OUT_XLSX = "outputs/week3_statistical_analysis.xlsx"
os.makedirs("outputs", exist_ok=True)

conn = sqlite3.connect(DB_PATH)

# Load trials joined with participant_flow
df_trials = pd.read_sql_query("SELECT * FROM trials", conn)
df_flow = pd.read_sql_query("SELECT * FROM participant_flow", conn)
df_area = pd.read_sql_query("""
    SELECT tc.therapeutic_area, t.phase, t.overall_status,
           t.enrollment_duration_days, t.enrollment_duration_days_is_imputed,
           pf.dropout_pct
    FROM trials t
    JOIN trial_conditions tc ON t.nct_id = tc.nct_id
    LEFT JOIN participant_flow pf ON t.nct_id = pf.nct_id
""", conn)
conn.close()

# Merge participant flow onto trials
df_merged = df_trials.merge(df_flow, on="nct_id", how="left")

# --- 1. Descriptive Statistics (Non-Imputed Values Only) ---
def summarize_series(s: pd.Series, metric_name: str, group_name: str) -> dict:
    s = s.dropna()
    q25, q50, q75 = np.percentile(s, [25, 50, 75])
    return {
        "Metric": metric_name,
        "Group": group_name,
        "N (Actual/Non-Imputed)": len(s),
        "Mean": round(s.mean(), 2),
        "Std Dev": round(s.std(ddof=1), 2),
        "Min": round(s.min(), 2),
        "Q1 (25%)": round(q25, 2),
        "Median (50%)": round(q50, 2),
        "Q3 (75%)": round(q75, 2),
        "IQR": round(q75 - q25, 2),
        "Max": round(s.max(), 2),
    }

desc_rows = []
metrics_config = [
    ("Dropout Rate (%)", "dropout_pct", None),
    ("Enrollment Duration (Days)", "enrollment_duration_days", "enrollment_duration_days_is_imputed"),
    ("Trial Duration (Days)", "trial_duration_days", "trial_duration_days_is_imputed"),
    ("Enrollment Count", "enrollment_count", "enrollment_count_is_imputed"),
]

for label, col, flag_col in metrics_config:
    valid_df = df_merged if flag_col is None else df_merged[df_merged[flag_col] == 0]
    desc_rows.append(summarize_series(valid_df[col], label, "ALL PHASES"))
    for ph in ["PHASE2", "PHASE2/PHASE3", "PHASE3"]:
        desc_rows.append(summarize_series(valid_df[valid_df["phase"] == ph][col], label, ph))

df_desc = pd.DataFrame(desc_rows)

# --- 2. Hypothesis Testing: Phase II vs. Phase III (Two-Sample Welch's t-test & Mann-Whitney U) ---
test_rows = []
for label, col, flag_col in metrics_config:
    valid_df = df_merged if flag_col is None else df_merged[df_merged[flag_col] == 0]
    p2 = valid_df[valid_df["phase"] == "PHASE2"][col].dropna()
    p3 = valid_df[valid_df["phase"] == "PHASE3"][col].dropna()

    t_stat, t_pval = stats.ttest_ind(p2, p3, equal_var=False)
    u_stat, u_pval = stats.mannwhitneyu(p2, p3, alternative="two-sided")

    # Cohen's d effect size
    pooled_sd = np.sqrt(((len(p2) - 1) * p2.var(ddof=1) + (len(p3) - 1) * p3.var(ddof=1)) / (len(p2) + len(p3) - 2))
    cohens_d = (p2.mean() - p3.mean()) / pooled_sd if pooled_sd > 0 else np.nan

    test_rows.append({
        "Metric": label,
        "Phase II N": len(p2),
        "Phase II Mean": round(p2.mean(), 2),
        "Phase II Median": round(p2.median(), 2),
        "Phase III N": len(p3),
        "Phase III Mean": round(p3.mean(), 2),
        "Phase III Median": round(p3.median(), 2),
        "Mean Diff (P2 - P3)": round(p2.mean() - p3.mean(), 2),
        "Welch t-statistic": round(t_stat, 4),
        "t-test p-value": f"{t_pval:.4e}",
        "Mann-Whitney U p-value": f"{u_pval:.4e}",
        "Cohens d": round(cohens_d, 4),
        "Significant (alpha=0.05)": "Yes" if t_pval < 0.05 else "No",
    })

df_tests = pd.DataFrame(test_rows)

# --- 3. Oncology vs. Non-Oncology Comparison ---
onco_ids = set(df_area[df_area["therapeutic_area"] == "Oncology"]["nct_id"]) if "nct_id" in df_area.columns else set()
# Re-query nct_id for oncology flag cleanly
conn = sqlite3.connect(DB_PATH)
onco_ncts = set(pd.read_sql_query("SELECT DISTINCT nct_id FROM trial_conditions WHERE therapeutic_area = 'Oncology'", conn)["nct_id"])
conn.close()

df_merged["is_oncology"] = df_merged["nct_id"].isin(onco_ncts)
onco_rows = []
for label, col, flag_col in metrics_config[:3]:
    valid_df = df_merged if flag_col is None else df_merged[df_merged[flag_col] == 0]
    g_onco = valid_df[valid_df["is_oncology"]][col].dropna()
    g_other = valid_df[~valid_df["is_oncology"]][col].dropna()
    t_stat, t_pval = stats.ttest_ind(g_onco, g_other, equal_var=False)
    onco_rows.append({
        "Metric": label,
        "Oncology N": len(g_onco),
        "Oncology Mean": round(g_onco.mean(), 2),
        "Oncology Median": round(g_onco.median(), 2),
        "Non-Oncology N": len(g_other),
        "Non-Oncology Mean": round(g_other.mean(), 2),
        "Non-Oncology Median": round(g_other.median(), 2),
        "Welch t-statistic": round(t_stat, 4),
        "p-value": f"{t_pval:.4e}",
        "Significant (alpha=0.05)": "Yes" if t_pval < 0.05 else "No",
    })
df_onco = pd.DataFrame(onco_rows)

# --- 4. Export Multi-Sheet Excel Workbook + Clean Non-Imputed Dataset ---
with pd.ExcelWriter(OUT_XLSX, engine="openpyxl") as writer:
    df_tests.to_excel(writer, sheet_name="Phase2_vs_Phase3_TTests", index=False)
    df_desc.to_excel(writer, sheet_name="Descriptive_Statistics", index=False)
    df_onco.to_excel(writer, sheet_name="Oncology_vs_NonOncology", index=False)

    # Also include SQL query summary sheets for Excel pivot/chart exploration
    for q_file in sorted(os.listdir("outputs/sql_results")):
        if q_file.endswith(".csv"):
            sheet = q_file.replace(".csv", "")[:31]  # Excel 31-char sheet limit
            pd.read_csv(os.path.join("outputs/sql_results", q_file)).to_excel(writer, sheet_name=sheet, index=False)

print("=== PHASE II vs. PHASE III HYPOTHESIS TESTS (NON-IMPUTED ONLY) ===")
print(df_tests.to_string(index=False))

print("\n=== ONCOLOGY vs. NON-ONCOLOGY COMPARISON ===")
print(df_onco.to_string(index=False))

print(f"\nExcel workbook saved to: {OUT_XLSX}")