"""Falco Wings: turn the suspect square from the cloud into a UAV area-search mission.

Reads the 4-corner square (NW, NE, SE, SW) that the cloud publishes for the top-ranked suspect,
plans a boustrophedon ("lawnmower") sweep over it plus a margin, and writes:
  mission.plan     QGroundControl / PX4 / ArduPilot mission (takeoff, sweep waypoints, RTL)
  mission.csv      seq,lat,lon,alt_m
  mission.geojson  square, search area and flight path, for a quick look on any map

Standard library only.

usage:
  python area_search_plan.py                                   # live square from the demo API
  python area_search_plan.py --square square.csv               # lat,lon rows, as /api/suspect/square?format=csv
  python area_search_plan.py --home 54.80,5.55 --alt 120 --spacing 250 --margin 500
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import urllib.request
from pathlib import Path

DEFAULT_API = "https://dte7wgkg8uv49.cloudfront.net/api/suspect/square"
R_EARTH = 6371000.0


def load_square(args):
    if args.square:
        text = Path(args.square).read_text(encoding="utf-8")
    else:
        with urllib.request.urlopen(args.api + "?format=csv", timeout=20) as r:
            text = r.read().decode()
    rows = [(float(r["lat"]), float(r["lon"])) for r in csv.DictReader(io.StringIO(text))]
    if len(rows) != 4:
        raise SystemExit(f"expected 4 corners (NW, NE, SE, SW), got {len(rows)}: no suspect yet?")
    return rows


def to_xy(lat, lon, lat0, lon0):
    """Local tangent plane, metres east/north of (lat0, lon0). Fine for a few km."""
    x = math.radians(lon - lon0) * R_EARTH * math.cos(math.radians(lat0))
    y = math.radians(lat - lat0) * R_EARTH
    return x, y


def to_ll(x, y, lat0, lon0):
    lat = lat0 + math.degrees(y / R_EARTH)
    lon = lon0 + math.degrees(x / (R_EARTH * math.cos(math.radians(lat0))))
    return lat, lon


def plan(square, spacing, margin):
    lat0 = sum(p[0] for p in square) / 4
    lon0 = sum(p[1] for p in square) / 4
    xy = [to_xy(la, lo, lat0, lon0) for la, lo in square]
    xmin, xmax = min(p[0] for p in xy) - margin, max(p[0] for p in xy) + margin
    ymin, ymax = min(p[1] for p in xy) - margin, max(p[1] for p in xy) + margin
    # sweep legs run along the longer side, so there are fewer turns
    along_x = (xmax - xmin) >= (ymax - ymin)
    legs = []
    if along_x:
        n = max(1, math.ceil((ymax - ymin) / spacing))
        for i in range(n + 1):
            y = ymin + i * (ymax - ymin) / n
            a, b = (xmin, y), (xmax, y)
            legs.append((a, b) if i % 2 == 0 else (b, a))
    else:
        n = max(1, math.ceil((xmax - xmin) / spacing))
        for i in range(n + 1):
            x = xmin + i * (xmax - xmin) / n
            a, b = (x, ymin), (x, ymax)
            legs.append((a, b) if i % 2 == 0 else (b, a))
    pts = [p for leg in legs for p in leg]
    length = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    area = [to_ll(x, y, lat0, lon0) for x, y in ((xmin, ymax), (xmax, ymax), (xmax, ymin), (xmin, ymin))]
    return [to_ll(x, y, lat0, lon0) for x, y in pts], area, length, (lat0, lon0)


def qgc_item(seq, cmd, lat, lon, alt, params=(0, 0, 0, None)):
    return {"type": "SimpleItem", "autoContinue": True, "command": cmd, "doJumpId": seq + 1, "frame": 3,
            "params": [*params, lat, lon, alt], "AMSLAltAboveTerrain": None, "Altitude": alt, "AltitudeMode": 1}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default=DEFAULT_API)
    ap.add_argument("--square", help="CSV file with lat,lon rows (NW, NE, SE, SW) instead of the API")
    ap.add_argument("--home", help="launch point lat,lon (default: 5 km south of the square)")
    ap.add_argument("--alt", type=float, default=120.0, help="sweep altitude above home, m")
    ap.add_argument("--spacing", type=float, default=250.0, help="distance between sweep legs, m (camera swath minus overlap)")
    ap.add_argument("--margin", type=float, default=500.0, help="extra margin around the square, m")
    ap.add_argument("--speed", type=float, default=18.0, help="cruise speed, m/s (for the time estimate)")
    ap.add_argument("--out", type=Path, default=Path("."))
    a = ap.parse_args()

    square = load_square(a)
    wps, area, length, (lat0, lon0) = plan(square, a.spacing, a.margin)
    home = tuple(float(v) for v in a.home.split(",")) if a.home else to_ll(0, -5000, lat0, lon0)
    transit = 2 * math.dist(to_xy(*home, lat0, lon0), to_xy(*wps[0], lat0, lon0))

    items = [qgc_item(0, 22, home[0], home[1], a.alt, (15, 0, 0, None))]                # NAV_TAKEOFF
    items += [qgc_item(i + 1, 16, la, lo, a.alt) for i, (la, lo) in enumerate(wps)]     # NAV_WAYPOINT
    items.append(qgc_item(len(items), 20, 0, 0, 0, (0, 0, 0, 0)))                       # NAV_RETURN_TO_LAUNCH
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "mission.plan").write_text(json.dumps({
        "fileType": "Plan", "version": 1, "groundStation": "Falco Wings area_search_plan.py",
        "mission": {"version": 2, "firmwareType": 12, "vehicleType": 1, "cruiseSpeed": a.speed, "hoverSpeed": 5,
                    "plannedHomePosition": [home[0], home[1], 0], "items": items},
        "geoFence": {"version": 2, "circles": [], "polygons": []},
        "rallyPoints": {"version": 2, "points": []}}, indent=1))
    with open(a.out / "mission.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["seq", "lat", "lon", "alt_m"])
        for i, (la, lo) in enumerate(wps, 1):
            w.writerow([i, round(la, 7), round(lo, 7), a.alt])
    ring = lambda pts: [[lo, la] for la, lo in pts] + [[pts[0][1], pts[0][0]]]
    (a.out / "mission.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"name": "suspect square"}, "geometry": {"type": "Polygon", "coordinates": [ring(square)]}},
        {"type": "Feature", "properties": {"name": "search area (square + margin)"}, "geometry": {"type": "Polygon", "coordinates": [ring(area)]}},
        {"type": "Feature", "properties": {"name": "sweep"}, "geometry": {"type": "LineString", "coordinates": [[lo, la] for la, lo in wps]}},
        {"type": "Feature", "properties": {"name": "home"}, "geometry": {"type": "Point", "coordinates": [home[1], home[0]]}}]}))
    total = length + transit
    print(f"square centre {lat0:.5f}N {lon0:.5f}E · {len(wps)} waypoints · sweep {length/1000:.1f} km "
          f"+ transit {transit/1000:.1f} km · ~{total / a.speed / 60:.0f} min at {a.speed} m/s · written to {a.out}")


if __name__ == "__main__":
    main()
