"""Pull GFW data for Falco Wings demo candidate A (6 Nov 2026, Constanta-Varna offshore).

Usage:
    pip install requests
    export GFW_API_TOKEN=...   # from https://globalfishingwatch.org/our-apis/tokens
    python fetch_gfw_candidate_a.py

Writes:
    sar_detections.json  - GFW Sentinel-1 vessel detections, hourly, per ~0.01 deg cell,
                           split into AIS-matched / not matched (dark ships)
    ais_presence.json    - AIS vessel presence, hourly, per cell and vessel id
NOTE: written against the GFW API v3 docs, not yet run. If a parameter is rejected,
check https://globalfishingwatch.org/our-apis/documentation#4wings-api
"""
import json, os, requests

TOKEN = os.environ["GFW_API_TOKEN"]
BASE = "https://gateway.api.globalfishingwatch.org/v3/4wings/report"
DATES = "2026-11-06,2026-11-07"
AOI = {"type": "Polygon", "coordinates": [[[28.6, 43.0], [30.5, 43.0], [30.5, 44.6], [28.6, 44.6], [28.6, 43.0]]]}
H = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}

def report(dataset, group_by, extra=None):
    params = {
        "spatial-resolution": "HIGH",
        "temporal-resolution": "HOURLY",
        "datasets[0]": dataset,
        "date-range": DATES,
        "format": "JSON",
    }
    if group_by:
        params["group-by"] = group_by
    if extra:
        params.update(extra)
    r = requests.post(BASE, params=params, headers=H, json={"geojson": AOI}, timeout=120)
    r.raise_for_status()
    return r.json()

for name, fltr in [("matched", "matched='true'"), ("dark", "matched='false'")]:
    data = report("public-global-sar-presence:latest", None, {"filters[0]": fltr})
    json.dump(data, open(f"sar_detections_{name}.json", "w"), indent=1)
    print("SAR", name, "saved")

data = report("public-global-presence:latest", "VESSEL_ID")
json.dump(data, open("ais_presence.json", "w"), indent=1)
print("AIS presence saved")
