"""Pull Global Fishing Watch data for the North Sea jamming scenario (9 Nov 2026).

Usage (needs a GFW API token, https://globalfishingwatch.org/our-apis/tokens):
    set GFW_API_TOKEN=...        (Windows)   /   export GFW_API_TOKEN=...
    python fetch_gfw_north_sea.py

Every step is independent: a failing step is logged and the rest still run.
Writes next to this script:
    sar_ais_matched.csv, sar_dark_unmatched.csv   GFW Sentinel-1 detections, hourly, 0.01 deg cells
    ais_presence_pass_hours_offport.csv            AIS vessel-hours per cell, every hour 8-9 Nov
    ais_by_vessel.json                             hourly cells per vessel id (coarse real tracks), 9 Nov
    vessel_info.json                               identity (name, flag, type, MMSI) for those ids
    gaps_events.json                               GFW "AIS off" (gap) events in the area, 8-10 Nov
    convoy_search.json                             identity search for Lady R, Lady D, Maia-1, Stoikiy
    fetch_log.txt
"""
import csv, json, os, sys, time, traceback
from pathlib import Path
import requests

HERE = Path(__file__).resolve().parent
TOKEN = os.environ.get("GFW_API_TOKEN", "").strip()
if not TOKEN:
    sys.exit("GFW_API_TOKEN is not set")
API = "https://gateway.api.globalfishingwatch.org/v3"
H = {"Authorization": f"Bearer {TOKEN}"}
W, S, E, N = 3.0, 53.9, 7.0, 55.5
AOI = {"type": "Polygon", "coordinates": [[[W, S], [E, S], [E, N], [W, N], [W, S]]]}
LOG = open(HERE / "fetch_log.txt", "w", encoding="utf-8")


def log(*a):
    msg = " ".join(str(x) for x in a)
    print(msg); LOG.write(msg + "\n"); LOG.flush()


def step(fn):
    def run():
        try:
            log(f"== {fn.__name__}")
            fn()
        except Exception as e:  # keep going
            log(f"!! {fn.__name__} failed: {e}")
            if isinstance(e, requests.HTTPError):
                log(e.response.text[:800])
            LOG.write(traceback.format_exc())
    return run


def report(dataset, dates, group_by=None, filt=None):
    params = {"spatial-resolution": "HIGH", "temporal-resolution": "HOURLY",
              "datasets[0]": dataset, "date-range": dates, "format": "JSON"}
    if group_by:
        params["group-by"] = group_by
    if filt:
        params["filters[0]"] = filt
    for attempt in range(3):
        r = requests.post(f"{API}/4wings/report", params=params, headers=H, json={"geojson": AOI}, timeout=300)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(10 * (attempt + 1)); continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def rows_of(js):
    """Flatten a 4wings JSON report into a list of dicts, whatever the dataset version key is."""
    out = []
    for entry in js.get("entries", []):
        for _, items in entry.items():
            out.extend(items or [])
    return out


def write_csv(name, rows, fields):
    with open(HERE / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    log(f"{name}: {len(rows)} rows")


@step
def sar():
    for fname, flt in (("sar_ais_matched.csv", "matched='true'"), ("sar_dark_unmatched.csv", "matched='false'")):
        js = report("public-global-sar-presence:latest", "2026-11-08,2026-11-11", filt=flt)
        (HERE / fname.replace(".csv", ".raw.json")).write_text(json.dumps(js))
        rows = [{"date_utc": r.get("date"), "lat": r.get("lat"), "lon": r.get("lon"),
                 "detections": r.get("detections", r.get("hours", 1)), "vessel_ids": r.get("vesselIDs", "")}
                for r in rows_of(js)]
        write_csv(fname, rows, ["date_utc", "lat", "lon", "detections", "vessel_ids"])


@step
def presence():
    js = report("public-global-presence:latest", "2026-11-08,2026-11-10")
    rows = [{"date_utc": r.get("date"), "lat": r.get("lat"), "lon": r.get("lon"), "vessel_hours": r.get("hours")}
            for r in rows_of(js)]
    write_csv("ais_presence_pass_hours_offport.csv", rows, ["date_utc", "lat", "lon", "vessel_hours"])


VESSEL_IDS = set()


@step
def by_vessel():
    js = report("public-global-presence:latest", "2026-11-09,2026-11-10", group_by="VESSEL_ID")
    tracks = {}
    for r in rows_of(js):
        vid = r.get("vesselId") or r.get("vessel_id") or r.get("id")
        if not vid:
            continue
        tracks.setdefault(vid, []).append({"t": r.get("date"), "lat": r.get("lat"), "lon": r.get("lon"),
                                           "h": r.get("hours"), "name": r.get("shipName"), "flag": r.get("flag"),
                                           "mmsi": r.get("mmsi"), "type": r.get("vesselType") or r.get("geartype")})
    for v in tracks.values():
        v.sort(key=lambda p: p["t"] or "")
    VESSEL_IDS.update(tracks)
    (HERE / "ais_by_vessel.json").write_text(json.dumps(tracks))
    log(f"ais_by_vessel.json: {len(tracks)} vessels, {sum(len(v) for v in tracks.values())} cells")


@step
def vessel_info():
    ids = sorted(VESSEL_IDS)
    info = {}
    for i in range(0, len(ids), 50):
        params = {"datasets[0]": "public-global-vessel-identity:latest"}
        for k, vid in enumerate(ids[i:i + 50]):
            params[f"ids[{k}]"] = vid
        r = requests.get(f"{API}/vessels", params=params, headers=H, timeout=120)
        r.raise_for_status()
        for e in r.json().get("entries", []):
            reg = (e.get("registryInfo") or [{}])[0] if e.get("registryInfo") else {}
            ss = (e.get("selfReportedInfo") or [{}])[0]
            comb = (e.get("combinedSourcesInfo") or [{}])[0]
            info[ss.get("id") or e.get("id")] = {
                "name": ss.get("shipname") or reg.get("shipname"), "mmsi": ss.get("ssvid"),
                "flag": ss.get("flag") or reg.get("flag"),
                "type": ((comb.get("shiptypes") or [{}])[0]).get("name"),
                "length_m": reg.get("lengthM"), "imo": ss.get("imo") or reg.get("imo")}
    (HERE / "vessel_info.json").write_text(json.dumps(info, indent=1))
    log(f"vessel_info.json: {len(info)} vessels")


@step
def gaps():
    body = {"datasets": ["public-global-gaps-events:latest"], "startDate": "2026-11-08", "endDate": "2026-11-11",
            "geometry": AOI}
    r = requests.post(f"{API}/events", params={"offset": 0, "limit": 500}, headers=H, json=body, timeout=180)
    r.raise_for_status()
    (HERE / "gaps_events.json").write_text(json.dumps(r.json(), indent=1))
    log(f"gaps_events.json: {len(r.json().get('entries', []))} events")


@step
def convoy():
    out = {}
    for q in ("LADY R", "LADY D", "MAIA-1", "MAIA 1", "STOIKIY", "STOYKIY"):
        r = requests.get(f"{API}/vessels/search", headers=H, timeout=60,
                         params={"query": q, "datasets[0]": "public-global-vessel-identity:latest", "limit": 5})
        r.raise_for_status()
        out[q] = r.json().get("entries", [])
        log(f"search {q}: {len(out[q])} hits")
    (HERE / "convoy_search.json").write_text(json.dumps(out, indent=1))


for s in (sar, presence, by_vessel, vessel_info, gaps, convoy):
    s()
log("done")
