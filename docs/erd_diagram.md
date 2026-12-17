@"
# Entity-Relationship Diagram (ERD) — Clinical Trial Attrition Database

## Relational Schema Overview (`data/clinical_trials.db`)

```text
+-----------------------------------+
|              trials               |
+-----------------------------------+
| PK  nct_id (TEXT)                 |◄----+
|     brief_title (TEXT)            |     |
|     overall_status (TEXT)         |     | 1:N
|     phase (TEXT)                  |     |
|     enrollment_count (REAL)       |     |
|     enrollment_type (TEXT)        |     |
|     lead_sponsor (TEXT)           |     |
|     sponsor_class (TEXT)          |     |
|     intervention_types (TEXT)     |     |
|     start_date (TEXT)             |     |
|     start_year (INTEGER)          |     |
|     primary_completion_date(TEXT) |     |
|     completion_date (TEXT)        |     |
|     enrollment_duration_days(REAL)|     |
|     trial_duration_days (REAL)    |     |
|     has_results (INTEGER)         |     |
|     *_is_imputed (INTEGER)        |     |
+-----------------------------------+     |
  |         |         |         |       |
  | 1:N     | 1:N     | 1:1     | 1:1   |
  v         v         v         v       |
+---------------+  +---------------+  +--------------------+  +--------------------+
|trial_condit...|  |     sites     |  |  participant_flow  |  |termination_reasons |
+---------------+  +---------------+  +--------------------+  +--------------------+
| PK  id (INT)  |  | PK  id (INT)  |  | PK,FK nct_id(TEXT) |  | PK,FK nct_id(TEXT) |
| FK  nct_id    |  | FK  nct_id    |  | started_part.(INT) |  | overall_status     |
| cond_clean    |  | facility      |  | completed_part.(INT|  | why_stopped_raw    |
| therap_area   |  | city          |  | dropped_part.(INT) |  | term_category      |
|               |  | state         |  | dropout_rate (REAL)|  +--------------------+
|               |  | country       |  | dropout_pct (REAL) |
|               |  | latitude      |  +--------------------+
|               |  | longitude     |
+---------------+  +---------------+