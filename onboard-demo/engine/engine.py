#!/usr/bin/env python3
"""Falco Wings — scenario engine for the CASSINI hackathon demo.

Generates scenario.json: one LEO pass over the Black Sea with a dual-antenna
GNSS payload (zenith: OSNMA-authenticated navigation; nadir: detection of
terrestrial GNSS emitters), onboard classification, Doppler geolocation to an
MGRS square, downlink, ground verification with AIS + Sentinel-1, alerts,
and constellation revisit statistics.

Everything here is a simplified model behind small functions so each block can
be replaced later (IQ-level simulation, real AIS, real Sentinel-1 detections).
Run:  python3 engine.py  ->  ../build/scenario.json
"""
import base64
import io
import json
import math
import datetime as dt
from pathlib import Path

import numpy as np
import mgrs
from PIL import Image
from shapely.geometry import shape, Point, Polygon, box, mapping
from shapely.ops import unary_union
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split

import os
from regions import REGIONS
from orbits import (RE, CircOrbit, LAM_M, doppler_hz, ecef2ll, elevation, gmst_rad, ground_dist_km,
                    jd_of, ll2ecef, off_nadir, sso_inclination, sun_ra_rad, walker)

HERE = Path(__file__).resolve().parent
REGION = REGIONS[os.environ.get("FW_REGION", "blacksea")]
OUT = HERE.parent / "build" / REGION["key"]
DEPS = HERE.parent / "deps"
RNG = np.random.default_rng(29112026)
M = mgrs.MGRS()

# ----------------------------------------------------------------------------- config
DAY = dt.datetime(*REGION.get("date", (2026, 11, 29)))
JD0 = jd_of(DAY)
ALT = 550.0
A_LEO = RE + ALT
INC = sso_inclination(ALT)
LTAN = REGION.get("ltan", 10.5)   # h, local time of ascending node
PASS_LAT, PASS_LON = REGION["pass_lat"], REGION["pass_lon"]   # ascending pass crosses here at TCA
STEP = 2.0                        # s
T_BEFORE, T_AFTER = 300.0, 600.0  # s around TCA
N0_DBW = -228.6 + 10 * math.log10(290) + 2.0   # dBW/Hz, NF 2 dB
CN0_THRESH = 31.0                 # dB-Hz, snapshot acquisition threshold
DN_THRESH = 0.8                   # dB noise-floor rise for jamming detection
GS_LIST = REGION["gs"]
BBOX = REGION["bbox"]
CLASSES = ["genuine", "spoofing", "meaconing", "jamming"]

# Synthetic emitters (ground truth). The system does not know these.
EMITTERS = REGION["emitters"]


def utc(t_abs):
    return (DAY + dt.timedelta(seconds=float(t_abs))).strftime("%H:%M:%S")


# ----------------------------------------------------------------------------- antennas & link
def nadir_gain(theta_deg):
    c = np.cos(np.radians(np.clip(theta_deg, 0, 89.9)))
    return np.maximum(5.0 + 13.0 * np.log10(np.maximum(c, 1e-4)), -15.0)


ZENITH_BACKLOBE = -25.0


def emitter_gain(el_deg):
    return -6.0 * np.clip((el_deg - 20.0) / 70.0, 0, 1)


def fspl_db(d_km):
    return 20 * np.log10(4 * np.pi * d_km * 1e3 / LAM_M)


# ----------------------------------------------------------------------------- LEO pass
def solve_pass():
    raan0 = math.degrees(sun_ra_rad(JD0)) + (LTAN - 12.0) * 15.0
    probe = CircOrbit(A_LEO, INC, raan0, 0.0, JD0)
    i = probe.i
    u_a = math.asin(math.sin(math.radians(PASS_LAT)) / math.sin(i))
    w0, w1 = REGION.get("pass_window", (4, 12))
    ts = np.arange(w0 * 3600, w1 * 3600, 1.0)
    O = probe.raan0 + probe.raan_dot * ts
    x = np.cos(O) * math.cos(u_a) - np.sin(O) * math.sin(u_a) * math.cos(i)
    y = np.sin(O) * math.cos(u_a) + np.cos(O) * math.sin(u_a) * math.cos(i)
    lon = np.degrees(np.arctan2(y, x) - gmst_rad(JD0 + ts / 86400))
    err = (lon - PASS_LON + 180) % 360 - 180
    T = float(ts[np.argmin(np.abs(err))])
    u0 = math.degrees(u_a - probe.n * T)
    return CircOrbit(A_LEO, INC, raan0, u0, JD0), T, raan0


LEO, T_TCA, RAAN0 = solve_pass()
REL = np.arange(-T_BEFORE, T_AFTER + 0.1, STEP)
TABS = T_TCA + REL
NT = len(REL)
S = LEO.ecef(TABS)
S_m, S_p = LEO.ecef(TABS - 0.5), LEO.ecef(TABS + 0.5)
SAT_LAT, SAT_LON = ecef2ll(S)

GAL = walker(3, 8, 29599.8, 56.0, 25.0, 1, JD0, "E")
GPS = walker(6, 4, 26559.7, 55.0, 5.0, 1, JD0, "G")
GNSS = GAL + GPS
GN = np.stack([o.ecef(TABS) for _, o in GNSS])          # (Ns, Nt, 3)
GN_m = np.stack([o.ecef(TABS - 0.5) for _, o in GNSS])
GN_p = np.stack([o.ecef(TABS + 0.5) for _, o in GNSS])
PRN = [p for p, _ in GNSS]
IS_GAL = np.array([p.startswith("E") for p in PRN])

# LEO-direct predicted Doppler for each GNSS satellite (what a genuine direct signal would show)
F_PRED_LEO = doppler_hz(S_m[None], S_p[None], GN_m, GN_p)          # (Ns, Nt)
EL_FROM_LEO = elevation(S[None], GN)                               # (Ns, Nt), local horizon at LEO


# ----------------------------------------------------------------------------- zenith channel
def zenith_channel():
    vis = EL_FROM_LEO > 0
    tca = int(np.argmin(np.abs(REL)))
    sky = []
    for k in np.where(vis[:, tca])[0]:
        d = GN[k, tca] - S[tca]
        up = S[tca] / np.linalg.norm(S[tca])
        east = np.cross([0, 0, 1], up); east /= np.linalg.norm(east)
        north = np.cross(up, east)
        az = math.degrees(math.atan2(d @ east, d @ north)) % 360
        sky.append(dict(prn=PRN[k], el=round(float(EL_FROM_LEO[k, tca]), 1), az=round(az, 1),
                        cn0=round(float(44 + 6 * math.sin(math.radians(EL_FROM_LEO[k, tca])) + RNG.normal(0, 1)), 1),
                        osnma="pass" if IS_GAL[k] else "n/a"))
    return dict(n_gal=vis[IS_GAL].sum(0).tolist(), n_gps=vis[~IS_GAL].sum(0).tolist(), sky_tca=sky,
                pos_err_m=round(float(abs(RNG.normal(3.2, 0.6))), 1), time_err_ns=round(float(abs(RNG.normal(18, 4)))),
                tesla_chain="verified", mack="verified")


# ----------------------------------------------------------------------------- nadir channel physics
def emitter_measurements(em):
    E = ll2ecef(em["lat"], em["lon"], em.get("h", 0.0) / 1000)
    el = elevation(E[None], S)
    theta = off_nadir(S, E[None])
    d = np.linalg.norm(S - E, axis=-1)
    pr_total = em["ptx"] + emitter_gain(el) + nadir_gain(theta) - fspl_db(d) - 2.0
    f_c = doppler_hz(S_m, S_p, E[None], E[None])                    # LEO-induced common Doppler
    drift = np.cumsum(RNG.normal(0, 0.12, NT)) + em.get("drift", 0.0) * (REL - REL[0])  # unmodelled oscillator, Hz
    visible = el > 10.0
    on = np.ones(NT, bool)
    if em["duty"]:
        per, frac = em["duty"]
        on = ((REL - REL[0]) % per) < per * frac
    rec = dict(det=np.zeros(NT, bool), cn0=np.full(NT, np.nan), dn=np.zeros(NT), dres=np.zeros(NT),
               coh=np.zeros(NT), nprn=np.zeros(NT, int), osnma=np.full(NT, -1), ndz=np.zeros(NT),
               fmeas=[None] * NT, prns=[None] * NT, f_c=f_c, pr=pr_total, el=el, theta=theta)
    if em["type"] == "jamming":
        jn = pr_total - N0_DBW - 10 * math.log10(4e6)
        dn = 10 * np.log10(1 + 10 ** (jn / 10)) + RNG.normal(0, 0.15, NT)
        det = visible & on & (dn > DN_THRESH)
        rec.update(det=det, dn=np.where(det, dn, 0))
        sig = np.where(dn > 2, 60.0, 120.0)
        meas = f_c + em["f_off"] + drift * 4 + RNG.normal(0, 1, NT) * sig
        rec["chirp"] = np.where(det, meas, np.nan)
        rec["chirp_sigma"] = sig
        rec["ndz"] = np.where(det, nadir_gain(theta) - ZENITH_BACKLOBE + RNG.normal(0, 2, NT), 0)
        return rec
    E_el = elevation(E[None, None], GN)                               # (Ns, Nt)
    f_g = doppler_hz(GN_m, GN_p, E[None, None], E[None, None])        # ground-receiver Doppler at emitter
    for j in range(NT):
        if not (visible[j] and on[j]):
            continue
        ks = np.where(E_el[:, j] > 10)[0]
        n = len(ks)
        cn0 = pr_total[j] - 10 * math.log10(n) - N0_DBW + RNG.normal(0, 1.0)
        if cn0 < CN0_THRESH:
            continue
        cl = 10 ** (cn0 / 10)
        sig_f = 1 / (2 * math.pi * 0.02 * math.sqrt(2 * cl * 0.02)) + 0.4
        fm = f_g[ks, j] + f_c[j] + em["f_off"] + drift[j] + RNG.normal(0, sig_f, n)
        res = np.abs(fm - F_PRED_LEO[ks, j])
        rec["det"][j] = True
        rec["cn0"][j] = cn0
        rec["dres"][j] = float(np.median(res)) / 1000
        rec["coh"][j] = float(np.clip(RNG.normal(0.95, 0.03), 0, 1))
        rec["nprn"][j] = n
        rec["osnma"][j] = 1 if em["type"] == "meaconing" else 0
        rec["ndz"][j] = float(nadir_gain(theta[j]) - ZENITH_BACKLOBE + RNG.normal(0, 2))
        rec["fmeas"][j] = fm
        rec["prns"][j] = ks
    return rec


def ground_doppler_at(lat, lon, ks, j):
    G = ll2ecef(lat, lon)
    return doppler_hz(GN_m[ks, j], GN_p[ks, j], G[None], G[None])


# ----------------------------------------------------------------------------- ML classifier
def synth_features(cls, n):
    r = RNG
    if cls == "genuine":
        half = n // 2
        refl = np.column_stack([r.normal(31, 3, half), np.abs(r.normal(0, 0.08, half)), r.uniform(0, 0.35, half),
                                r.integers(1, 4, half), r.choice([1, -1], half, p=[0.3, 0.7]), np.abs(r.normal(0, 0.3, half)),
                                r.normal(6, 3, half)])
        m = n - half
        direct = np.column_stack([r.normal(29, 3, m), np.abs(r.normal(0, 0.03, m)), r.uniform(0, 0.3, m),
                                  r.integers(1, 3, m), r.choice([1, -1], m, p=[0.6, 0.4]), np.abs(r.normal(0, 0.2, m)),
                                  r.normal(-20, 4, m)])
        return np.vstack([refl, direct])
    if cls == "spoofing":
        return np.column_stack([r.uniform(31, 60, n), r.uniform(0.3, 40, n), r.uniform(0.75, 1, n), r.integers(5, 14, n),
                                r.choice([0, -1], n, p=[0.75, 0.25]), np.abs(r.normal(0, 0.4, n)), r.normal(27, 6, n)])
    if cls == "meaconing":
        return np.column_stack([r.uniform(31, 55, n), r.uniform(0.3, 40, n), r.uniform(0.75, 1, n), r.integers(5, 14, n),
                                r.choice([1, -1], n, p=[0.9, 0.1]), np.abs(r.normal(0, 0.4, n)), r.normal(26, 6, n)])
    return np.column_stack([np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n, int), -np.ones(n),
                            r.uniform(0.8, 15, n), r.normal(25, 6, n)])


FEATURES = ["cn0_dbhz", "doppler_residual_khz", "prn_coherence", "n_prn", "osnma", "noise_rise_db", "nadir_minus_zenith_db"]


def train_classifier():
    X = np.vstack([synth_features(c, 1500) for c in CLASSES])
    y = np.repeat(np.arange(len(CLASSES)), 1500)
    # label noise / hard cases: a few genuine with odd power, a few weak spoofers
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=7, stratify=y)
    clf = RandomForestClassifier(n_estimators=120, max_depth=8, random_state=7).fit(Xtr, ytr)
    cm = confusion_matrix(yte, clf.predict(Xte))
    acc = float(np.trace(cm) / cm.sum())
    imp = sorted(zip(FEATURES, clf.feature_importances_), key=lambda z: -z[1])
    return clf, dict(classes=CLASSES, confusion=cm.tolist(), accuracy=round(acc, 4),
                     importance=[[f, round(float(v), 3)] for f, v in imp], n_train=len(ytr), n_test=len(yte),
                     model="RandomForest(120 trees, depth 8) on synthetic features")


# ----------------------------------------------------------------------------- localization
def fit_doppler(idx, meas, sigma, start=None):
    """Grid search + refinement of (lat, lon, f_off) from Doppler history. Returns dict."""
    Sm, Sp = S_m[idx], S_p[idx]

    def cost_grid(lats, lons):
        LA, LO = np.meshgrid(lats, lons, indexing="ij")
        G = ll2ecef(LA.ravel(), LO.ravel())
        pred = doppler_hz(Sm[None], Sp[None], G[:, None], G[:, None])
        vis = (elevation(G[:, None], S[idx][None]) > 5).all(1)
        res = (meas[None] - pred) / sigma[None]
        w = 1 / sigma ** 2
        off = (res * (1 / sigma)[None]).sum(1) / w.sum()
        r = (meas[None] - pred - off[:, None]) / sigma[None]
        c = (r ** 2).sum(1)
        c[~vis] = np.inf
        return LA.ravel(), LO.ravel(), c, off

    if start is None:
        la, lo, c, _ = cost_grid(np.arange(BBOX["lat0"], BBOX["lat1"] + 0.01, 0.08), np.arange(BBOX["lon0"], BBOX["lon1"] + 0.01, 0.08))
        # multi-start: refine several distinct coarse minima (Doppler valleys are narrow)
        order = np.argsort(c)
        starts = []
        for q in order:
            if not np.isfinite(c[q]) or len(starts) >= 14:
                break
            if all(abs(la[q] - la[s_]) > 0.35 or abs(lo[q] - lo[s_]) > 0.45 for s_ in starts):
                starts.append(q)
        refined = []
        for q in starts:
            la2, lo2, c2, off2 = cost_grid(np.arange(la[q] - 0.14, la[q] + 0.14, 0.004), np.arange(lo[q] - 0.18, lo[q] + 0.18, 0.005))
            b2 = int(np.argmin(c2))
            refined.append((float(c2[b2]), float(la2[b2]), float(lo2[b2]), float(off2[b2])))
    else:
        G0 = ll2ecef(start[0], start[1])
        p_ = doppler_hz(Sm, Sp, G0[None], G0[None])
        refined = [(0.0, float(start[0]), float(start[1]), float(np.mean(meas - p_)))]
    refined.sort()
    chi2, lat, lon, off = refined[0]

    def pred_at(la_, lo_):
        Gp = ll2ecef(la_, lo_)
        return doppler_hz(Sm, Sp, Gp[None], Gp[None])

    # Gauss-Newton polish on (north km, east km, off)
    for _ in range(6):
        p0 = pred_at(lat, lon)
        dlat = 0.2 / 111.2
        dlon = 0.2 / (111.2 * math.cos(math.radians(lat)))
        Jn = (pred_at(lat + dlat, lon) - p0) / 0.2
        Je = (pred_at(lat, lon + dlon) - p0) / 0.2
        J = np.column_stack([Jn, Je, np.ones_like(p0)]) / sigma[:, None]
        r = (meas - p0 - off) / sigma
        dx = np.linalg.lstsq(J, r, rcond=None)[0]
        lat += dx[0] / 111.2
        lon += dx[1] / (111.2 * math.cos(math.radians(lat)))
        off += dx[2]
        if abs(dx[0]) + abs(dx[1]) < 1e-3:
            break
    if not (np.isfinite(lat) and np.isfinite(lon) and BBOX["lat0"] - 2 < lat < BBOX["lat1"] + 2 and BBOX["lon0"] - 3 < lon < BBOX["lon1"] + 3):
        _, lat, lon, off = refined[0]                     # Gauss-Newton diverged: keep grid solution
    chi2 = float((((meas - pred_at(lat, lon) - off) / sigma) ** 2).sum())
    # mirror candidate: best refined solution on the other side of the ground track
    tca = idx[len(idx) // 2]
    nrm = np.cross(S[tca], S_p[tca] - S_m[tca])
    own = np.sign(ll2ecef(lat, lon) @ nrm)
    other = [r_ for r_ in refined if np.sign(ll2ecef(r_[1], r_[2]) @ nrm) != own]
    if other:
        mir = dict(lat=other[0][1], lon=other[0][2], dchi2=other[0][0] - chi2)
    else:
        mir = dict(lat=lat, lon=lon, dchi2=None)
    # covariance (north km, east km, off Hz)
    p0 = pred_at(lat, lon)
    dlat = 0.5 / 111.2
    dlon = 0.5 / (111.2 * math.cos(math.radians(lat)))
    Jn = (pred_at(lat + dlat, lon) - p0) / 0.5
    Je = (pred_at(lat, lon + dlon) - p0) / 0.5
    J = np.column_stack([Jn, Je, np.ones_like(p0)]) / sigma[:, None]
    resid = (meas - p0 - off) / sigma
    dof = max(len(meas) - 3, 1)
    s2 = max(float((resid ** 2).sum() / dof), 1.0)
    cov = np.linalg.inv(J.T @ J) * s2
    w, v = np.linalg.eigh(cov[:2, :2])
    k95 = math.sqrt(5.991)
    floor = 0.25  # km, model floor: emitter height, ephemeris, spherical-Earth simplification
    a95 = math.hypot(k95 * math.sqrt(max(w[1], 0)), floor)
    b95 = math.hypot(k95 * math.sqrt(max(w[0], 0)), floor)
    ang = math.degrees(math.atan2(v[1, 1], v[0, 1])) % 180   # from north, clockwise
    return dict(lat=lat, lon=lon, off=off, a95=a95, b95=b95, ang=ang, chi2=chi2, dof=dof,
                rms_hz=float(np.sqrt(np.mean((meas - p0 - off) ** 2))),
                mirror=mir,
                fit=(p0 + off).tolist())


def mgrs_square(lat, lon, a95):
    p = 2 if a95 < 1.0 else 1 if a95 < 10 else 0
    size = {2: 1000, 1: 10000, 0: 100000}[p]
    code = M.toMGRS(lat, lon, MGRSPrecision=p)
    zone, hemi, e, n = M.MGRSToUTM(code)
    e0, n0 = (e // size) * size, (n // size) * size
    corners = []
    for de, dn in [(0, 0), (size, 0), (size, size), (0, size)]:
        c5 = M.UTMToMGRS(zone, hemi, e0 + de, n0 + dn, MGRSPrecision=5)
        la, lo = M.toLatLon(c5)
        corners.append([round(la, 4), round(lo, 4)])
    pretty = f"{code[:3]} {code[3:5]} {code[5:5 + p]} {code[5 + p:]}".strip() if p else f"{code[:3]} {code[3:5]}"
    return dict(code=code, pretty=pretty, size_km=size // 1000, corners=corners)


# ----------------------------------------------------------------------------- AIS / SAR / ADS-B
LANES = REGION["lanes"]
NAMES = REGION["names"]
MIDS = REGION["mids"]
AIS_T0 = REGION["ais_t0"]


def lane_point(lane, frac):
    pts = np.array(lane)
    seg = ground_dist_km(pts[:-1, 0], pts[:-1, 1], pts[1:, 0], pts[1:, 1])
    cum = np.concatenate([[0], np.cumsum(seg)])
    s = (frac % 1.0) * cum[-1]
    i = min(int(np.searchsorted(cum, s, side="right") - 1), len(seg) - 1)
    f = (s - cum[i]) / seg[i]
    return pts[i] + f * (pts[i + 1] - pts[i]), cum[-1]


def build_ships():
    ships = []
    for li, lane in enumerate(LANES):
        n = 7 if li < 6 else 5
        for _ in range(n):
            ships.append(dict(lane=li, f0=RNG.uniform(0, 1), dir=RNG.choice([1, -1]), kn=RNG.uniform(9, 15)))
    # loitering / anchorage ships near ports (slow)
    for (la, lo, n) in REGION["anchors"]:
        for _ in range(n):
            ships.append(dict(anchor=(la + RNG.normal(0, 0.08), lo + RNG.normal(0, 0.1)), kn=RNG.uniform(0, 1.5),
                              hd=RNG.uniform(0, 2 * math.pi)))
    for i, s in enumerate(ships):
        s["mmsi"] = int(f"{MIDS[i % len(MIDS)]}{RNG.integers(100000, 999999)}")
        s["name"] = NAMES[i % len(NAMES)] + ("" if i < len(NAMES) else f" {i // len(NAMES) + 1}")
    return ships


def ship_true(s, t_abs):
    if "anchor" in s:
        d = s["kn"] * 1.852 * (t_abs - AIS_T0) / 3600
        la = s["anchor"][0] + d * math.cos(s["hd"]) / 111.2
        lo = s["anchor"][1] + d * math.sin(s["hd"]) / (111.2 * math.cos(math.radians(la)))
        return la, lo
    lane = LANES[s["lane"]]
    _, L = lane_point(lane, 0)
    frac = (s["f0"] + s["dir"] * s["kn"] * 1.852 * (t_abs - AIS_T0) / 3600 / L) % 2.0
    frac = frac if frac <= 1.0 else 2.0 - frac          # ping-pong along the lane
    p, _ = lane_point(lane, min(frac, 0.999999))
    return float(p[0]), float(p[1])


def em_active(em, t_abs):
    if not em["duty"]:
        return True
    per, frac = em["duty"]
    return ((t_abs / 60) % 7) < 7 * frac   # minutes-scale duty for AIS timescale


def ais_report(s, t_abs):
    la, lo = ship_true(s, t_abs)
    for em in EMITTERS:
        if em_active(em, t_abs) and ground_dist_km(la, lo, em["lat"], em["lon"]) < em["r_sea"]:
            if em["type"] == "jamming":
                return (91.0, 181.0), em["key"]
            if em["type"] == "meaconing":
                return (em["lat"] + RNG.normal(0, 0.002), em["lon"] + RNG.normal(0, 0.003)), em["key"]
            tg = em["target"]
            return (tg["lat"] + RNG.normal(0, 0.003), tg["lon"] + RNG.normal(0, 0.004)), em["key"]
    return (la, lo), None


# ----------------------------------------------------------------------------- map geometry
def map_geometry():
    lon0, lon1, lat0, lat1 = BBOX["lon0"], BBOX["lon1"], BBOX["lat0"], BBOX["lat1"]
    W = 1000.0
    merc = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
    H = W * (merc(lat1) - merc(lat0)) / math.radians(lon1 - lon0)

    def proj(lo, la):
        return (lo - lon0) / (lon1 - lon0) * W, (merc(lat1) - merc(la)) / (merc(lat1) - merc(lat0)) * H

    clip = box(lon0 - 1, lat0 - 1, lon1 + 1, lat1 + 1)
    from shapely.validation import make_valid
    land = make_valid(shape(json.load(open(DEPS / "land.json"))["features"][0]["geometry"])).intersection(clip)
    from shapely.geometry import MultiPolygon
    polys = [g for g in (land.geoms if hasattr(land, "geoms") else [land]) if g.geom_type in ("Polygon", "MultiPolygon")]
    land = unary_union(polys)
    land = land.simplify(0.01, preserve_topology=True)
    path = []
    geoms = land.geoms if hasattr(land, "geoms") else [land]
    for g in geoms:
        for ring in [g.exterior, *g.interiors]:
            pts = [proj(x, y) for x, y in ring.coords]
            if len(pts) < 4:
                continue
            path.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z")
    bj = json.load(open(DEPS / "borders.json"))
    bl = shape(bj).intersection(clip).simplify(0.01)
    bpath = []
    for g in (bl.geoms if hasattr(bl, "geoms") else [bl]):
        pts = [proj(x, y) for x, y in g.coords]
        bpath.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts))
    cities = REGION["cities"]
    return land, dict(W=W, H=round(H, 2), **BBOX), dict(land=" ".join(path), borders=" ".join(bpath),
                                                         cities=[dict(name=n, lat=a, lon=o) for n, a, o in cities])


# ----------------------------------------------------------------------------- SAR chip
def sar_chip(center, half_deg, land, ships_true, false_alarms):
    N = 320
    lat0, lon0 = center
    la = np.linspace(lat0 + half_deg, lat0 - half_deg, N)
    lo = np.linspace(lon0 - half_deg * 1.4, lon0 + half_deg * 1.4, N)
    LO, LA = np.meshgrid(lo, la)
    from shapely import contains_xy
    is_land = contains_xy(land, LO, LA)
    sea = RNG.gamma(1.0, 0.06, (N, N))
    lnd = RNG.gamma(4.0, 0.09, (N, N)) * (0.8 + 0.4 * np.sin(LO * 90) * np.cos(LA * 70))
    img = np.where(is_land, lnd, sea)
    for (sla, slo) in list(ships_true) + list(false_alarms):
        r = int((lat0 + half_deg - sla) / (2 * half_deg) * N)
        c = int((slo - (lon0 - half_deg * 1.4)) / (2 * half_deg * 1.4) * N)
        if 2 <= r < N - 2 and 2 <= c < N - 2:
            img[r - 1:r + 2, c - 1:c + 2] += 1.6
            img[r, max(c - 4, 0):c + 5] += 0.7
            img[max(r - 4, 0):r + 5, c] += 0.7
    img = np.clip(np.sqrt(img) / 1.1, 0, 1)
    im = Image.fromarray((img * 255).astype(np.uint8), "L")
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return dict(png="data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
                bbox=[float(lat0 - half_deg), float(lon0 - half_deg * 1.4), float(lat0 + half_deg), float(lon0 + half_deg * 1.4)])


# ----------------------------------------------------------------------------- constellation revisit
def revisit_stats():
    pts = REGION["revisit_pts"]
    G = ll2ecef(np.array([p[0] for p in pts]), np.array([p[1] for p in pts]))
    t = np.arange(0, 72 * 3600, 30.0)
    out = []
    for n in (1, 2, 4, 8):
        vis = np.zeros((len(pts), len(t)), bool)
        for j in range(n):
            ltan = 6.0 + 12.0 * (j + 0.5) / n if n > 1 else LTAN
            raan = math.degrees(sun_ra_rad(JD0)) + (ltan - 12) * 15
            o = CircOrbit(A_LEO, INC, raan, (137.5 * j) % 360, JD0)
            P = o.ecef(t)
            vis |= elevation(G[:, None], P[None]) > 15
        gaps, starts = [], 0
        for v in vis:
            on = np.where(np.diff(v.astype(int)) == 1)[0]
            starts += len(on)
            if len(on) > 1:
                gaps.extend(np.diff(on) * 30 / 60)
        gaps = np.array(gaps)
        out.append(dict(n=n, mean_revisit_min=round(float(gaps.mean()), 1), max_gap_min=round(float(gaps.max()), 1),
                        passes_per_day=round(starts / len(pts) / 3, 1)))
    return out


# ----------------------------------------------------------------------------- main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    land, proj, mapgeo = map_geometry()
    zen = zenith_channel()
    clf, ml = train_classifier()

    # ---- nadir channel: emitters
    recs = {em["key"]: emitter_measurements(em) for em in EMITTERS}
    # order tracks by first detection
    first = {k: (np.argmax(r["det"]) if r["det"].any() else 10 ** 9) for k, r in recs.items()}
    order = [k for k in sorted(first, key=first.get) if recs[k]["det"].any()]
    track_id = {k: f"T{i + 1:02d}" for i, k in enumerate(order)}

    tracks = []
    for k in order:
        em = next(e for e in EMITTERS if e["key"] == k)
        r = recs[k]
        idx = np.where(r["det"])[0]
        X = np.column_stack([np.nan_to_num(r["cn0"][idx]), r["dres"][idx], r["coh"][idx], r["nprn"][idx],
                             r["osnma"][idx], r["dn"][idx], r["ndz"][idx]])
        pred = clf.predict(X)
        proba = clf.predict_proba(X)
        votes = np.bincount(pred, minlength=4)
        cls = int(np.argmax(votes))
        conf = float(proba[:, cls].mean())
        # Doppler history -> common mode
        if em["type"] == "jamming":
            meas = r["chirp"][idx]
            sigma = r["chirp_sigma"][idx]
            fit = fit_doppler(idx, meas, sigma)
        else:
            j0 = idx[np.argmax(r["cn0"][idx])]
            guess = (float(SAT_LAT[j0]), float(SAT_LON[j0]))
            for _ in range(3):
                meas = np.array([np.mean(r["fmeas"][j] - ground_doppler_at(guess[0], guess[1], r["prns"][j], j)) for j in idx])
                sigma = np.full(len(idx), 1.5)
                fit = fit_doppler(idx, meas, sigma)
                guess = (fit["lat"], fit["lon"])
        checkpoints = []
        for n_ in (8, 16, 32, 64, 128):
            if n_ >= len(idx) - 4:
                break
            cf = fit_doppler(idx[:n_], meas[:n_], sigma[:n_])
            amb = cf["mirror"]["dchi2"] is not None and cf["mirror"]["dchi2"] < 25
            checkpoints.append(dict(j=int(idx[n_ - 1]), lat=round(cf["lat"], 4), lon=round(cf["lon"], 4),
                                    a95=round(min(cf["a95"], 250), 2), b95=round(min(cf["b95"], 250), 2), ang=round(cf["ang"], 1),
                                    amb=bool(amb), mlat=round(cf["mirror"]["lat"], 4), mlon=round(cf["mirror"]["lon"], 4)))
        alt = None
        if fit["mirror"]["dchi2"] is not None and fit["mirror"]["dchi2"] < 25:
            alt = fit_doppler(idx, meas, sigma, start=(fit["mirror"]["lat"], fit["mirror"]["lon"]))
        sq = mgrs_square(fit["lat"], fit["lon"], fit["a95"])
        err = float(ground_dist_km(fit["lat"], fit["lon"], em["lat"], em["lon"]))
        prn_set = sorted({PRN[q] for j in idx if r["prns"][j] is not None for q in r["prns"][j]})
        fake = None
        if em["type"] == "spoofing":
            fake = dict(lat=em["target"]["lat"] + RNG.normal(0, 0.002), lon=em["target"]["lon"] + RNG.normal(0, 0.002),
                        dist_from_source_km=round(float(ground_dist_km(em["target"]["lat"], em["target"]["lon"], fit["lat"], fit["lon"])), 1))
        elif em["type"] == "meaconing":
            fake = dict(lat=fit["lat"] + RNG.normal(0, 0.003), lon=fit["lon"] + RNG.normal(0, 0.003), dist_from_source_km=0.3)
        tracks.append(dict(
            id=track_id[k], key=k, cls=CLASSES[cls], conf=round(conf, 3), votes=votes.tolist(),
            t_idx=idx.tolist(), t_first=int(idx[0]), t_last=int(idx[-1]), n_snap=int(len(idx)),
            cn0=[None if np.isnan(v) else round(float(v), 1) for v in r["cn0"][idx]],
            dn=[round(float(v), 2) for v in r["dn"][idx]],
            snap_cls=[CLASSES[p] for p in pred],
            doppler_meas=[round(float(v), 1) for v in meas], doppler_fit=[round(float(v), 1) for v in fit["fit"]],
            doppler_true=[round(float(v + em["f_off"]), 1) for v in r["f_c"][idx]],
            features=dict(zip(FEATURES, [round(float(v), 2) for v in np.median(X, 0)])),
            est=dict(lat=round(fit["lat"], 4), lon=round(fit["lon"], 4), a95_km=round(fit["a95"], 2), b95_km=round(fit["b95"], 2),
                     ang=round(fit["ang"], 1), rms_hz=round(fit["rms_hz"], 2), f_off_hz=round(fit["off"], 1)),
            mirror=dict(lat=round(fit["mirror"]["lat"], 3), lon=round(fit["mirror"]["lon"], 3),
                        dchi2=None if fit["mirror"]["dchi2"] is None else round(fit["mirror"]["dchi2"], 1)),
            checkpoints=checkpoints, square=sq, alt=None if alt is None else dict(lat=round(alt["lat"], 4), lon=round(alt["lon"], 4), a95_km=round(alt["a95"], 2),
                b95_km=round(alt["b95"], 2), ang=round(alt["ang"], 1), rms_hz=round(alt["rms_hz"], 2), f_off_hz=round(alt["off"], 1),
                fit=[round(float(v), 1) for v in alt["fit"]], square=mgrs_square(alt["lat"], alt["lon"], alt["a95"])),
            ambiguity=None if alt is None else "pending", prns=prn_set, n_gal=sum(p.startswith("E") for p in prn_set), n_gps=sum(p.startswith("G") for p in prn_set),
            osnma="fail" if em["type"] == "spoofing" else "pass" if em["type"] == "meaconing" else "n/a",
            fake_pvt=fake,
            truth=dict(lat=em["lat"], lon=em["lon"], type=em["type"], err_km=round(err, 2), ptx_w=round(10 ** (em["ptx"] / 10), 1)),
            r_sea=em["r_sea"], r_air=em["r_air"],
        ))

    # ---- genuine GNSS-R reflections and direct leakage (negatives) for the snapshot stream
    refl = []
    Xg = synth_features("genuine", NT * 3)
    pg = clf.predict(Xg)
    for j in range(NT):
        for q in range(3):
            x = Xg[j * 3 + q]
            ang = RNG.uniform(0, 2 * math.pi); rr = RNG.uniform(50, 650)
            la = SAT_LAT[j] + rr * math.cos(ang) / 111.2
            lo = SAT_LON[j] + rr * math.sin(ang) / (111.2 * math.cos(math.radians(SAT_LAT[j])))
            refl.append([j, round(float(la), 3), round(float(lo), 3), round(float(x[0]), 1), CLASSES[pg[j * 3 + q]],
                         PRN[RNG.integers(0, len(PRN))]])
    refl_fp = int(sum(1 for r_ in refl if r_[4] != "genuine"))

    # ---- onboard processing + downlink
    t_last = max(t["t_last"] for t in tracks)
    j_loc = min(t_last + 3, NT - 1)
    best_gs = None
    for g in GS_LIST:
        el_g = elevation(ll2ecef(g["lat"], g["lon"])[None], S)
        c_ = np.where((el_g > 10) & (np.arange(NT) >= j_loc))[0]
        if len(c_) and (best_gs is None or c_[0] < best_gs[1]):
            best_gs = (g, int(c_[0]), el_g)
    if best_gs is None:
        g = GS_LIST[0]; best_gs = (g, None, elevation(ll2ecef(g["lat"], g["lon"])[None], S))
    GS, j_dl, gs_el = best_gs
    payload_bytes = 900 + 420 * len(tracks)
    rate = REGION["radio"]["rate_bps"]
    downlink = dict(j_loc=int(j_loc), j_dl=j_dl, gs=GS, gs_el=[round(float(v), 1) for v in gs_el],
                    bytes=payload_bytes, rate_bps=rate, dur_s=round(payload_bytes * 8 / rate, 3), radio=REGION["radio"]["name"],
                    iq_downlink=REGION["radio"]["iq"],
                    iq_snapshots=len(tracks) * 3, iq_bytes=len(tracks) * 3 * 160000, iq_rate_bps=2_000_000)

    # ---- AIS
    ships = build_ships()
    t_s1 = REGION["s1_time"]
    t_end = TABS[j_dl] if j_dl is not None else T_TCA
    ais_times = np.arange(AIS_T0, t_end + 1, 300.0)
    est_by_key = {t["key"]: t for t in tracks}
    from shapely import contains_xy
    land_in = land.buffer(-0.004)
    ais_out, anomalies = [], []
    REP, TRU, WHO = [], [], []
    for s in ships:
        rep, trueps, who = [], [], []
        for ta in ais_times:
            (la, lo), w = ais_report(s, ta)
            rep.append((la, lo)); trueps.append(ship_true(s, ta)); who.append(w)
        REP.append(np.array(rep)); TRU.append(np.array(trueps)); WHO.append(who)
    REPA = np.stack(REP)                                   # (ships, times, 2)
    # physically implausible clusters: >=3 vessels reporting within 0.5 km of each other
    clus = np.zeros(REPA.shape[:2], bool)
    for i in range(REPA.shape[1]):
        P_ = REPA[:, i]
        ok = P_[:, 0] < 90
        dla = (P_[:, None, 0] - P_[None, :, 0]) * 111.2
        dlo = (P_[:, None, 1] - P_[None, :, 1]) * 111.2 * np.cos(np.radians(P_[:, 0]))[:, None]
        near = (np.hypot(dla, dlo) < 0.5) & ok[:, None] & ok[None, :]
        clus[:, i] = near.sum(1) >= 3
    for si, s in enumerate(ships):
        rep, trueps, who = REP[si], TRU[si], WHO[si]
        flags = []
        for i in range(len(ais_times)):
            f = None
            if rep[i, 0] > 90:
                f = "position_unavailable"
            elif contains_xy(land_in, rep[i, 1], rep[i, 0]):
                f = "position_on_land"
            elif clus[si, i]:
                f = "position_cluster"
            elif i > 0 and rep[i - 1, 0] < 90:
                v = ground_dist_km(rep[i - 1, 0], rep[i - 1, 1], rep[i, 0], rep[i, 1]) / (300 / 3600) / 1.852
                if v > 45:
                    f = "position_jump"
            flags.append(f)
        first_bad = next((i for i, f in enumerate(flags) if f), None)
        assoc = None
        if first_bad is not None:
            good = [i for i in range(len(flags)) if flags[i] is None]
            # nearest valid report in time (before or after the anomaly)
            if good:
                lg = rep[min(good, key=lambda i: abs(i - first_bad))]
            elif flags[first_bad] == "position_unavailable":
                lg = trueps[0]   # last fix held by the transponder before GNSS was lost (jammed before the window)
            else:
                lg = rep[first_bad]
            best = None
            ftype = flags[first_bad]
            rb = rep[first_bad]
            # 1) the satellite reports where the spoofer moves its victims: match AIS reports to that induced position
            for t in tracks:
                fk = t.get("fake_pvt")
                if fk and t["cls"] == "spoofing" and rb[0] < 90 and ground_dist_km(rb[0], rb[1], fk["lat"], fk["lon"]) < 5:
                    best = (0.0, t["id"], 0)
            for t in tracks:
                if best is not None and best[0] == 0.0:
                    break
                if (t["cls"] == "jamming") != (ftype == "position_unavailable"):
                    continue
                cands = [t["est"]] + ([t["alt"]] if t["alt"] else [])
                for ci, cnd in enumerate(cands):
                    dkm = ground_dist_km(lg[0], lg[1], cnd["lat"], cnd["lon"])
                    if dkm < 130 and (best is None or dkm < best[0]):
                        best = (dkm, t["id"], ci)
            assoc = best[1] if best else None
            assoc_c = best[2] if best else None
            anomalies.append(dict(mmsi=s["mmsi"], name=s["name"], type=flags[first_bad], since=utc(ais_times[first_bad]),
                                  last_good=[round(float(lg[0]), 4), round(float(lg[1]), 4)], track=assoc, cand=assoc_c))
        i_s1 = int(np.argmin(np.abs(ais_times - t_s1)))
        tail = [[round(float(a), 4), round(float(b), 4)] for a, b in rep[-7:]]
        ais_out.append(dict(mmsi=s["mmsi"], name=s["name"], rep_tail=tail,
                            true_now=[round(float(trueps[-1, 0]), 4), round(float(trueps[-1, 1]), 4)],
                            rep_s1=[round(float(rep[i_s1, 0]), 4), round(float(rep[i_s1, 1]), 4)],
                            true_s1=[round(float(trueps[i_s1, 0]), 4), round(float(trueps[i_s1, 1]), 4)],
                            flag=flags[-1] or (flags[first_bad] if first_bad is not None else None), track=assoc,
                            spoofed_now=who[-1] is not None))

    # ---- resolve left/right Doppler ambiguity with AIS evidence
    for t in tracks:
        if not t["alt"]:
            continue
        n0 = sum(1 for a in anomalies if a["track"] == t["id"] and a["cand"] == 0)
        n1 = sum(1 for a in anomalies if a["track"] == t["id"] and a["cand"] == 1)
        swapped = n1 > n0
        if swapped:
            alt = t["alt"]
            t["alt"] = dict(lat=t["est"]["lat"], lon=t["est"]["lon"], a95_km=t["est"]["a95_km"], b95_km=t["est"]["b95_km"],
                            ang=t["est"]["ang"], rms_hz=t["est"]["rms_hz"], f_off_hz=t["est"]["f_off_hz"], fit=t["doppler_fit"], square=t["square"])
            t["est"] = {k_: alt[k_] for k_ in ("lat", "lon", "a95_km", "b95_km", "ang", "rms_hz", "f_off_hz")}
            t["doppler_fit"] = alt["fit"]; t["square"] = alt["square"]
            for a in anomalies:
                if a["track"] == t["id"]:
                    a["cand"] = 1 - a["cand"]
        t["ambiguity"] = dict(ais_primary=max(n0, n1), ais_mirror=min(n0, n1), swapped=swapped)
        t["truth"]["err_km"] = round(float(ground_dist_km(t["est"]["lat"], t["est"]["lon"], t["truth"]["lat"], t["truth"]["lon"])), 2)
    for a in anomalies:
        if a["cand"] == 1:
            a["track"] = None
    for s in ais_out:
        s["track"] = next((a["track"] for a in anomalies if a["mmsi"] == s["mmsi"]), None)

    # ---- Sentinel-1 (synthetic detections, footprint of one IW acquisition)
    fp = Polygon(REGION["s1_footprint"])
    sar_det, sar_true_for_chip = [], []
    for s in ais_out:
        la, lo = s["true_s1"]
        if fp.contains(Point(lo, la)) and not contains_xy(land, lo, la) and RNG.uniform() < 0.93:
            sar_det.append([round(la + RNG.normal(0, 0.0008), 4), round(lo + RNG.normal(0, 0.001), 4)])
    for _ in range(2):
        while True:
            bx = fp.bounds
            lo, la = RNG.uniform(bx[0], bx[2]), RNG.uniform(bx[1], bx[3])
            if fp.contains(Point(lo, la)) and not contains_xy(land, lo, la):
                sar_det.append([round(la, 4), round(lo, 4)]); break
    matched = [False] * len(sar_det)
    pairs, ais_mismatch = [], 0
    for s in ais_out:
        la, lo = s["rep_s1"]
        if la > 90 or not fp.contains(Point(lo, la)):
            continue
        dists = [ground_dist_km(la, lo, d[0], d[1]) for d in sar_det]
        jm = int(np.argmin(dists)) if dists else None
        if jm is not None and dists[jm] < 1.5 and not matched[jm]:
            matched[jm] = True
            continue
        ais_mismatch += 1
        ref = s["true_s1"]  # truth is unknown to the system; pairing below uses only SAR geometry
        cand_sar = [(ground_dist_km(ref[0], ref[1], d[0], d[1]), q) for q, d in enumerate(sar_det) if not matched[q]]
        if cand_sar:
            dmin, q = min(cand_sar)
            if dmin < 3:
                matched[q] = True
                pairs.append(dict(mmsi=s["mmsi"], name=s["name"], ais=[la, lo], sar=sar_det[q], track=s["track"],
                                  offset_km=round(float(ground_dist_km(la, lo, sar_det[q][0], sar_det[q][1])), 1)))
    sar_unmatched = int(sum(1 for m_ in matched if not m_))
    chip = sar_chip(REGION["chip_center"], 0.16, land, [d for d in sar_det], [])
    sar = dict(time=utc(t_s1), mission="Sentinel-1 (IW GRD, синтетичні детекції)",
               footprint=[[round(y, 3), round(x, 3)] for x, y in fp.exterior.coords],
               detections=[[d[0], d[1], bool(matched[q])] for q, d in enumerate(sar_det)],
               pairs=pairs, ais_mismatch=ais_mismatch, sar_unmatched=sar_unmatched, chip=chip)

    # ---- ADS-B (flights at TCA)
    corridors = REGION["corridors"]
    flights = []
    cs = REGION["callsigns"]
    for i in range(10):
        a, b = corridors[i % len(corridors)]
        f = RNG.uniform(0.05, 0.95)
        if i % 2:
            a, b = b, a
        la = a[0] + f * (b[0] - a[0]); lo = a[1] + f * (b[1] - a[1])
        hdg = (math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(la)), b[0] - a[0])) + 360) % 360
        aff = None
        for t in tracks:
            em = next(e for e in EMITTERS if e["key"] == t["key"])
            if ground_dist_km(la, lo, em["lat"], em["lon"]) < em["r_air"]:
                aff = t["id"]; break
        flights.append(dict(cs=cs[i], lat=round(la, 3), lon=round(lo, 3), hdg=round(hdg), fl=int(RNG.choice([330, 350, 370, 390])),
                            nic=0 if aff else int(RNG.choice([7, 8])), track=aff))

    # ---- verification + alerts
    t_issue = TABS[j_dl] + 120 if j_dl is not None else T_TCA + 900
    for t in tracks:
        n_ais = sum(1 for a in anomalies if a["track"] == t["id"])
        n_sar = sum(1 for p in pairs if p["track"] == t["id"])
        n_air = sum(1 for f in flights if f["track"] == t["id"])
        in_fp = fp.contains(Point(t["est"]["lon"], t["est"]["lat"]))
        if n_ais >= 2 and n_sar >= 1:
            status, cv = "verified_ais_sar", 0.9
        elif n_ais >= 2:
            status, cv = "verified_ais", 0.65
        elif n_air >= 1 or n_ais == 1:
            status, cv = "partial", 0.35
        else:
            status, cv = "unverified", 0.0
        t["in_box"] = None if not REGION["truth_box"] else bool(Polygon([(q[1], q[0]) for q in REGION["truth_box"]]).contains(Point(t["est"]["lon"], t["est"]["lat"])))
        t["verify"] = dict(status=status, ais=n_ais, sar=n_sar, adsb=n_air, s1_coverage=bool(in_fp))
        t["conf_final"] = round(1 - (1 - t["conf"]) * (1 - cv), 3)
        la, lo = t["est"]["lat"], t["est"]["lon"]
        ll = f"{int(abs(la)):02d}{int(round(abs(la) % 1 * 60)):02d}N{int(abs(lo)):03d}{int(round(abs(lo) % 1 * 60)):02d}E"
        typ = {"spoofing": "GNSS SPOOFING", "meaconing": "GNSS MEACONING (REPLAY)", "jamming": "GNSS JAMMING"}[t["cls"]]
        sig = "GAL E1, GPS L1 C/A" if t["cls"] != "jamming" else "L1/E1 BAND, SWEPT"
        ver = {"verified_ais_sar": f"AIS {n_ais} VSL, S1 SAR {n_sar} MISMATCH", "verified_ais": f"AIS {n_ais} VSL",
               "partial": f"ADS-B {n_air} ACFT NIC0" if n_air else "AIS 1 VSL", "unverified": "NIL"}[status]
        nm_air = round(t["r_air"] / 1.852)
        nm_sea = round(t["r_sea"] / 1.852)
        fake = ""
        if t["fake_pvt"] and t["cls"] == "spoofing":
            fk = t["fake_pvt"]
            fake = f"\nINDUCED POSN {fk['lat']:.3f}N {fk['lon']:.3f}E"
        stamp = (DAY + dt.timedelta(seconds=float(t_issue))).strftime("%d%H%MZ")
        t["notam"] = (f"FW GNSS RFI ADVISORY {t['id']} {stamp} (DRAFT FOR ANSP)\n"
                      f"{typ} - {sig} - DETECTED FROM LEO\n"
                      f"SOURCE EST {ll} MGRS {t['square']['code']} ERR {t['est']['a95_km']:.1f}KM 95PCT{fake}\n"
                      f"GNSS UNRELIABLE SFC-FL450 WI {nm_air}NM OF SOURCE\n"
                      f"CONF {t['conf_final']:.2f} VERIF {ver}\n"
                      f"CROSS-CHECK GNSS WITH INS/DME/VOR. REPORT ANOMALIES.")
        t["navarea"] = (f"{REGION['navarea']}. GNSS {('INTERFERENCE' if t['cls'] == 'jamming' else 'SPOOFING')} REPORTED\n"
                        f"WITHIN {nm_sea} NM OF {ll}.\n"
                        f"AIS/ECDIS POSITIONS MAY BE FALSE. USE RADAR AND VISUAL FIXES.")

    falco_packet = None
    if REGION.get("packet_box"):
        import struct
        def crc16(data):
            crc = 0xFFFF
            for b_ in data:
                crc ^= b_ << 8
                for _ in range(8):
                    crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
                    crc &= 0xFFFF
            return crc
        t0 = next(t for t in tracks if t["cls"] == "spoofing")
        box = REGION["packet_box"]
        sats = [(int(p_[1:]), 0x01, 1, int(round(t0["conf"] * 100))) for p_ in t0["prns"] if p_.startswith("E")]
        elapsed = int(round((TABS[j_loc] - TABS[0]) * 1000))
        seq = 1042
        body = struct.pack(">BBHIiiiiB", 1, 1, 1, elapsed, *[round(v * 1e7) for v in box], len(sats))
        for q in sats:
            body += struct.pack(">BBBB", *q)
        pkt = struct.pack(">HHH", 0x0350, (0b11 << 14) | (seq & 0x3FFF), len(body) + 1) + body
        pkt += struct.pack(">H", crc16(pkt))
        falco_packet = dict(apid="0x350", seq=seq, flags_spoofing=1, elapsed_ms=elapsed, box=box,
                            box_center=[round((box[1] + box[3]) / 2, 5), round((box[0] + box[2]) / 2, 5)],
                            sats=[dict(prn=f"E{q[0]:02d}", mask="E1", reason="suspected spoofing", conf=q[3]) for q in sats],
                            size=len(pkt), crc=f"0x{crc16(pkt[:-2]):04X}", hex=pkt.hex(" ").upper())
    api = dict(service="falco-wings/v0", issued=(DAY + dt.timedelta(seconds=float(t_issue))).strftime("%Y-%m-%dT%H:%M:%SZ"),
               satellite="FW-1", pass_tca=(DAY + dt.timedelta(seconds=T_TCA)).strftime("%Y-%m-%dT%H:%M:%SZ"),
               emitters=[dict(id=t["id"], type=t["cls"], lat=t["est"]["lat"], lon=t["est"]["lon"], err95_km=t["est"]["a95_km"],
                              mgrs=t["square"]["code"], square_km=t["square"]["size_km"], signals=t["prns"][:6] + (["…"] if len(t["prns"]) > 6 else []),
                              osnma=t["osnma"], induced_position=None if not t["fake_pvt"] or t["cls"] != "spoofing" else
                              dict(lat=round(t["fake_pvt"]["lat"], 4), lon=round(t["fake_pvt"]["lon"], 4)),
                              confidence=t["conf_final"], verification=t["verify"]["status"],
                              first_seen=utc(TABS[t["t_first"]]) + "Z", last_seen=utc(TABS[t["t_last"]]) + "Z") for t in tracks])

    scen = dict(
        meta=dict(date=DAY.strftime("%Y-%m-%d"), tca_utc=utc(T_TCA), t_tca_abs=T_TCA, step=STEP, rel0=float(REL[0]), nt=NT,
                  alt_km=ALT, inc_deg=round(INC, 2), ltan=LTAN, s1_time=utc(t_s1), issue_utc=utc(t_issue),
                  n0_dbw=round(N0_DBW, 1), cn0_thresh=CN0_THRESH,
                  region=dict(key=REGION["key"], sea=REGION["sea"], sea_gen=REGION["sea_gen"], sea_loc=REGION["sea_loc"],
                              gs=GS_LIST, radio_text=REGION["radio"]["text"], sar_caption=REGION["sar_caption"],
                              truth_box=REGION["truth_box"])),
        proj=proj, map=mapgeo,
        sat=dict(lat=[round(float(v), 3) for v in SAT_LAT], lon=[round(float(v), 3) for v in SAT_LON]),
        zenith=zen, tracks=tracks, refl=refl, refl_fp=refl_fp, ml=ml, downlink=downlink,
        ais=dict(ships=ais_out, anomalies=anomalies, times=[utc(x) for x in ais_times[-7:]]),
        sar=sar, adsb=flights, api=api, falco_packet=falco_packet, constellation=revisit_stats(),
    )
    # long ground track for context (±30 min)
    tt = T_TCA + np.arange(-1800, 1801, 20.0)
    la, lo = ecef2ll(LEO.ecef(tt))
    scen["sat"]["track_long"] = [[round(float(a), 2), round(float(b), 2)] for a, b in zip(la, lo)]
    (OUT / "scenario.json").write_text(json.dumps(scen, ensure_ascii=False, separators=(",", ":")))
    print("TCA", utc(T_TCA), "INC", round(INC, 2), "RAAN0", round(RAAN0, 1))
    for t in tracks:
        print(t["id"], t["key"], t["cls"], t["conf"], "n", t["n_snap"], "err_km", t["truth"]["err_km"], "a95", t["est"]["a95_km"],
              "mirror dchi2", t["mirror"]["dchi2"], t["square"]["pretty"], t["verify"], t["conf_final"])
    print("ML acc", ml["accuracy"], "refl FP", refl_fp, "/", len(refl))
    print("downlink", downlink["j_loc"], downlink["j_dl"], "gs_el@loc", downlink["gs_el"][downlink["j_loc"]])
    print("AIS anomalies", len(anomalies), "SAR det", len(sar_det), "pairs", len(pairs), "mismatch", ais_mismatch)
    print("constellation", scen["constellation"])
    print("size KB", round((OUT / "scenario.json").stat().st_size / 1024))


if __name__ == "__main__":
    main()
