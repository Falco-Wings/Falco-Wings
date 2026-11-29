# Falco CCSDS application

This directory contains the CubeSat-side CCSDS/UDP demonstrator used by Falco
Wings. Its application code creates a FreeRTOS task that exchanges CCSDS Space
Packets with the ground data system (GDS) over a bench Ethernet link.

The current application is a demonstrator, not flight software. Ten seconds
after its task starts, it changes from a normal report to a hard-coded Galileo
E11/E1 spoofing report. The coordinates, reason, and confidence are simulated.

## GDS relationship

```text
Falco board                         GDS host                         Falco cloud
192.168.1.18                       192.168.1.1

CCSDS TM APID 0x350, 20 Hz  --->  UDP :10000 bridge  ----------->  /api/falco/ingest
                                   validates packet                  state changes only
                                   tracks sequence loss
                                   reports heartbeat  ------------>  /api/falco/heartbeat

CCSDS TC APID 0x351          <---  UDP :10001 sender
```

One UDP datagram carries one CCSDS Space Packet; there is no CCSDS transfer
frame layer on this bench link. All multibyte packet fields are big-endian.

The GDS implementation is under
[`../aws-cloud/ground-bridge/`](../aws-cloud/ground-bridge/):

- `falco_udp_bridge.py` receives board telemetry, records packet loss and
  validation errors, and converts a detected event to the cloud JSON schema;
- `falco_ccsds.py` decodes the CCSDS packet;
- `SCHEMA.md` defines the packet contract expected by the bridge;
- `falco_test_sender.py` emulates the board without hardware.

The bridge consumes the 20 Hz stream but sends an ingest event only when the
spoofing state, area, or satellite list changes. It sends link statistics and
the latest board state to the heartbeat endpoint every two seconds.

## Network contract

| Endpoint | Purpose |
|---|---|
| Board `192.168.1.18/24` | Static address configured by the generated TCP/IP stack |
| GDS host `192.168.1.1/24` | Telemetry destination and bench bridge host |
| Board -> GDS UDP `10000` | APID `0x350` telemetry every 50 ms (20 Hz) |
| GDS -> board UDP `10001` | APID `0x351` trust command |

The CCSDS task waits for a ready Harmony network interface before opening its
sockets. If the interface goes down, it closes both sockets and recreates them
after the network becomes ready again.

## APID 0x350: spoofing-report telemetry

The firmware emits application format version `2`. The packet is 36 bytes with
no satellite records and 40 bytes with its one simulated record.

| Offset | Size | Field |
|---:|---:|---|
| 0 | 2 | Packet ID `0x0350`: CCSDS version 0, telemetry, no secondary header, APID `0x350` |
| 2 | 2 | Sequence flags `0b11` and 14-bit sequence count |
| 4 | 2 | CCSDS packet data length (`total bytes - 7`) |
| 6 | 1 | Application format version (`2`) |
| 7 | 1 | Message type (`1`, spoofing report) |
| 8 | 2 | Flags; bit 0 means spoofing detected |
| 10 | 4 | Milliseconds since the CCSDS task started |
| 14 | 4 | Minimum longitude, signed degrees x 10^7 |
| 18 | 4 | Minimum latitude, signed degrees x 10^7 |
| 22 | 4 | Maximum longitude, signed degrees x 10^7 |
| 26 | 4 | Maximum latitude, signed degrees x 10^7 |
| 30 | 1 | Last command status: `0` none, `1` accepted, `2` proof failed |
| 31 | 2 | Sequence count of the last processed command |
| 33 | 1 | Number of four-byte satellite records (`N`) |
| 34 + 4i | 4 | PRN, signal mask, reason, confidence percent |
| 34 + 4N | 2 | CRC-16/CCITT-FALSE over every preceding byte |

Signal-mask values are E1 `0x01`, E5a `0x02`, E5b `0x04`, and E6 `0x08`.
Reason `1` means suspected spoofing. CRC-16/CCITT-FALSE uses polynomial
`0x1021`, initial value `0xFFFF`, no reflection, and no final XOR.

The 14-bit sequence counter increments only after a packet is successfully
flushed to UDP and wraps modulo 16384. The GDS uses gaps in this counter to
estimate lost telemetry packets.

## APID 0x351: Galileo trust command

The board listens for a 106-byte, unsegmented CCSDS command on UDP port `10001`.

| Offset | Size | Field |
|---:|---:|---|
| 0 | 2 | Packet ID `0x1351`: command, APID `0x351` |
| 2 | 2 | Sequence flags `0b11` and 14-bit command sequence |
| 4 | 2 | CCSDS packet data length |
| 6 | 1 | Command format version (`1`) |
| 7 | 1 | Command ID (`1`, load Galileo trust) |
| 8 | 32 | Merkle root |
| 40 | 32 | Public key |
| 72 | 32 | Proof |
| 104 | 2 | CRC-16/CCITT-FALSE |

Malformed packets and packets with a bad CRC are discarded without changing
the reported command status. For this demonstrator, a valid command is
"accepted" only when its three 32-byte fields equal the fixed patterns
`00..1f`, `20..3f`, and `40..5f`; any other well-formed payload reports
`proof failed` in subsequent telemetry.

This comparison is demo logic. It does not perform Merkle-proof or OSNMA
cryptographic verification and must not be treated as a security boundary.

## Run the GDS bridge

Configure the host Ethernet interface as `192.168.1.1/24`, allow inbound UDP
port `10000`, and set the cloud ingest token. From the repository root:

```powershell
$env:FALCO_INGEST_TOKEN = '<ingest token>'
python aws-cloud\ground-bridge\falco_udp_bridge.py
```

Use `--area-mode real` to preserve the area sent by the board. The default
`--area-mode scenario` lets the cloud place a same-size box over the selected
demo scenario. Until the format mismatch described above is resolved, use the
format-1 test sender to exercise the GDS independently of the board:

```powershell
python aws-cloud\ground-bridge\falco_test_sender.py
```

## Build the CCSDS application

The target requires CMake 3.26+, Ninja, and Arm GNU Toolchain 12.3.Rel1. From
this directory in PowerShell:

```powershell
$env:ARM_GCC_12_3_TOOL_PATH = 'C:\path\to\arm-gnu-toolchain-12.3.rel1\bin'

cmake -S . -B Build\Debug -G Ninja `
  -DCMAKE_BUILD_TYPE=Debug `
  '-DCMAKE_TOOLCHAIN_FILE=BuildSystem\Toolchains\arm-none-eabi-gcc.SAMV71Q21B.cmake'
cmake --build Build\Debug -j 12
```

The build produces ELF, BIN, HEX, and map files named
`Falco.MainMCU.CassiniHackathon` under `Build/Debug`. This repository does not
define a flashing command; use the programmer and debug probe appropriate for
the target board.

## Relevant source

```text
Source/main.cpp
    Creates the CCSDS application task before the scheduler starts.

Source/CCSDSCommunication/CCSDSCommunication.{h,cpp}
    Owns UDP sockets, telemetry encoding, command validation, timing, and
    sequence counters.

../aws-cloud/ground-bridge/falco_ccsds.py
    GDS format-1 CCSDS decoder/encoder.

../aws-cloud/ground-bridge/falco_udp_bridge.py
    GDS UDP-to-HTTPS bridge and link monitoring.
```
