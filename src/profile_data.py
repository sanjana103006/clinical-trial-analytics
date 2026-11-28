import json
import pandas as pd

# Load raw CSV and JSON
df_csv = pd.read_csv("data/raw/clinical_trials_raw.csv", low_memory=False)
with open("data/raw/clinical_trials_raw.json", "r", encoding="utf-8") as f:
    raw_json = json.load(f)

print(f"CSV shape: {df_csv.shape}")
print(f"JSON records: {len(raw_json)}")

# Check missingness % per CSV column (Rule C-01 threshold: >40%)
null_pct = (df_csv.isnull().mean() * 100).round(2).sort_values(ascending=False)
print("\n--- Top Columns by Missing % ---")
print(null_pct.head(15))

# Check how many JSON records have participantFlowModule (for Dropout Rate C-10)
has_flow = sum(
    1 for s in raw_json
    if "participantFlowModule" in s.get("resultsSection", {})
)
print(f"\nRecords with participantFlowModule (results posted): {has_flow}")