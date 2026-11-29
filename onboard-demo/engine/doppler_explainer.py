#!/usr/bin/env python3
"""Export data for the Doppler-detection explainer page (build/doppler.json).

Uses the same pass and the same emitter model as engine.py, for one spoofer
(Novorossiysk, key "B" -> T01 in the dashboard).
"""
import json
import math
from pathlib import Path

import numpy as np
from skimage.measure import find_contours

import engine as E
from orbits import doppler_hz, elevation, ll2ecef, RE

OUT = E.OUT
scen = json.loads((OUT / "scenario.json").read_text())
trk = next(t for t in scen["tracks"] if t["key"] == E.REGION["explainer_key"])
em = next(e for e in E.EMITTERS if e["key"] == E.REGION["explainer_key"])
est_lat, est_lon, est_off = trk["est"]["lat"], trk["est"]["lon"], trk["est"]["f_off_hz"]

rec = E.emitter_measurements(em)
idx = np.where(rec["det"])[0]
rel = E.REL[idx]

# ---- per-PRN snapshots (every 6th detection)
Gest = ll2ecef(est_lat, est_lon)
snaps = []
for j in idx[::6]:
    ks = rec["prns"][j]
    fm = rec["fmeas"][j]
    pred = E.F_PRED_LEO[ks, j]
    fg = doppler_hz(E.GN_m[ks, j], E.GN_p[ks, j], Gest[None], Gest[None])
    zen = pred + E.RNG.normal(0, 0.6, len(ks))                     # zenith channel: genuine, matches prediction
    order = np.argsort([E.PRN[k] for k in ks])
    snaps.append(dict(j=int(j), rel=float(E.REL[j]), prn=[E.PRN[ks[o]] for o in order],
                      pred=[round(float(pred[o]), 1) for o in order], meas=[round(float(fm[o]), 1) for o in order],
                      zen=[round(float(zen[o]), 1) for o in order], ground=[round(float(fg[o]), 1) for o in order]))

# ---- per-PRN time series (raw measured and after subtracting ground Doppler at the estimate)
all_prn = sorted({E.PRN[k] for j in idx for k in rec["prns"][j]})
series = {p: dict(rel=[], raw=[], corr=[]) for p in all_prn}
common = []
for j in idx:
    ks = rec["prns"][j]
    fm = rec["fmeas"][j]
    fg = doppler_hz(E.GN_m[ks, j], E.GN_p[ks, j], Gest[None], Gest[None])
    for q, k in enumerate(ks):
        s = series[E.PRN[k]]
        s["rel"].append(float(E.REL[j])); s["raw"].append(round(float(fm[q]), 1)); s["corr"].append(round(float(fm[q] - fg[q]), 1))
    common.append(float(np.mean(fm - fg)))
common = np.array(common)

# ---- hypothesis family: shift the emitter across the ground track
jt = int(idx[np.argmin(np.abs(np.array([np.linalg.norm(E.S[j] - Gest) for j in idx])))])   # closest approach
nrm = np.cross(E.S[jt], E.S_p[jt] - E.S_m[jt]); nrm /= np.linalg.norm(nrm)
up = Gest / np.linalg.norm(Gest)
nh = nrm - (nrm @ up) * up; nh /= np.linalg.norm(nh)
# signed cross-track distance of the estimate from the track (km): project onto nh relative to sub-satellite point at TCA
sub = E.S[jt] / np.linalg.norm(E.S[jt]) * RE
d0 = float((Gest - sub) @ nh)
Sm, Sp = E.S_m[idx], E.S_p[idx]
shifts = np.arange(-2 * d0 - 120, 260, 10.0) if d0 > 0 else np.arange(-260, -2 * d0 + 120, 10.0)
fam = []
for dlt in shifts:
    P = Gest + dlt * nh
    P = P / np.linalg.norm(P) * RE
    pred = doppler_hz(Sm, Sp, P[None], P[None])
    off = float(np.mean(common - pred))
    chi2 = float(np.sum((common - pred - off) ** 2) / 1.5 ** 2)
    fam.append(dict(d=round(float(d0 + dlt), 1), curve=[round(float(v + off), 1) for v in pred], chi2=round(chi2, 1),
                    rms=round(float(np.sqrt(np.mean((common - pred - off) ** 2))), 2)))
best = min(range(len(fam)), key=lambda i: fam[i]["chi2"])
mir = min(range(len(fam)), key=lambda i: abs(fam[i]["d"] + fam[best]["d"]))

# ---- iso-Doppler lines on the ground at several moments
la_g = np.arange(round(est_lat - 4.5, 2), est_lat + 4.5, 0.04)
lo_g = np.arange(round(est_lon - 8.0, 2), est_lon + 8.0, 0.04)
LA, LO = np.meshgrid(la_g, lo_g, indexing="ij")
G = ll2ecef(LA.ravel(), LO.ravel())
iso = []
for n_, i in enumerate(np.linspace(len(idx) * 0.08, len(idx) * 0.9, 7).astype(int)):
    j = idx[i]
    fld = doppler_hz(E.S_m[j][None], E.S_p[j][None], G, G).reshape(LA.shape) + est_off
    lines = []
    for c in find_contours(fld, common[i]):
        if len(c) < 6:
            continue
        pts = [[round(float(la_g[0] + r * 0.04), 3), round(float(lo_g[0] + q * 0.04), 3)] for r, q in c[::2]]
        lines.append(pts)
    iso.append(dict(j=int(j), rel=float(E.REL[j]), f=round(float(common[i]), 1), lines=lines,
                    sat=[round(float(E.SAT_LAT[j]), 3), round(float(E.SAT_LON[j]), 3)]))

# ---- genuine Galileo Doppler seen by the zenith antenna over the whole detection window
gal = {}
for k, p in enumerate(E.PRN):
    if not p.startswith("E"):
        continue
    vis = E.EL_FROM_LEO[k, idx] > 0
    if vis.mean() < 0.9:
        continue
    pred = E.F_PRED_LEO[k, idx]
    zen = pred + E.RNG.normal(0, 0.6, len(idx))
    gal[p] = dict(pred=[round(float(v), 1) for v in pred], zen=[round(float(v), 1) for v in zen])

out = dict(gal=gal,
    track=trk["id"], name=E.REGION["explainer_name"], truth_box=E.REGION["truth_box"], crop=[est_lon - 5.2, est_lon + 5.1, est_lat - 3.0, est_lat + 2.6], tca=scen["meta"]["tca_utc"],
    rel=[float(v) for v in rel], common=[round(float(v), 1) for v in common],
    snaps=snaps, series=series, prns=all_prn,
    family=fam, best=best, mirror=mir, d0=round(d0, 1), mirror_maxdiff=round(float(np.max(np.abs(np.array(fam[best]["curve"]) - np.array(fam[mir]["curve"])))), 1),
    iso=iso, est=trk["est"], square=trk["square"], truth=trk["truth"], alt_mirror=[fam[mir]["d"]],
    sat=scen["sat"], proj=scen["proj"], land=scen["map"]["land"], cities=scen["map"]["cities"],
    lam_m=E.LAM_M, v_kms=round(float(np.linalg.norm(E.S_p[jt] - E.S_m[jt])), 2),
)
(OUT / "doppler.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
print("snaps", len(snaps), "prns", len(all_prn), "d0", round(d0, 1), "best d", fam[best]["d"], "rms", fam[best]["rms"],
      "mirror d", fam[mir]["d"], "chi2 mirror", fam[mir]["chi2"], "maxdiff", out["mirror_maxdiff"],
      "iso", [len(x["lines"]) for x in iso], "size KB", round((OUT / "doppler.json").stat().st_size / 1024))
print("residual median kHz", np.median([abs(m - p) for s in snaps for m, p in zip(s["meas"], s["pred"])]) / 1000)
