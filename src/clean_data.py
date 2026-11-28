import json
import os
import re
import numpy as np
import pandas as pd

os.makedirs("data/processed", exist_ok=True)

with open("data/raw/clinical_trials_raw.json", "r", encoding="utf-8") as f:
    studies = json.load(f)

# --- Helper Functions for Rules C-02, C-05, C-06, C-07, C-08 ---

def parse_ctg_date(date_str):
    """C-02: Normalize YYYY, YYYY-MM, or YYYY-MM-DD into pandas Timestamp."""
    if not date_str or not isinstance(date_str, str):
        return pd.NaT
    date_str = date_str.strip()
    if re.match(r"^\d{4}$", date_str):
        date_str += "-01-01"
    elif re.match(r"^\d{4}-\d{2}$", date_str):
        date_str += "-01"
    return pd.to_datetime(date_str, errors="coerce")

def standardize_phase(phases_list):
    """C-05: Standardize phase strings into PHASE2, PHASE2/PHASE3, or PHASE3."""
    if not phases_list:
        return "UNKNOWN"
    joined = "/".join(sorted(set(p.upper().strip() for p in phases_list)))
    joined = re.sub(r"PHASE\s*2", "PHASE2", joined)
    joined = re.sub(r"PHASE\s*3", "PHASE3", joined)
    if "PHASE2" in joined and "PHASE3" in joined:
        return "PHASE2/PHASE3"
    if "PHASE2" in joined:
        return "PHASE2"
    if "PHASE3" in joined:
        return "PHASE3"
    return joined

def clean_text(text):
    """C-06: Strip extra whitespace and trailing punctuation."""
    if not text or not isinstance(text, str):
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"^[,;:\-\.\s]+|[,;:\-\.\s]+$", "", text)

THERAPEUTIC_KEYWORDS = {
    "Oncology": r"(cancer|carcinoma|tumor|tumour|neoplasm|leukemia|lymphoma|melanoma|myeloma|sarcoma|oncology|glioma|metasta\w+|adenocarcinoma|malignan\w+|hodgkin|neuroblastoma|mesothelioma|blastoma)",
    "Cardiovascular": r"(cardio\w+|heart|hypertension|coronary|myocardial|arrhythmia|atrial|vascular|atherosclerosis|thrombosis|angina|ischemi\w+|heart failure|hypertrophic|aortic|venous|embolism|blood pressure|lipid|cholesterol|dyslipidemia|hypercholesterolemia)",
    "Endocrinology & Metabolic": r"(diabetes|diabetic|glycemic|insulin|obesity|overweight|metabolic|thyroid|endocrin\w+|osteoporosis|pituitary|adrenal|polycystic ovary|pcos|hyperglycemia|hypoglycemia|weight loss)",
    "Neurology & Psychiatry": r"(alzheimer|parkinson|epilepsy|seizure|multiple sclerosis|neuropath\w+|migraine|headache|depression|depressive|schizophrenia|bipolar|anxiety|stroke|dementia|autism|adhd|insomnia|sleep|cognitive|neurolog\w+|psychiatr\w+|als|amyotrophic|huntington|tremor|cerebral|brain|spinal cord|spasticity|narcolepsy|ptsd|obsessive|addiction|substance use|alcohol|opioid|smoking|tobacco)",
    "Infectious Diseases": r"(hiv|hepatitis|covid|sars-cov|influenza|tuberculosis|malaria|bacterial|viral|infection|infectious|sepsis|pneumonia|vaccine|immunization|herpes|hpv|papillomavirus|fungal|candidiasis|clostridium|mrsa|dengue|ebola|zika|rsv|respiratory syncytial|meningitis|bacteremia|antimicrobial|antibiotic)",
    "Respiratory": r"(asthma|copd|pulmonary|respiratory|bronchitis|cystic fibrosis|interstitial lung|apnea|dyspnea|emphysema|bronchiectasis|lung|airway|rhinitis|sinusitis)",
    "Immunology & Rheumatology": r"(arthritis|lupus|psoriasis|psoriatic|crohn|colitis|autoimmune|inflammatory|immun\w+|spondylitis|fibromyalgia|gout|vasculitis|scleroderma|sjogren|allergy|allergic|transplant|graft|rejection|rheumat\w+)",
    "Gastroenterology & Hepatology": r"(gastro\w+|liver|hepatic|cirrhosis|pancreatitis|bowel|ulcer|esophag\w+|reflux|gerd|celiac|steatohepatitis|nash|nafld|constipation|diarrhea|biliary|cholecyst\w+|colon|rectal)",
    "Hematology": r"(anemia|hemophilia|sickle cell|thalassemia|coagulation|platelet|hematolog\w+|thrombocytopenia|neutropenia|myelodysplastic|polycythemia|hemorrhag\w+|bleeding|transfusion)",
    "Ophthalmology": r"(macular|glaucoma|cataract|retin\w+|ocular|ophthalm\w+|vision|eye|cornea\w+|uveitis|dry eye|myopia|amblyopia|blindness)",
    "Nephrology & Urology": r"(renal|kidney|nephro\w+|dialysis|urinary|prostate|prostatic|bladder|incontinence|erectile|ureter\w+|glomerulonephritis|ckd|esrd)",
    "Dermatology": r"(dermatitis|eczema|acne|skin|cutaneous|alopecia|vitiligo|urticaria|rosacea|wound|burn|ulcer|pruritus|hidradenitis)",
    "Musculoskeletal & Pain": r"(pain|osteoarthritis|back pain|fracture|musculoskeletal|tendon|ligament|joint|knee|hip|shoulder|spine|orthopedic|arthroplasty|sarcopenia|muscular dystrophy|myopathy|postoperative)",
    "Obstetrics & Gynecology": r"(pregnan\w+|endometriosis|uterine|fibroid|menopaus\w+|ovarian|cervical|fertility|infertility|ivf|contracepti\w+|preterm|preeclampsia|gynecolog\w+|obstetric|menstrual|vaginal|pelvic)",
    "Pediatrics & Rare/Genetic": r"(pediatric|neonatal|infant|premature|congenital|genetic|syndrome|hereditary|rare disease|lysosomal|gaucher|fabry|pompe|mucopolysaccharidosis)",
    "Healthy Volunteers & General": r"(healthy|pharmacokinetic|bioequivalence|safety|tolerability|dental|oral health|periodont\w+|gingivitis|nutrition|dietary|vitamin|deficiency)",
}

def classify_therapeutic_area(condition_str):
    """C-07: Map cleaned condition string to broad therapeutic area."""
    if not condition_str:
        return "Other"
    low = condition_str.lower()
    for area, pattern in THERAPEUTIC_KEYWORDS.items():
        if re.search(pattern, low):
            return area
    return "Other"

def classify_termination_reason(why_stopped):
    """C-08: Classify early termination/withdrawal text into standard buckets."""
    if not why_stopped or not isinstance(why_stopped, str):
        return "Not Provided"
    low = why_stopped.lower()
    if re.search(r"recruit|accrual|enroll|slow|lack of patient|insufficient patient", low):
        return "Recruitment / Accrual Difficulty"
    if re.search(r"futility|lack of efficacy|no efficacy|interim|ineffective", low):
        return "Futility / Lack of Efficacy"
    if re.search(r"safety|adverse|toxicity|side effect|dsmb|dmc|risk", low):
        return "Safety / Adverse Events"
    if re.search(r"fund|budget|financ|sponsor|business|strategic|resource|commercial|priorit", low):
        return "Sponsor / Funding / Business Decision"
    if re.search(r"covid|pandemic|supply|drug shortage|regulatory|protocol", low):
        return "Operational / Regulatory / Supply"
    return "Other"

# --- Extract Normalized Records from JSON ---
trials_rows = []
conditions_rows = []
sites_rows = []
flow_rows = []
term_rows = []

for s in studies:
    proto = s.get("protocolSection", {})
    ident = proto.get("identificationModule", {})
    status_mod = proto.get("statusModule", {})
    design_mod = proto.get("designModule", {})
    sponsor_mod = proto.get("sponsorCollaboratorsModule", {})
    cond_mod = proto.get("conditionsModule", {})
    arms_mod = proto.get("armsInterventionsModule", {})
    loc_mod = proto.get("contactsLocationsModule", {})

    nct_id = ident.get("nctId")
    if not nct_id:
        continue

    overall_status = status_mod.get("overallStatus", "UNKNOWN")
    phase_std = standardize_phase(design_mod.get("phases", []))
    enrollment = design_mod.get("enrollmentInfo", {}).get("count", np.nan)
    enrollment_type = design_mod.get("enrollmentInfo", {}).get("type", "")
    lead_sponsor = sponsor_mod.get("leadSponsor", {}).get("name", "")
    sponsor_class = sponsor_mod.get("leadSponsor", {}).get("class", "")

    interventions = arms_mod.get("interventions", [])
    intervention_types = "|".join(sorted(set(i.get("type", "") for i in interventions if i.get("type"))))

    start_date = parse_ctg_date(status_mod.get("startDateStruct", {}).get("date"))
    prim_comp_date = parse_ctg_date(status_mod.get("primaryCompletionDateStruct", {}).get("date"))
    comp_date = parse_ctg_date(status_mod.get("completionDateStruct", {}).get("date"))

    # C-03: Derive durations (in days)
    enrollment_duration_days = (prim_comp_date - start_date).days if pd.notna(start_date) and pd.notna(prim_comp_date) else np.nan
    trial_duration_days = (comp_date - start_date).days if pd.notna(start_date) and pd.notna(comp_date) else np.nan
    # Guard against negative durations from imprecise YYYY-01 approximations
    if pd.notna(enrollment_duration_days) and enrollment_duration_days < 0:
        enrollment_duration_days = np.nan
    if pd.notna(trial_duration_days) and trial_duration_days < 0:
        trial_duration_days = np.nan

    trials_rows.append({
        "nct_id": nct_id,
        "brief_title": clean_text(ident.get("briefTitle", "")),
        "overall_status": overall_status,
        "phase": phase_std,
        "enrollment_count": enrollment,
        "enrollment_type": enrollment_type,
        "lead_sponsor": clean_text(lead_sponsor),
        "sponsor_class": sponsor_class,
        "intervention_types": intervention_types,
        "start_date": start_date,
        "start_year": start_date.year if pd.notna(start_date) else np.nan,
        "primary_completion_date": prim_comp_date,
        "completion_date": comp_date,
        "enrollment_duration_days": enrollment_duration_days,
        "trial_duration_days": trial_duration_days,
        "has_results": s.get("hasResults", False),
    })

    # Table 2: trial_conditions (C-06 & C-07)
    mesh_terms = " ".join(
        m.get("term", "")
        for m in s.get("derivedSection", {}).get("conditionBrowseModule", {}).get("meshes", [])
    )
    for raw_cond in cond_mod.get("conditions", []):
        cleaned_c = clean_text(raw_cond)
        if cleaned_c:
            area = classify_therapeutic_area(cleaned_c)
            if area == "Other" and mesh_terms:
                area = classify_therapeutic_area(mesh_terms)
            conditions_rows.append({
                "nct_id": nct_id,
                "condition_clean": cleaned_c,
                "therapeutic_area": area,
            })

    # Table 3: sites
    for loc in loc_mod.get("locations", []):
        geo = loc.get("geoPoint", {})
        sites_rows.append({
            "nct_id": nct_id,
            "facility": clean_text(loc.get("facility", "")),
            "city": clean_text(loc.get("city", "")),
            "state": clean_text(loc.get("state", "")),
            "country": clean_text(loc.get("country", "")),
            "latitude": geo.get("lat", np.nan),
            "longitude": geo.get("lon", np.nan),
        })

    # Table 4: participant_flow (C-10: Dropout calculation)
    flow_mod = s.get("resultsSection", {}).get("participantFlowModule", {})
    periods = flow_mod.get("periods", [])
    if periods:
        # Sum STARTED in first period and COMPLETED in final period across groups
        first_milestones = periods[0].get("milestones", [])
        last_milestones = periods[-1].get("milestones", [])

        started_total = 0
        for m in first_milestones:
            if m.get("type", "").upper() == "STARTED":
                for ach in m.get("achievements", []):
                    val = ach.get("numSubjects")
                    if val is not None and str(val).isdigit():
                        started_total += int(val)

        completed_total = 0
        for m in last_milestones:
            if m.get("type", "").upper() == "COMPLETED":
                for ach in m.get("achievements", []):
                    val = ach.get("numSubjects")
                    if val is not None and str(val).isdigit():
                        completed_total += int(val)

        if started_total > 0 and completed_total <= started_total:
            dropout_rate = round(1.0 - (completed_total / started_total), 6)
            flow_rows.append({
                "nct_id": nct_id,
                "started_participants": started_total,
                "completed_participants": completed_total,
                "dropped_participants": started_total - completed_total,
                "dropout_rate": dropout_rate,
                "dropout_pct": round(dropout_rate * 100, 2),
            })

    # Table 5: termination_reasons (C-08)
    why_stopped = status_mod.get("whyStopped")
    if overall_status in {"TERMINATED", "SUSPENDED", "WITHDRAWN"} or why_stopped:
        term_rows.append({
            "nct_id": nct_id,
            "overall_status": overall_status,
            "why_stopped_raw": clean_text(why_stopped or ""),
            "termination_category": classify_termination_reason(why_stopped),
        })

# --- Build DataFrames & Apply C-09 (Deduplication) & C-04 (Median Imputation + Flag) ---
df_trials = pd.DataFrame(trials_rows).drop_duplicates(subset=["nct_id"]).reset_index(drop=True)
df_conditions = pd.DataFrame(conditions_rows).drop_duplicates().reset_index(drop=True)
df_sites = pd.DataFrame(sites_rows).drop_duplicates().reset_index(drop=True)
df_flow = pd.DataFrame(flow_rows).drop_duplicates(subset=["nct_id"]).reset_index(drop=True)
df_term = pd.DataFrame(term_rows).drop_duplicates(subset=["nct_id"]).reset_index(drop=True)

# C-01: Drop columns with >40% nulls (protecting core duration/date fields)
protected_cols = {
    "nct_id", "overall_status", "phase", "start_date",
    "primary_completion_date", "completion_date",
    "enrollment_duration_days", "trial_duration_days"
}
for col in list(df_trials.columns):
    if col not in protected_cols and df_trials[col].isnull().mean() > 0.40:
        print(f"C-01 Dropped column (>40% null): {col}")
        df_trials.drop(columns=[col], inplace=True)

# C-04: Median imputation within same phase + explicit imputation flag (for Week 3 exclusion)
for num_col in ["enrollment_count", "enrollment_duration_days", "trial_duration_days"]:
    flag_col = f"{num_col}_is_imputed"
    df_trials[flag_col] = df_trials[num_col].isnull()
    df_trials[num_col] = df_trials.groupby("phase")[num_col].transform(
        lambda x: x.fillna(x.median())
    )

# Save all 5 processed tables
df_trials.to_csv("data/processed/trials.csv", index=False)
df_conditions.to_csv("data/processed/trial_conditions.csv", index=False)
df_sites.to_csv("data/processed/sites.csv", index=False)
df_flow.to_csv("data/processed/participant_flow.csv", index=False)
df_term.to_csv("data/processed/termination_reasons.csv", index=False)

# Summary Validation Printout
mapped_pct = (df_conditions["therapeutic_area"] != "Other").mean() * 100
print("\n=== WEEK 1 CLEANING SUMMARY ===")
print(f"1. trials.csv           : {len(df_trials):,} unique trials")
print(f"2. trial_conditions.csv : {len(df_conditions):,} rows (Therapeutic Area Mapped: {mapped_pct:.1f}% | Target: >=85%)")
print(f"3. sites.csv            : {len(df_sites):,} site locations")
print(f"4. participant_flow.csv : {len(df_flow):,} trials with valid dropout rates")
print(f"5. termination_reasons  : {len(df_term):,} stopped/terminated records")