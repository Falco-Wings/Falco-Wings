"""Falco Wings: Sentinel-1 ship detection on CDSE openEO, as ship points matched to AIS.

Adapted from the ESA APEx `ship_detection` UDP (Development Seed, after the Sentinel Hub
S1/S2 fusion script by M. B. Sebela), used in ESA-APEx/apex_events 202611_cassini.
Changes against the APEx version:
  * No Sentinel-2. The cloud-free S2 NDWI water mask is replaced by a fixed land mask
    from ESA WorldCover 2021 (also on CDSE), buffered seaward to drop piers and breakwaters.
  * Calibrated backscatter (sigma0, ellipsoid) at 20 m in UTM 35N instead of 50 m.
  * Output is ship points (CSV), not an RGB picture: the openEO job returns the masked
    VV/VH of ship pixels, which are grouped into objects and turned into lat/lon here.
  * Each point is matched to AIS presence and cross-checked against GFW SAR detections.

Steps (each step skips itself if its output already exists, use --force to redo):
  1. openeo     run one batch job per Sentinel-1 pass on CDSE, download GeoTIFFs
  2. vectorise  GeoTIFF -> detections_<pass>.csv
  3. match      AIS + GFW cross-check -> detections_matched.csv, summary.json, map PNG

Usage:
  pip install openeo rasterio scipy pyproj matplotlib
  python falco_ship_detection.py                       # all steps (asks for CDSE login once)
  python falco_ship_detection.py --steps vectorise match
  python falco_ship_detection.py --ellipse 43.9,29.6,25,10,60   # rank dark ships in a
                                                       # jammer error ellipse: lat,lon,a_km,b_km,azimuth_deg

CDSE login: the openEO client opens a browser / prints a link (OIDC device flow). No password
is stored in this script; the client keeps a refresh token in your user config afterwards.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DEFAULT_GFW_DIR = HERE / "gfw"
DEFAULT_OUT = HERE / "output"

# Scenario: North Sea GNSS jamming, 9 Nov 2026 17:08-17:27 UTC, ~80 aircraft near Schiphol.
# Source estimate 80-110 nmi north of Texel (search box 54.2-55.2 N, 3.5-6.5 E).
BBOX = {"west": 3.0, "south": 53.9, "east": 7.0, "north": 55.5}
PASSES = {
    # name: (temporal window for openEO [start, end), GFW/AIS hour bins to compare with)
    "am": (["2026-11-09T05:50:00Z", "2026-11-09T06:20:00Z"], ["2026-11-09 06:00"]),   # S1C 06:04, west half
    "pm": (["2026-11-09T17:00:00Z", "2026-11-09T17:35:00Z"], ["2026-11-09 17:00"]),   # S1C 17:16, during the event
    "ref": (["2026-11-08T17:10:00Z", "2026-11-08T17:40:00Z"], ["2026-11-08 17:00"]),  # S1D 8 Nov, only to flag static objects
}
PASS_TIME = {"am": "2026-11-09T06:04Z", "pm": "2026-11-09T17:16Z", "ref": "2026-11-08T17:24Z"}
SCENE_PASSES = ("am", "pm")   # passes shown in the demo; "ref" only marks wind turbines/platforms

CDSE_URL = "https://openeo.dataspace.copernicus.eu"
UTM_EPSG = 32631
PIXEL_M = 20

# ---------------------------------------------------------------- step 1: openEO

def build_cube(con, temporal_extent, threshold=0.3, coast_buffer_px=7):
    """openEO graph: sigma0 VV/VH where bright (> threshold, linear) and away from land.

    threshold 0.3 linear (~ -5.2 dB) is the APEx/Sentinel Hub value. Open sea is
    normally -15..-25 dB, so this keeps only strong point targets.
    """
    from openeo.processes import and_, gt, if_, neq

    s1 = con.load_collection(
        "SENTINEL1_GRD",
        spatial_extent=BBOX,
        temporal_extent=temporal_extent,
        bands=["VV", "VH"],
    )
    s1 = s1.sar_backscatter(coefficient="sigma0-ellipsoid")
    # Adjacent frames of one pass share the time window; max merges them.
    s1 = s1.reduce_dimension(dimension="t", reducer="max")
    s1 = s1.resample_spatial(resolution=PIXEL_M, projection=UTM_EPSG, method="near")

    # Fixed land mask. WorldCover class 80 = permanent water; 0/no-data = open sea
    # (WorldCover tiles stop offshore). Everything else is land.
    wc = con.load_collection(
        "ESA_WORLDCOVER_10M_2021_V2",
        spatial_extent=BBOX,
        temporal_extent=["2021-01-01", "2022-01-01"],
        bands=["MAP"],
    )
    wc = wc.reduce_dimension(dimension="t", reducer="max").band("MAP")
    # if(null) -> reject, so no-data becomes 0 (= sea).
    land = wc.apply(lambda x: if_(and_(gt(x, 0), neq(x, 80)), 1, 0))
    land = land.resample_cube_spatial(target=s1, method="max")
    if coast_buffer_px > 0:
        k = 2 * coast_buffer_px + 1
        land = land.apply_kernel(kernel=np.ones((k, k)).tolist(), factor=1.0, border=0)
    near_land = land > 0

    vv, vh = s1.band("VV"), s1.band("VH")
    bright = (vv > threshold) | (vh > threshold)
    # Two masks: null near land, then null where not bright. What is left = ship pixels.
    return s1.mask(near_land).mask(~bright)


def run_openeo(out_dir: Path, force: bool, threshold: float, coast_buffer_px: int):
    import openeo

    con = None
    for name, (window, _) in PASSES.items():
        tif = out_dir / f"s1_ships_{name}.tif"
        if tif.exists() and not force:
            print(f"[openeo] {tif.name} exists, skipping")
            continue
        if con is None:
            con = openeo.connect(CDSE_URL).authenticate_oidc()
        cube = build_cube(con, window, threshold, coast_buffer_px)
        (out_dir / f"process_graph_{name}.json").write_text(cube.to_json())
        job = cube.create_job(
            title=f"Falco Wings ship detection {name} {window[0]}",
            out_format="GTiff",
        )
        print(f"[openeo] pass {name}: job {job.job_id}")
        job.start_and_wait()
        assets = job.get_results().get_assets()
        tifs = [a for a in assets if a.name.lower().endswith((".tif", ".tiff"))]
        if not tifs:
            raise RuntimeError(f"job {job.job_id} returned no GeoTIFF: {[a.name for a in assets]}")
        tifs[0].download(tif)
        print(f"[openeo] saved {tif}")


# ---------------------------------------------------------------- step 1b: backdrop (real SAR images)

BACKDROP_M = 40
CHIP_KM = 3.0


def vv_db_cube(con, temporal_extent, resolution, spatial_extent=None):
    """VV sigma0 in dB, same pre-processing as build_cube, for maps and chips."""
    from openeo.processes import log

    s1 = con.load_collection("SENTINEL1_GRD", spatial_extent=spatial_extent or BBOX,
                             temporal_extent=temporal_extent, bands=["VV"])
    s1 = s1.sar_backscatter(coefficient="sigma0-ellipsoid")
    s1 = s1.reduce_dimension(dimension="t", reducer="max")
    s1 = s1.resample_spatial(resolution=resolution, projection=UTM_EPSG, method="bilinear")
    return s1.apply(lambda x: 10 * log(x, 10))


def chip_polygons(dets):
    """3 x 3 km squares (as lon/lat polygons) around each detection."""
    from pyproj import Transformer

    fwd = Transformer.from_crs("EPSG:4326", f"EPSG:{UTM_EPSG}", always_xy=True)
    inv = Transformer.from_crs(f"EPSG:{UTM_EPSG}", "EPSG:4326", always_xy=True)
    h = CHIP_KM * 500
    polys = []
    for d in dets:
        x, y = fwd.transform(float(d["lon"]), float(d["lat"]))
        ring = [inv.transform(x + dx, y + dy) for dx, dy in ((-h, -h), (h, -h), (h, h), (-h, h), (-h, -h))]
        polys.append([[list(p) for p in ring]])
    return polys


def chip_targets(out_dir: Path):
    """All am detections + pm dark candidates (from detections_matched.csv)."""
    f = out_dir / "detections_matched.csv"
    if not f.exists():
        return []
    return [d for d in read_csv(f) if d["pass"] in SCENE_PASSES and d["status"] in ("dark_candidate", "ais_present")]


def _run_job(cube, title, tif: Path):
    job = cube.create_job(title=title, out_format="GTiff")
    print(f"[backdrop] {tif.name}: job {job.job_id}")
    job.start_and_wait()
    assets = job.get_results().get_assets()
    tifs = [a for a in assets if a.href.split("?")[0].lower().endswith((".tif", ".tiff"))]
    if not tifs:
        raise RuntimeError(f"job {job.job_id} returned no GeoTIFF")
    tifs[0].download(tif)
    print(f"[backdrop] saved {tif}")


def run_backdrop(out_dir: Path, force: bool):
    import openeo

    con = None
    targets = chip_targets(out_dir)
    for name, (window, _) in PASSES.items():
        if name not in SCENE_PASSES:
            continue
        tif = out_dir / f"s1_vv_db_{name}.tif"
        if force or not tif.exists():
            con = con or openeo.connect(CDSE_URL).authenticate_oidc()
            _run_job(vv_db_cube(con, window, BACKDROP_M), f"Falco Wings VV dB backdrop {name}", tif)
        else:
            print(f"[backdrop] {tif.name} exists, skipping")

        # 10 m VV only inside the chip squares (rest masked), so the file stays small.
        chips = [d for d in targets if d["pass"] == name]
        tif10 = out_dir / f"s1_vv_db_chips10m_{name}.tif"
        if not chips:
            continue
        if force or not tif10.exists():
            con = con or openeo.connect(CDSE_URL).authenticate_oidc()
            # Squares of nearby ships overlap; a raw MultiPolygon of them is invalid for GEOS.
            from shapely.geometry import Polygon, mapping
            from shapely.ops import unary_union
            merged = unary_union([Polygon(p[0]) for p in chip_polygons(chips)])
            geom = mapping(merged)
            w, s, e, n = merged.bounds
            ext = {"west": w, "east": e, "south": s, "north": n}
            cube = vv_db_cube(con, window, 10, ext).mask_polygon(geom)
            _run_job(cube, f"Falco Wings VV dB 10 m chips {name}", tif10)
        else:
            print(f"[backdrop] {tif10.name} exists, skipping")


# ---------------------------------------------------------------- step 2: vectorise

def vectorise(tif: Path, pass_name: str, min_px: int, max_px: int):
    import rasterio
    from pyproj import Transformer
    from scipy import ndimage

    with rasterio.open(tif) as src:
        data = src.read().astype("float64")
        nodata = src.nodata
        transform, crs = src.transform, src.crs
        descr = list(src.descriptions or [])
    if nodata is not None and not (isinstance(nodata, float) and math.isnan(nodata)):
        data[data == nodata] = np.nan
    vv = data[0]
    vh = data[1] if data.shape[0] > 1 else np.full_like(vv, np.nan)
    if descr and descr[0] and descr[0].upper() == "VH":  # band order safety
        vv, vh = vh, vv
    ship = np.isfinite(vv) & (np.nan_to_num(vv) > 0) | (np.isfinite(vh) & (np.nan_to_num(vh) > 0))

    labels, n = ndimage.label(ship, structure=np.ones((3, 3)))
    if n == 0:
        return []
    idx = np.arange(1, n + 1)
    npx = ndimage.sum(ship, labels, idx)
    strength = np.fmax(np.nan_to_num(vv), np.nan_to_num(vh))
    cy, cx = np.array(ndimage.center_of_mass(strength, labels, idx)).T
    peak_vv = ndimage.maximum(np.nan_to_num(vv), labels, idx)
    peak_vh = ndimage.maximum(np.nan_to_num(vh), labels, idx)
    slices = ndimage.find_objects(labels)

    px_m = abs(transform.a)
    to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    rows = []
    for i in range(n):
        if not (min_px <= npx[i] <= max_px):
            continue
        x, y = transform * (cx[i] + 0.5, cy[i] + 0.5)
        lon, lat = to_ll.transform(x, y)
        # The UTM grid overhangs the lat/lon BBOX; WorldCover (loaded for BBOX only) has no
        # data there, so land in those corners passes as sea. Keep only points inside BBOX.
        if not (BBOX["west"] <= lon <= BBOX["east"] and BBOX["south"] <= lat <= BBOX["north"]):
            continue
        sl = slices[i]
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        rows.append({
            "pass": pass_name,
            "time_utc": PASS_TIME.get(pass_name, ""),
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "n_pixels": int(npx[i]),
            "area_m2": int(npx[i] * px_m * px_m),
            "extent_m": int(round(math.hypot(h, w) * px_m)),  # rough length, smeared by SAR
            "peak_vv_db": round(10 * math.log10(peak_vv[i]), 1) if peak_vv[i] > 0 else "",
            "peak_vh_db": round(10 * math.log10(peak_vh[i]), 1) if peak_vh[i] > 0 else "",
        })
    rows.sort(key=lambda r: (r["lat"], r["lon"]))
    for k, r in enumerate(rows, 1):
        r["det_id"] = f"{pass_name}-{k:03d}"
    return rows


# ---------------------------------------------------------------- step 3: match

def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def read_csv(path: Path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows, fields=None):
    fields = fields or (list(rows[0].keys()) if rows else ["det_id"])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# GFW gives cell coordinates on a 0.01 deg grid (~1.1 x 0.8 km here). Treat lat/lon as the
# cell's lower-left corner and compare to its centre.
GFW_HALF_CELL = 0.005


def in_port(lat, lon):
    """Constanta inner port: the box whose AIS cells were dropped from the GFW pull
    (data README: lat 44.05-44.20, lon <= 28.72). Ships there would all look 'dark'."""
    return False  # North Sea scenario: AOI is offshore, no port cells removed


def gfw_points(rows, hours, label):
    pts = []
    for r in rows:
        if r["date_utc"] in hours:
            pts.append((float(r["lat"]) + GFW_HALF_CELL, float(r["lon"]) + GFW_HALF_CELL, label, r["date_utc"]))
    return pts


def ellipse_score(lat, lon, ell):
    """Normalised distance (1.0 = on the ellipse edge) from a jammer error ellipse."""
    clat, clon, a_km, b_km, az = ell
    dy = (lat - clat) * 111.32
    dx = (lon - clon) * 111.32 * math.cos(math.radians(clat))
    th = math.radians(az)  # azimuth of major axis, clockwise from north
    along = dx * math.sin(th) + dy * math.cos(th)
    across = dx * math.cos(th) - dy * math.sin(th)
    return math.sqrt((along / a_km) ** 2 + (across / b_km) ** 2)


def match(dets, gfw_dir: Path, out_dir: Path, gfw_tol_km: float, ais_tol_km: float,
          static_tol_km: float, ellipse=None):
    matched_gfw = read_csv(gfw_dir / "sar_ais_matched.csv")
    dark_gfw = read_csv(gfw_dir / "sar_dark_unmatched.csv")
    ais = read_csv(gfw_dir / "ais_presence_pass_hours_offport.csv")

    summary = {"bbox": BBOX, "tolerances_km": {"gfw": gfw_tol_km, "ais": ais_tol_km, "static": static_tol_km},
               "passes": {}}

    # Static objects: bright at the same place in both passes, ~12 h apart -> platform,
    # wind turbine, navigation mark or anchored ship. Kept, but flagged.
    # Generalised to N passes: bright within static_tol_km in any OTHER pass -> static.
    for d in dets:
        others = [o for o in dets if o["pass"] != d["pass"]]
        if not others:
            continue
        olat = np.array([o["lat"] for o in others]); olon = np.array([o["lon"] for o in others])
        dist = haversine_km(d["lat"], d["lon"], olat, olon)
        j = int(np.argmin(dist))
        if dist[j] <= static_tol_km:
            d["static_pair"] = others[j]["det_id"]

    for name, (_, hours) in PASSES.items():
        pd_ = [d for d in dets if d["pass"] == name]
        gfw = gfw_points(matched_gfw, hours, "gfw_ais_matched") + gfw_points(dark_gfw, hours, "gfw_dark")
        cells = [(float(r["lat"]) + GFW_HALF_CELL, float(r["lon"]) + GFW_HALF_CELL, float(r["vessel_hours"]))
                 for r in ais if r["date_utc"] in hours]
        glat = np.array([g[0] for g in gfw]); glon = np.array([g[1] for g in gfw])
        clat = np.array([c[0] for c in cells]); clon = np.array([c[1] for c in cells])
        gfw_hit = np.zeros(len(gfw), bool)

        for d in pd_:
            d["gfw_match"], d["gfw_dist_km"] = "none", ""
            if len(gfw):
                dist = haversine_km(d["lat"], d["lon"], glat, glon)
                j = int(np.argmin(dist))
                if dist[j] <= gfw_tol_km:
                    d["gfw_match"], d["gfw_dist_km"] = gfw[j][2], round(float(dist[j]), 2)
                    gfw_hit[j] = True
            d["ais_vessel_hours_nearby"] = 0.0
            if len(cells):
                dist = haversine_km(d["lat"], d["lon"], clat, clon)
                d["ais_vessel_hours_nearby"] = round(float(sum(c[2] for c, k in zip(cells, dist <= ais_tol_km) if k)), 2)
            if d.get("static_pair"):
                d["status"] = "static_object"
            elif in_port(d["lat"], d["lon"]):
                d["status"] = "in_port"  # AIS for these cells was removed from the GFW pull
            elif d["ais_vessel_hours_nearby"] > 0 or d["gfw_match"] == "gfw_ais_matched":
                d["status"] = "ais_present"
            else:
                d["status"] = "dark_candidate"

        missed = [dict(lat=round(g[0], 3), lon=round(g[1], 3), gfw_class=g[2], hour=g[3])
                  for g, hit in zip(gfw, gfw_hit) if not hit]
        write_csv(out_dir / f"gfw_not_found_{name}.csv", missed, ["hour", "lat", "lon", "gfw_class"])
        summary["passes"][name] = {
            "time_utc": PASS_TIME[name],
            "openeo_detections": len(pd_),
            "by_status": {s: sum(d["status"] == s for d in pd_) for s in ("ais_present", "dark_candidate", "static_object", "in_port")},
            "gfw_detections": len(gfw),
            "gfw_found_by_openeo": int(gfw_hit.sum()),
            "gfw_dark_found_by_openeo": int(sum(h for g, h in zip(gfw, gfw_hit) if g[2] == "gfw_dark")),
            "gfw_dark_total": sum(g[2] == "gfw_dark" for g in gfw),
            "openeo_confirmed_by_gfw": sum(d["gfw_match"] != "none" for d in pd_),
        }

    if ellipse:
        for d in dets:
            d["ellipse_dist"] = round(ellipse_score(d["lat"], d["lon"], ellipse), 3)
        ranked = sorted((d for d in dets if d["status"] == "dark_candidate" and d["ellipse_dist"] <= 1.0),
                        key=lambda d: (d["ellipse_dist"], -d["n_pixels"]))
        for k, d in enumerate(ranked, 1):
            d["ellipse_rank"] = k
        summary["ellipse"] = {"lat_lon_a_km_b_km_az": ellipse, "dark_candidates_inside": len(ranked),
                              "top": [d["det_id"] for d in ranked[:10]]}

    fields = ["det_id", "pass", "time_utc", "lat", "lon", "status", "n_pixels", "area_m2", "extent_m",
              "peak_vv_db", "peak_vh_db", "ais_vessel_hours_nearby", "gfw_match", "gfw_dist_km", "static_pair"]
    if ellipse:
        fields += ["ellipse_dist", "ellipse_rank"]
    write_csv(out_dir / "detections_matched.csv", dets, fields)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary["passes"], indent=2))
    return summary


def plot(dets, gfw_dir: Path, out_dir: Path, ellipse=None):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[plot] matplotlib not installed, skipping map")
        return
    gm = read_csv(gfw_dir / "sar_ais_matched.csv")
    gd = read_csv(gfw_dir / "sar_dark_unmatched.csv")
    style = {"ais_present": ("#2b7bba", "o", "openEO: AIS present"),
             "dark_candidate": ("#e8202a", "o", "openEO: dark candidate"),
             "static_object": ("#7f7f7f", "s", "openEO: static (both passes)"),
             "in_port": ("#f2a33a", "^", "openEO: in Constanta port (no AIS data)")}
    fig, axes = plt.subplots(1, 2, figsize=(14, 7), sharey=True)
    for ax, (name, (_, hours)) in zip(axes, PASSES.items()):
        for st, (c, m, lab) in style.items():
            pts = [d for d in dets if d["pass"] == name and d["status"] == st]
            ax.scatter([d["lon"] for d in pts], [d["lat"] for d in pts], s=22, c=c, marker=m, label=f"{lab} ({len(pts)})")
        for rows, c, lab in ((gm, "#2b7bba", "GFW SAR, AIS-matched"), (gd, "#e8202a", "GFW SAR, dark")):
            pts = [r for r in rows if r["date_utc"] in hours]
            ax.scatter([float(r["lon"]) + GFW_HALF_CELL for r in pts], [float(r["lat"]) + GFW_HALF_CELL for r in pts],
                       s=90, facecolors="none", edgecolors=c, linewidths=1.2, label=f"{lab} ({len(pts)})")
        if ellipse:
            clat, clon, a, b, az = ellipse
            t = np.linspace(0, 2 * np.pi, 200)
            along, across = a * np.cos(t), b * np.sin(t)
            th = math.radians(az)
            dx = along * math.sin(th) + across * math.cos(th)
            dy = along * math.cos(th) - across * math.sin(th)
            ax.plot(clon + dx / (111.32 * math.cos(math.radians(clat))), clat + dy / 111.32, "k--", lw=1, label="jammer error ellipse")
        ax.set_xlim(BBOX["west"], BBOX["east"]); ax.set_ylim(BBOX["south"], BBOX["north"])
        ax.set_aspect(1 / math.cos(math.radians(54.7)))
        ax.set_title(f"Sentinel-1 pass {PASS_TIME[name]}")
        ax.set_xlabel("Longitude"); ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="lower right")
    axes[0].set_ylabel("Latitude")
    fig.suptitle("Falco Wings: ship detection on CDSE openEO (adapted ESA APEx UDP) vs GFW SAR and AIS, 6 Nov 2026")
    fig.tight_layout()
    fig.savefig(out_dir / "ship_detections_map.png", dpi=150)
    print(f"[plot] saved {out_dir / 'ship_detections_map.png'}")


# ---------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--steps", nargs="+", default=["openeo", "vectorise", "match"],
                   choices=["openeo", "vectorise", "match", "backdrop", "render"],
                   help="backdrop = extra openEO jobs for real VV images; render = maps, chips, HTML map")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--gfw-dir", type=Path, default=DEFAULT_GFW_DIR)
    p.add_argument("--force", action="store_true", help="re-run openEO jobs even if GeoTIFFs exist")
    p.add_argument("--threshold", type=float, default=0.3, help="sigma0 linear threshold (APEx default 0.3)")
    p.add_argument("--coast-buffer-px", type=int, default=7, help="land buffer in 20 m pixels (7 = 140 m)")
    p.add_argument("--min-px", type=int, default=2, help="drop objects smaller than this (speckle)")
    p.add_argument("--max-px", type=int, default=1500, help="drop objects larger than this (land/artefacts)")
    p.add_argument("--gfw-tol-km", type=float, default=1.5)
    p.add_argument("--ais-tol-km", type=float, default=1.5)
    p.add_argument("--static-tol-km", type=float, default=0.15)
    p.add_argument("--ellipse", type=str, default=None, help="lat,lon,a_km,b_km,azimuth_deg of a jammer error ellipse")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    ellipse = tuple(float(v) for v in a.ellipse.split(",")) if a.ellipse else None

    if "openeo" in a.steps:
        run_openeo(a.out, a.force, a.threshold, a.coast_buffer_px)
    if "vectorise" in a.steps:
        for name in PASSES:
            tif = a.out / f"s1_ships_{name}.tif"
            if not tif.exists():
                print(f"[vectorise] {tif} missing, skipping pass {name}")
                continue
            rows = vectorise(tif, name, a.min_px, a.max_px)
            write_csv(a.out / f"detections_{name}.csv", rows,
                      ["det_id", "pass", "time_utc", "lat", "lon", "n_pixels", "area_m2", "extent_m", "peak_vv_db", "peak_vh_db"])
            print(f"[vectorise] pass {name}: {len(rows)} detections")
    if "match" in a.steps:
        dets = []
        for name in PASSES:
            f = a.out / f"detections_{name}.csv"
            if f.exists():
                for r in read_csv(f):
                    for k in ("lat", "lon"):
                        r[k] = float(r[k])
                    r["n_pixels"] = int(r["n_pixels"])
                    dets.append(r)
        if not dets:
            print("[match] no detections to match")
            return
        match(dets, a.gfw_dir, a.out, a.gfw_tol_km, a.ais_tol_km, a.static_tol_km, ellipse)
        plot(dets, a.gfw_dir, a.out, ellipse)
    if "backdrop" in a.steps:
        run_backdrop(a.out, a.force)
    if "render" in a.steps:
        from falco_render import render_all
        render_all(a.out, a.gfw_dir)


if __name__ == "__main__":
    main()
