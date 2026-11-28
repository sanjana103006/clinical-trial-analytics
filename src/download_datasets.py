import csv
import io
import sys
import time
import requests

# Increase CSV field size limit for long eligibility/outcome text blocks
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"
FILTER_EXPR = (
    "AREA[StudyType]INTERVENTIONAL AND "
    "(AREA[Phase]PHASE2 OR AREA[Phase]PHASE3) AND "
    "AREA[StartDate]RANGE[2010-01-01,MAX]"
)

def download_csv(output_path: str, max_records: int | None = 15000):
    print("--- Starting CSV Download ---")
    page_token = None
    page = 1
    total_rows = 0

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        while True:
            params = {
                "format": "csv",
                "pageSize": 1000,
                "filter.advanced": FILTER_EXPR,
            }
            if page_token:
                params["pageToken"] = page_token

            resp = requests.get(BASE_URL, params=params, timeout=60)
            resp.raise_for_status()

            reader = csv.reader(io.StringIO(resp.text))
            rows = list(reader)
            if not rows:
                break

            # API returns header row only on Page 1
            data_rows = rows
            if not data_rows:
                break

            if max_records:
                remaining = max_records - total_rows
                if remaining <= 0:
                    break
                data_rows = data_rows[: remaining + 1] if page == 1 else data_rows[:remaining]

            writer.writerows(data_rows)
            batch_count = len(data_rows) - (1 if page == 1 else 0)
            total_rows += batch_count
            print(f"CSV Page {page}: fetched {batch_count} rows (total: {total_rows})")

            if max_records and total_rows >= max_records:
                break

            page_token = resp.headers.get("x-next-page-token")
            if not page_token:
                break

            page += 1
            time.sleep(0.2)

    print(f"Saved {total_rows} clean CSV rows to {output_path}")

if __name__ == "__main__":
    download_csv("data/raw/clinical_trials_raw.csv", max_records=15000)