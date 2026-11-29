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
flowchart TB
    subgraph SPACE["🛰️ Space segment: Falco CubeSat"]
        direction LR
        A["Galileo satellites<br/>reference signals"] --> C
        B["Earth's surface<br/>re-radiated signals"] --> C
        C["Falco CubeSat<br/>Falco + NASA F´"] --> D{"Distorted<br/>signal?"}
        D -->|yes| E["Square of interest<br/>+ spectrum signature"]
    end

    subgraph CLOUD["☁️ Ground and cloud: AWS"]
        direction LR
        G1["AWS<br/>Ground Station"] --> G3["Falco Wings fusion<br/>AIS · Copernicus"]
    end

    subgraph ACT["🎯 Response"]
        direction LR
        H{"Source identified<br/>accurately enough?"} -->|yes| I["Traffic monitoring<br/>service"]
        H -->|no| J["HALE UAV<br/>search"] --> K["Confirm: signature<br/>+ live video vs Copernicus"] --> I
    end

    SPACE ==>|downlink| CLOUD ==> ACT

    linkStyle default stroke:#5b6b7d,stroke-width:2px
    classDef sat fill:#0f2f4a,stroke:#e3a83b,stroke-width:2px,color:#ffffff
    classDef aws fill:#fff4e5,stroke:#ff9900,stroke-width:2px,color:#232f3e
    classDef act fill:#e8f4f2,stroke:#1f8a7a,stroke-width:2px,color:#0f2f4a
    classDef dec fill:#e3a83b,stroke:#0f2f4a,stroke-width:2px,color:#0f2f4a
    class A,B,C,E sat
    class G1,G3 aws
    class I,J,K act
    class D,H dec
    style SPACE fill:#f3f6fa,stroke:#0f2f4a,stroke-width:1px,color:#0f2f4a
    style CLOUD fill:#fffaf2,stroke:#ff9900,stroke-width:1px,color:#232f3e
    style ACT fill:#f4faf9,stroke:#1f8a7a,stroke-width:1px,color:#0f2f4a
```

## How it works

| Step | Where | What happens |
|---|---|---|
| 1. Detect | **Falco onboard** ([`falco-cubesat-fw/`](falco-cubesat-fw/), simulation in [`onboard-demo/`](onboard-demo/)) | The receiver tracks Galileo. A C/N0 collapse plus an AGC drop means **jamming**. Near-normal power with failed OSNMA tags or a single-direction signal geometry means **spoofing**. The board flags the affected satellites and the area. |
| 2. Downlink | Ground segment | CCSDS Space Packets (APID 0x350). Bench today: board → UDP 20 Hz → laptop bridge → HTTPS. In orbit: AWS Ground Station → EC2 decoder → IoT Core. |
| 3. Locate | **AWS** ([`aws-cloud/`](aws-cloud/)) | IoT Core rule → Lambda classifies jamming or spoofing. Either a single-pass Doppler fit gives a 95 % error ellipse, or the board's area box is used. |
| 4. Look | **Copernicus** ([`eo-ship-detection/`](eo-ship-detection/)) | Sentinel-1 GRD on CDSE openEO: σ0 VV/VH threshold with a WorldCover land mask gives ship points. Day and night, all weather. |
| 5. Match | AWS | AIS history (Global Fishing Watch, with adapters for aisstream.io and EMSA): who entered, who left, who switched AIS off. A radar ship with no AIS within 1.5 km is a *dark* vessel. |
| 6. Rank | AWS | A DynamoDB stream triggers the ranker. It scores dark ships inside the area by distance, size and backscatter, and links them to vessels that went dark within reach. |
| 7. Act | Ops console and public API | Map console for the operator. `GET /api/suspect/square` gives a 1.8 km square around the top suspect. |
| 8. Search | **UAV** ([`mission-planner-autoloader-plugin/`](mission-planner-autoloader-plugin/)) | The Mission Planner plugin loads that square as a search mission. Inside a jammed area the UAV has to navigate without GNSS. |

Each data stream arrives on its own schedule: the Falco event, the AIS history and the Sentinel-1 pass. The picture
is rebuilt whenever one of them lands.

## On board: steps 1–5 ([`onboard-demo/`](onboard-demo/))

A simulation of one FW-1 pass that shows what the satellite does before the ground segment takes over. It ends with
the same Falco event packet the ground segment ingests.

| On board | What happens |
|---|---|
| 1. Navigate | Zenith antenna, Galileo E1 with OSNMA: trusted position and time of the satellite. A ground spoofer cannot arrive from above. |
| 2. Listen | Nadir antenna: genuine GNSS shows up only as weak reflections. A GNSS-like signal ~27 dB stronger than in the zenith antenna comes from the ground. |
| 3. Classify | Falco OBC: Doppler offset from the genuine satellites (~20 kHz), one common Doppler for all PRNs, OSNMA, C/N0, noise rise → spoofing / meaconing / jamming. |
| 4. Locate | Single-pass Doppler fit: a fixed emitter gives an S-shaped Doppler curve; its zero crossing and slope give position, a 95 % ellipse and an MGRS square. |
| 5. Downlink | CCSDS Space Packet, APID 0x350, in the [`SCHEMA.md`](aws-cloud/ground-bridge/SCHEMA.md) format: spoofing flag, area box, flagged PRNs. Decodes with `falco_ccsds.py`. |

North Sea scenario, same event as the ops console: FW-1 passes at 17:15 UTC on 9 Nov 2026, the first signal arrives at
17:10:56, and the event reaches the ground through AWS Ground Station 7.9 min later. The fit lands in MGRS square
31U FA 69 79 around radar lead pm-1670, and the packet carries the console's 20 km search box. The onboard demo models
the source as a ship-borne spoofer to show the Doppler test, while the ops console follows the public jamming reports.

Open [`onboard-demo/demo/onboard_demo_north_sea.html`](onboard-demo/demo/onboard_demo_north_sea.html) (5-step
dashboard) and [`onboard-demo/demo/doppler_north_sea.html`](onboard-demo/demo/doppler_north_sea.html) (how the
Doppler test works) in a browser. They work offline.

## Repository layout

```
onboard-demo/                       on-board steps 1–5: pass simulation, Doppler geolocation, Falco event packet, demo pages and GIFs
aws-cloud/                          AWS stack: CloudFormation, Lambdas, ops console, deploy script, data builders
  ground-bridge/                    laptop bridge: Falco board UDP/CCSDS -> cloud (bench hardware-in-the-loop)
falco-cubesat-fw/                   CubeSat-side firmware demonstrator (FreeRTOS, CCSDS Space Packets over UDP)
eo-ship-detection/                  Sentinel-1 ship detection on Copernicus openEO + Global Fishing Watch pulls
mission-planner-autoloader-plugin/  suspect square -> UAV search mission in Mission Planner
docs/                               logo, architecture diagram (SVG + PNG), demo/ recordings of the ops console (GIF)
```

## Demo

On board, North Sea, 9 Nov 2026: FW-1 navigates with OSNMA, the nadir antenna picks up the emitter, the Doppler fit
narrows it to a 1 km square, and the event packet goes down to AWS Ground Station.

![On-board demo](onboard-demo/demo/onboard-flow-north-sea.gif)

Ground segment, North Sea, 9 Nov 2026: a Falco jamming report, the AIS history and the Sentinel-1C 17:16 UTC pass are fused, and radar lead pm-1670 becomes the top dark suspect.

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
| On-board pass, signals, classification, Doppler geolocation ([`onboard-demo/`](onboard-demo/)) | **Simulated**: synthetic emitter, AIS tracks and flights; Galileo/GPS as Walker models; signals at feature and link-budget level, not IQ |

## Team and licence

CASSINI Hackathon 2026, Falco Wings team. Contains modified Copernicus Sentinel-1 data (2026) processed on CDSE.
AIS data © Global Fishing Watch.
