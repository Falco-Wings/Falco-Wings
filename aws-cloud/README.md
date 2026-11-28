# aws-cloud: the Falco Wings ground processing on AWS

The stack is serverless and pay per request, in region eu-central-1, named `falco-wings-demo`.
Live at https://dte7wgkg8uv49.cloudfront.net.

```
template.yaml        CloudFormation: DynamoDB, Lambdas, IoT rule, Step Functions, HTTP API, S3 + CloudFront
deploy.sh            package Lambdas, deploy the stack, sync the site, invalidate CloudFront
lambdas/             Python 3.12 (one zip, several handlers)
  scenarios.py       demo scenarios (area, date, passes, data files, presets). North Sea is the default.
  falco.py           Falco emulator + classify handler (jamming vs spoofing, Doppler fit or area box)
  geo.py             ENU maths, single-pass Doppler least squares, 95 % ellipse
  ais.py             AIS ingest with pluggable adapters + entered/left/went-dark analysis
  s1.py              Sentinel-1 Step Functions steps (submit, poll, vectorise)
  ranker.py          fuses Falco + AIS + Sentinel-1 into ranked suspects (DynamoDB stream)
  api.py             HTTP API routes (see below)
  common.py          DynamoDB state, event log, S3 data helpers
site/                ops console (MapLibre, no build step) + data/ + img/ (radar backdrops and chips)
data_prep/           builds site/data from the eo-ship-detection outputs
  build_northsea.py  North Sea, 9 Nov 2026
  build_data.py      Black Sea, 6 Nov 2026
ground-bridge/       laptop bridge for the Falco board (UDP/CCSDS -> HTTPS); see SCHEMA.md
```

## Data flow

| Stream | Path |
|---|---|
| Falco event | UI or bridge → API → **IoT Core** topic `falco/events` → rule → `falco-classify` Lambda → DynamoDB `FALCO` |
| AIS history | API → async `ais-ingest` Lambda → adapter (`gfw_replay`, `gfw_api`, `aisstream`, `emsa_cmss`) → DynamoDB `AIS` |
| Sentinel-1 | API → **Step Functions** (submit openEO job → wait → poll → wait → vectorise) → DynamoDB `S1` |
| Ranking | **DynamoDB stream** on any `arrived` item → `ranker` Lambda → DynamoDB `RESULT` |
| UI | S3 + CloudFront. `/api/*` is routed to the HTTP API. The page polls `/api/state` every 1.5 s. |

## API

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /api/state` | none | full state for the console |
| `GET /api/suspect/square` | none, CORS `*` | 1.79 km square around the top dark suspect, `[{"lat","lon"} x4]` NW, NE, SE, SW. `?format=csv` for CSV. 404 with `[]` when there is no suspect. |
| `POST /api/scenario` | none (demo) | `{"id": "northsea" \| "blacksea"}`. Switches scenario and clears state. |
| `POST /api/falco` | none (demo) | emulated Falco event, `{"preset": ...}` or `{"lat","lon"}` |
| `POST /api/ais` | none (demo) | `{"source": "gfw_replay"}` |
| `POST /api/sentinel` | none (demo) | `{"pass": "pm" \| "am"}` |
| `POST /api/reset` | none (demo) | clears the state. Keeps the scenario and the bridge link status. |
| `POST /api/falco/ingest` | header `x-falco-token` | real Falco event from the bridge |
| `POST /api/falco/heartbeat` | header `x-falco-token` | bridge liveness and link statistics |

## Deploy

Needs the AWS CLI, Python 3 with pip, and `zip`. Run from bash (Git Bash on Windows).

    export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=...     # from your own key file, never commit it
    export INGEST_TOKEN=...      # random string, also put in ground-bridge/falco_bridge.env as FALCO_INGEST_TOKEN=
    # optional: export GFW_TOKEN=...  AISSTREAM_KEY=...
    bash deploy.sh falco-wings-demo eu-central-1

To rebuild the North Sea demo data after a new detection run:

    python data_prep/build_northsea.py <folder with ship_detection/output and gfw> site

The `ship_detection/output` folder needs `detections_matched.csv`, plus `backdrop_*_4326.png`,
`backdrop_bounds.json` and `chips/` from `eo-ship-detection/render_backdrops.py`. The `gfw` folder needs the CSVs
from `eo-ship-detection/gfw/fetch_gfw_north_sea.py`.

The builder prints the top dark lead and a 20 km Falco box around it. It drops speckle (<5 px), wind-farm and
platform returns, and the scene seam, and records how many it removed.

To delete the stack, empty the site bucket first, then run:

    aws cloudformation delete-stack --stack-name falco-wings-demo

Idle cost is close to zero: S3 storage of a few MB, with everything else pay per request.

## Falco hardware (bench)

1. Connect the laptop's Ethernet to the board. Set the laptop to IP **192.168.1.1**, mask 255.255.255.0, and allow inbound UDP 10000 in the firewall.
2. Run `ground-bridge/run_bridge.bat` or `python ground-bridge/falco_udp_bridge.py`. It reads the token from
   `ground-bridge/falco_bridge.env`, which is gitignored.
3. In the console, switch section 1 to **Hardware (UDP)**. "Falco link" turns green at about 20 pkt/s.

Bridge area modes:
- With `--area-mode real`, the board's area box is used as sent. For the North Sea demo, set the firmware box to
  X1 5.476093, Y1 54.748229, X2 5.788067, Y2 54.927891. As int32 ×1e7 that is 54760930, 547482290, 57880670, 549278910.
- The default `--area-mode scenario` moves the box onto the selected scenario.

No board? `python ground-bridge/falco_test_sender.py --area 5.476093,54.748229,5.788067,54.927891`.

## Security notes

- AWS keys, the GFW token and the ingest token are passed only through environment variables. `.gitignore` blocks
  `*accessKeys*.csv`, `*.env` and `*token*.txt`.
- The demo POST routes are open, so anyone with the URL can drive the demo. Put them behind Cognito or an API key
  before any real use. `/api/falco/*` already needs the ingest token.
