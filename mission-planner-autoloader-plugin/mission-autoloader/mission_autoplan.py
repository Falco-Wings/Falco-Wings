#!/usr/bin/env python3
"""
mission_autoplan.py - build an ArduCopter area-coverage mission from a 4-corner CSV
and publish it where the MissionAutoLoader plugin loads it into Mission Planner.

Flow: fetch CSV -> validate -> convex polygon -> best lawnmower route -> QGC WPL 110 file.
Runs continuously by default: polls the source and republishes when the CSV changes.

Requirements: Python 3.8+, standard library only (boto3 only for s3:// sources).

CSV: 4 rows of corners. Header optional; recognised column names:
    lat/latitude and lon/lng/long/longitude (any order, extra columns ignored).
Without a header, columns 1 and 2 are read as lat, lon. ',', ';' or tab delimiters;
decimal commas ("50,4501") are accepted with ';' or tab delimiters.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import math
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- #
# Settings - edit once, then just run the script. CLI flags override these.
# --------------------------------------------------------------------------- #
DEFAULTS = {
    "source": "https://dte7wgkg8uv49.cloudfront.net/api/suspect/square?format=csv", # https://..., s3://bucket/key, or local path to the CSV
    #"home": "52.3084786,4.7625732",   # North sea
    "home": "44.2668380,28.4902954", # Black sea
    "alt": 120.0,            # legal ceiling; higher only if your authorization allows it
    "hfov": 70.0,            # wide camera of a zoom/thermal payload; set from its spec
    "sidelap": 0.20,
    "spacing": 0.0,            # auto: ~0.8 km between passes
    "speed": 15.0,             # assumption; Zephyr's ground speed isn't published
    "gimbal_pitch": -90.0,
    "terrain": False,
    "max_dist_km": 500.0,
    "max_area_km2": 2000.0,    # covers the 40 x 30 km area (1,200 km2)
    "max_flight_min": 0,       # endurance is weeks; check off
    
    "interval": 2.0,        # s between source polls (ignored with --once)
    "timeout": 15.0,         # s network timeout
}

MAX_CSV_BYTES = 1_000_000
MIN_POINT_SEPARATION_M = 1.0
LAT_NAMES = {"lat", "latitude"}
LON_NAMES = {"lon", "lng", "long", "longitude"}

# MAVLink
MAV_FRAME_GLOBAL = 0
MAV_FRAME_GLOBAL_RELATIVE_ALT = 3
MAV_FRAME_GLOBAL_TERRAIN_ALT = 10
MAV_CMD_NAV_WAYPOINT = 16
MAV_CMD_NAV_RETURN_TO_LAUNCH = 20
MAV_CMD_NAV_TAKEOFF = 22
MAV_CMD_DO_CHANGE_SPEED = 178
MAV_CMD_DO_MOUNT_CONTROL = 205
MAV_MOUNT_MODE_MAVLINK_TARGETING = 2

# ArduCopter defaults used for the time estimate (WPNAV_SPEED_UP / _DN, per-corner decel/accel).
CLIMB_MPS, DESCENT_MPS, TURN_PENALTY_S, LANDING_OVERHEAD_S = 2.5, 1.5, 2.0, 30.0

log = logging.getLogger("mission_autoplan")

LatLon = Tuple[float, float]
XY = Tuple[float, float]


class PlanError(Exception):
    """Input or plan rejected; message is user-facing."""


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Config:
    source: str
    home: LatLon
    alt: float
    spacing: float
    speed: float
    gimbal_pitch: Optional[float]
    terrain: bool
    max_dist_km: float
    max_area_km2: float
    max_flight_min: float
    interval: float
    timeout: float
    once: bool
    out: Path
    parent_pid: int
    headers: Dict[str, str]


def default_output_path() -> Path:
    # Next to this script, i.e. Documents\mission_autoloader\ - the folder MissionAutoLoader.cs watches.
    return Path(__file__).resolve().parent / "mission.waypoints"


def parse_latlon(text: str) -> LatLon:
    try:
        lat_s, lon_s = text.split(",")
        lat, lon = float(lat_s), float(lon_s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected 'lat,lon', got {text!r}") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise argparse.ArgumentTypeError(f"coordinates out of range: {text!r}")
    return lat, lon


def parse_args(argv: Optional[Sequence[str]] = None) -> Config:
    d = DEFAULTS
    p = argparse.ArgumentParser(description="Build a coverage mission from a 4-corner CSV for Mission Planner.")
    p.add_argument("--source", default=d["source"], help="CSV location: https URL, s3://bucket/key or file path")
    p.add_argument("--home", default=d["home"], help="launch point 'lat,lon'")
    p.add_argument("--alt", type=float, default=d["alt"], help="altitude, m")
    p.add_argument("--hfov", type=float, default=d["hfov"], help="camera horizontal FOV, deg")
    p.add_argument("--sidelap", type=float, default=d["sidelap"], help="pass overlap 0..0.9")
    p.add_argument("--spacing", type=float, default=d["spacing"], help="pass spacing, m (overrides hfov/sidelap)")
    p.add_argument("--speed", type=float, default=d["speed"], help="survey speed, m/s")
    p.add_argument("--gimbal-pitch", type=float, default=d["gimbal_pitch"], help="gimbal pitch, deg (e.g. -90)")
    p.add_argument("--terrain", action="store_true", default=d["terrain"], help="terrain-relative altitude")
    p.add_argument("--max-dist-km", type=float, default=d["max_dist_km"])
    p.add_argument("--max-area-km2", type=float, default=d["max_area_km2"])
    p.add_argument("--max-flight-min", type=float, default=d["max_flight_min"], help="0 disables")
    p.add_argument("--interval", type=float, default=d["interval"], help="poll interval, s")
    p.add_argument("--timeout", type=float, default=d["timeout"], help="network timeout, s")
    p.add_argument("--once", action="store_true", help="process the source once and exit")
    p.add_argument("--parent-pid", type=int, default=0,
                   help="exit when this process ends (set by the Mission Planner plugin)")
    p.add_argument("--out", type=Path, default=default_output_path(), help="output .waypoints path")
    p.add_argument("--header", action="append", default=[], metavar="'Name: value'",
                   help="extra HTTP header, repeatable (e.g. auth token)")
    a = p.parse_args(argv)

    if not a.source:
        p.error("set --source (or DEFAULTS['source'] at the top of the script)")
    if not a.home:
        p.error("set --home lat,lon (or DEFAULTS['home'] at the top of the script)")
    try:
        home = parse_latlon(a.home)
    except argparse.ArgumentTypeError as e:
        p.error(f"--home: {e}")

    if a.alt <= 0 or a.speed <= 0:
        p.error("--alt and --speed must be > 0")
    if a.spacing > 0:
        spacing = a.spacing
    else:
        if not (0 < a.hfov < 170) or not (0 <= a.sidelap <= 0.9):
            p.error("--hfov must be in (0,170) and --sidelap in [0,0.9]")
        footprint = 2.0 * a.alt * math.tan(math.radians(a.hfov) / 2.0)
        spacing = footprint * (1.0 - a.sidelap)

    headers: Dict[str, str] = {}
    for h in a.header:
        name, sep, value = h.partition(":")
        if not sep or not name.strip():
            p.error(f"bad --header {h!r}, expected 'Name: value'")
        headers[name.strip()] = value.strip()

    return Config(
        source=a.source, home=home, alt=a.alt, spacing=spacing, speed=a.speed,
        gimbal_pitch=a.gimbal_pitch, terrain=a.terrain, max_dist_km=a.max_dist_km,
        max_area_km2=a.max_area_km2, max_flight_min=a.max_flight_min,
        interval=max(1.0, a.interval), timeout=a.timeout, once=a.once, out=a.out, headers=headers,
        parent_pid=a.parent_pid,
    )


# --------------------------------------------------------------------------- #
# Fetch + parse
# --------------------------------------------------------------------------- #
def fetch_source(cfg: Config) -> bytes:
    src = cfg.source
    if src.startswith(("http://", "https://")):
        req = urllib.request.Request(src, headers={"User-Agent": "mission-autoplan/1.0", **cfg.headers})
        try:
            with urllib.request.urlopen(req, timeout=cfg.timeout) as resp:
                data = resp.read(MAX_CSV_BYTES + 1)
        except urllib.error.HTTPError as e:
            raise ConnectionError(f"HTTP {e.code} from source") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise ConnectionError(f"cannot reach source: {getattr(e, 'reason', e)}") from None
    elif src.startswith("s3://"):
        try:
            import boto3  # type: ignore
        except ImportError:
            raise PlanError("s3:// sources need boto3: pip install boto3") from None
        bucket, _, key = src[5:].partition("/")
        if not bucket or not key:
            raise PlanError(f"bad S3 URI {src!r}, expected s3://bucket/key")
        try:
            obj = boto3.client("s3").get_object(Bucket=bucket, Key=key)
            data = obj["Body"].read(MAX_CSV_BYTES + 1)
        except Exception as e:  # botocore raises many types; treat all as transient
            raise ConnectionError(f"S3 read failed: {e}") from None
    else:
        path = Path(src)
        if not path.is_file():
            raise ConnectionError(f"file not found: {path}")
        data = path.read_bytes()[: MAX_CSV_BYTES + 1]

    if len(data) > MAX_CSV_BYTES:
        raise PlanError(f"CSV larger than {MAX_CSV_BYTES} bytes")
    return data


def _to_float(cell: str) -> float:
    s = cell.strip().replace(" ", "")
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    return float(s)


def _is_number(cell: str) -> bool:
    try:
        _to_float(cell)
        return True
    except ValueError:
        return False


def parse_corners(data: bytes) -> List[LatLon]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise PlanError("CSV is not valid UTF-8") from None

    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise PlanError("CSV is empty")
    sample = "\n".join(lines[:10])
    delimiter = ";" if ";" in sample else "\t" if "\t" in sample else ","
    rows = [[c.strip() for c in r] for r in csv.reader(lines, delimiter=delimiter) if any(c.strip() for c in r)]
    if not rows:
        raise PlanError("CSV has no data")

    lat_i, lon_i = 0, 1
    if any(not _is_number(c) for c in rows[0] if c):
        header = [c.lower() for c in rows[0]]
        lat_i = next((i for i, c in enumerate(header) if c in LAT_NAMES), -1)
        lon_i = next((i for i, c in enumerate(header) if c in LON_NAMES), -1)
        if lat_i < 0 or lon_i < 0:
            raise PlanError(f"CSV header {rows[0]} has no lat/lon columns")
        rows = rows[1:]
    else:
        log.info("CSV has no header; reading column 1 as lat, column 2 as lon")

    points: List[LatLon] = []
    for n, row in enumerate(rows, start=1):
        try:
            lat, lon = _to_float(row[lat_i]), _to_float(row[lon_i])
        except (IndexError, ValueError):
            raise PlanError(f"CSV data row {n} is malformed: {row}") from None
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise PlanError(f"CSV data row {n}: coordinates out of range: {lat}, {lon}")
        points.append((lat, lon))
    return points


# --------------------------------------------------------------------------- #
# Geometry
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class LocalFrame:
    """Local tangent plane (x east, y north, metres). Error < 0.1 % within ~10 km."""
    lat0: float
    lon0: float
    m_per_deg_lat: float
    m_per_deg_lon: float

    @classmethod
    def at(cls, lat0: float, lon0: float) -> "LocalFrame":
        a, e2 = 6378137.0, 6.69437999014e-3  # WGS84
        phi = math.radians(lat0)
        w = 1.0 - e2 * math.sin(phi) ** 2
        meridional = a * (1.0 - e2) / w ** 1.5
        normal = a / math.sqrt(w)
        return cls(lat0, lon0, math.radians(1.0) * meridional, math.radians(1.0) * normal * math.cos(phi))

    def to_xy(self, p: LatLon) -> XY:
        return (p[1] - self.lon0) * self.m_per_deg_lon, (p[0] - self.lat0) * self.m_per_deg_lat

    def to_latlon(self, p: XY) -> LatLon:
        return self.lat0 + p[1] / self.m_per_deg_lat, self.lon0 + p[0] / self.m_per_deg_lon


def convex_hull(points: Sequence[XY]) -> List[XY]:
    """Andrew's monotone chain; counter-clockwise, no collinear points."""
    pts = sorted(set(points))
    if len(pts) < 3:
        return list(pts)

    def cross(o: XY, a: XY, b: XY) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: List[XY] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 1e-9:
            lower.pop()
        lower.append(p)
    upper: List[XY] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 1e-9:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def polygon_area(poly: Sequence[XY]) -> float:
    return abs(sum(poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1] for i in range(len(poly)))) / 2.0


def _rotate(p: XY, c: float, s: float) -> XY:
    return p[0] * c - p[1] * s, p[0] * s + p[1] * c


def _chord(poly: Sequence[XY], y: float) -> Optional[Tuple[float, float]]:
    """x-extent of a convex polygon along the horizontal line at y."""
    xs: List[float] = []
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if min(y1, y2) <= y <= max(y1, y2):
            if abs(y2 - y1) < 1e-9:
                xs += [x1, x2]
            else:
                xs.append(x1 + (y - y1) / (y2 - y1) * (x2 - x1))
    return (min(xs), max(xs)) if xs else None


def _strip_extent(poly: Sequence[XY], y_lo: float, y_hi: float) -> Tuple[float, float]:
    """x-extent of the convex polygon inside the strip y_lo..y_hi (so the pass covers the whole strip)."""
    ys = [p[1] for p in poly]
    y_lo, y_hi = max(y_lo, min(ys)), min(y_hi, max(ys))
    xs = [x for x, y in poly if y_lo <= y <= y_hi]
    for y in (y_lo, y_hi):
        c = _chord(poly, y)
        if c:
            xs += list(c)
    return min(xs), max(xs)


def _dist(a: XY, b: XY) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _path_length(pts: Sequence[XY]) -> float:
    return sum(_dist(pts[i - 1], pts[i]) for i in range(1, len(pts)))


@dataclass
class Route:
    points: List[XY]          # local frame, survey waypoints in flight order
    passes: int
    pass_spacing: float       # effective spacing (<= requested)
    bearing_deg: float        # pass direction, 0..180 from north
    survey_m: float
    total_m: float            # home -> survey -> home


def plan_route(poly: Sequence[XY], home: XY, spacing: float) -> Route:
    """
    Boustrophedon coverage of a convex polygon. Tries passes parallel to each edge
    (the minimum-width direction is always parallel to an edge) and all 4 entry corners,
    keeps the shortest total flight home -> area -> home.
    """
    best: Optional[Route] = None
    seen_angles: List[float] = []

    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        theta = math.atan2(y2 - y1, x2 - x1) % math.pi
        if any(abs(theta - a) < 1e-3 or abs(abs(theta - a) - math.pi) < 1e-3 for a in seen_angles):
            continue
        seen_angles.append(theta)

        c, s = math.cos(-theta), math.sin(-theta)
        rot = [_rotate(p, c, s) for p in poly]  # passes now run along x
        ys = [p[1] for p in rot]
        y_min, height = min(ys), max(ys) - min(ys)
        n = max(1, math.ceil(height / spacing - 1e-9))
        step = height / n

        passes: List[Tuple[float, float, float]] = []
        for k in range(n):
            y_lo = y_min + k * step
            xa, xb = _strip_extent(rot, y_lo, y_lo + step)
            passes.append((y_lo + step / 2.0, xa, xb))

        cb, sb = math.cos(theta), math.sin(theta)
        for reverse_order in (False, True):
            ordered = passes[::-1] if reverse_order else passes
            for start_left in (True, False):
                pts_rot: List[XY] = []
                left = start_left
                for y, xa, xb in ordered:
                    a, b = (xa, xb) if left else (xb, xa)
                    pts_rot += [(a, y), (b, y)]
                    left = not left
                pts = _dedupe([_rotate(p, cb, sb) for p in pts_rot])
                survey = _path_length(pts)
                back = _dist(pts[-1], home)
                total = _dist(home, pts[0]) + survey + back
                # Shortest total wins; on a tie, finish nearest home (battery is lowest at the end).
                if best is None or total < best.total_m - 0.5 or (
                        abs(total - best.total_m) <= 0.5 and back < _dist(best.points[-1], home)):
                    bearing = (90.0 - math.degrees(theta)) % 180.0
                    best = Route(pts, n, step, bearing, survey, total)
    assert best is not None
    return best


def _dedupe(pts: Sequence[XY], tol: float = 0.5) -> List[XY]:
    out: List[XY] = []
    for p in pts:
        if not out or _dist(out[-1], p) > tol:
            out.append(p)
    return out


# --------------------------------------------------------------------------- #
# Mission
# --------------------------------------------------------------------------- #
@dataclass
class Plan:
    waypoints: List[LatLon]
    route: Route
    area_m2: float
    est_flight_s: float


def build_plan(corners: Sequence[LatLon], cfg: Config) -> Plan:
    if len(corners) != 4:
        raise PlanError(f"expected 4 corner points, got {len(corners)}")

    lat0 = sum(p[0] for p in corners) / 4.0
    lon0 = sum(p[1] for p in corners) / 4.0
    frame = LocalFrame.at(lat0, lon0)
    pts = [frame.to_xy(p) for p in corners]
    home = frame.to_xy(cfg.home)

    for i in range(4):
        for j in range(i + 1, 4):
            if _dist(pts[i], pts[j]) < MIN_POINT_SEPARATION_M:
                raise PlanError(f"corner points {i + 1} and {j + 1} coincide")

    far_km = max(_dist(home, p) for p in pts) / 1000.0
    if far_km > cfg.max_dist_km:
        raise PlanError(f"area is {far_km:.2f} km from home (limit {cfg.max_dist_km} km); check lat/lon order")

    hull = convex_hull(pts)
    if len(hull) < 3:
        raise PlanError("corner points are collinear")
    if len(hull) < 4:
        log.warning("one corner lies inside the triangle of the others; covering the triangle")
    area = polygon_area(hull)
    if area / 1e6 > cfg.max_area_km2:
        raise PlanError(f"area {area / 1e6:.3f} km2 exceeds limit {cfg.max_area_km2} km2")

    route = plan_route(hull, home, cfg.spacing)
    est = (route.total_m / cfg.speed + len(route.points) * TURN_PENALTY_S
           + cfg.alt / CLIMB_MPS + cfg.alt / DESCENT_MPS + LANDING_OVERHEAD_S)
    if cfg.max_flight_min > 0 and est / 60.0 > cfg.max_flight_min:
        raise PlanError(f"estimated flight {est / 60.0:.1f} min exceeds limit {cfg.max_flight_min} min; "
                        f"raise altitude/spacing or split the area")

    return Plan([frame.to_latlon(p) for p in route.points], route, area, est)


def _fmt(v: float) -> str:
    s = f"{v:.8f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def mission_text(plan: Plan, cfg: Config) -> str:
    """QGC WPL 110: idx, current, frame, cmd, p1..p4, lat, lon, alt, autocontinue (tab-separated)."""
    wp_frame = MAV_FRAME_GLOBAL_TERRAIN_ALT if cfg.terrain else MAV_FRAME_GLOBAL_RELATIVE_ALT
    rel = MAV_FRAME_GLOBAL_RELATIVE_ALT
    rows: List[Tuple[int, int, int, float, float, float, float, float, float, float]] = []

    def add(current: int, frame: int, cmd: int, p1: float = 0, p2: float = 0, p3: float = 0, p4: float = 0,
            lat: float = 0, lon: float = 0, alt: float = 0) -> None:
        rows.append((current, frame, cmd, p1, p2, p3, p4, lat, lon, alt))

    add(1, MAV_FRAME_GLOBAL, MAV_CMD_NAV_WAYPOINT, lat=cfg.home[0], lon=cfg.home[1])  # home (replaced on arming)
    add(0, rel, MAV_CMD_NAV_TAKEOFF, alt=cfg.alt)
    add(0, rel, MAV_CMD_DO_CHANGE_SPEED, p1=1, p2=cfg.speed, p3=-1)
    if cfg.gimbal_pitch is not None:
        add(0, rel, MAV_CMD_DO_MOUNT_CONTROL, p1=cfg.gimbal_pitch, alt=MAV_MOUNT_MODE_MAVLINK_TARGETING)
    for lat, lon in plan.waypoints:
        add(0, wp_frame, MAV_CMD_NAV_WAYPOINT, lat=lat, lon=lon, alt=cfg.alt)
    add(0, rel, MAV_CMD_NAV_RETURN_TO_LAUNCH)

    out = ["QGC WPL 110"]
    for idx, (cur, frm, cmd, p1, p2, p3, p4, lat, lon, alt) in enumerate(rows):
        out.append("\t".join([str(idx), str(cur), str(frm), str(cmd), _fmt(p1), _fmt(p2), _fmt(p3), _fmt(p4),
                              f"{lat:.8f}", f"{lon:.8f}", _fmt(alt), "1"]))
    return "\r\n".join(out) + "\r\n"


def publish(text: str, out: Path) -> bool:
    """Atomic write; returns False if the file already holds this mission."""
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = text.encode("ascii")
    try:
        if out.read_bytes() == payload:
            return False
    except FileNotFoundError:
        pass

    tmp = out.with_name(out.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(10):  # Mission Planner may hold the file open for a moment (Windows)
        try:
            os.replace(tmp, out)
            return True
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.2)
    return True


# --------------------------------------------------------------------------- #
# Main loop
# --------------------------------------------------------------------------- #
def process(cfg: Config, last_digest: Optional[str]) -> Tuple[str, bool]:
    """One poll -> (CSV digest, success). An unchanged CSV is skipped."""
    data = fetch_source(cfg)
    digest = hashlib.sha256(data).hexdigest()
    if digest == last_digest:
        return digest, True
    try:
        plan = build_plan(parse_corners(data), cfg)
        changed = publish(mission_text(plan, cfg), cfg.out)
    except PlanError as e:
        log.error("CSV rejected, mission not updated: %s", e)
        return digest, False  # remembered, so the same bad CSV isn't re-reported every poll

    r = plan.route
    log.info("%s %s | area %.0f m2 | %d passes @ %.1f m, bearing %.0f deg | %d WPs | "
             "survey %.0f m, total %.0f m | ~%.1f min",
             "Published" if changed else "Unchanged", cfg.out, plan.area_m2, r.passes, r.pass_spacing,
             r.bearing_deg, len(plan.waypoints), r.survey_m, r.total_m, plan.est_flight_s / 60.0)
    return digest, True


def process_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: exists, not ours
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def wait_next_poll(cfg: Config) -> bool:
    """Sleep until the next poll; False if the parent process (Mission Planner) is gone."""
    deadline = time.monotonic() + cfg.interval
    while True:
        if cfg.parent_pid and not process_alive(cfg.parent_pid):
            return False
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        time.sleep(min(1.0, remaining))


def main(argv: Optional[Sequence[str]] = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cfg = parse_args(argv)
    log.info("source=%s home=%.6f,%.6f alt=%.0f m spacing=%.1f m speed=%.1f m/s out=%s",
             cfg.source, cfg.home[0], cfg.home[1], cfg.alt, cfg.spacing, cfg.speed, cfg.out)
    if cfg.source.startswith("http://"):
        log.warning("source uses plain HTTP; coordinates can be tampered with in transit, use HTTPS")

    if cfg.once:
        try:
            return 0 if process(cfg, None)[1] else 1
        except (ConnectionError, OSError, PlanError) as e:
            log.error("%s", e)
            return 1

    digest: Optional[str] = None
    log.info("polling every %.0f s, Ctrl+C to stop", cfg.interval)
    try:
        while True:
            try:
                digest, _ = process(cfg, digest)
            except (ConnectionError, OSError, PlanError) as e:
                log.error("%s (retrying)", e)
            if not wait_next_poll(cfg):
                log.info("parent process %d exited, stopping", cfg.parent_pid)
                return 0
    except KeyboardInterrupt:
        log.info("stopped")
        return 0


if __name__ == "__main__":
    sys.exit(main())
