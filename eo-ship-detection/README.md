# eo-ship-detection: Sentinel-1 ship detection on Copernicus + AIS from Global Fishing Watch

These scripts are adapted from the ESA APEx `ship_detection` UDP and run on the **CDSE openEO** back-end.
Processing happens at Copernicus. Only the results are downloaded, and they feed `aws-cloud/data_prep/`.

```
falco_ship_detection.py   openEO graph + vectorise + AIS/GFW match (North Sea, 9 Nov 2026 settings)
falco_render.py           maps, chips and HTML map from the openEO outputs
render_backdrops.py       radar backdrops (EPSG:4326 PNG) + 40 m chips for the ops console
gfw/fetch_gfw_north_sea.py   GFW SAR detections, AIS presence, gap events, convoy identity search
gfw/fetch_gfw_black_sea.py   the same for the 6 Nov Black Sea scenario
```

## Method

1. Load `SENTINEL1_GRD`. Apply `sar_backscatter` (σ0 ellipsoid), resample to 20 m UTM, and merge frames with a max over time.
2. Build a land mask from ESA WorldCover 2021 (anything not water), buffered 140 m seaward.
3. Keep pixels where VV or VH σ0 > 0.3 linear (about −5 dB), the APEx threshold.
4. Group pixels into objects and convert them to lat/lon points with size and peak dB.
5. Match against GFW AIS presence (within 1.5 km, same hour) and GFW SAR detections. Detections bright in two passes are flagged as static.

## Run

You need a free CDSE account. The first run opens a device-code login, and the token is cached afterwards.

    pip install openeo rasterio scipy pyproj matplotlib shapely requests
    set GFW_API_TOKEN=...                      (from globalfishingwatch.org/our-apis, never commit)
    python gfw/fetch_gfw_north_sea.py
    python falco_ship_detection.py --steps openeo vectorise match
    python falco_ship_detection.py --steps backdrop render

Each CDSE batch job takes about 20–30 min on a busy day. The scenario constants (`BBOX`, `PASSES`, `PASS_TIME`,
`UTM_EPSG`) are at the top of `falco_ship_detection.py`.

The Black Sea run used `BBOX` 28.6–30.5 E, 43.0–44.6 N, passes 6 Nov 04:04 and 15:59 UTC, and EPSG 32635.

## North Sea run, 28 Nov 2026

| Pass | Job | Objects | AIS-matched |
|---|---|---|---|
| S1C 9 Nov 06:04 (west of 5.3 E) | j-261128153740494f934061e370a05faf | 353 | 17 |
| S1C 9 Nov 17:16 (east of 4.9 E, during the jamming) | j-26112816062542468631222753a72c59 | 1800 | 306 |

GFW found 68 SAR detections in the 17:16 hour, and openEO found 57 of them. Most unmatched returns in the 17:16
pass are wind turbines in the German Bight farms (Gemini, BARD, Global Tech, Hohe See and others).
`aws-cloud/data_prep/build_northsea.py` removes them. After that, 10 dark contacts remain, and the most
ship-like is pm-1670 (216 m, open water, 54.838 N 5.632 E).
