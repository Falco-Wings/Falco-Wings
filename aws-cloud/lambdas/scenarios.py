"""Demo scenarios. The active one is stored in DynamoDB (pk STATE, sk SCENARIO) and survives a Reset.
Every scenario-specific constant (area, date, passes, data files, simulator presets) lives here."""

DEFAULT = "northsea"

SCENARIOS = {
    "northsea": {
        "label": "North Sea north of Texel · 9 Nov 2026",
        "region": "North Sea, 3.0–7.0°E 53.9–55.5°N",
        "date": "2026-11-09", "day": "09 Nov",
        "bbox": {"west": 3.0, "south": 53.9, "east": 7.0, "north": 55.5},
        "view": {"center": [5.0, 54.7], "zoom": 7.2},
        "falco_time": "2026-11-09T17:15:00Z",
        "event": {"start_min": 17 * 60 + 8, "end_min": 17 * 60 + 27,
                  "reported_kind": "jamming",
                  "text": "GNSS jamming 17:08–17:27 UTC, about 80 aircraft affected around Schiphol. "
                          "Source estimated at sea level 80–110 nmi north of Texel (reported area 54.2–55.2°N, 3.5–6.5°E). "
                          "Reported as jamming: LVNL and skeyes received no spoofing reports."},
        "reported_area": {"lon_min": 3.5, "lat_min": 54.2, "lon_max": 6.5, "lat_max": 55.2},
        "passes": {
            "pm": {"platform": "Sentinel-1C", "time": "2026-11-09T17:16Z", "file": "data/northsea/s1_pm.json",
                   "label": "Sentinel-1C, 9 Nov 17:16 UTC (during the event, east of 4.9°E)"},
            "am": {"platform": "Sentinel-1C", "time": "2026-11-09T06:04Z", "file": "data/northsea/s1_am.json",
                   "label": "Sentinel-1C, 9 Nov 06:04 UTC (west of 5.3°E)"},
        },
        "default_pass": "pm",
        "ais_file": "data/northsea/ais_history.json",
        "gfw_file": "data/northsea/gfw_real.json",
        "presets": {
            "reported": {"box": [3.5, 54.2, 6.5, 55.2], "kind": "jamming",
                         "label": "Reported source area, 54.2–55.2°N 3.5–6.5°E (press / GPSJam estimate)"},
            "lead": {"box": [5.476093, 54.748229, 5.788067, 54.927891], "kind": "jamming",
                     "label": "Falco area report, 20 km box 54.75–54.93°N 5.48–5.79°E (staged on radar lead pm-1670)"},
        },
        "default_preset": "lead",
        "marks": [],
    },
    "blacksea": {
        "label": "Western Black Sea · 6 Nov 2026",
        "region": "Western Black Sea, 28.6–30.5°E 43.0–44.6°N",
        "date": "2026-11-06", "day": "06 Nov",
        "bbox": {"west": 28.6, "south": 43.0, "east": 30.5, "north": 44.6},
        "view": {"center": [29.55, 43.78], "zoom": 7.6},
        "falco_time": "2026-11-06T15:41:20Z",
        "event": {"start_min": None, "end_min": None, "reported_kind": None,
                  "text": "GPSJam shows interference over the western Black Sea on 6 Nov 2026. The offshore spoofer position is illustrative."},
        "reported_area": None,
        "passes": {
            "pm": {"platform": "Sentinel-1D", "time": "2026-11-06T15:59Z", "file": "data/s1_pm.json",
                   "label": "Sentinel-1D, 6 Nov 15:59 UTC"},
            "am": {"platform": "Sentinel-1C", "time": "2026-11-06T04:04Z", "file": "data/s1_am.json",
                   "label": "Sentinel-1C, 6 Nov 04:04 UTC"},
        },
        "default_pass": "pm",
        "ais_file": "data/ais_history_2026-11-06.json",
        "gfw_file": "data/gfw_real.json",
        "presets": {
            "storyline": {"lat": 43.928, "lon": 29.656, "kind": "spoofing", "label": "Offshore spoofer (illustrative)"},
            "gpsjam": {"lat": 43.70, "lon": 29.10, "kind": "jamming", "label": "GPSJam hotspot 43.70N 29.10E"},
        },
        "default_preset": "storyline",
        "marks": [],
    },
}


def centre(sc):
    b = sc["bbox"]
    if sc.get("presets", {}).get("lead", {}).get("box"):
        x0, y0, x1, y1 = sc["presets"]["lead"]["box"]
        return (y0 + y1) / 2, (x0 + x1) / 2
    if "storyline" in sc["presets"]:
        p = sc["presets"]["storyline"]
        return p["lat"], p["lon"]
    return (b["south"] + b["north"]) / 2, (b["west"] + b["east"]) / 2
