# MissionAutoLoader.cs

Mission Planner plugin that runs [`mission_autoplan.py`](README_mission_autoplan.md) in the background and
loads every mission it produces into the **Flight Plan** screen.

- Adds **Scan** / **Stop scanning** buttons and a status line to the Flight Plan map
- Nothing is uploaded to the vehicle: review the mission, then press **Write WPs** yourself

## Interface

![Scan / Stop scanning panel on the Flight Plan map](../../docs/mission_planner_ui.png)

The panel sits at the bottom centre of the Flight Plan map.

| Element | Behaviour |
|---|---|
| **Scan** | Starts the Python script (no console window). Disabled while running. |
| **Stop scanning** | Kills the script. Enabled only while running. |
| Status label | `Idle`, `Scanning...`, the latest script log line, `Stopped`, or an error. Hover for the full text. |

## How it works

```mermaid
sequenceDiagram
    participant U as User
    participant P as MissionAutoLoader
    participant S as mission_autoplan.py
    participant F as mission.waypoints
    participant FP as Flight Plan

    U->>P: Scan
    P->>P: Delete old mission.waypoints
    P->>S: Start (--out, --parent-pid, --home from vehicle)
    loop every poll interval
        S->>F: Atomic write when CSV changes
    end
    loop every 1 s (UI timer)
        P->>F: Check timestamp + size
        P->>FP: readQGC110wpfile(snapshot) + show Flight Plan
    end
    S-->>P: stdout/stderr lines → status label
    U->>P: Stop scanning
    P->>S: Kill
```

1. **Scan** deletes any stale mission file, resolves Python, and starts the script with `--out`,
   `--parent-pid` (Mission Planner's PID) and, if a vehicle is connected, `--home <vehicle home>`.
2. A 1 s UI timer watches `mission.waypoints`. On change it copies the file to a temp snapshot, so the script
   can replace the original at any moment, and calls `FlightPlanner.readQGC110wpfile`.
3. Script output (Python logging goes to stderr) is shown in the status label and written to the
   Mission Planner log.
4. If the script exits on its own, the status shows `Script exited (code N): <last line>`.

## Install

1. Copy `MissionAutoLoader.cs` to `<Mission Planner install dir>\plugins\`.
2. Copy `mission_autoplan.py` to `Documents\mission_autoloader\` and set `source` / `home` in its `DEFAULTS`.
   Relative paths (e.g. `test.csv`) resolve from that folder.
3. Restart Mission Planner.

Requirements: Windows, Mission Planner, Python 3 on the PATH (`py -3` or `python`).

Folder layout:

```
Documents\mission_autoloader\
├── mission_autoplan.py     # you put it here
├── mission.waypoints       # written by the script, watched by the plugin
└── (your CSVs)
```

## Plugin settings

Constants at the top of the class.

| Constant | Default | Description |
|---|---|---|
| `DataDir` | `Documents\mission_autoloader` | Script, CSVs and output (follows OneDrive/folder redirection) |
| `PythonExe` | `""` | Empty = try `py -3`, then `python`. Set a full path to force one. |
| `UseVehicleHome` | `true` | Pass the connected vehicle's home to the script (otherwise the script's `DEFAULTS` home is used) |
| `SwitchToFlightPlan` | `true` | Open the Flight Plan screen after each load |
| `PollIntervalMs` | 1000 | File-watch interval |
| `MaxStatusChars` | 110 | Status text is truncated beyond this (full text in tooltip) |

## Behaviour details

- **Python resolution:** runs the launcher once to get the real `sys.executable` and requires Python 3, then
  launches that `python.exe` directly, so **Stop** kills the interpreter and not a wrapper.
- **Home position:** used only when the link is open and the home is non-zero. Coordinates are formatted with
  the invariant culture so a decimal comma cannot break `lat,lon`.
- **Stale missions:** a mission file left over from an earlier session is not auto-loaded; **Scan** always
  produces a fresh one and loads it even if unchanged.
- **Shutdown:** closing Mission Planner stops the script (`Exit()`), and the script also exits on its own
  through `--parent-pid`.
- **Threading:** process output and exit events arrive on thread-pool threads and are marshalled to the UI
  thread with `BeginInvoke`.
- **Reload guard:** while `readQGC110wpfile` is showing a modal error, the timer skips ticks. A file being
  replaced triggers an `IOException` and is retried on the next tick.

## Troubleshooting

| Status message | Cause / fix |
|---|---|
| `mission_autoplan.py not found in …` | Copy the script to `Documents\mission_autoloader\` |
| `Python 3 not found: install it or set PythonExe in the plugin` | Install Python 3 or set `PythonExe` |
| `Cannot start Python: …` | Wrong `PythonExe` path or blocked executable |
| `Script exited (code 1): …` | Read the last line; typically a rejected CSV, unreachable source or bad `DEFAULTS` |
| Nothing loads | Check the log in Mission Planner (lines prefixed `mission_autoplan:`) |

## Safety

The mission is only **loaded into Flight Plan**. Always check the route, altitude, home position and
terrain, then write it to the vehicle manually.
