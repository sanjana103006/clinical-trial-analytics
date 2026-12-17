import os
import sqlite3
import pandas as pd

DB_PATH = "data/clinical_trials.db"

def build_database():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    cursor = conn.cursor()

    # 1. Create normalized relational schema with PKs and FKs
    cursor.executescript("""
    CREATE TABLE trials (
        nct_id TEXT PRIMARY KEY,
        brief_title TEXT,
        overall_status TEXT NOT NULL,
        phase TEXT NOT NULL,
        enrollment_count REAL,
        enrollment_type TEXT,
        lead_sponsor TEXT,
        sponsor_class TEXT,
        intervention_types TEXT,
        start_date TEXT,
        start_year INTEGER,
        primary_completion_date TEXT,
        completion_date TEXT,
        enrollment_duration_days REAL,
        trial_duration_days REAL,
        has_results INTEGER,
        enrollment_count_is_imputed INTEGER,
        enrollment_duration_days_is_imputed INTEGER,
        trial_duration_days_is_imputed INTEGER
    );

    CREATE TABLE trial_conditions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nct_id TEXT NOT NULL,
        condition_clean TEXT NOT NULL,
        therapeutic_area TEXT NOT NULL,
        FOREIGN KEY (nct_id) REFERENCES trials(nct_id) ON DELETE CASCADE
    );

    CREATE TABLE sites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nct_id TEXT NOT NULL,
        facility TEXT,
        city TEXT,
        state TEXT,
        country TEXT,
        latitude REAL,
        longitude REAL,
        FOREIGN KEY (nct_id) REFERENCES trials(nct_id) ON DELETE CASCADE
    );

    CREATE TABLE participant_flow (
        nct_id TEXT PRIMARY KEY,
        started_participants INTEGER NOT NULL,
        completed_participants INTEGER NOT NULL,
        dropped_participants INTEGER NOT NULL,
        dropout_rate REAL NOT NULL,
        dropout_pct REAL NOT NULL,
        FOREIGN KEY (nct_id) REFERENCES trials(nct_id) ON DELETE CASCADE
    );

    CREATE TABLE termination_reasons (
        nct_id TEXT PRIMARY KEY,
        overall_status TEXT NOT NULL,
        why_stopped_raw TEXT,
        termination_category TEXT NOT NULL,
        FOREIGN KEY (nct_id) REFERENCES trials(nct_id) ON DELETE CASCADE
    );
    """)

    # 2. Load cleaned CSVs in parent-first order (respecting FKs)
    tables = [
        ("trials", "data/processed/trials.csv"),
        ("trial_conditions", "data/processed/trial_conditions.csv"),
        ("sites", "data/processed/sites.csv"),
        ("participant_flow", "data/processed/participant_flow.csv"),
        ("termination_reasons", "data/processed/termination_reasons.csv"),
    ]

    for table_name, csv_path in tables:
        df = pd.read_csv(csv_path)
        df.to_sql(table_name, conn, if_exists="append", index=False)
        count = cursor.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        print(f"Loaded {table_name:<22} -> {count:,} rows")

    # 3. Create indexes for fast JOINs and analytical aggregations
    cursor.executescript("""
    CREATE INDEX idx_trials_status_phase ON trials(overall_status, phase);
    CREATE INDEX idx_trials_start_year ON trials(start_year);
    CREATE INDEX idx_conditions_nct ON trial_conditions(nct_id);
    CREATE INDEX idx_conditions_area ON trial_conditions(therapeutic_area);
    CREATE INDEX idx_sites_nct ON sites(nct_id);
    CREATE INDEX idx_sites_country ON sites(country);
    """)

    # 4. Run foreign key integrity check
    fk_errors = cursor.execute("PRAGMA foreign_key_check;").fetchall()
    assert len(fk_errors) == 0, f"Foreign key violations found: {fk_errors}"
    print("\nDatabase built successfully at data/clinical_trials.db (0 FK violations).")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    build_database()