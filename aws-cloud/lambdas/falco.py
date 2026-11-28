"""Falco path.
 - emulate(): the ground-gateway emulator. Builds the downlinked event packet (C/N0, AGC, OSNMA,
   Doppler samples of the interferer) and publishes it to AWS IoT Core topic falco/events.
 - classify_handler(): IoT rule target. Classifies jamming vs spoofing and fits the single-pass
   Doppler curve to locate the emitter, giving the 95% error ellipse. No RF is ever transmitted.
"""
import json, math, os, random, uuid
import boto3
import geo
from common import put_state, log, get_state, scenario

TOPIC = os.environ.get("FALCO_TOPIC", "falco/events")

def presets(sc=None):
    return (sc or scenario())["presets"]


def emulate(req):
    pkt = build_packet(req)
    publish(pkt)
    return pkt


def synth_pass(lat, lon, rnd, sigma=140.0):
    """Pass geometry + Doppler samples for an emitter at lat/lon (used by the emulator and,
    for bench hardware without an orbit, by the UDP bridge)."""
    track_az, off = 192.0, 165.0
    perp = math.radians(track_az + 90)          # satellite ground track lies west of the emitter
    tca_lat, tca_lon = geo.from_enu(off * math.sin(perp), off * math.cos(perp), lat, lon)
    track = {"azimuth_deg": track_az, "x0": 0.0, "y0": 0.0}
    ex, ey = geo.to_enu(lat, lon, tca_lat, tca_lon)
    b = rnd.uniform(-800, 800)
    samples = [[t, round(geo.doppler(t, ex, ey, b, track) + rnd.gauss(0, sigma), 2)] for t in range(-130, 131, 10)]
    return ({"azimuth_deg": track_az, "tca_lat": tca_lat, "tca_lon": tca_lon, "alt_km": geo.H_SAT,
             "emitter_side": "left"}, samples)


def build_packet(req):
    sc = scenario()
    pr = presets(sc)
    name = req.get("preset") if req.get("preset") in pr else sc["default_preset"]
    p = dict(pr[name])
    if p.get("box") and not ("lat" in req and "lon" in req):
        return box_packet(p, name, sc)
    if p.get("box"):
        p = {"kind": p["kind"]}
    if "lat" in req and "lon" in req:
        p.update(lat=float(req["lat"]), lon=float(req["lon"]), label="Custom emitter position")
    if req.get("kind") in ("jamming", "spoofing"):
        p["kind"] = req["kind"]
    rnd = random.Random(req.get("seed", 42))   # fixed by default for a repeatable pitch; UI can send seed=null
    pass_geo, samples = synth_pass(p["lat"], p["lon"], rnd)
    spoof = p["kind"] == "spoofing"
    pkt = {
        "event_id": "FW-" + uuid.uuid4().hex[:8].upper(),
        "sat": "FALCO-1 (emulator)", "band": "E1/L1", "t_tca_utc": sc["falco_time"],
        "pass": pass_geo,
        "rf": {"cn0_drop_db": round(rnd.uniform(1, 2.5) if spoof else rnd.uniform(14, 22), 1),
               "agc_change_db": round(rnd.uniform(-1.5, -0.5) if spoof else rnd.uniform(-12, -8), 1),
               "osnma_fail_ratio": round(rnd.uniform(0.85, 1.0) if spoof else 0.0, 2),
               "nadir_power_dbm": round(-118 + rnd.uniform(0, 3) if spoof else -96 + rnd.uniform(0, 6), 1)},
        "doppler": {"f0_hz": geo.F0, "samples": samples},
        "scenario": {"preset": name, "label": p.get("label", "Custom emitter position"),
                     "truth_lat": p["lat"], "truth_lon": p["lon"], "origin": "simulator"},
    }
    return pkt


def box_packet(p, name, sc):
    """Simulated Falco area report (same shape as the hardware CCSDS report): a search box."""
    x0, y0, x1, y1 = p["box"]
    return {"event_id": "FW-" + uuid.uuid4().hex[:8].upper(), "sat": "FALCO-1 (emulator)", "band": "E1/L1",
            "t_tca_utc": sc["falco_time"], "kind": p["kind"], "spoofing_detected": True,
            "area": {"lon_min": x0, "lat_min": y0, "lon_max": x1, "lat_max": y1}, "satellites": [],
            "scenario": {"preset": name, "label": p["label"], "origin": "simulator"}}


def publish(pkt):
    boto3.client("iot-data", endpoint_url=_iot_endpoint()).publish(
        topic=TOPIC, qos=1, payload=json.dumps(pkt).encode())


REQUIRED_RF = ("cn0_drop_db", "agc_change_db", "osnma_fail_ratio")
SIGNALS = {0x01: "E1", 0x02: "E5a", 0x04: "E5b", 0x08: "E6"}
REASONS = {1: "suspected spoofing"}


def validate_external(pkt):
    """Check a packet from real hardware via the UDP bridge. Two shapes are accepted:
    - 'area' packets: Falco CCSDS spoofing report (bounding box + flagged Galileo satellites)
    - 'doppler' packets: RF metrics + orbit + Doppler samples (future flight format)."""
    if "event_id" not in pkt:
        raise ValueError("missing event_id")
    if "area" in pkt:
        a = pkt["area"]
        b = [float(a[k]) for k in ("lon_min", "lat_min", "lon_max", "lat_max")]
        if not (-180 <= b[0] < b[2] <= 180 and -90 <= b[1] < b[3] <= 90):
            raise ValueError("bad area box")
        if not isinstance(pkt.get("satellites", []), list):
            raise ValueError("satellites must be a list")
    else:
        for k in ("rf", "doppler", "pass"):
            if k not in pkt:
                raise ValueError(f"missing {k}")
        for k in REQUIRED_RF:
            float(pkt["rf"][k])
        if len(pkt["doppler"].get("samples", [])) < 6:
            raise ValueError("need at least 6 Doppler samples")
        pkt["doppler"].setdefault("f0_hz", geo.F0)
    pkt.setdefault("sat", "FALCO-1")
    pkt.setdefault("band", "E1/L1")
    pkt.setdefault("t_tca_utc", scenario()["falco_time"])
    pkt.setdefault("scenario", {})
    pkt["scenario"].setdefault("label", "Falco hardware via UDP")
    pkt["scenario"]["origin"] = "falco-udp"
    return pkt


def area_event(pkt):
    """Falco CCSDS spoofing report -> classification + search box."""
    a = pkt["area"]
    b = [a["lon_min"], a["lat_min"], a["lon_max"], a["lat_max"]]
    clat, clon = (b[1] + b[3]) / 2, (b[0] + b[2]) / 2
    sats = pkt.get("satellites", [])
    for sv in sats:
        sv["signals"] = [n for bit, n in SIGNALS.items() if sv.get("signal_mask", 0) & bit]
        sv["reason_text"] = REASONS.get(sv.get("reason"), f"reason {sv.get('reason')}")
    detected = bool(pkt.get("spoofing_detected", True))
    kind = pkt.get("kind") or ("spoofing" if detected else "anomaly")
    conf = max([sv.get("confidence", 0) for sv in sats] or [0]) / 100.0 if detected else 0.0
    why = (pkt["scenario"].get("label", "simulated area report") if not sats and pkt.get("scenario", {}).get("origin") == "simulator" else
           f"{len(sats)} Galileo satellite(s) flagged: " +
           ", ".join(f"E{sv['prn']:02d} {'+'.join(sv['signals'])} {sv['reason_text']} {sv.get('confidence')}%" for sv in sats)
           if sats else "spoofing flag set, no satellite records")
    e = {"shape": "box", "bounds": [round(v, 6) for v in b], "lat": round(clat, 5), "lon": round(clon, 5),
         "a_km": round(geo.dist_km(clat, b[0], clat, b[2]) / 2, 1), "b_km": round(geo.dist_km(b[1], clon, b[3], clon) / 2, 1),
         "azimuth_deg": 0, "confidence": None,
         "polygon": [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]], [b[0], b[1]]]}
    return kind, round(conf, 2), why, e


_EP = None


def _iot_endpoint():
    global _EP
    if not _EP:
        _EP = "https://" + boto3.client("iot").describe_endpoint(endpointType="iot:Data-ATS")["endpointAddress"]
    return _EP


def classify(pkt):
    rf = pkt["rf"]
    if rf["osnma_fail_ratio"] > 0.5 and rf["cn0_drop_db"] < 6:
        kind, conf = "spoofing", min(0.99, 0.6 + 0.4 * rf["osnma_fail_ratio"])
        why = f"OSNMA tag failures {rf['osnma_fail_ratio']:.0%}, C/N0 only -{rf['cn0_drop_db']} dB, GNSS-like signal from nadir"
    elif rf["cn0_drop_db"] >= 6:
        kind, conf = "jamming", min(0.99, 0.55 + rf["cn0_drop_db"] / 50)
        why = f"C/N0 collapse -{rf['cn0_drop_db']} dB, AGC {rf['agc_change_db']} dB, strong nadir energy"
    else:
        kind, conf, why = "anomaly", 0.4, "weak signature"
    return kind, round(conf, 2), why


def locate(pkt):
    ps = pkt["pass"]
    track = {"azimuth_deg": ps["azimuth_deg"], "x0": 0.0, "y0": 0.0}
    # initial guess: emitter ~150 km off-track on the side reported by the antenna pattern
    # (single-pass Doppler is mirror-ambiguous across the ground track)
    perp = math.radians(ps["azimuth_deg"] + (-90 if ps.get("emitter_side") == "left" else 90))
    gx, gy = 150 * math.sin(perp), 150 * math.cos(perp)
    fit = geo.fit_emitter(pkt["doppler"]["samples"], track, gx, gy)
    lat, lon = geo.from_enu(fit["x"], fit["y"], ps["tca_lat"], ps["tca_lon"])
    a, b, az = geo.cov_to_ellipse(fit["cov"])
    e = {"lat": round(lat, 5), "lon": round(lon, 5), "a_km": round(a, 2), "b_km": round(b, 2),
         "azimuth_deg": round(az, 1), "confidence": 0.95, "rms_hz": round(fit["rms_hz"], 1),
         "freq_offset_hz": round(fit["b"], 1), "n_samples": len(pkt["doppler"]["samples"])}
    e["polygon"] = geo.ellipse_polygon(e)
    return e


def classify_handler(event, context):
    pkt = event if ("rf" in event or "area" in event) else json.loads(event.get("body", "{}"))
    sc = pkt.get("scenario", {})
    src = "Falco hardware (UDP bridge)" if sc.get("origin") == "falco-udp" else "emulator"
    sc.setdefault("scenario_id", scenario()["id"])
    log("falco", f"Downlink received {pkt['event_id']} from {src} via IoT Core topic {TOPIC}")
    if "area" in pkt:
        kind, conf, why, e = area_event(pkt)
        body = {"event_id": pkt["event_id"], "sat": pkt.get("sat"), "band": pkt.get("band"), "time": pkt["t_tca_utc"],
                "kind": kind, "confidence": conf, "why": why, "ellipse": e, "pass": None,
                "satellites": pkt.get("satellites", []), "ccsds": pkt.get("ccsds"), "scenario": sc,
                "origin": sc.get("origin", "falco-udp"), "rx_utc": pkt.get("rx_utc"), "fit_error_km": None}
        put_state("FALCO", "arrived", body)
        b = e["bounds"]
        log("falco", f"{kind.upper()} ({conf:.0%}) reported for area {b[0]:.2f}-{b[2]:.2f}E {b[1]:.2f}-{b[3]:.2f}N "
                     f"({2*e['a_km']:.0f} x {2*e['b_km']:.0f} km). {why}", level="alert")
        return {"ok": True}
    kind, conf, why = classify(pkt)
    e = locate(pkt)
    err_km = (geo.dist_km(e["lat"], e["lon"], sc["truth_lat"], sc["truth_lon"])
              if "truth_lat" in sc else None)
    body = {"event_id": pkt["event_id"], "sat": pkt["sat"], "band": pkt["band"], "time": pkt["t_tca_utc"],
            "kind": kind, "confidence": conf, "why": why, "rf": pkt["rf"], "ellipse": e,
            "pass": pkt["pass"], "scenario": sc, "fit_error_km": round(err_km, 2) if err_km is not None else None,
            "origin": sc.get("origin", "simulator"), "rx_utc": pkt.get("rx_utc"),
            "doppler": pkt["doppler"]["samples"]}
    put_state("FALCO", "arrived", body)
    log("falco", f"{kind.upper()} ({conf:.0%}) located: {e['lat']:.3f}N {e['lon']:.3f}E, "
                 f"95% ellipse {e['a_km']:.1f} x {e['b_km']:.1f} km", level="alert")
    return {"ok": True}
