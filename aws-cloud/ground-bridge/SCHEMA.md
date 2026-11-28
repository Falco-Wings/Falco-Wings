# Falco → host UDP format (as specified by the board team, 28 Nov 2026)

- Board 192.168.1.18 → host **192.168.1.1:10000** (mask 255.255.255.0), dynamic source port, every 50 ms (20 Hz).
- One UDP datagram = one CCSDS Space Packet, no transfer frame. Big-endian. Coordinates int32 × 1e-7°.

| Offset | Size | Field |
|---|---|---|
| 0 | 2 | Packet ID 0x0350 (version 0, TM, no sec. header, APID 0x350) |
| 2 | 2 | Sequence control: flags 0b11 + 14-bit count (loss detection) |
| 4 | 2 | Packet data length (= total − 7) |
| 6 | 1 | Format version (1) |
| 7 | 1 | Message type (1) |
| 8 | 2 | Flags, bit 0 = spoofing detected |
| 10 | 4 | ms since CCSDS task start |
| 14..29 | 4×4 | X1 lon min, Y1 lat min, X2 lon max, Y2 lat max |
| 30 | 1 | N satellite records |
| 31+4i | 4 | PRN, signal mask (E1 0x01, E5a 0x02, E5b 0x04, E6 0x08), reason (1 = suspected spoofing), confidence % |
| 31+4N | 2 | CRC-16/CCITT-FALSE over everything before it |

Size = 33 + 4N bytes. `falco_ccsds.py` implements decode/encode and self-tests against the worked example
(`python falco_ccsds.py`).

## What the bridge does with it
- Validates length, header, count and CRC; counts CRC / length / header errors.
- Counts lost packets from sequence-count gaps (mod 16384).
- Timestamps on the host (`elapsed_ms` is board uptime, kept for reference).
- Forwards to the cloud **only on a state change** (spoofing flag rises, satellite list or area changes),
  not 20×/s. A heartbeat every 2 s carries link stats and a 1 s-binned history for the live panel.
- `--area-mode scenario` (default): the cloud moves the board's area box onto the centre of the selected demo scenario,
  keeping its size, so the Sentinel-1/AIS attribution has data to work with. `--area-mode real` keeps it
  as sent (set the firmware box inside the scenario area; North Sea: 5.476093, 54.748229, 5.788067, 54.927891).
