"""Suspect ranker. Runs on every DynamoDB stream insert/modify of FALCO, AIS or S1 with status
'arrived', so the picture is rebuilt whichever stream lands first."""
import math
import geo
from common import all_state, put_state, log, s3_json, hhmm

AIS_TOL_KM = 1.5


def _pos_at(v, minute, max_gap=25):
    pts = v["pts"]
    for a, b in zip(pts, pts[1:]):
        if a[0] <= minute <= b[0]:
            if b[0] - a[0] > max_gap:
                return None
            f = (minute - a[0]) / max(1, b[0] - a[0])
            return a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2])
    return None


def _t_min(iso):
    hh, mm = iso[11:13], iso[14:16]
    return int(hh) * 60 + int(mm)


def rank(state):
    falco = state.get("FALCO", {}) if state.get("FALCO", {}).get("status") == "arrived" else None
    ais = state.get("AIS", {}) if state.get("AIS", {}).get("status") == "arrived" else None
    s1 = state.get("S1", {}) if state.get("S1", {}).get("status") == "arrived" else None
    fb, ab, sb = (falco or {}).get("body"), (ais or {}).get("body"), (s1 or {}).get("body")
    tracks = None
    if ab and ab.get("tracks_url"):
        tracks = {v["id"]: v for v in s3_json(ab["tracks_url"])["vessels"]}
    res = {"have": {"falco": bool(fb), "ais": bool(ab), "s1": bool(sb)}, "suspects": [], "near": [],
           "ais_in_ellipse": [], "dark_near_ellipse": [], "steps": []}
    e = fb["ellipse"] if fb else None

    # --- AIS vs ellipse ---------------------------------------------------
    if e and ab:
        t_ev = _t_min(fb["time"])
        reach_km = max(e["a_km"], e["b_km"]) * (1.0 if e.get("shape") == "box" else 3)
        for h in ab["vessels"]:
            v = tracks.get(h["id"]) if tracks else None
            p = _pos_at(v, t_ev) if v else None
            if p and geo.ellipse_norm_dist(p[0], p[1], e) <= 1.0:
                res["ais_in_ellipse"].append({"id": h["id"], "name": h["name"], "type": h["type"], "flag": h["flag"],
                                              "lat": p[0], "lon": p[1]})
            for ev in h["events"]:
                if ev["type"] in ("went_dark", "gap") and ev.get("at"):
                    d = geo.dist_km(ev["at"][0], ev["at"][1], e["lat"], e["lon"])
                    if d <= reach_km + min(30.0, (h.get("last_sog") or 8) * 1.852 * max(0, (t_ev - ev["t"])) / 60):
                        res["dark_near_ellipse"].append({"id": h["id"], "name": h["name"], "type": h["type"],
                                                         "length_m": h.get("length_m"), "event": ev["type"],
                                                         "t": ev["t"], "at": ev["at"], "dist_km": round(d, 1),
                                                         "text": ev["text"]})
        res["steps"].append(f"{len(res['ais_in_ellipse'])} AIS vessels inside the ellipse at {hhmm(t_ev)} UTC; "
                            f"{len(res['dark_near_ellipse'])} went dark within reach")

    # --- radar vs ellipse ---------------------------------------------------
    if e and sb:
        t_pass = _t_min(sb["time"])
        for d in sb["detections"]:
            nd = geo.ellipse_norm_dist(d["lat"], d["lon"], e)
            if nd > 3.0 or d["status"] in ("static_object", "in_port"):
                continue
            ident = None
            if tracks:
                for v in tracks.values():
                    p = _pos_at(v, t_pass)
                    if p and geo.dist_km(p[0], p[1], d["lat"], d["lon"]) <= AIS_TOL_KM:
                        ident = {"id": v["id"], "name": v["name"], "type": v["type"], "flag": v["flag"]}
                        break
            if not ident and d["status"] == "ais_present":
                ident = {"id": "GFW grid", "name": "AIS present (GFW gridded)", "type": "?", "flag": None}
            link = None
            # prefer vessels that went dark for good, then the most recent silence
            for dk in sorted(res["dark_near_ellipse"], key=lambda k: (k["event"] != "went_dark", -k["t"])):
                gap_h = max(0.0, (t_pass - dk["t"]) / 60)
                reach = 14 * 1.852 * gap_h + 5     # max 14 kn since AIS went off
                dd = geo.dist_km(dk["at"][0], dk["at"][1], d["lat"], d["lon"])
                if dk["t"] <= t_pass and dd <= reach:
                    link = {"id": dk["id"], "name": dk["name"], "type": dk["type"], "length_m": dk["length_m"],
                            "dist_km": round(dd, 1), "ais_off": hhmm(dk["t"]),
                            "silent_h": round(gap_h, 1)}
                    break
            size = min(d["extent_m"] / 250.0, 1.0)
            clean = max(0.0, min((d["peak_vv_db"] + 5) / 25.0, 1.0))
            score = (0.45 * max(0.0, 1 - min(nd, 1.0)) + 0.25 * size + 0.15 * clean + (0.15 if link else 0)) if not ident else 0
            row = {**{k: d[k] for k in ("id", "lat", "lon", "extent_m", "peak_vv_db", "peak_vh_db", "chip", "status", "gfw_match")},
                   "norm_dist": round(nd, 2), "dist_km": round(geo.dist_km(d["lat"], d["lon"], e["lat"], e["lon"]), 1),
                   "ais": ident, "dark": ident is None, "possible_identity": link, "score": round(score, 2)}
            (res["suspects"] if nd <= 1.0 else res["near"]).append(row)
        res["suspects"].sort(key=lambda r: (-r["dark"], -r["score"]))
        res["n_inside"] = len(res["suspects"])
        res["n_dark_inside"] = sum(r["dark"] for r in res["suspects"])
        res["suspects"] = res["suspects"][:25]
        res["near"].sort(key=lambda r: r["norm_dist"])
        res["near"] = res["near"][:6]
        res["steps"].append(f"{sb['platform']} {sb['time']}: {res['n_inside']} radar objects inside the search area, {res['n_dark_inside']} dark")

    # --- alert -----------------------------------------------------------
    dark_in = [r for r in res["suspects"] if r["dark"]]
    if not fb:
        res["level"], res["headline"] = "standby", "Waiting for a Falco interference event"
    elif not sb and not ab:
        res["level"] = "watch"
        res["headline"] = f"{fb['kind'].capitalize()} detected. Waiting for AIS and Sentinel-1 to attribute"
    elif dark_in:
        top = dark_in[0]
        res["level"] = "high" if (top["possible_identity"] or top["score"] >= 0.55) else "medium"
        area = "Falco search area" if e.get("shape") == "box" else "ellipse"
        nd = res.get("n_dark_inside", len(dark_in))
        msg = f"{nd} dark vessel{'s' if nd > 1 else ''} inside the {fb['kind']} {area}"
        if top["possible_identity"]:
            pi = top["possible_identity"]
            msg += f". Top lead {top['id']} ({top['extent_m']} m) could be {pi['name']} ({pi['type']}), AIS off {pi['ais_off']} UTC"
        res["headline"] = msg
    elif sb:
        res["level"] = "medium" if res["near"] else "low"
        res["headline"] = ((f"No dark radar target inside the search area; {len(res['suspects'])} identified ship(s) inside"
                            if res["suspects"] else "No ship inside the search area on radar or AIS: emitter may be ashore, airborne, or outside the radar/AIS coverage")
                           + (f", nearest dark contact {min(n['dist_km'] for n in res['near'] if n['dark'])} km away" if any(n['dark'] for n in res['near']) else ""))
    else:
        res["level"] = "medium" if res["dark_near_ellipse"] else "watch"
        res["headline"] = (f"{len(res['dark_near_ellipse'])} vessel(s) switched AIS off near the ellipse. Waiting for Sentinel-1"
                           if res["dark_near_ellipse"] else "AIS shows no suspicious behaviour near the ellipse yet. Waiting for Sentinel-1")
    return res


def handler(event, context):
    state = all_state()
    res = rank(state)
    put_state("RESULT", "arrived", res)
    if res["have"]["falco"] and (res["have"]["ais"] or res["have"]["s1"]):
        log("ranker", res["headline"], level="alert" if res["level"] in ("high", "medium") else "info")
    return {"level": res["level"]}
