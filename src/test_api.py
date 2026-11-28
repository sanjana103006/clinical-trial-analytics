import requests

url = "https://clinicaltrials.gov/api/v2/studies"
params = {
    "pageSize": 10,
    "countTotal": "true",
    "filter.advanced": (
        "AREA[StudyType]INTERVENTIONAL AND "
        "(AREA[Phase]PHASE2 OR AREA[Phase]PHASE3) AND "
        "AREA[StartDate]RANGE[2010-01-01,MAX]"
    ),
}

resp = requests.get(url, params=params, timeout=30)
resp.raise_for_status()
data = resp.json()

print("Total matching studies:", data.get("totalCount"))
for s in data.get("studies", []):
    ident = s["protocolSection"]["identificationModule"]
    phases = s["protocolSection"].get("designModule", {}).get("phases", [])
    print(ident["nctId"], "|", phases, "|", ident["briefTitle"][:60])