# onboard-detection: interference detection on Falco

This folder covers what the Falco payload does before anything reaches the ground: it detects GNSS interference,
classifies it, and reports it in a small, fixed-size telemetry packet. The board firmware is kept by the hardware team
and is not in this repository yet. This folder holds the detection logic and the interface the rest of the system
relies on.

## Jamming and spoofing

| | Jamming | Spoofing |
|---|---|---|
| What the attacker does | Transmits noise or a CW tone in the GNSS band | Transmits fake GNSS-like signals |
| Effect on a receiver | Loses lock, no position | Keeps a "valid" fix, but in the wrong place or time |
| Power seen from orbit | Strong. AGC gain drops sharply. | Weak, close to real GNSS power |
| C/N0 | Collapses on all satellites at once (−10 dB or worse) | Almost unchanged, or suspiciously uniform across satellites |
| Galileo OSNMA | No data (no lock) | Tag or MAC-key checks **fail** |
| Other clues | Wideband spectrum rise | All signals arrive from one direction, unrealistic Doppler, position or clock jumps |

### Decision rules used in the demo

These are mirrored in `aws-cloud/lambdas/falco.py → classify()`:

```
if OSNMA failure ratio > 0.5 and C/N0 drop < 6 dB:   SPOOFING   conf = 0.6 + 0.4 * osnma_fail
elif C/N0 drop >= 6 dB:                              JAMMING    conf = 0.55 + drop / 50
else:                                                anomaly
```

## Locating the emitter

The packet can carry the location in either of two ways:

1. **Area report** (current board). A bounding box `X1 lon_min, Y1 lat_min, X2 lon_max, Y2 lat_max`, plus the flagged satellites.
2. **Doppler report** (flight format). C/N0, AGC and OSNMA metrics, plus interferer Doppler samples over one pass. The
   cloud fits the emitter position (single-pass Gauss-Newton) and returns a 95 % error ellipse. The mirror ambiguity
   across the ground track is resolved by the antenna pattern (`emitter_side`). See `aws-cloud/lambdas/geo.py`.

## Telemetry format (board → ground)

CCSDS Space Packet, APID **0x350**, big-endian, 33 + 4N bytes, CRC-16/CCITT-FALSE. The full byte layout is in
[`aws-cloud/ground-bridge/SCHEMA.md`](../aws-cloud/ground-bridge/SCHEMA.md). The reference codec,
`falco_ccsds.py`, self-tests against the board team's worked example.

Satellite record `reason` codes:

| Code | Meaning | Status |
|---|---|---|
| 1 | suspected spoofing | implemented on the board |
| 2 | jamming (C/N0 collapse + AGC drop) | **proposed**. Add an optional byte for the C/N0 drop in dB. |

## Next steps

- Add reason code 2 (jamming) to the firmware so the board reports both classes. The bridge and cloud need only a
  one-line mapping change.
- Downlink interferer Doppler samples, so the cloud can return an ellipse instead of a fixed box.
- Flight: replace the UDP bench link with AWS Ground Station S-band contacts and an EC2 frame decoder, publishing
  to the same IoT Core topic.
