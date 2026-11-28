"""Build the static demo data set for the AWS demo from the real 6 Nov 2026 outputs.

Real inputs (from ship_detection/ and data/gfw_candidateA_2026-11-06/):
  detections_matched.csv, backdrop_*_4326.png, chips/*.png, GFW presence + SAR csvs.
Simulated output (clearly labelled): AIS vessel tracks. GFW's vessel-ID endpoint was
unavailable, so tracks are synthesised so that they pass through the real AIS-matched
Sentinel-1 positions at pass time; 'went dark' vessels end near real dark candidates.

usage: python build_data.py <cassini2026 root> <site dir>
"""
import csv, json, math, random, sys
from pathlib import Path
from PIL import Image

root, site = Path(sys.argv[1]), Path(sys.argv[2])
out = site / "data"; out.mkdir(parents=True, exist_ok=True)
img = site / "img"; (img / "chips").mkdir(parents=True, exist_ok=True)
sd = root / "ship_detection" / "output"
gfw = root / "data" / "gfw_candidateA_2026-11-06"
rnd = random.Random(611)

BOUNDS = [[28.557751648666645, 42.95745734655464], [30.594879779343504, 44.642458131211036]]  # [sw lon,lat],[ne lon,lat]
PASS_T = {"am": "2026-11-06T04:04:00Z", "pm": "2026-11-06T15:59:00Z"}
PASS_MIN = {"am": 4 * 60 + 4, "pm": 15 * 60 + 59}

# ---------- images ----------
for p in ("am", "pm"):
    im = Image.open(sd / f"backdrop_{p}_4326.png").convert("RGBA")
    im = im.resize((im.width * 3 // 4, im.height * 3 // 4), Image.LANCZOS)
    im.save(img / f"backdrop_{p}.webp", "WEBP", quality=72, method=6)
chips = set()
for f in sorted((sd / "chips").glob("*.png")):
    im = Image.open(f).convert("RGB"); im.thumbnail((360, 360))
    im.save(img / "chips" / (f.stem + ".webp"), "WEBP", quality=78); chips.add(f.stem)

# ---------- detections ----------
dets = {"am": [], "pm": []}
for r in csv.DictReader(open(sd / "detections_matched.csv")):
    dets[r["pass"]].append({
        "id": r["det_id"], "pass": r["pass"], "time": PASS_T[r["pass"]],
        "lat": float(r["lat"]), "lon": float(r["lon"]), "status": r["status"],
        "extent_m": int(float(r["extent_m"])), "area_m2": int(float(r["area_m2"])),
        "peak_vv_db": float(r["peak_vv_db"]), "peak_vh_db": float(r["peak_vh_db"]),
        "gfw_match": r["gfw_match"], "chip": f"img/chips/{r['det_id']}.webp" if r["det_id"] in chips else None})
for p in dets:
    json.dump({"pass": p, "time": PASS_T[p], "platform": "Sentinel-1C" if p == "am" else "Sentinel-1D",
               "backdrop": {"url": f"img/backdrop_{p}.webp", "bounds": BOUNDS},
               "source": "CDSE openEO, adapted ESA APEx ship_detection (real run 27 Nov 2026)",
               "detections": dets[p]}, open(out / f"s1_{p}.json", "w"))

# ---------- GFW real layers ----------
pres = [{"t": r["date_utc"], "lat": float(r["lat"]), "lon": float(r["lon"]), "vh": float(r["vessel_hours"])}
        for r in csv.DictReader(open(gfw / "ais_presence_pass_hours_offport.csv"))]
sar = []
for fn, cls in (("sar_ais_matched.csv", "matched"), ("sar_dark_unmatched.csv", "dark")):
    for r in csv.DictReader(open(gfw / fn)):
        sar.append({"t": r["date_utc"], "lat": float(r["lat"]), "lon": float(r["lon"]), "cls": cls})
json.dump({"presence": pres, "sar": sar, "source": "Global Fishing Watch API v3 (public-global-presence v5.0, public-global-sar-presence v5.0)"},
          open(out / "gfw_real.json", "w"))

# ---------- simulated AIS tracks ----------
KM = 111.32
def kmlon(lat): return KM * math.cos(math.radians(lat))
def move(lat, lon, hdg, km):
    return lat + km * math.cos(math.radians(hdg)) / KM, lon + km * math.sin(math.radians(hdg)) / kmlon(lat)
def bearing(a, b):
    return math.degrees(math.atan2((b[1] - a[1]) * kmlon(a[0]), (b[0] - a[0]) * KM)) % 360
BOX = (42.6, 45.0, 28.3, 30.95)
def inbox(la, lo): return BOX[0] <= la <= BOX[1] and BOX[2] <= lo <= BOX[3]

# sea-lane end points
BOSPHORUS, ODESA, CONSTANTA, VARNA, SULINA = (41.6, 29.15), (46.2, 30.8), (44.12, 28.70), (43.20, 28.05), (45.15, 29.9)
TYPES = ["cargo", "tanker", "cargo", "tanker", "bulk carrier", "container", "tug", "fishing", "passenger"]
vessels, n = [], 0

def make(kind, anchor_lat, anchor_lon, anchor_min, hdg, kn, t0=0, t1=18 * 60, gaps=(), vtype=None, length=None):
    global n
    n += 1
    vt = vtype or rnd.choice(TYPES)
    pts = []
    for m in range(t0, t1 + 1, 10):
        if any(g0 <= m < g1 for g0, g1 in gaps):
            continue
        d = (m - anchor_min) / 60 * kn * 1.852
        if kind == "anchored":
            la, lo = anchor_lat + rnd.gauss(0, 0.0015), anchor_lon + rnd.gauss(0, 0.002)
        else:
            la, lo = move(anchor_lat, anchor_lon, hdg, d)
            la += rnd.gauss(0, 0.0007); lo += rnd.gauss(0, 0.0009)
        if inbox(la, lo):
            pts.append([m, round(la, 5), round(lo, 5), round(0 if kind == "anchored" else kn + rnd.gauss(0, .4), 1)])
    v = {"id": f"SIM-{n:03d}", "name": f"Vessel {n:03d}", "type": vt,
         "length_m": length or rnd.choice([90, 120, 150, 180, 225, 250]),
         "flag": rnd.choice(["PA", "LR", "MT", "MH", "RO", "BG", "TR", "GR"]), "pts": pts}
    if len(pts) >= 3:
        vessels.append(v)
    return v

def lane_heading(lat, lon):
    # choose a plausible lane through this point
    opts = [(bearing((lat, lon), BOSPHORUS), bearing(BOSPHORUS, (lat, lon)))]
    if lon < 29.0: opts.append((bearing((lat, lon), CONSTANTA), bearing(VARNA, CONSTANTA)))
    else: opts.append((bearing((lat, lon), ODESA), bearing(BOSPHORUS, ODESA)))
    return rnd.choice(rnd.choice(opts))

# 1) AIS-matched radar detections -> tracks through them at pass time
for p in ("am", "pm"):
    for d in dets[p]:
        if d["status"] not in ("ais_present", "in_port"):
            continue
        if d["status"] == "in_port" and rnd.random() < 0.7:
            continue
        near_port = d["lon"] < 28.95 and 43.85 < d["lat"] < 44.25
        if near_port and rnd.random() < 0.55:
            make("anchored", d["lat"], d["lon"], PASS_MIN[p], 0, 0)
        else:
            make("moving", d["lat"], d["lon"], PASS_MIN[p], lane_heading(d["lat"], d["lon"]), rnd.uniform(7, 14))

# 2) background traffic (seen on AIS, not tied to a radar point)
for _ in range(14):
    la, lo = rnd.uniform(43.1, 44.5), rnd.uniform(28.8, 30.4)
    make("moving", la, lo, rnd.randint(0, 1080), lane_heading(la, lo), rnd.uniform(8, 13))

# 3) vessels that went dark (AIS stops inside the watch area), ending near real dark candidates
DARK_PLAN = [  # (det id, last-ping minute, km before the radar point, kn, note, type, length, reappear minute)
    ("pm-013", 13 * 60 + 12, 14.0, 9.0, "tanker", 152, None),
    ("pm-033", 11 * 60 + 40, 22.0, 7.5, "cargo", 100, 17 * 60 + 20),
    ("pm-092", 14 * 60 + 25, 9.0, 8.0, "cargo", 89, None),
    ("am-006", 1 * 60 + 50, 12.0, 6.0, "tanker", 117, None),
    ("am-005", 2 * 60 + 30, 10.0, 7.0, "bulk carrier", 172, None),
]
by_id = {d["id"]: d for p in dets for d in dets[p]}
dark_truth = []
for did, tlast, back_km, kn, vt, L, reap in DARK_PLAN:
    d = by_id[did]
    hdg = bearing(BOSPHORUS, (d["lat"], d["lon"])) + rnd.uniform(-25, 25)
    # position at last ping: back_km behind the radar point along its heading
    la0, lo0 = move(d["lat"], d["lon"], hdg + 180, back_km)
    t_start = max(0, tlast - 9 * 60)
    gaps = [(tlast + 1, reap if reap else 99999)]
    v = make("moving", la0, lo0, tlast, hdg, kn, t0=t_start, t1=18 * 60, gaps=gaps, vtype=vt, length=L)
    if reap and v["pts"]:
        # reappears somewhere else, heading north
        la1, lo1 = move(d["lat"], d["lon"], hdg, 25)
        v["pts"] = [q for q in v["pts"] if q[0] <= tlast]
        for m in range(reap, 18 * 60 + 1, 10):
            la, lo = move(la1, lo1, hdg, (m - reap) / 60 * kn * 1.852)
            if inbox(la, lo): v["pts"].append([m, round(la, 5), round(lo, 5), kn])
    dark_truth.append({"vessel": v["id"], "near_det": did})

# shuffle so IDs carry no hint of which vessels went dark
rnd.shuffle(vessels)
ren = {}
for i, v in enumerate(vessels, 1):
    ren[v["id"]] = f"SIM-{i:03d}"; v["id"] = f"SIM-{i:03d}"; v["name"] = f"Vessel {i:03d}"
for d in dark_truth: d["vessel"] = ren[d["vessel"]]
json.dump({"date": "2026-11-06", "t_unit": "minutes since 00:00 UTC", "step_min": 10,
           "simulated": True,
           "note": "Track geometry simulated: anchored to real AIS-matched Sentinel-1 detections (GFW) at pass time. "
                   "Vessel names/IDs are placeholders. GFW vessel-ID endpoint was unavailable when pulled.",
           "vessels": vessels}, open(out / "ais_history_2026-11-06.json", "w"), separators=(",", ":"))
print("vessels", len(vessels), "points", sum(len(v["pts"]) for v in vessels), "dark plan", dark_truth)
