"""Falco Wings: render real Sentinel-1 images for the ship detections.

Used by `falco_ship_detection.py --steps render` (needs the `backdrop` step first). Writes:
  map_am.png, map_pm.png         VV dB backdrop + coastline + detections + GFW rings
  chips/<det_id>.png             3 x 3 km VV chip per detection (am: all, pm: dark candidates)
  dark_candidates_chips.png      contact sheet, top 24 dark candidates by size
  ship_map.html (+ backdrop_<pass>_4326.png)   Leaflet map on OpenStreetMap
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from falco_ship_detection import BBOX, CHIP_KM, GFW_HALF_CELL, PASS_TIME, PASSES, SCENE_PASSES, UTM_EPSG, read_csv
PASSES = {k: v for k, v in PASSES.items() if k in SCENE_PASSES}

CREDIT = "Contains modified Copernicus Sentinel-1 data 2026, processed on CDSE openEO (adapted ESA APEx ship_detection)"
STATUS = {"ais_present": ("#2b7bba", "AIS present"),
          "dark_candidate": ("#e8202a", "dark candidate"),
          "static_object": ("#9a9a9a", "static (both passes)"),
          "in_port": ("#f2a33a", "in port (no AIS data)")}
VMIN, VMAX = -25.0, 0.0


def _read_db(tif: Path):
    import rasterio

    with rasterio.open(tif) as src:
        a = src.read(1).astype("float32")
        nd = src.nodata
        if nd is not None and not math.isnan(nd):
            a[a == nd] = np.nan
        a[~np.isfinite(a)] = np.nan
        return a, src.transform, src.crs, src.bounds


def _dets(out_dir: Path):
    rows = read_csv(out_dir / "detections_matched.csv")
    for r in rows:
        r["lat"], r["lon"], r["n_pixels"] = float(r["lat"]), float(r["lon"]), int(r["n_pixels"])
    return [r for r in rows if r["pass"] in SCENE_PASSES]


def _gfw(gfw_dir: Path, hours):
    out = []
    for fname, cls in (("sar_ais_matched.csv", "gfw_ais_matched"), ("sar_dark_unmatched.csv", "gfw_dark")):
        for r in read_csv(gfw_dir / fname):
            if r["date_utc"] in hours:
                out.append({"lat": float(r["lat"]) + GFW_HALF_CELL, "lon": float(r["lon"]) + GFW_HALF_CELL,
                            "gfw_class": cls, "hour": r["date_utc"]})
    return out


# ---------------------------------------------------------------- static maps

def render_maps(out_dir: Path, gfw_dir: Path, dets):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature

    utm = ccrs.UTM(35)
    pc = ccrs.PlateCarree()
    for name, (_, hours) in PASSES.items():
        tif = out_dir / f"s1_vv_db_{name}.tif"
        if not tif.exists():
            print(f"[render] {tif.name} missing, skipping map")
            continue
        img, _, _, b = _read_db(tif)
        fig = plt.figure(figsize=(10, 11))
        ax = fig.add_subplot(1, 1, 1, projection=utm)
        ax.set_facecolor("#d9d4c7")
        ax.imshow(img, extent=(b.left, b.right, b.bottom, b.top), origin="upper", transform=utm,
                  cmap="gray", vmin=VMIN, vmax=VMAX, interpolation="nearest")
        ax.set_extent((BBOX["west"], BBOX["east"], BBOX["south"], BBOX["north"]), crs=pc)
        try:
            ax.add_feature(cfeature.NaturalEarthFeature("physical", "coastline", "10m"),
                           edgecolor="#f2c14e", facecolor="none", linewidth=0.8)
            ax.add_feature(cfeature.NaturalEarthFeature("cultural", "admin_0_boundary_lines_land", "10m"),
                           edgecolor="#f2c14e", facecolor="none", linewidth=0.5, linestyle="--")
        except Exception as e:  # offline: no coastline, map still useful
            print(f"[render] coastline skipped: {e}")
        g = _gfw(gfw_dir, hours)
        for cls, c, lab in (("gfw_ais_matched", "#6fb3ff", "GFW SAR, AIS-matched"), ("gfw_dark", "#ff6b6b", "GFW SAR, dark")):
            pts = [p for p in g if p["gfw_class"] == cls]
            ax.scatter([p["lon"] for p in pts], [p["lat"] for p in pts], s=110, facecolors="none",
                       edgecolors=c, linewidths=1.3, transform=pc, label=f"{lab} ({len(pts)})", zorder=4)
        for st, (c, lab) in STATUS.items():
            pts = [d for d in dets if d["pass"] == name and d["status"] == st]
            ax.scatter([d["lon"] for d in pts], [d["lat"] for d in pts], s=18, c=c, edgecolors="white",
                       linewidths=0.4, marker={"static_object": "s", "in_port": "^"}.get(st, "o"), transform=pc,
                       label=f"openEO: {lab} ({len(pts)})", zorder=5)
        # 20 km scale bar, axes are UTM metres
        x0, x1, y0, y1 = ax.get_extent(crs=utm)
        sx, sy = x0 + 0.05 * (x1 - x0), y0 + 0.04 * (y1 - y0)
        ax.plot([sx, sx + 20000], [sy, sy], color="white", lw=4, transform=utm, zorder=6, solid_capstyle="butt")
        ax.plot([sx, sx + 20000], [sy, sy], color="black", lw=1.5, transform=utm, zorder=7, solid_capstyle="butt")
        ax.text(sx + 10000, sy + 0.012 * (y1 - y0), "20 km", ha="center", color="white", fontsize=9,
                transform=utm, zorder=7, fontweight="bold")
        gl = ax.gridlines(draw_labels=True, linewidth=0.3, color="white", alpha=0.4)
        gl.top_labels = gl.right_labels = False
        ax.legend(loc="lower right", fontsize=8, framealpha=0.85)
        ax.set_title(f"Falco Wings: Sentinel-1 VV backscatter and ship detections, pass {PASS_TIME[name]} UTC\n"
                     f"North Sea north of Texel, greyscale {VMIN:.0f}..{VMAX:.0f} dB, 40 m", fontsize=11)
        fig.text(0.5, 0.01, CREDIT, ha="center", fontsize=7, color="#444")
        fig.tight_layout(rect=(0, 0.02, 1, 1))
        f = out_dir / f"map_{name}.png"
        fig.savefig(f, dpi=150)
        plt.close(fig)
        print(f"[render] saved {f}")


# ---------------------------------------------------------------- chips

def _chip(out_dir: Path, d, cache):
    """Return (array, extent_m) of a CHIP_KM square around d, 10 m if available else 40 m."""
    import rasterio
    from rasterio.windows import from_bounds
    from pyproj import Transformer

    fwd = Transformer.from_crs("EPSG:4326", f"EPSG:{UTM_EPSG}", always_xy=True)
    x, y = fwd.transform(d["lon"], d["lat"])
    h = CHIP_KM * 500
    for fname, res in ((f"s1_vv_db_chips10m_{d['pass']}.tif", 10), (f"s1_vv_db_{d['pass']}.tif", 40)):
        tif = out_dir / fname
        if not tif.exists():
            continue
        src = cache.get(tif) or cache.setdefault(tif, rasterio.open(tif))
        win = from_bounds(x - h, y - h, x + h, y + h, src.transform).round_offsets().round_lengths()
        a = src.read(1, window=win, boundless=True, fill_value=np.nan).astype("float32")
        if src.nodata is not None and not math.isnan(src.nodata):
            a[a == src.nodata] = np.nan
        if np.isfinite(a).mean() > 0.5:
            return a, res
    return None, None


def render_chips(out_dir: Path, dets):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    chip_dir = out_dir / "chips"
    chip_dir.mkdir(exist_ok=True)
    targets = [d for d in dets if d["status"] in ("dark_candidate", "ais_present")]
    cache, done = {}, {}
    for d in targets:
        a, res = _chip(out_dir, d, cache)
        if a is None:
            print(f"[render] no image for chip {d['det_id']}")
            continue
        done[d["det_id"]] = (a, res)
        fig, ax = plt.subplots(figsize=(3.2, 3.5))
        _draw_chip(ax, d, a, res)
        fig.tight_layout()
        fig.savefig(chip_dir / f"{d['det_id']}.png", dpi=130)
        plt.close(fig)
    for src in cache.values():
        src.close()
    print(f"[render] {len(done)} chips in {chip_dir}")

    dark = sorted((d for d in dets if d["status"] == "dark_candidate" and d["det_id"] in done),
                  key=lambda d: -d["n_pixels"])[:24]
    if dark:
        cols = 6
        rows = math.ceil(len(dark) / cols)
        fig, axes = plt.subplots(rows, cols, figsize=(cols * 2.6, rows * 3.1), gridspec_kw={"hspace": 0.35})
        for ax in np.atleast_1d(axes).ravel():
            ax.axis("off")
        for ax, d in zip(np.atleast_1d(axes).ravel(), dark):
            _draw_chip(ax, d, *done[d["det_id"]], small=True)
        fig.suptitle(f"Falco Wings: dark ship candidates (no AIS within 1.5 km), Sentinel-1 VV, {CHIP_KM:.0f} x {CHIP_KM:.0f} km, "
                     f"{VMIN:.0f}..5 dB", fontsize=11)
        fig.text(0.5, 0.005, CREDIT, ha="center", fontsize=7, color="#444")
        fig.tight_layout(rect=(0, 0.015, 1, 0.97))
        f = out_dir / "dark_candidates_chips.png"
        fig.savefig(f, dpi=130)
        plt.close(fig)
        print(f"[render] saved {f}")


def _draw_chip(ax, d, a, res, small=False):
    h = CHIP_KM / 2
    ax.imshow(a, cmap="gray", vmin=VMIN, vmax=5, extent=(-h, h, -h, h), interpolation="nearest")
    ax.add_patch(__import__("matplotlib.patches", fromlist=["Circle"]).Circle(
        (0, 0), 0.25, fill=False, ec=STATUS[d["status"]][0], lw=1.2))
    ax.set_xticks([]); ax.set_yticks([])
    gfw = "" if d.get("gfw_match", "none") == "none" else f", {d['gfw_match']}"
    ax.set_title(f"{d['det_id']} ({d['status'].replace('_', ' ')}{gfw})\n"
                 f"{d['lat']:.4f}N {d['lon']:.4f}E, {d['n_pixels']} px, {res} m",
                 fontsize=6.5 if small else 7.5)


# ---------------------------------------------------------------- interactive map

def _backdrop_png_4326(out_dir: Path, name):
    import rasterio
    from rasterio.warp import Resampling, calculate_default_transform, reproject
    import matplotlib.pyplot as plt

    tif = out_dir / f"s1_vv_db_{name}.tif"
    if not tif.exists():
        return None
    with rasterio.open(tif) as src:
        # half resolution (~80 m) keeps the overlay PNG a few MB for the browser
        tr, w, h = calculate_default_transform(src.crs, "EPSG:4326", src.width // 2, src.height // 2, *src.bounds)
        dst = np.full((h, w), np.nan, "float32")
        reproject(rasterio.band(src, 1), dst, src_transform=src.transform, src_crs=src.crs,
                  dst_transform=tr, dst_crs="EPSG:4326", resampling=Resampling.bilinear,
                  src_nodata=src.nodata, dst_nodata=np.nan)
    norm = np.clip((dst - VMIN) / (VMAX - VMIN), 0, 1)
    rgba = np.dstack([norm, norm, norm, np.isfinite(dst).astype("float32")])
    rgba[~np.isfinite(rgba)] = 0
    f = out_dir / f"backdrop_{name}_4326.png"
    plt.imsave(f, rgba)
    west, north = tr * (0, 0)
    east, south = tr * (w, h)
    return f.name, [[south, west], [north, east]]


def render_html(out_dir: Path, gfw_dir: Path, dets):
    feats = {}
    for name, (_, hours) in PASSES.items():
        feats[name] = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [d["lon"], d["lat"]]},
                        "properties": {k: d.get(k, "") for k in ("det_id", "status", "time_utc", "n_pixels", "area_m2",
                                                                 "extent_m", "peak_vv_db", "peak_vh_db", "gfw_match",
                                                                 "gfw_dist_km", "ais_vessel_hours_nearby", "static_pair")}}
                       for d in dets if d["pass"] == name]
        feats[f"gfw_{name}"] = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [g["lon"], g["lat"]]},
                                 "properties": g} for g in _gfw(gfw_dir, hours)]
    overlays = {n: o for n in PASSES if (o := _backdrop_png_4326(out_dir, n))}
    html = HTML.replace("__DATA__", json.dumps(feats)).replace("__OVERLAYS__", json.dumps(overlays)) \
               .replace("__STATUS__", json.dumps({k: v[0] for k, v in STATUS.items()})) \
               .replace("__PASSTIME__", json.dumps(PASS_TIME)).replace("__CREDIT__", CREDIT) \
               .replace("__CENTER__", json.dumps([(BBOX["south"] + BBOX["north"]) / 2, (BBOX["west"] + BBOX["east"]) / 2]))
    f = out_dir / "ship_map.html"
    f.write_text(html, encoding="utf-8")
    print(f"[render] saved {f}")


HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Falco Wings ship map</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#map{height:100%;margin:0;font:13px system-ui,sans-serif}
.legend{background:#fff;padding:6px 9px;border-radius:4px;line-height:1.5;box-shadow:0 1px 4px #0004}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:middle}
.popup td{padding:0 6px 0 0}.popup td:first-child{color:#666}</style></head>
<body><div id="map"></div><script>
const DATA=__DATA__, OVER=__OVERLAYS__, STATUS=__STATUS__, PT=__PASSTIME__;
const map=L.map('map').setView(__CENTER__,9);
const osm=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,
  attribution:'&copy; OpenStreetMap contributors | __CREDIT__'}).addTo(map);
const layers={};
function popup(p){return '<table class="popup">'+Object.entries(p).filter(([k,v])=>v!==''&&v!==null)
  .map(([k,v])=>`<tr><td>${k}</td><td><b>${v}</b></td></tr>`).join('')+'</table>';}
for(const [n,o] of Object.entries(OVER)){
  layers[`S1 VV backdrop ${n} (${PT[n]})`]=L.imageOverlay(o[0],o[1],{opacity:0.85});}
for(const n of Object.keys(PT)){
  layers[`openEO detections ${n} (${PT[n]})`]=L.geoJSON(DATA[n],{pointToLayer:(f,ll)=>L.circleMarker(ll,{
    radius:Math.max(4,Math.min(10,Math.sqrt(f.properties.n_pixels))),color:'#fff',weight:1,
    fillColor:STATUS[f.properties.status],fillOpacity:0.95}),onEachFeature:(f,l)=>l.bindPopup(popup(f.properties))});
  layers[`GFW SAR ${n}`]=L.geoJSON(DATA['gfw_'+n],{pointToLayer:(f,ll)=>L.circleMarker(ll,{radius:11,fill:false,weight:1.5,
    color:f.properties.gfw_class==='gfw_dark'?'#e8202a':'#2b7bba'}),onEachFeature:(f,l)=>l.bindPopup(popup(f.properties))});
}
const pm=Object.keys(PT).slice(-1)[0];
for(const [k,l] of Object.entries(layers)) if(k.includes(' '+pm)) l.addTo(map);
L.control.layers({'OpenStreetMap':osm},layers,{collapsed:false}).addTo(map);
const lg=L.control({position:'bottomleft'});lg.onAdd=()=>{const d=L.DomUtil.create('div','legend');
 d.innerHTML='<b>Falco Wings ship detections</b><br>'+Object.entries(STATUS).map(([k,c])=>`<i style="background:${c}"></i>${k.replace('_',' ')}`).join('<br>')
 +'<br><i style="border:2px solid #2b7bba;background:none"></i>GFW SAR (AIS-matched)<br><i style="border:2px solid #e8202a;background:none"></i>GFW SAR (dark)';return d;};
lg.addTo(map);L.control.scale({imperial:false}).addTo(map);
</script></body></html>
"""


def render_all(out_dir: Path, gfw_dir: Path):
    dets = _dets(out_dir)
    render_maps(out_dir, gfw_dir, dets)
    render_chips(out_dir, dets)
    render_html(out_dir, gfw_dir, dets)
