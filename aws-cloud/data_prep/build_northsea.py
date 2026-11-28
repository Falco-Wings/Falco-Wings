"""Build the North Sea (9 Nov 2026) demo data set from the real openEO + GFW outputs.

Real inputs: north_sea/ship_detection/output (detections_matched.csv, backdrop_*_4326.png, chips/,
ship_map.html for the backdrop bounds) and north_sea/gfw (GFW SAR + AIS presence csvs).
Simulated output (labelled in the data and UI): AIS vessel tracks. GFW's per-vessel endpoint
answered 404 "temporarily unavailable", so tracks are synthesised to pass through the real
AIS-matched Sentinel-1 positions at pass time; 'went dark' vessels end near real dark candidates.

usage: python build_northsea.py <north_sea dir> <site dir>   -> prints the chosen lead + Falco box
"""
import csv, json, math, random, re, sys
from pathlib import Path
from PIL import Image

ns, site = Path(sys.argv[1]), Path(sys.argv[2])
out = site / "data" / "northsea"; out.mkdir(parents=True, exist_ok=True)
img = site / "img" / "northsea"; (img / "chips").mkdir(parents=True, exist_ok=True)
sd, gfw = ns / "ship_detection" / "output", ns / "gfw"
rnd = random.Random(911)

DATE = "2026-11-09"
PASS_T = {"am": "2026-11-09T06:04:00Z", "pm": "2026-11-09T17:16:00Z"}
PASS_MIN = {"am": 6 * 60 + 4, "pm": 17 * 60 + 16}
PLATFORM = {"am": "Sentinel-1C", "pm": "Sentinel-1C"}
REPORTED = (3.5, 54.2, 6.5, 55.2)          # lon_min, lat_min, lon_max, lat_max
BOX = (53.6, 55.8, 2.6, 7.4)               # lat_min, lat_max, lon_min, lon_max for simulated tracks
EVENT_MIN = 17 * 60 + 15
BOX_KM = 20.0                              # Falco search box size (square)

# ---------- backdrops + chips ----------
html_f = sd / "ship_map.html"
over = {}
if html_f.exists():
    m = re.search(r"OVER=(\{.*?\})\s*,\s*STATUS=", html_f.read_text(encoding="utf-8"), re.S)
    over = json.loads(m.group(1)) if m else {}
if (sd / "backdrop_bounds.json").exists():
    over.update({k: [None, v] for k, v in json.load(open(sd / "backdrop_bounds.json")).items()})
bounds = {}
for p in ("am", "pm"):
    if p not in over or not (sd / f"backdrop_{p}_4326.png").exists():
        continue
    (s, w), (n, e) = over[p][1]
    bounds[p] = [[w, s], [e, n]]
    im = Image.open(sd / f"backdrop_{p}_4326.png").convert("RGBA")
    im = im.resize((im.width * 3 // 4, im.height * 3 // 4), Image.LANCZOS)
    im.save(img / f"backdrop_{p}.webp", "WEBP", quality=70, method=6)
chips = set()
for f in sorted((sd / "chips").glob("*.png")) if (sd / "chips").exists() else []:
    im = Image.open(f).convert("RGB"); im.thumbnail((360, 360))
    im.save(img / "chips" / (f.stem + ".webp"), "WEBP", quality=78); chips.add(f.stem)

# ---------- detections ----------
dets = {"am": [], "pm": []}
for r in csv.DictReader(open(sd / "detections_matched.csv")):
    if r["pass"] not in dets:
        continue
    dets[r["pass"]].append({
        "id": r["det_id"], "pass": r["pass"], "time": PASS_T[r["pass"]],
        "lat": float(r["lat"]), "lon": float(r["lon"]), "status": r["status"],
        "extent_m": int(float(r["extent_m"])), "area_m2": int(float(r["area_m2"])),
        "peak_vv_db": float(r["peak_vv_db"]), "peak_vh_db": float(r["peak_vh_db"]),
        "gfw_match": r["gfw_match"], "n_px": int(float(r["n_pixels"])),
        "chip": f"img/northsea/chips/{r['det_id']}.webp" if r["det_id"] in chips else None})
# Static-object fallback where only one pass covers the sea: offshore wind farms (approximate centres,
# radius in km). Any detection inside one is a turbine/substation candidate, not a ship.
WIND_FARMS = [("BARD Offshore 1", 54.36, 5.98, 5.5), ("Veja Mate", 54.32, 5.87, 4.5), ("Deutsche Bucht", 54.31, 5.80, 3.5),
              ("Global Tech I", 54.50, 6.36, 4.5), ("Hohe See", 54.44, 6.32, 4.5), ("Albatros", 54.48, 6.43, 3.0),
              ("Gemini", 54.04, 5.96, 8.0), ("Trianel Borkum", 54.04, 6.46, 4.0), ("Alpha Ventus", 54.01, 6.60, 2.0),
              ("Merkur", 54.04, 6.55, 4.0), ("Borkum Riffgrund 1/2", 53.97, 6.53, 5.0), ("Gode Wind", 54.05, 7.00, 6.0),
              ("Nordsee One", 53.98, 6.81, 4.0), ("Meerwind / Nordsee Ost", 54.43, 7.69, 5.0)]
def wind_farm(lat, lon):
    if (54.24 <= lat <= 54.46 and 5.70 <= lon <= 6.48) or (54.44 <= lat <= 54.57 and 6.12 <= lon <= 6.50):   # German Bight cluster incl. extensions
        return "German Bight wind-farm zone"
    for nm, la, lo, r in WIND_FARMS:
        if math.hypot((lat - la) * 111.32, (lon - lo) * 111.32 * math.cos(math.radians(la))) <= r:
            return nm
    return None
def neighbours(d, pool, km=1.5):
    return sum(1 for o in pool if o is not d and
               math.hypot((o["lat"] - d["lat"]) * 111.32, (o["lon"] - d["lon"]) * 111.32 * math.cos(math.radians(d["lat"]))) <= km)
big = {p: [d for d in dets[p] if d["n_px"] >= 5] for p in dets}
for p in dets:
    for d in dets[p]:
        wf = wind_farm(d["lat"], d["lon"])
        if not wf and d["status"] != "ais_present" and d["n_px"] >= 5 and neighbours(d, big[p], 3.0) >= 6:
            wf = "dense cluster (turbine or platform field)"
        if not wf and d["lon"] > 6.95:
            wf = "edge of the scene (masking seam)"
        if wf and d["status"] != "static_object":
            d["status"], d["static_reason"] = "static_object", f"inside {wf} wind farm"
# Keep the state item small (DynamoDB 400 KB) and the map readable: drop speckle (< 5 px, i.e. < ~40 m)
# and wind-farm turbines; their counts are kept in "filtered".
filtered = {}
for p in dets:
    keep, f = [], {"speckle_lt5px": 0, "fixed_structure": 0}
    for d in dets[p]:
        if d["n_px"] < 5:
            f["speckle_lt5px"] += 1
        elif d.get("static_reason"):
            f["fixed_structure"] += 1
        else:
            keep.append(d)
    dets[p], filtered[p] = keep, f
for p in dets:
    json.dump({"pass": p, "filtered": filtered[p], "time": PASS_T[p], "platform": PLATFORM[p],
               "backdrop": {"url": f"img/northsea/backdrop_{p}.webp", "bounds": bounds[p]} if p in bounds else None,
               "source": "CDSE openEO, adapted ESA APEx ship_detection (real run 28 Nov 2026); static objects = bright in both passes or inside a known wind farm",
               "detections": dets[p]}, open(out / f"s1_{p}.json", "w"))

# ---------- GFW real layers ----------
pres = [{"t": r["date_utc"], "lat": float(r["lat"]), "lon": float(r["lon"]), "vh": float(r["vessel_hours"])}
        for r in csv.DictReader(open(gfw / "ais_presence_pass_hours_offport.csv"))
        if r["date_utc"] in (f"{DATE} 06:00", f"{DATE} 17:00")]
sar = []
for fn, cls in (("sar_ais_matched.csv", "matched"), ("sar_dark_unmatched.csv", "dark")):
    for r in csv.DictReader(open(gfw / fn)):
        if r["date_utc"].startswith(DATE):
            sar.append({"t": r["date_utc"], "lat": float(r["lat"]), "lon": float(r["lon"]), "cls": cls})
json.dump({"presence": pres, "sar": sar,
           "source": "Global Fishing Watch API v3 (public-global-presence v5.0, public-global-sar-presence v5.0)"},
          open(out / "gfw_real.json", "w"))

# ---------- choose the lead: best dark candidate in the 17:16 pass inside the reported area ----------
def inside_rep(d):
    return REPORTED[0] <= d["lon"] <= REPORTED[2] and REPORTED[1] <= d["lat"] <= REPORTED[3]
cands = [d for d in dets["pm"] if d["status"] == "dark_candidate" and inside_rep(d)]
cands.sort(key=lambda d: (-min(d["extent_m"], 250), -d["peak_vv_db"]))
LEAD_ID = "pm-1670"   # isolated 216 m dark target, open water, clear of wind farms (picked 28 Nov)
lead = next((d for d in cands if d["id"] == LEAD_ID), cands[0] if cands else None)

# ---------- simulated AIS tracks ----------
KM = 111.32
def kmlon(lat): return KM * math.cos(math.radians(lat))
def move(lat, lon, hdg, km):
    return lat + km * math.cos(math.radians(hdg)) / KM, lon + km * math.sin(math.radians(hdg)) / kmlon(lat)
def inbox(la, lo): return BOX[0] <= la <= BOX[1] and BOX[2] <= lo <= BOX[3]
TYPES = ["cargo", "tanker", "cargo", "container", "bulk carrier", "offshore supply", "fishing", "ro-ro", "tug"]
FLAGS = ["NL", "DE", "DK", "NO", "GB", "PA", "LR", "MT", "MH", "CY", "BS"]
vessels, n = [], 0

def make(kind, alat, alon, amin, hdg, kn, t0=0, t1=18 * 60, gaps=(), vtype=None, length=None):
    global n
    n += 1
    pts = []
    for m in range(t0, t1 + 1, 10):
        if any(g0 <= m < g1 for g0, g1 in gaps):
            continue
        if kind == "anchored":
            la, lo = alat + rnd.gauss(0, 0.0015), alon + rnd.gauss(0, 0.0025)
        else:
            la, lo = move(alat, alon, hdg, (m - amin) / 60 * kn * 1.852)
            la += rnd.gauss(0, 0.0006); lo += rnd.gauss(0, 0.001)
        if inbox(la, lo):
            pts.append([m, round(la, 5), round(lo, 5), round(0 if kind == "anchored" else kn + rnd.gauss(0, .4), 1)])
    v = {"id": f"SIM-{n:03d}", "name": f"Vessel {n:03d}", "type": vtype or rnd.choice(TYPES),
         "length_m": length or rnd.choice([80, 110, 140, 180, 230, 290]), "flag": rnd.choice(FLAGS), "pts": pts}
    if len(pts) >= 3:
        vessels.append(v)
    return v

def lane_heading(lat, lon):
    # German Bight western approach TSS (E-W near 54.0-54.3N) and the N-S Rotterdam - Skagen routes
    if lat < 54.35:
        return rnd.choice([rnd.uniform(80, 100), rnd.uniform(260, 280)])
    return rnd.choice([rnd.uniform(10, 30), rnd.uniform(190, 210), rnd.uniform(40, 60), rnd.uniform(220, 240)])

for p in ("am", "pm"):
    for d in dets[p]:
        if d["status"] != "ais_present":
            continue
        if d["extent_m"] < 60 and rnd.random() < 0.6:      # small returns: fishing / service, often slow
            make("anchored", d["lat"], d["lon"], PASS_MIN[p], 0, 0, vtype=rnd.choice(["fishing", "offshore supply"]), length=rnd.choice([30, 45, 60]))
        else:
            make("moving", d["lat"], d["lon"], PASS_MIN[p], lane_heading(d["lat"], d["lon"]), rnd.uniform(8, 15))
for _ in range(18):
    la, lo = rnd.uniform(53.95, 55.45), rnd.uniform(3.1, 6.9)
    make("moving", la, lo, rnd.randint(0, 1080), lane_heading(la, lo), rnd.uniform(8, 14))

# vessels that switch AIS off, ending near real dark candidates (the lead first)
plan = []
if lead:
    plan.append((lead, 13 * 60 + 40, 30.0, 10.0, "cargo", 120, None))
others = [d for d in dets["pm"] if d["status"] == "dark_candidate" and d is not lead and d["extent_m"] >= 60]
rnd.shuffle(others)
for d, (tl, back, kn, vt, L, reap) in zip(others[:3], [(11 * 60 + 5, 20.0, 8.0, "fishing", 40, 15 * 60 + 30),
                                                       (9 * 60 + 50, 25.0, 9.0, "tanker", 183, None),
                                                       (14 * 60 + 20, 12.0, 7.0, "offshore supply", 70, None)]):
    plan.append((d, tl, back, kn, vt, L, reap))
dark_truth = []
for d, tlast, back_km, kn, vt, L, reap in plan:
    hdg = rnd.choice([rnd.uniform(15, 35), rnd.uniform(195, 215), rnd.uniform(255, 275)])
    la0, lo0 = move(d["lat"], d["lon"], hdg + 180, back_km)
    v = make("moving", la0, lo0, tlast, hdg, kn, t0=max(0, tlast - 9 * 60), gaps=[(tlast + 1, reap or 99999)], vtype=vt, length=L)
    if reap and v["pts"]:
        la1, lo1 = move(d["lat"], d["lon"], hdg, 25)
        v["pts"] = [q for q in v["pts"] if q[0] <= tlast]
        for m in range(reap, 18 * 60 + 1, 10):
            la, lo = move(la1, lo1, hdg, (m - reap) / 60 * kn * 1.852)
            if inbox(la, lo): v["pts"].append([m, round(la, 5), round(lo, 5), kn])
    dark_truth.append({"vessel": v["id"], "near_det": d["id"]})

rnd.shuffle(vessels)
ren = {}
for i, v in enumerate(vessels, 1):
    ren[v["id"]] = f"SIM-{i:03d}"; v["id"] = f"SIM-{i:03d}"; v["name"] = f"Vessel {i:03d}"
for d in dark_truth: d["vessel"] = ren[d["vessel"]]
json.dump({"date": DATE, "t_unit": "minutes since 00:00 UTC", "step_min": 10, "simulated": True,
           "source": "Radar and AIS presence: real (CDSE openEO, GFW 9 Nov 2026).",
           "note": "Track geometry simulated: anchored to real AIS-matched Sentinel-1 detections at pass time. "
                   "Vessel names/IDs are placeholders. GFW per-vessel endpoint was unavailable when pulled.",
           "vessels": vessels}, open(out / "ais_history.json", "w"), separators=(",", ":"))

# ---------- Falco box on the lead ----------
res = {"vessels": len(vessels), "dark_plan": dark_truth,
       "counts": {p: {s: sum(d["status"] == s for d in dets[p]) for s in ("dark_candidate", "ais_present", "static_object")} for p in dets},
       "dark_inside_reported_pm": len(cands)}
if lead:
    hh = BOX_KM / 2 / KM
    hw = BOX_KM / 2 / kmlon(lead["lat"])
    box = [round(lead["lon"] - hw, 4), round(lead["lat"] - hh, 4), round(lead["lon"] + hw, 4), round(lead["lat"] + hh, 4)]
    res["lead"] = {k: lead[k] for k in ("id", "lat", "lon", "extent_m", "peak_vv_db")}
    res["box"] = box
    res["box_int32_1e7"] = [int(round(v * 1e7)) for v in box]
    res["top_dark_inside_reported"] = [{k: d[k] for k in ("id", "lat", "lon", "extent_m", "peak_vv_db")} for d in cands[:8]]
json.dump(res, open(out / "build_summary.json", "w"), indent=1)
print(json.dumps(res, indent=1))
