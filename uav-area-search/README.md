# uav-area-search: from suspect square to UAV search mission

The cloud publishes a 1.8 km square around the top-ranked suspect vessel at `GET /api/suspect/square`, with corners
in the order NW, NE, SE, SW. This folder turns that square into a flight plan for a fixed-wing or VTOL UAV, so a
crew can confirm the vessel visually.

## area_search_plan.py

```
python area_search_plan.py                                  # live square from the demo API
python area_search_plan.py --square square.csv              # or from a saved CSV
python area_search_plan.py --home 54.80,5.55 --alt 120 --spacing 250 --margin 500 --speed 18
```

The script writes these files to `--out` (default: the current folder):

- `mission.plan`: QGroundControl format (PX4 and ArduPilot). It contains takeoff, a boustrophedon ("lawnmower")
  sweep over the square plus a margin, and RTL.
- `mission.csv`: the waypoints.
- `mission.geojson`: the square, the search area and the flight path, for a quick check on a map.

Planning parameters:

- **`--spacing`**: the distance between sweep legs. Set it to the camera footprint width minus about 20 % overlap.
  For example, a 60° HFOV at 120 m gives roughly a 140 m footprint, so use about 110 m spacing for small boats.
  The 250 m default suits ship-size targets.
- **`--margin`**: the extra distance around the square. It covers the vessel's movement since the Sentinel-1 pass
  (speed × elapsed time).
- **Leg direction**: legs run along the longer side of the area, which minimises the number of turns.

Example: for the North Sea lead pm-1670 (54.838 N, 5.632 E) with the defaults, the plan has 26 waypoints and a
39 km sweep, taking about 43 min at 18 m/s.

## Navigating inside a jammed area (next step)

The UAV is sent into the area where GNSS is being jammed or spoofed, so GNSS cannot be trusted there.

- Fly the mission with a navigation stack that does not depend on GNSS. Options are visual-inertial odometry (VIO)
  on the downward camera, plus barometric altitude and heading from a magnetometer. Optionally add terrain or
  coastline matching on the way in.
- On the way in, cross-check GNSS against VIO and treat GNSS as untrusted as soon as they diverge. Use Falco's
  area as a geofence where GNSS is ignored.
- Update the target in flight: re-fetch `/api/suspect/square` before entering the area, because a newer radar pass
  can move it.

Planned folder contents: an autopilot integration (MAVLink mission upload, PX4 or ArduPilot parameters for
GNSS-denied flight) and a VIO module. Neither is implemented yet.
