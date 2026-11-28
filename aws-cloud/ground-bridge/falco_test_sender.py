#!/usr/bin/env python3
"""Stand-in for the Falco board: sends CCSDS spoofing reports exactly like the firmware
(20 Hz, spoofing flagged from 10 s with one record E11/E1/95%).

  python falco_test_sender.py                         # to 127.0.0.1:10000
  python falco_test_sender.py --loss 0.02 --corrupt 0.01 --duration 30
"""
import argparse, random, socket, time
from falco_ccsds import encode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=10000)
    ap.add_argument("--rate", type=float, default=20, help="packets per second")
    ap.add_argument("--detect-after", type=float, default=10)
    ap.add_argument("--duration", type=float, default=25)
    ap.add_argument("--area", default="32.0,43.0,33.0,44.0", help="lon_min,lat_min,lon_max,lat_max")
    ap.add_argument("--loss", type=float, default=0.0, help="fraction of packets to drop")
    ap.add_argument("--corrupt", type=float, default=0.0, help="fraction of packets with a flipped byte")
    a = ap.parse_args()
    area = tuple(float(x) for x in a.area.split(","))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    t0, seq, sent = time.time(), 0, 0
    while (el := time.time() - t0) < a.duration:
        det = el >= a.detect_after
        pkt = encode(seq, int(el * 1000), det, area, [(11, 0x01, 1, 95)] if det else [])
        if random.random() >= a.loss:
            if random.random() < a.corrupt:
                b = bytearray(pkt); b[random.randrange(6, len(b) - 2)] ^= 0xFF; pkt = bytes(b)
            s.sendto(pkt, (a.host, a.port)); sent += 1
        seq = (seq + 1) & 0x3FFF
        if seq % int(a.rate) == 0:
            print(f"t={el:5.1f}s seq={seq} spoofing={det} sent={sent}")
        time.sleep(1 / a.rate)


if __name__ == "__main__":
    main()
