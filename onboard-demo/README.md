# onboard-demo: Falco Wings on board, steps 1–5

Simulation and demo pages for what happens **on the satellite** before the ground segment takes over:

| Step | What the demo shows |
|---|---|
| On board 1 · Satellite navigation | Zenith antenna, Galileo E1 with OSNMA: trusted position and time of FW-1 |
| On board 2 · Signals from below | Nadir antenna: a GNSS-like signal ~27 dB stronger than in the zenith antenna comes from the ground |
| On board 3 · Onboard classification | Falco OBC features + classifier (spoofing / meaconing / jamming / genuine) |
| On board 4 · Geolocation | Single-pass Doppler fit → position, 95 % ellipse, MGRS square |
| On board 5 · Downlink | Falco event packet (CCSDS APID 0x350, format of `aws-cloud/ground-bridge/SCHEMA.md`) |

After step 5 the event enters the AWS ground segment (`aws-cloud/`, console steps 1–3: Falco event, AIS history, Sentinel-1).

The North Sea scenario is the same event as the AWS console (`aws-cloud/lambdas/scenarios.py`, `northsea`): 9 Nov 2026,
north of Texel, FW-1 pass with closest approach at 17:14:58 UTC, a ship-borne **spoofer** at the radar lead pm-1670
(54.8381° N, 5.6321° E). The step 5 packet carries the 20 km "lead" box (5.476093–5.788067° E, 54.748229–54.927891° N),
seven Galileo PRNs at 89 % and decodes with `aws-cloud/ground-bridge/falco_ccsds.py`.

Everything is synthetic: emitters, AIS tracks, flights. See "What is simplified" below.

## Open the demo

No build needed:

- `demo/onboard_demo_north_sea.html`: the 5-step dashboard, works offline. Space plays or pauses, ← → jump between steps, "Ground truth" shows the true position and the given square.
- `demo/doppler_north_sea.html`: how the Doppler test and the Doppler geolocation work (genuine Galileo vs spoofer, test 1, test 2, S-curve, iso-Doppler lines).
- `demo/onboard-flow-north-sea.gif` (map + step panel) and `demo/onboard-map-north-sea.gif` (map only, no captions, no pauses).
- `site/northsea/`: the same pages as static files (`index.html` + `scenario.json`, `doppler.html` + `doppler.json`) for hosting, e.g. next to `aws-cloud/site`.

## Rebuild

Python 3.11+ and Node (only for the coastline):

    pip install numpy scikit-learn shapely mgrs pillow scikit-image
    cd deps && npm install && node extract.mjs && cd ..        # coastline -> deps/land.json, deps/borders.json
    cd engine
    FW_REGION=northsea_en python3 engine.py                    # -> build/northsea_en/scenario.json
    FW_REGION=northsea_en python3 doppler_explainer.py         # -> build/northsea_en/doppler.json
    cd ..
    python3 web/make_en.py && python3 web/make_doppler_en.py   # English 5-step templates from the base templates
    python3 web/build.py                                       # -> build/<region>/*.html and dist/*.html (single-file, offline)

GIFs (needs `pip install playwright && playwright install chromium`):

    python3 tools/gif_flow.py northsea_en
    python3 tools/gif_map.py northsea_en

## Layout

```
engine/
  regions.py            scenario configs: blacksea, northsea, northsea_en (the AWS-aligned one)
  orbits.py             circular orbits with J2 nodal drift, geometry, Doppler
  engine.py             the scenario: pass, Galileo/GPS Walker models, nadir channel physics, classifier,
                        Doppler fit + mirror ambiguity, MGRS square, downlink, Falco event packet
  doppler_explainer.py  data for the Doppler page
  accuracy.py           error budget: Doppler noise, emitter height, oscillator drift, geometry
  coverage.py           minimum constellation for regional coverage (sun-synchronous and inclined)
web/
  template.html, doppler_template.html     base pages (Ukrainian, 7 steps incl. verification and alerts)
  make_en.py, make_doppler_en.py           derive the English 5-step pages in the AWS console style
  build.py                                 builds every region in build/ into pages and offline files
tools/                  GIF recorders (drive the page through window.FW_CAPTURE)
deps/                   coastline extraction (Natural Earth 1:10m via world-atlas)
site/northsea/          built pages for hosting
demo/                   offline pages and GIFs
```

## Key numbers (North Sea scenario)

- First signal 17:10:56 UTC, event on the ground via AWS Ground Station (Stockholm) 17:18:48 UTC: 7.9 min.
- Classified as spoofing, onboard confidence 89 %. Estimate 54.8382° N, 5.6335° E, actual error 0.1 km; MGRS square 31U FA 69 79.
- The 95 % error shown (0.25 km) is the model's floor. Realistic for one pass: 0.3–1 km for a spoofer transmitting through the pass; the limits are emitter height and oscillator drift, not Doppler noise (`engine/accuracy.py`).

## What is simplified

- Spherical Earth, circular orbits; Galileo and GPS are Walker models, not real almanacs.
- Signals are modelled at feature and link-budget level, not IQ. The modules can be swapped for gps-sdr-sim / GNSS-SDR.
- The classifier (RandomForest) is trained on synthetic features: a placeholder for a model trained on real recordings.
- The downlink rate (1 Mbit/s, S-band) is an estimate.
