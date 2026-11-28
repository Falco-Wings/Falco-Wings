#!/usr/bin/env python3
"""Falco UDP bridge: runs on the laptop wired to the Falco board.

  Falco 192.168.1.18 --UDP 20 Hz, CCSDS--> laptop 192.168.1.1:10000 (this bridge)
      --HTTPS, x-falco-token--> /api/falco/ingest     (only on a state change: spoofing starts,
                                                       satellite list or area changes)
                            --> /api/falco/heartbeat  (every 2 s: link stats, loss, CRC errors, live state)

Python 3.8+, standard library only.
  set FALCO_INGEST_TOKEN=...        (or put it in ground-bridge/falco_bridge.env)
  python falco_udp_bridge.py                          # listens on 0.0.0.0:10000, accepts 192.168.1.18
  python falco_udp_bridge.py --area-mode real         # forward the board's area box unchanged
"""
import argparse, json, os, socket, sys, threading, time, urllib.request, urllib.error, uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from falco_ccsds import decode, PacketError

DEFAULT_API = "https://dte7wgkg8uv49.cloudfront.net/api"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def post(args, path, body):
    req = urllib.request.Request(args.api.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-falco-token": args.token,
                                          "user-agent": "falco-udp-bridge/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode(errors="replace")[:200]}
    except Exception as e:  # noqa
        return 0, {"error": repr(e)}


class Bridge:
    def __init__(self, args):
        self.args = args
        self.lock = threading.Lock()
        self.st = {"packets_rx": 0, "valid": 0, "lost": 0, "crc_err": 0, "len_err": 0, "hdr_err": 0,
                   "ignored_src": 0, "events_tx": 0, "last_rx": None, "falco_addr": None, "last_seq": None,
                   "elapsed_ms": None, "detected": False, "area": None, "satellites": []}
        self.prev_seq = None
        self.sig = None                       # (detected, area, sats) last forwarded
        self.status = deque(maxlen=90)        # one sample per second for the live chart
        self.sec = {"t": int(time.time()), "pkts": 0, "lost": 0, "bad": 0}
        self.last_event = None
        self.outbox = []

    # ---------------------------------------------------------------- per packet
    def handle(self, data, addr):
        a = self.args
        with self.lock:
            if a.falco_ip and addr[0] != a.falco_ip:
                self.st["ignored_src"] += 1
                return
            self.st["packets_rx"] += 1
            self.roll_second()
            self.sec["pkts"] += 1
            try:
                d = decode(data)
            except PacketError as e:
                self.st[{"crc": "crc_err", "header": "hdr_err"}.get(e.kind, "len_err")] += 1
                self.sec["bad"] += 1
                if a.verbose:
                    print(f"[bridge] bad packet from {addr[0]}: {e}", flush=True)
                return
            # loss from the 14-bit CCSDS sequence count
            if self.prev_seq is not None:
                gap = (d["seq"] - self.prev_seq - 1) % 0x4000
                if 0 < gap < 2000:            # ignore a board restart / huge jump
                    self.st["lost"] += gap
                    self.sec["lost"] += gap
            self.prev_seq = d["seq"]
            self.st.update(valid=self.st["valid"] + 1, last_rx=now_iso(), falco_addr=f"{addr[0]}:{addr[1]}",
                           last_seq=d["seq"], elapsed_ms=d["elapsed_ms"], detected=d["spoofing_detected"],
                           area=d["area"], satellites=d["satellites"])
            sig = (d["spoofing_detected"], tuple(d["area"].values()),
                   tuple((s["prn"], s["signal_mask"], s["reason"]) for s in d["satellites"]))
            changed = sig != self.sig
            self.sig = sig
        if changed:
            if d["spoofing_detected"]:
                self.forward(d)
            else:
                print(f"[bridge] seq {d['seq']}: no spoofing flagged (elapsed {d['elapsed_ms']} ms)", flush=True)

    def roll_second(self):
        t = int(time.time())
        if t != self.sec["t"]:
            self.status.append({**self.sec, "detected": self.st["detected"], "nsat": len(self.st["satellites"])})
            self.sec = {"t": t, "pkts": 0, "lost": 0, "bad": 0}

    # ---------------------------------------------------------------- cloud
    def area_for_cloud(self, area):
        # The board's box is sent unchanged. With --area-mode scenario the cloud moves it onto the
        # centre of the active demo scenario (it knows which scenario is selected); real = keep it.
        return dict(area), None

    def forward(self, d):
        area, original = self.area_for_cloud(d["area"])
        pkt = {"event_id": f"FW-HW-{d['seq']:05d}-{uuid.uuid4().hex[:4].upper()}",
               "sat": "FALCO board (bench)", "band": "+".join(sorted({s for sv in d["satellites"] for s in sv["signals"]})) or "E1",
               "rx_utc": now_iso(),
               **({"t_tca_utc": now_iso()} if self.args.keep_time else {}),
               "spoofing_detected": d["spoofing_detected"], "area": area, "satellites": d["satellites"],
               "ccsds": {"apid": "0x350", "seq": d["seq"], "elapsed_ms": d["elapsed_ms"], "format_version": d["format_version"],
                         "size": d["size"]},
               "scenario": {"label": "Falco board over UDP (CCSDS)",
                            "area_mode": self.args.area_mode, "area_size_km": self.args.area_size or None}}
        code, r = post(self.args, "/falco/ingest", pkt)
        print(f"[bridge] seq {d['seq']}: SPOOFING flagged, {len(d['satellites'])} sat(s) "
              f"{[s['id'] for s in d['satellites']]} -> cloud {code} {r}", flush=True)
        with self.lock:
            if code == 202:
                self.st["events_tx"] += 1
            self.last_event = {"id": pkt["event_id"], "rx_utc": pkt["rx_utc"], "accepted": code == 202, "seq": d["seq"]}

    def heartbeat_loop(self):
        while True:
            with self.lock:
                self.roll_second()
                body = {"bridge_id": socket.gethostname(), "listen": f"{self.args.bind}:{self.args.port}",
                        "version": "1.0", "schema": "Falco CCSDS APID 0x350 v1", "area_mode": self.args.area_mode,
                        **self.st, "status": list(self.status)[-60:], "last_event": self.last_event, "sent_utc": now_iso(),
                        "loss_pct": round(100 * self.st["lost"] / max(1, self.st["lost"] + self.st["valid"]), 2)}
            code, r = post(self.args, "/falco/heartbeat", body)
            if code != 200:
                print(f"[bridge] heartbeat failed ({code}): {r.get('error')}", flush=True)
            time.sleep(self.args.heartbeat)

    def stats_loop(self):
        while True:
            time.sleep(10)
            s = self.st
            if s["packets_rx"] == 0:
                print("[bridge] no UDP packets yet: check the board link is Up, laptop has 192.168.1.1/24 on that "
                      "adapter, and nothing else listens on the port", flush=True)
                continue
            print(f"[bridge] rx {s['packets_rx']} valid {s['valid']} lost {s['lost']} crc {s['crc_err']} "
                  f"len {s['len_err']} seq {s['last_seq']} spoofing={s['detected']}", flush=True)

    def run(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Exclusive bind: a second listener on the same port would silently steal the packets.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):          # Windows
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind((self.args.bind, self.args.port))
        except OSError as e:
            sys.exit(f"[bridge] cannot bind UDP {self.args.bind}:{self.args.port}: {e}\n"
                     f"         Another program is already listening there. Find it with:\n"
                     f"         netstat -ano -p udp | findstr :{self.args.port}   then   taskkill /PID <pid> /F")
        print(f"[bridge] listening on udp://{self.args.bind}:{self.args.port}"
              f"{' (only from ' + self.args.falco_ip + ')' if self.args.falco_ip else ''} -> {self.args.api}"
              f" · area mode: {self.args.area_mode}", flush=True)
        for fn in (self.heartbeat_loop, self.stats_loop):
            threading.Thread(target=fn, daemon=True).start()
        while True:
            data, addr = s.recvfrom(2048)
            self.handle(data, addr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=int(os.environ.get("FALCO_UDP_PORT", 10000)))
    ap.add_argument("--bind", default=os.environ.get("FALCO_BIND", "0.0.0.0"),
                    help="0.0.0.0 or the host address 192.168.1.1")
    ap.add_argument("--falco-ip", default=os.environ.get("FALCO_IP", "192.168.1.18"),
                    help="accept datagrams only from this source IP ('' = any)")
    ap.add_argument("--api", default=os.environ.get("FALCO_API", DEFAULT_API))
    ap.add_argument("--token", default=os.environ.get("FALCO_INGEST_TOKEN", ""))
    ap.add_argument("--area-mode", choices=["scenario", "real"], default="scenario",
                    help="scenario: the cloud moves the board's area box onto the active demo scenario (keeps its size); "
                         "real: use the board's box as sent (set the firmware box inside the scenario area)")
    ap.add_argument("--area-size", type=float, default=0,
                    help="with --area-mode scenario, override the box height in km (e.g. 20)")
    ap.add_argument("--keep-time", action="store_true", help="timestamp the event now instead of the scenario's event time")
    ap.add_argument("--heartbeat", type=float, default=2.0)
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    if not a.token:
        env = Path(__file__).with_name("falco_bridge.env")
        if env.exists():
            for line in env.read_text().splitlines():
                if line.startswith("FALCO_INGEST_TOKEN="):
                    a.token = line.split("=", 1)[1].strip()
    if not a.token:
        sys.exit("FALCO_INGEST_TOKEN not set (env var or ground-bridge/falco_bridge.env)")
    Bridge(a).run()


if __name__ == "__main__":
    main()
