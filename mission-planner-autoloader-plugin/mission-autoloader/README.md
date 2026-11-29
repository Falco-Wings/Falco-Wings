# mission_autoplan.py

Builds an ArduCopter **area-coverage (lawnmower) mission** from a 4-corner CSV and publishes it as a
QGC WPL 110 file. The companion plugin [`MissionAutoLoader.cs`](README_MissionAutoLoader.md) loads that
file into Mission Planner automatically.

- Python 3.8+, standard library only (`boto3` only for `s3://` sources)
- Runs continuously by default: polls the source and republishes when the CSV changes
- Never uploads to the vehicle; it only writes `mission.waypoints`

## Trajectory example

![Generated coverage trajectory in Mission Planner](../../docs/trajectory.png)

Parallel passes across the area, alternating direction. The yellow lines at the top-left and bottom-left
are the legs from/to home (takeoff leg in, RTL leg out).

## Pipeline

```mermaid
flowchart LR
    A[Source<br/>https / s3 / file] --> B[Fetch<br/>size limit 1 MB]
    B --> C{SHA-256<br/>changed?}
    C -- no --> Z[Skip]
    C -- yes --> D[Parse CSV<br/>4 corners]
    D --> E[Validate<br/>distance, area, separation]
    E --> F[Local ENU frame<br/>+ convex hull]
    F --> G[Route search<br/>best lawnmower]
    G --> H[QGC WPL 110<br/>text]
    H --> I[Atomic write<br/>mission.waypoints]
    I --> J[MissionAutoLoader<br/>loads into Flight Plan]
```

## Input CSV

Four rows, one corner per row. Header is optional.

```csv
lat,lon
44.2701,28.4802
44.2701,28.5201
44.2455,28.5201
44.2455,28.4802
```

| Rule | Detail |
|---|---|
| Header | Recognised names: `lat`/`latitude`, `lon`/`lng`/`long`/`longitude` (any order, extra columns ignored) |
| No header | Column 1 = lat, column 2 = lon |
| Delimiter | `,`, `;` or tab (auto-detected) |
| Decimal comma | `50,4501` accepted with `;` or tab delimiters |
| Comments / blanks | Lines starting with `#` and empty lines are ignored |
| Encoding | UTF-8 (BOM allowed) |
| Max size | 1 000 000 bytes |

## Route planning

1. Corners are projected to a local tangent plane (x east, y north, metres, WGS84 radii).
2. A convex hull is built (a corner inside the triangle of the others is dropped with a warning).
3. For passes parallel to **each hull edge** (the minimum-width direction is always parallel to an edge),
   with **4 start variants** (first/last pass × left/right start), the script generates a boustrophedon
   route and computes `home → survey → home` length.
4. The shortest total wins; ties are broken by finishing nearest to home.

Pass spacing:

```
footprint = 2 · alt · tan(hfov / 2)
spacing   = footprint · (1 − sidelap)          # unless --spacing > 0
```

With the defaults (`alt = 120 m`, `hfov = 70°`, `sidelap = 0.20`): footprint ≈ 168 m, spacing ≈ 134 m.
The effective spacing is adjusted down so passes divide the area height evenly.

## Generated mission

| # | Command | Notes |
|---|---|---|
| 0 | `NAV_WAYPOINT` | Home (frame 0), replaced by the real home on arming |
| 1 | `NAV_TAKEOFF` | Relative altitude = `alt` |
| 2 | `DO_CHANGE_SPEED` | Ground speed = `speed` |
| 3 | `DO_MOUNT_CONTROL` | Gimbal pitch, MAVLink targeting (only if `gimbal_pitch` is set) |
| 4…n | `NAV_WAYPOINT` | Survey points; relative frame, or terrain frame with `--terrain` |
| n+1 | `NAV_RETURN_TO_LAUNCH` | |

File format: `QGC WPL 110`, tab-separated, CRLF line endings, ASCII.

## Safety checks

A CSV that fails any check is rejected and the previous mission file is left untouched.

| Check | Setting |
|---|---|
| Exactly 4 corners | – |
| Corners not coincident (< 1 m) | – |
| Corners not collinear | – |
| Farthest corner from home | `--max-dist-km` (default 500) |
| Polygon area | `--max-area-km2` (default 2000) |
| Estimated flight time | `--max-flight-min` (0 = off) |
| Coordinates finite and in range | – |
| Plain `http://` source | Warning (coordinates can be tampered with in transit) |

A rejected CSV is remembered by its hash, so it is not re-reported every poll.

## Usage

```bash
# Continuous mode (poll the source every 2 s)
python mission_autoplan.py

# One shot, local file, custom home
python mission_autoplan.py --once --source corners.csv --home 44.2668,28.4903 --out mission.waypoints

# S3 source with an auth header on an HTTPS source
python mission_autoplan.py --source s3://bucket/corners.csv
python mission_autoplan.py --source https://host/api/corners.csv --header "Authorization: Bearer TOKEN"
```

Exit code with `--once`: `0` success, `1` failure. In continuous mode, errors are logged and retried.

### Settings

Edit `DEFAULTS` at the top of the script once; CLI flags override them.

| Flag | Default | Description |
|---|---|---|
| `--source` | CloudFront URL | `https://…`, `s3://bucket/key`, or local file path |
| `--home` | `44.2668380,28.4902954` | Launch point `lat,lon` (the plugin overrides it with the vehicle's home when connected) |
| `--alt` | 120 m | Flight altitude (relative to home, or to terrain with `--terrain`) |
| `--hfov` | 70° | Camera horizontal FOV |
| `--sidelap` | 0.20 | Overlap between passes (0–0.9) |
| `--spacing` | 0 (auto) | Pass spacing in metres; overrides `hfov`/`sidelap` |
| `--speed` | 15 m/s | Survey ground speed |
| `--gimbal-pitch` | -90° | Gimbal pitch (nadir) |
| `--terrain` | off | Terrain-relative waypoints |
| `--max-dist-km` | 500 | Max distance from home |
| `--max-area-km2` | 2000 | Max polygon area |
| `--max-flight-min` | 0 | Max estimated flight time; 0 disables |
| `--interval` | 2 s | Poll interval (minimum 1 s) |
| `--timeout` | 15 s | Network timeout |
| `--once` | off | Process once and exit |
| `--parent-pid` | 0 | Exit when this PID ends (set by the plugin) |
| `--out` | `mission.waypoints` next to the script | Output path |
| `--header` | – | Extra HTTP header, repeatable |

## Implementation notes

- **Change detection:** SHA-256 of the downloaded bytes; unchanged CSV is skipped. `publish()` also
  skips writing if the file already holds identical content.
- **Atomic publish:** writes `mission.waypoints.tmp`, `fsync`, then `os.replace`. On Windows it retries up
  to 10 × 200 ms if Mission Planner holds the file open.
- **Flight time estimate:** `route / speed + 2 s per waypoint + climb (2.5 m/s) + descent (1.5 m/s) + 30 s landing`.
- **Parent watchdog:** with `--parent-pid`, the script exits when Mission Planner closes
  (Win32 `GetExitCodeProcess` on Windows, `os.kill(pid, 0)` elsewhere).
- **Projection accuracy:** local-plane error < 0.1 % within ~10 km. For the 40 × 30 km areas allowed by the
  default area limit it is larger; fine for planning, but verify the mission in Mission Planner.

## Limitations

- Convex area only: the 4 corners are always reduced to their convex hull.
- No geofence, obstacle or terrain data is considered.
- Speed, climb and descent rates in the time estimate are assumptions; tune them for your airframe.
- The altitude default is a ceiling; make sure it is allowed by your authorization.
