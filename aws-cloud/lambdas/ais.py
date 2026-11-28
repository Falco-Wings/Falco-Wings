"""AIS history ingest with pluggable source adapters.

Adapters (select with request field "source"):
  gfw_replay  (default) Global Fishing Watch data for 6 Nov 2026, replayed from S3.
  gfw_api     GFW API v3 'AIS off' (gap) events for the area. Needs GFW_TOKEN.
  aisstream   aisstream.io live websocket snapshot (positions only, no history). Needs AISSTREAM_KEY.
  emsa_cmss   Copernicus Maritime Surveillance (EMSA) fused AIS/LRIT/SAT-AIS feed. Production slot:
              access is limited to authorised authorities, so it is not wired here.
Every adapter returns the same shape: {"vessels": [{id,name,type,length_m,flag,pts:[[min,lat,lon,sog]]}]}.
The analysis (who entered, who left, who went dark) is the same for every source.
"""
import json, os, time, asyncio, datetime
import geo
from common import put_state, log, s3_json, hhmm, scenario

BBOX = dict({"west": 28.6, "south": 43.0, "east": 30.5, "north": 44.6})  # updated from the active scenario on every request
GAP_MIN = 90          # an AIS silence this long inside the area counts as a gap
EDGE_KM = 8.0         # a track ending this close to the area edge 'left the area'


class NotConfigured(Exception):
    pass


ADAPTERS = {}


def adapter(name, label, live=False):
    def deco(fn):
        ADAPTERS[name] = {"fn": fn, "label": label, "live": live}
        return fn
    return deco


@adapter("gfw_replay", "Global Fishing Watch · scenario-day replay")
def _gfw_replay(req):
    f = scenario()["ais_file"]
    d = s3_json(f)
    return {"vessels": d["vessels"], "simulated_tracks": d.get("simulated", False), "note": d.get("note"),
            "tracks_url": f, "source_detail": d.get("source")}


@adapter("gfw_api", "Global Fishing Watch API · AIS-off events")
def _gfw_api(req):
    tok = os.environ.get("GFW_TOKEN", "")
    if not tok:
        raise NotConfigured("GFW API token not set (stack parameter GfwToken)")
    import urllib.request, urllib.parse
    import datetime as _dt
    day = _dt.date.fromisoformat(scenario()["date"])
    q = urllib.parse.urlencode({"datasets[0]": "public-global-gaps-events:latest",
                                "start-date": str(day - _dt.timedelta(days=1)), "end-date": str(day + _dt.timedelta(days=1)),
                                "limit": 200, "offset": 0})
    body = json.dumps({"geometry": {"type": "Polygon", "coordinates": [[[BBOX["west"], BBOX["south"]],
                       [BBOX["east"], BBOX["south"]], [BBOX["east"], BBOX["north"]], [BBOX["west"], BBOX["north"]],
                       [BBOX["west"], BBOX["south"]]]]}}).encode()
    r = urllib.request.Request("https://gateway.api.globalfishingwatch.org/v3/events?" + q, data=body,
                               headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    ev = json.loads(urllib.request.urlopen(r, timeout=20).read())["entries"]
    vessels = []
    for e in ev:
        t0 = datetime.datetime.fromisoformat(e["start"].replace("Z", "+00:00"))
        m = (t0 - t0.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds() / 60
        v = e.get("vessel", {})
        vessels.append({"id": v.get("ssvid", e["id"]), "name": v.get("name") or v.get("ssvid"), "type": v.get("type", "?"),
                        "length_m": None, "flag": v.get("flag"),
                        "pts": [[int(m), e["position"]["lat"], e["position"]["lon"], 0]]})
    return {"vessels": vessels, "simulated_tracks": False}


@adapter("aisstream", "aisstream.io · live snapshot", live=True)
def _aisstream(req):
    key = os.environ.get("AISSTREAM_KEY", "")
    if not key:
        raise NotConfigured("aisstream.io API key not set (stack parameter AisStreamKey)")
    import websockets  # bundled in the deployment package

    async def run():
        seen = {}
        async with websockets.connect("wss://stream.aisstream.io/v0/stream") as ws:
            await ws.send(json.dumps({"APIKey": key, "BoundingBoxes": [[[BBOX["south"], BBOX["west"]],
                                      [BBOX["north"], BBOX["east"]]]], "FilterMessageTypes": ["PositionReport"]}))
            end = time.time() + float(req.get("listen_s", 20))
            while time.time() < end:
                try:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=end - time.time()))
                except asyncio.TimeoutError:
                    break
                md, pr = msg.get("MetaData", {}), msg.get("Message", {}).get("PositionReport", {})
                now = datetime.datetime.utcnow()
                seen[md.get("MMSI")] = {"id": str(md.get("MMSI")), "name": (md.get("ShipName") or "").strip(),
                                        "type": "?", "length_m": None, "flag": None,
                                        "pts": [[now.hour * 60 + now.minute, pr.get("Latitude"), pr.get("Longitude"), pr.get("Sog", 0)]]}
        return list(seen.values())
    return {"vessels": asyncio.run(run()), "simulated_tracks": False, "live": True}


@adapter("emsa_cmss", "Copernicus Maritime Surveillance (EMSA) feed")
def _emsa(req):
    raise NotConfigured("Copernicus Maritime Surveillance is restricted to authorised authorities. "
                        "Production slot: plug the EMSA IMDatE/CMS feed in here.")


def _edge_km(lat, lon):
    return min(geo.dist_km(lat, lon, BBOX["south"], lon), geo.dist_km(lat, lon, BBOX["north"], lon),
               geo.dist_km(lat, lon, lat, BBOX["west"]), geo.dist_km(lat, lon, lat, BBOX["east"]))


def _inside(lat, lon):
    return BBOX["south"] <= lat <= BBOX["north"] and BBOX["west"] <= lon <= BBOX["east"]


def analyse(vessels, t_end):
    """Per-vessel history in the watch area: entered / left / went dark / gap."""
    out = []
    for v in vessels:
        pts = [p for p in v["pts"] if p[0] <= t_end]
        ins = [p for p in pts if _inside(p[1], p[2])]
        if not ins:
            continue
        first, last = ins[0], ins[-1]
        s = {"id": v["id"], "name": v["name"], "type": v["type"], "length_m": v.get("length_m"), "flag": v.get("flag"),
             "first_min": first[0], "last_min": last[0], "n_pts": len(ins),
             "first": [first[1], first[2]], "last": [last[1], last[2]], "last_sog": last[3],
             "events": []}
        if first[0] > 0 and _edge_km(first[1], first[2]) < EDGE_KM * 2:
            s["events"].append({"t": first[0], "type": "entered", "text": f"entered the area {hhmm(first[0])}"})
        elif first[0] > 0:
            s["events"].append({"t": first[0], "type": "appeared", "text": f"first AIS {hhmm(first[0])} inside area"})
        for a, b in zip(ins, ins[1:]):
            if b[0] - a[0] >= GAP_MIN:
                s["events"].append({"t": a[0], "type": "gap", "t_back": b[0],
                                    "text": f"AIS silent {hhmm(a[0])}-{hhmm(b[0])} ({(b[0]-a[0])/60:.1f} h), "
                                            f"reappeared {geo.dist_km(a[1], a[2], b[1], b[2]):.0f} km away",
                                    "at": [a[1], a[2]]})
        silent = t_end - last[0]
        if silent >= GAP_MIN:
            if _edge_km(last[1], last[2]) < EDGE_KM:
                s["events"].append({"t": last[0], "type": "left", "text": f"left the area {hhmm(last[0])}"})
            else:
                s["events"].append({"t": last[0], "type": "went_dark", "at": [last[1], last[2]],
                                    "text": f"AIS off at {hhmm(last[0])} in open sea, {last[3]:.0f} kn, silent {silent/60:.1f} h"})
        s["status"] = ("went_dark" if any(e["type"] == "went_dark" for e in s["events"]) else
                       "gap" if any(e["type"] == "gap" for e in s["events"]) else
                       "left" if any(e["type"] == "left" for e in s["events"]) else "active")
        out.append(s)
    return out


def ingest_handler(event, context):
    sc = scenario()
    BBOX.update(sc["bbox"])
    src = event.get("source", "gfw_replay")
    t_end = int(event.get("t_end_min", 18 * 60))
    a = ADAPTERS.get(src)
    if not a:
        put_state("AIS", "error", {"error": f"unknown source {src}"}); return
    log("ais", f"Querying {a['label'].replace('scenario-day', sc['day'] + ' ' + sc['date'][:4])} for watch area {BBOX['west']}-{BBOX['east']}E {BBOX['south']}-{BBOX['north']}N")
    put_state("AIS", "processing", {"source": src, "label": a["label"]}, stage="querying source")
    time.sleep(float(event.get("delay_s", 3)))
    try:
        res = a["fn"](event)
    except NotConfigured as e:
        put_state("AIS", "error", {"source": src, "label": a["label"], "error": str(e)})
        log("ais", f"{a['label']}: {e}", level="warn"); return
    except Exception as e:  # noqa
        put_state("AIS", "error", {"source": src, "label": a["label"], "error": repr(e)[:300]})
        log("ais", f"{a['label']} failed: {e!r}", level="warn"); return
    put_state("AIS", "processing", {"source": src, "label": a["label"]}, stage="analysing history")
    hist = analyse(res["vessels"], t_end)
    dark = [h for h in hist if h["status"] == "went_dark"]
    gaps = [h for h in hist if h["status"] == "gap"]
    entered = [h for h in hist if any(e["type"] == "entered" for e in h["events"])]
    label = a["label"].replace("scenario-day", sc["day"] + " " + sc["date"][:4])
    body = {"source": src, "label": label, "window": [f"{sc['date']}T00:00Z", f"{sc['date']}T{hhmm(t_end)}Z"],
            "source_detail": res.get("source_detail"),
            "tracks_url": res.get("tracks_url"), "simulated_tracks": res.get("simulated_tracks", False),
            "note": res.get("note"), "counts": {"vessels": len(hist), "entered": len(entered), "went_dark": len(dark),
                                                "gaps": len(gaps), "left": sum(h["status"] == "left" for h in hist)},
            "vessels": hist, "adapters": {k: {"label": v["label"], "live": v["live"]} for k, v in ADAPTERS.items()}}
    put_state("AIS", "arrived", body)
    log("ais", f"AIS history: {len(hist)} vessels in area, {len(entered)} entered, {len(dark)} went dark, "
               f"{len(gaps)} with gaps", level="alert" if dark else "info")
