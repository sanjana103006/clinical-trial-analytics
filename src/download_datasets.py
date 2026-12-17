import csv
import io
import json
import sys
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"
PAGE_SIZE = 100
REQUEST_TIMEOUT = (10, 180)
FILTER_EXPR = (
    "AREA[StudyType]INTERVENTIONAL AND "
    "(AREA[Phase]PHASE2 OR AREA[Phase]PHASE3) AND "
    "AREA[StartDate]RANGE[2010-01-01,MAX]"
)

def create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ClinicalTrialResearch/1.0",
        "Accept": "application/json, text/csv, */*",
    })
    retries = Retry(
        total=8,
        connect=5,
        read=8,
        status=5,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def download_json(output_path: str, max_records: int = 15000):
    print("--- Starting JSON Download ---")
    session = create_session()
    all_studies = []
    page_token = None
    page = 1

    while True:
        params = {
            "format": "json",
            "pageSize": PAGE_SIZE,
            "filter.advanced": FILTER_EXPR,
        }
        if page == 1:
            params["countTotal"] = "true"
        if page_token:
            params["pageToken"] = page_token

        resp = session.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        payload = resp.json()

        if page == 1:
            print(f"Total matching studies in registry: {payload.get('totalCount')}")

        batch = payload.get("studies", [])
        if not batch:
            break

        all_studies.extend(batch)
        print(f"JSON Page {page}: fetched {len(batch)} (total: {len(all_studies)})")

        if max_records and len(all_studies) >= max_records:
            all_studies = all_studies[:max_records]
            break

        page_token = payload.get("nextPageToken")
        if not page_token:
            break

        page += 1
        time.sleep(0.5)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_studies, f)

    print(f"Saved {len(all_studies)} JSON records to {output_path}\n")


def download_csv(output_path: str, max_records: int = 15000):
    print("--- Starting CSV Download ---")
    session = create_session()
    page_token = None
    page = 1
    total_rows = 0

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        while True:
            params = {
                "format": "csv",
                "pageSize": PAGE_SIZE,
                "filter.advanced": FILTER_EXPR,
            }
            if page_token:
                params["pageToken"] = page_token

            resp = session.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()

            reader = csv.reader(io.StringIO(resp.text))
            rows = list(reader)
            if not rows:
                break

            if max_records:
                remaining = max_records - total_rows
                if remaining <= 0:
                    break
                rows = rows[: remaining + 1] if page == 1 else rows[:remaining]

            writer.writerows(rows)
            batch_count = len(rows) - (1 if page == 1 else 0)
            total_rows += batch_count
            print(f"CSV Page {page}: fetched {batch_count} rows (total: {total_rows})")

            if max_records and total_rows >= max_records:
                break

            page_token = resp.headers.get("x-next-page-token")
            if not page_token:
                break

            page += 1
            time.sleep(0.5)

    print(f"Saved {total_rows} clean CSV rows to {output_path}\n")


if __name__ == "__main__":
    download_json("data/raw/clinical_trials_raw.json", max_records=15000)
    download_csv("data/raw/clinical_trials_raw.csv", max_records=15000)