"""Falco CCSDS spoofing-report codec (format version 1, APID 0x350). Big-endian.

  CCSDS primary header (6) | spoofing report (25) | N x satellite record (4) | CRC-16/CCITT-FALSE (2)
  total = 33 + 4*N bytes, one packet per UDP datagram, 20 Hz.
"""
import struct

APID = 0x350
SIGNALS = {0x01: "E1", 0x02: "E5a", 0x04: "E5b", 0x08: "E6"}
REASONS = {1: "suspected spoofing"}


class PacketError(ValueError):
    def __init__(self, kind, msg):
        super().__init__(msg)
        self.kind = kind  # 'short' | 'length' | 'header' | 'count' | 'crc'


def crc16_ccitt_false(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def decode(packet: bytes) -> dict:
    if len(packet) < 33:
        raise PacketError("short", f"packet too short ({len(packet)} B)")
    packet_id, seq_ctrl, data_len = struct.unpack_from(">HHH", packet, 0)
    if len(packet) != 6 + data_len + 1:
        raise PacketError("length", f"CCSDS length {6 + data_len + 1} != datagram {len(packet)}")
    version, ptype, apid = (packet_id >> 13) & 7, (packet_id >> 12) & 1, packet_id & 0x07FF
    if version != 0 or ptype != 0 or apid != APID:
        raise PacketError("header", f"unexpected CCSDS header 0x{packet_id:04X}")
    (fmt, mtype, flags, elapsed_ms, x1, y1, x2, y2, n) = struct.unpack_from(">BBHIiiiiB", packet, 6)
    if len(packet) != 33 + 4 * n:
        raise PacketError("count", f"satellite count {n} does not match size {len(packet)}")
    rx_crc = struct.unpack_from(">H", packet, len(packet) - 2)[0]
    calc = crc16_ccitt_false(packet[:-2])
    if rx_crc != calc:
        raise PacketError("crc", f"CRC 0x{rx_crc:04X} != 0x{calc:04X}")
    sats = []
    for i in range(n):
        prn, mask, reason, conf = struct.unpack_from(">BBBB", packet, 31 + 4 * i)
        sats.append({"id": f"E{prn:02d}", "prn": prn, "signal_mask": mask,
                     "signals": [s for b, s in SIGNALS.items() if mask & b],
                     "reason": reason, "reason_text": REASONS.get(reason, f"reason {reason}"), "confidence": conf})
    return {"seq": seq_ctrl & 0x3FFF, "seq_flags": seq_ctrl >> 14, "format_version": fmt, "message_type": mtype,
            "flags": flags, "spoofing_detected": bool(flags & 1), "elapsed_ms": elapsed_ms,
            "area": {"lon_min": x1 / 1e7, "lat_min": y1 / 1e7, "lon_max": x2 / 1e7, "lat_max": y2 / 1e7},
            "satellites": sats, "size": len(packet)}


def encode(seq, elapsed_ms, detected, area, sats):
    """Build a packet exactly as the Falco board does (used by the test sender)."""
    body = struct.pack(">BBHIiiiiB", 1, 1, 1 if detected else 0, elapsed_ms,
                       round(area[0] * 1e7), round(area[1] * 1e7), round(area[2] * 1e7), round(area[3] * 1e7), len(sats))
    for prn, mask, reason, conf in sats:
        body += struct.pack(">BBBB", prn, mask, reason, conf)
    data_len = len(body) + 2 - 1
    pkt = struct.pack(">HHH", 0x0350, (0b11 << 14) | (seq & 0x3FFF), data_len) + body
    return pkt + struct.pack(">H", crc16_ccitt_false(pkt))


if __name__ == "__main__":  # self-test against the worked example in the Falco spec
    assert crc16_ccitt_false(b"123456789") == 0x29B1
    ex = bytes.fromhex("0350C0C8001E 01010001 00002710 1312D000 19A14780 13AB6680 1A39DE00 01 0B01015F AA12".replace(" ", ""))
    d = decode(ex)
    assert d["seq"] == 200 and d["elapsed_ms"] == 10000 and d["spoofing_detected"]
    assert d["area"] == {"lon_min": 32.0, "lat_min": 43.0, "lon_max": 33.0, "lat_max": 44.0}
    assert d["satellites"][0]["id"] == "E11" and d["satellites"][0]["confidence"] == 95
    assert encode(200, 10000, True, (32.0, 43.0, 33.0, 44.0), [(11, 1, 1, 95)]) == ex
    print("falco_ccsds self-test OK:", d)
