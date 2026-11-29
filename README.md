<table>
<tr>
<td><img src="docs/falco_wings_logo.jpg" alt="Falco Wings logo" width="110"></td>
<td>
<h1>Falco Wings</h1>
<b>Detect GNSS jamming and spoofing from orbit, locate it, and attribute it to a vessel.</b><br>
Team entry for the 12th CASSINI Hackathon (27–29 Nov 2026), Challenge #1: detect and locate Galileo jamming and spoofing.
</td>
</tr>
</table>

A CubeSat with an L-band receiver watches Galileo E1/E5 from orbit. It flags interference using C/N0, AGC and
Galileo OSNMA authentication, and reports a search area for the emitter. On the ground, AWS fuses that report with
Copernicus Sentinel-1 radar ship detections and AIS history. The result is a short list of vessels that were in the
area with their AIS switched off. A maritime authority can then send a UAV or a patrol to a 1.8 km square.

![System architecture](docs/falco_architecture.png)

## Mission flow

```mermaid
flowchart TD
    A["Falco nanosatellite (one or a constellation)<br/>built on Falco and NASA F´ (F Prime) flight software"]
    A -->|"scans Galileo signals re-radiated from the Earth's surface<br/>and compares them with reference signals received directly from the satellites"| B{"Distorted signal<br/>detected?"}
    B -->|no| A
    B -->|yes| C["On board: compute a large square of interest<br/>+ radio spectrum signature of the interference"]
    C -->|downlink| D["AWS Ground Station"]
    D --> E["Data streams into the<br/>nanosatellite digital twin on AWS"]
    E --> F["Falco Wings software fuses the square of interest<br/>with AIS and other sources + Copernicus imagery"]
    F --> G{"Can the source of the<br/>distorted signal be identified<br/>accurately enough?"}
    G -->|yes| H["Identify the source and pass it<br/>to the traffic monitoring service"]
    G -->|no| I["Send one or more HALE UAVs<br/>(High Altitude Long Endurance)"]
    I --> J["Confirm the object: search for the spectrum signature<br/>+ match live UAV video and photos with Copernicus data"]
    J --> H
```

## How it works

| Step | Where | What happens |
|---|---|---|
| 1. Detect | **Falco onboard** ([`onboard-detection/`](onboard-detection/)) | The receiver tracks Galileo. A C/N0 collapse plus an AGC drop means **jamming**. Near-normal power with failed OSNMA tags or a single-direction signal geometry means **spoofing**. The board flags the affected satellites and the area. |
| 2. Downlink | Ground segment | CCSDS Space Packets (APID 0x350). Bench today: board → UDP 20 Hz → laptop bridge → HTTPS. In orbit: AWS Ground Station → EC2 decoder → IoT Core. |
| 3. Locate | **AWS** ([`aws-cloud/`](aws-cloud/)) | IoT Core rule → Lambda classifies jamming or spoofing. Either a single-pass Doppler fit gives a 95 % error ellipse, or the board's area box is used. |
| 4. Look | **Copernicus** ([`eo-ship-detection/`](eo-ship-detection/)) | Sentinel-1 GRD on CDSE openEO: σ0 VV/VH threshold with a WorldCover land mask gives ship points. Day and night, all weather. |
| 5. Match | AWS | AIS history (Global Fishing Watch, with adapters for aisstream.io and EMSA): who entered, who left, who switched AIS off. A radar ship with no AIS within 1.5 km is a *dark* vessel. |
| 6. Rank | AWS | A DynamoDB stream triggers the ranker. It scores dark ships inside the area by distance, size and backscatter, and links them to vessels that went dark within reach. |
| 7. Act | Ops console and public API | Map console for the operator. `GET /api/suspect/square` gives a 1.8 km square around the top suspect. |
| 8. Search | **UAV** ([`uav-area-search/`](uav-area-search/)) | That square becomes a lawnmower search mission (QGroundControl `.plan`). Inside a jammed area the UAV has to navigate without GNSS. |

Each data stream arrives on its own schedule: the Falco event, the AIS history and the Sentinel-1 pass. The picture
is rebuilt whenever one of them lands.

## Repository layout

```
aws-cloud/            AWS stack: CloudFormation, Lambdas, ops console, deploy script, data builders
  ground-bridge/      laptop bridge: Falco board UDP/CCSDS -> cloud (bench hardware-in-the-loop)
onboard-detection/    onboard jamming/spoofing detection logic and the Falco telemetry format
eo-ship-detection/    Sentinel-1 ship detection on Copernicus openEO + Global Fishing Watch pulls
uav-area-search/      suspect square -> UAV area-search mission
docs/                 logo, architecture diagram (SVG + PNG), demo/ recordings of the ops console (GIF)
```

## Demo

North Sea, 9 Nov 2026: a Falco jamming report, the AIS history and the Sentinel-1C 17:16 UTC pass are fused, and radar lead pm-1670 becomes the top dark suspect.

![North Sea demo](docs/demo/demo-north-sea.gif)

Western Black Sea, 6 Nov 2026:

![Black Sea demo](docs/demo/demo-black-sea.gif)

## Live demo

- Ops console: https://dte7wgkg8uv49.cloudfront.net. It has two scenarios, selectable in the header:
  - **North Sea, 9 Nov 2026** (default). Real GNSS jamming hit about 80 aircraft near Schiphol, 17:08–17:27 UTC. The source was estimated 80–110 nmi north of Texel. Sentinel-1C imaged the area at 17:16 UTC, during the event.
  - **Western Black Sea, 6 Nov 2026**. A GPSJam interference area off Constanta and Varna.
- Public API: `GET https://dte7wgkg8uv49.cloudfront.net/api/suspect/square` returns `[{"lat","lon"} x4]` (NW, NE, SE, SW). Add `?format=csv` for CSV.

## What is real and what is simulated

| Item | Status |
|---|---|
| Sentinel-1 ship detections, radar images, chips | **Real**: CDSE openEO runs on 27 and 28 Nov 2026 |
| GFW AIS presence and GFW SAR detections | **Real**: Global Fishing Watch API v3 |
| AIS vessel *tracks* | **Simulated** around real AIS-matched radar positions. GFW's per-vessel endpoint was unavailable. Names are placeholders. |
| Falco event | The Falco board connected to a PC over UDP, or the simulator. No RF is ever transmitted. |

## Team and licence

CASSINI Hackathon 2026, Falco Wings team. Contains modified Copernicus Sentinel-1 data (2026) processed on CDSE.
AIS data © Global Fishing Watch.
