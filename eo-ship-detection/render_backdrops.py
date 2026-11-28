"""Backdrop PNGs (EPSG:4326) + 3x3 km VV chips (40 m) for the demo, from the openEO VV dB GeoTIFFs.
usage: python render_backdrops.py <dir with s1_vv_db_am/pm.tif> <output dir> <aws-cloud/site/data/northsea>"""
import json, math, sys
from pathlib import Path
import numpy as np, rasterio
from rasterio.warp import Resampling, calculate_default_transform, reproject
from rasterio.windows import from_bounds
from pyproj import Transformer
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
tifdir, outdir, s1dir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
outdir.mkdir(parents=True, exist_ok=True); (outdir / "chips").mkdir(exist_ok=True)
VMIN, VMAX = -25.0, 0.0
bounds = {}
for p in ("am", "pm"):
    with rasterio.open(tifdir / f"s1_vv_db_{p}.tif") as src:
        tr, w, h = calculate_default_transform(src.crs, "EPSG:4326", src.width // 2, src.height // 2, *src.bounds)
        dst = np.full((h, w), np.nan, "float32")
        reproject(rasterio.band(src, 1), dst, src_transform=src.transform, src_crs=src.crs, dst_transform=tr,
                  dst_crs="EPSG:4326", resampling=Resampling.bilinear, src_nodata=src.nodata, dst_nodata=np.nan)
    norm = np.clip((dst - VMIN) / (VMAX - VMIN), 0, 1)
    rgba = np.dstack([norm, norm, norm, np.isfinite(dst).astype("float32")]); rgba[~np.isfinite(rgba)] = 0
    plt.imsave(outdir / f"backdrop_{p}_4326.png", rgba)
    west, north = tr * (0, 0); east, south = tr * (w, h)
    bounds[p] = [[south, west], [north, east]]
    print(p, w, h, bounds[p])
json.dump(bounds, open(outdir / "backdrop_bounds.json", "w"))
# chips for the detections kept in the demo json
fwd = Transformer.from_crs("EPSG:4326", "EPSG:32631", always_xy=True)
n = 0
for p in ("am", "pm"):
    dets = json.load(open(s1dir / f"s1_{p}.json"))["detections"]
    with rasterio.open(tifdir / f"s1_vv_db_{p}.tif") as src:
        for d in dets:
            x, y = fwd.transform(d["lon"], d["lat"]); hk = 1500
            win = from_bounds(x - hk, y - hk, x + hk, y + hk, src.transform).round_offsets().round_lengths()
            a = src.read(1, window=win, boundless=True, fill_value=np.nan).astype("float32")
            if src.nodata is not None and not math.isnan(src.nodata): a[a == src.nodata] = np.nan
            if np.isfinite(a).mean() < 0.5: continue
            fig, ax = plt.subplots(figsize=(3.2, 3.5))
            ax.imshow(a, cmap="gray", vmin=VMIN, vmax=VMAX, extent=(-1.5, 1.5, -1.5, 1.5))
            ax.plot(0, 0, marker="o", mfc="none", mec="#e0525e", ms=18, mew=1.2)
            ax.set_title(f"{d['id']}  {d['status'].replace('_', ' ')}\n{d['lat']:.4f}N {d['lon']:.4f}E · {d['extent_m']} m", fontsize=8)
            ax.set_xticks([]); ax.set_yticks([]); ax.text(-1.45, -1.45, "S1 VV 40 m · 3 km", color="w", fontsize=6)
            fig.tight_layout(); fig.savefig(outdir / "chips" / f"{d['id']}.png", dpi=110); plt.close(fig); n += 1
print("chips", n)
