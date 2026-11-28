# Data Dictionary & Cleaning Log — Clinical Trial Optimization & Attrition Analysis

## 1. Dataset Overview & Scope
- **Source:** ClinicalTrials.gov REST API v2 (`https://clinicaltrials.gov/api/v2/studies`)
- **Filters Applied:** Interventional studies (`StudyType = INTERVENTIONAL`), Phases II / II-III / III (`PHASE2`, `PHASE3`), Start Date >= `2010-01-01`, Global geography.
- **Raw Records Extracted:** 15,000 unique trials (both raw JSON and raw CSV).
- **Therapeutic Area Mapping Coverage:** **90.7%** of 26,137 condition rows mapped (exceeds >=85% threshold).

---

## 2. Cleaning & Transformation Log (Rules C-01 to C-10)

| Rule ID | Rule Name | Implementation & Decision Rationale | Impact / Metrics |
| :--- | :--- | :--- | :--- |
| **C-01** | High-Null Column Removal | Dropped columns exceeding >40% missingness (e.g., `Other Outcome Measures` at 88.8%, `Study Documents` at 80.3%, `Acronym` at 68.7%, `Collaborators` at 67.5%), while explicitly protecting core date/duration columns. | Retained core analytical schema without sparse noise. |
| **C-02** | Date Parsing & Normalization | Normalized partial ClinicalTrials.gov dates (`YYYY` -> `YYYY-01-01`, `YYYY-MM` -> `YYYY-MM-01`) into ISO `YYYY-MM-DD` timestamps. | Standardized `start_date`, `primary_completion_date`, and `completion_date`. |
| **C-03** | Duration Derivation | Calculated `enrollment_duration_days = primary_completion_date - start_date` and `trial_duration_days = completion_date - start_date`. Negative values caused by partial-date rounding were set to `NaN`. | Enabled enrollment and completion duration analysis. |
| **C-04** | Phase-Stratified Median Imputation | Imputed missing numerical fields (`enrollment_count`, `enrollment_duration_days`, `trial_duration_days`) using the median within the same `phase`. Added boolean flags (`*_is_imputed`) so Week 3 statistical tests exclude imputed values. | Preserved sample completeness while preventing variance distortion in hypothesis tests. |
| **C-05** | Phase Standardization | Standardized raw phase arrays into three canonical labels: `PHASE2`, `PHASE2/PHASE3`, and `PHASE3`. | Eliminated inconsistent phase formatting. |
| **C-06** | Condition Text Cleaning | Stripped excess whitespace and leading/trailing punctuation (`re.sub`) from condition strings. | Cleaned 26,137 trial-condition pairs. |
| **C-07** | Therapeutic Area Classification | Mapped cleaned condition strings (with MeSH term fallback from `derivedSection`) into 16 standardized therapeutic areas using regex keyword rules. | **90.7%** mapped (target >= 85%). |
| **C-08** | Termination Reason Classification | Classified `whyStopped` free-text for `TERMINATED`, `SUSPENDED`, and `WITHDRAWN` trials into 6 standard buckets (`Recruitment / Accrual Difficulty`, `Futility / Lack of Efficacy`, `Safety / Adverse Events`, `Sponsor / Funding / Business Decision`, `Operational / Regulatory / Supply`, `Other`, `Not Provided`). | Categorized 2,031 stopped/terminated trials. |
| **C-09** | Deduplication | Deduplicated primary records on `nct_id` and normalized child tables (`trial_conditions`, `sites`, `participant_flow`, `termination_reasons`). | Verified 15,000 unique `nct_id` records. |
| **C-10** | Participant Dropout Rate Calculation | Extracted `STARTED` (first period) and `COMPLETED` (final period) counts from `resultsSection.participantFlowModule` and computed `dropout_rate = 1 - (completed / started)`. | Computed valid dropout rates for 3,996 trials with posted results. |

---

## 3. Processed Data Dictionary (5 Normalized Tables)

### Table 1: `data/processed/trials.csv` (15,000 rows)
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `nct_id` | VARCHAR (PK) | Unique ClinicalTrials.gov study identifier (e.g., `NCT01918345`) |
| `brief_title` | TEXT | Cleaned short title of the clinical trial |
| `overall_status` | VARCHAR | Current status (`COMPLETED`, `TERMINATED`, `RECRUITING`, `WITHDRAWN`, etc.) |
| `phase` | VARCHAR | Standardized trial phase (`PHASE2`, `PHASE2/PHASE3`, `PHASE3`) |
| `enrollment_count` | FLOAT | Target or actual number of enrolled participants |
| `enrollment_type` | VARCHAR | `ACTUAL` or `ESTIMATED` |
| `lead_sponsor` | TEXT | Primary sponsoring organization |
| `sponsor_class` | VARCHAR | Sponsor category (`INDUSTRY`, `NIH`, `OTHER`, `FED`, etc.) |
| `intervention_types` | VARCHAR | Pipe-separated intervention types (`DRUG`, `BIOLOGICAL`, `DEVICE`, etc.) |
| `start_date` | DATE | Normalized trial start date (`YYYY-MM-DD`) |
| `start_year` | FLOAT | Four-digit calendar year of trial start |
| `primary_completion_date` | DATE | Date final data collection occurred for primary outcome |
| `completion_date` | DATE | Date study concluded completely |
| `enrollment_duration_days` | FLOAT | Days from `start_date` to `primary_completion_date` |
| `trial_duration_days` | FLOAT | Days from `start_date` to `completion_date` |
| `has_results` | BOOLEAN | Whether summary results are posted on ClinicalTrials.gov |
| `*_is_imputed` | BOOLEAN | Flags (`True`/`False`) indicating whether median imputation was applied |

### Table 2: `data/processed/trial_conditions.csv` (26,137 rows)
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `nct_id` | VARCHAR (FK) | Foreign key referencing `trials.nct_id` |
| `condition_clean` | TEXT | Standardized condition/disease name |
| `therapeutic_area` | VARCHAR | Mapped therapeutic category (16 categories + `Other`) |

### Table 3: `data/processed/sites.csv` (265,067 rows)
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `nct_id` | VARCHAR (FK) | Foreign key referencing `trials.nct_id` |
| `facility` | TEXT | Hospital, clinic, or research center name |
| `city` | VARCHAR | City of the trial site |
| `state` | VARCHAR | State or province |
| `country` | VARCHAR | Country name |
| `latitude` | FLOAT | Geographic latitude coordinate |
| `longitude` | FLOAT | Geographic longitude coordinate |

### Table 4: `data/processed/participant_flow.csv` (3,996 rows)
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `nct_id` | VARCHAR (PK, FK) | Foreign key referencing `trials.nct_id` |
| `started_participants` | INT | Total participants who started the study across arms |
| `completed_participants` | INT | Total participants who completed the final study period |
| `dropped_participants` | INT | `started_participants - completed_participants` |
| `dropout_rate` | FLOAT | Proportion of participants who dropped out (`0.0` to `1.0`) |
| `dropout_pct` | FLOAT | Dropout rate expressed as a percentage (`0.0` to `100.0`) |

### Table 5: `data/processed/termination_reasons.csv` (2,031 rows)
| Column | Data Type | Description |
| :--- | :--- | :--- |
| `nct_id` | VARCHAR (PK, FK) | Foreign key referencing `trials.nct_id` |
| `overall_status` | VARCHAR | `TERMINATED`, `SUSPENDED`, or `WITHDRAWN` |
| `why_stopped_raw` | TEXT | Original free-text termination explanation from registry |
| `termination_category` | VARCHAR | Standardized termination bucket (Rule C-08) |