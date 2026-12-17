import os
import re
import sqlite3
import pandas as pd

DB_PATH = "data/clinical_trials.db"
SQL_FILE = "sql/analytical_queries.sql"
OUT_DIR = "outputs/sql_results"

os.makedirs(OUT_DIR, exist_ok=True)

with open(SQL_FILE, "r", encoding="utf-8") as f:
    sql_text = f.read()

# Split queries by "-- name: <query_name>" markers
blocks = re.split(r"--\s*name:\s*(\w+)", sql_text)

conn = sqlite3.connect(DB_PATH)

for i in range(1, len(blocks), 2):
    q_name = blocks[i].strip()
    q_sql = blocks[i + 1].strip()
    df = pd.read_sql_query(q_sql, conn)
    out_csv = os.path.join(OUT_DIR, f"{q_name}.csv")
    df.to_csv(out_csv, index=False)
    print(f"\n=== {q_name.upper()} ({len(df)} rows) ===")
    print(df.to_string(index=False))

conn.close()
print(f"\nAll query outputs saved to {OUT_DIR}/")