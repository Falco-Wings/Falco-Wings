"""HTTP API (API Gateway HTTP API -> Lambda). Routes:
  GET  /api/state           full picture for the UI (polled)
  POST /api/falco           emulate a Falco downlink -> IoT Core falco/events
  POST /api/ais             request AIS history (async Lambda)
  POST /api/sentinel        request a Sentinel-1 pass (Step Functions)
  POST /api/reset           clear the demo state (keeps scenario + bridge status)
  POST /api/scenario        switch scenario {"id": "northsea"|"blacksea"} (clears the demo state)
  POST /api/falco/ingest    real Falco event from the laptop UDP bridge (header x-falco-token)
  POST /api/falco/heartbeat bridge liveness + live RF status samples (header x-falco-token)
  GET  /api/suspect/square  PUBLIC (no auth, CORS *): 1.79 km square around the top-ranked suspect,
                            [{"lat","lon"} x4] in order NW, NE, SE, SW. ?format=csv gives lat,lon rows.
                            404 with [] when there is no suspect yet.
"""
import json, os, hmac, time, datetime, math
import boto3
from common import all_state, put_state, log, recent_logs, clear_all, scenario
from scenarios import SCENARIOS, centre as scenario_centre
import falco
from ais import ADAPTERS

_lambda = boto3.client("lambda")
_sfn = boto3.client("stepfunctions")


def _resp(code, body):
    return {"statusCode": code, "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": json.dumps(body, default=str)}


def handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    try:
        raw = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            import base64
            raw = base64.b64decode(raw).decode()
        req = json.loads(raw)
    except ValueError:
        req = {}
    try:
        if path.endswith("/suspect/square"):
            return _suspect_square(event, method)
        if path.endswith("/state"):
            st = all_state()
            sc = scenario()
            st.pop("SCENARIO", None)
            return _resp(200, {"state": st, "logs": recent_logs(), "server_time": time.time(), "scenario": sc,
                               "config": {"adapters": {k: {"label": v["label"].replace("scenario-day", sc["day"] + " " + sc["date"][:4]),
                                                           "live": v["live"], "configured": _configured(k)} for k, v in ADAPTERS.items()},
                                          "presets": sc["presets"],
                                          "scenarios": {k: v["label"] for k, v in SCENARIOS.items()}}})
        if method != "POST":
            return _resp(405, {"error": "POST only"})
        if path.endswith("/falco/ingest") or path.endswith("/falco/heartbeat"):
            if not _token_ok(event):
                return _resp(401, {"error": "bad or missing x-falco-token"})
            if path.endswith("/heartbeat"):
                req["server_seen"] = time.time()
                put_state("BRIDGE", "online", req)
                _rearm_from_link(req)
                return _resp(200, {"ok": True})
            pkt = falco.validate_external(req)
            if "area" in pkt:
                _place_area(pkt, pkt["scenario"].get("area_mode", "real"), pkt["scenario"].get("area_size_km"))
            pkt["rx_utc"] = pkt.get("rx_utc") or datetime.datetime.utcnow().isoformat() + "Z"
            put_state("FALCO", "processing", {"origin": "falco-udp"}, stage="hardware event received, classifying")
            falco.publish(pkt)
            what = (f"spoofing report, {len(pkt.get('satellites', []))} satellite record(s), CCSDS seq {pkt.get('ccsds', {}).get('seq')}"
                    if "area" in pkt else f"C/N0 drop {pkt['rf']['cn0_drop_db']} dB")
            log("gateway", f"UDP bridge: Falco hardware event {pkt['event_id']} ({what}) published to IoT Core falco/events",
                level="alert")
            return _resp(202, {"event_id": pkt["event_id"]})
        if path.endswith("/falco"):
            put_state("FALCO", "processing", {"preset": req.get("preset")}, stage="downlink in progress")
            pkt = falco.emulate(req)
            if "rf" in pkt:
                log("gateway", f"Ground gateway: event {pkt['event_id']} ({pkt['rf']['cn0_drop_db']} dB C/N0 drop, "
                               f"OSNMA fail {pkt['rf']['osnma_fail_ratio']:.0%}) published to IoT Core falco/events")
            else:
                log("gateway", f"Ground gateway: area report {pkt['event_id']} ({pkt['kind']}) published to IoT Core falco/events")
            return _resp(202, {"event_id": pkt["event_id"]})
        if path.endswith("/ais"):
            src = req.get("source", "gfw_replay")
            put_state("AIS", "requested", {"source": src, "label": ADAPTERS.get(src, {}).get("label", src)}, stage="request queued")
            _lambda.invoke(FunctionName=os.environ["AIS_FN"], InvocationType="Event",
                           Payload=json.dumps({"source": src, "delay_s": req.get("delay_s", 3)}).encode())
            log("api", f"AIS history requested from {ADAPTERS.get(src, {}).get('label', src)}")
            return _resp(202, {"ok": True})
        if path.endswith("/sentinel"):
            p = req.get("pass", "pm")
            put_state("S1", "requested", {"pass": p}, stage="searching CDSE catalogue")
            ex = _sfn.start_execution(stateMachineArn=os.environ["S1_SFN"],
                                      input=json.dumps({"pass": p, "wait_s": int(req.get("wait_s", 6))}))
            log("api", f"Sentinel-1 {p.upper()} pass requested (Step Functions run started)")
            return _resp(202, {"execution": ex["executionArn"].split(":")[-1]})
        if path.endswith("/reset") or path.endswith("/scenario"):
            st = all_state()
            bridge, scen = st.get("BRIDGE"), st.get("SCENARIO")
            if path.endswith("/scenario"):
                if req.get("id") not in SCENARIOS:
                    return _resp(400, {"error": "unknown scenario"})
                scen = {"status": "set", "body": {"id": req["id"]}}
            clear_all()
            if bridge:   # keep the hardware link status across a demo reset
                put_state("BRIDGE", bridge["status"], bridge["body"])
            if scen:
                put_state("SCENARIO", scen["status"], scen["body"])
            log("api", f"Scenario: {SCENARIOS[scenario()['id']]['label']}" if path.endswith("/scenario") else "Demo reset")
            return _resp(200, {"ok": True})
        return _resp(404, {"error": "not found"})
    except Exception as e:  # noqa
        log("api", f"error on {path}: {e!r}", level="warn")
        return _resp(500, {"error": repr(e)})


def _place_area(pkt, mode, size_km=None):
    """--area-mode scenario: move the board's box onto the active scenario centre (size kept,
    or size_km tall). Keeps the original box in scenario.board_area so the UI can show it."""
    if mode == "real":
        return
    a = pkt["area"]
    lat, lon = scenario_centre(scenario())
    hw, hh = (a["lon_max"] - a["lon_min"]) / 2, (a["lat_max"] - a["lat_min"]) / 2
    if size_km:
        hh = float(size_km) / 2 / 111.32
        hw = hh / max(0.2, math.cos(math.radians(lat)))
    pkt["scenario"]["board_area"] = dict(a)
    pkt["area"] = {"lon_min": round(lon - hw, 5), "lat_min": round(lat - hh, 5),
                   "lon_max": round(lon + hw, 5), "lat_max": round(lat + hh, 5)}
    pkt["scenario"]["label"] = (pkt["scenario"].get("label", "Falco board") +
                                f"; board area {a['lon_min']:.2f}-{a['lon_max']:.2f}E {a['lat_min']:.2f}-{a['lat_max']:.2f}N "
                                "moved onto the scenario centre (bridge --area-mode scenario)")


def _rearm_from_link(hb):
    """The bridge forwards only on a state change. If the board is flagging spoofing but the cloud
    holds no Falco event (e.g. after a demo Reset), rebuild the event from the live link state."""
    if not hb.get("detected") or not hb.get("area"):
        return
    if all_state().get("FALCO"):
        return
    sats = hb.get("satellites", [])
    pkt = falco.validate_external({
        "event_id": f"FW-HW-{int(hb.get('last_seq') or 0):05d}-R", "sat": "FALCO board (bench)",
        "band": "+".join(sorted({x for sv in sats for x in sv.get("signals", [])})) or "E1",
        "rx_utc": hb.get("last_rx"), "spoofing_detected": True, "area": dict(hb["area"]), "satellites": sats,
        "ccsds": {"apid": "0x350", "seq": hb.get("last_seq"), "elapsed_ms": hb.get("elapsed_ms"), "size": 33 + 4 * len(sats)},
        "scenario": {"label": "Falco board over UDP (CCSDS), re-armed from live link state"}})
    _place_area(pkt, hb.get("area_mode", "scenario"), hb.get("area_size_km"))
    put_state("FALCO", "processing", {"origin": "falco-udp"}, stage="board is flagging spoofing, re-arming event")
    falco.publish(pkt)
    log("gateway", f"Board still flagging spoofing (seq {hb.get('last_seq')}); event re-armed from live link state", level="alert")


SQUARE_HALF_DEG_LAT = 0.008047   # half side, same size as the agreed sample (about 1.79 km square)
CORS = {"access-control-allow-origin": "*", "access-control-allow-methods": "GET, OPTIONS",
        "access-control-allow-headers": "*", "cache-control": "no-store"}


def _suspect_square(event, method):
    if method == "OPTIONS":
        return {"statusCode": 204, "headers": CORS, "body": ""}
    res = (all_state().get("RESULT") or {}).get("body") or {}
    top = next((s for s in res.get("suspects", []) if s.get("dark")), None)
    csv_out = ((event.get("queryStringParameters") or {}).get("format") or "").lower() == "csv"
    if not top:
        body, code = ("lat,lon\n" if csv_out else "[]"), 404
    else:
        dlat = SQUARE_HALF_DEG_LAT
        dlon = dlat / math.cos(math.radians(top["lat"]))
        n, s_, w, e = top["lat"] + dlat, top["lat"] - dlat, top["lon"] - dlon, top["lon"] + dlon
        corners = [(n, w), (n, e), (s_, e), (s_, w)]          # NW, NE, SE, SW
        rows = [{"lat": round(la, 6), "lon": round(lo, 6)} for la, lo in corners]
        body, code = (("lat,lon\n" + "".join(f"{r['lat']},{r['lon']}\n" for r in rows)) if csv_out
                      else json.dumps(rows)), 200
    return {"statusCode": code, "headers": {**CORS, "content-type": "text/csv" if csv_out else "application/json"},
            "body": body}


def _token_ok(event):
    want = os.environ.get("INGEST_TOKEN", "")
    got = {k.lower(): v for k, v in (event.get("headers") or {}).items()}.get("x-falco-token", "")
    return bool(want) and hmac.compare_digest(want, got)


def _configured(k):
    return {"gfw_replay": True, "gfw_api": bool(os.environ.get("GFW_TOKEN")),
            "aisstream": bool(os.environ.get("AISSTREAM_KEY")), "emsa_cmss": False}[k]
