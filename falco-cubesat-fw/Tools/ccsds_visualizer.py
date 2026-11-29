#!/usr/bin/env python3
"""Live desktop visualization for the CCSDS spoofing-report UDP stream."""

from __future__ import annotations

import argparse
import queue
import socket
import threading
import tkinter as tk
from tkinter import ttk
from typing import Any

from ccsds_receiver import (
    DEFAULT_BIND_ADDRESS,
    DEFAULT_UDP_PORT,
    PacketError,
    build_load_trust_command,
    parse_packet,
)


DEFAULT_COMMAND_HOST = "192.168.1.18"
DEFAULT_COMMAND_PORT = 10001
VIEW_LONGITUDE_MIN = 5.60
VIEW_LONGITUDE_MAX = 5.66
VIEW_LATITUDE_MIN = 54.82
VIEW_LATITUDE_MAX = 54.855
CANVAS_PADDING = 46


class CCSDSVisualizer:
    def __init__(
        self, bind_address: str, port: int, command_host: str, command_port: int
    ) -> None:
        self.bind_address = bind_address
        self.port = port
        self.command_host = command_host
        self.command_port = command_port
        self.command_sequence = 0
        self.messages: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.stop_event = threading.Event()
        self.last_report: dict[str, Any] | None = None

        self.root = tk.Tk()
        self.root.title("CCSDS Galileo Spoofing Monitor")
        self.root.geometry("980x620")
        self.root.minsize(760, 500)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.status_text = tk.StringVar(value="WAITING FOR CCSDS DATA")
        self.source_text = tk.StringVar(value="Source: —")
        self.sequence_text = tk.StringVar(value="Sequence: —")
        self.time_text = tk.StringVar(value="Mission time: —")
        self.packet_text = tk.StringVar(value="Packets: 0   Rejected: 0")
        self.packet_count = 0
        self.rejected_count = 0

        self._build_ui()
        self.root.after(100, self._process_messages)

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)

        self.status_label = tk.Label(
            self.root,
            textvariable=self.status_text,
            bg="#475569",
            fg="white",
            font=("Segoe UI", 18, "bold"),
            pady=12,
        )
        self.status_label.grid(row=0, column=0, sticky="ew")

        metadata = ttk.Frame(self.root, padding=(12, 10))
        metadata.grid(row=1, column=0, sticky="ew")
        for column in range(4):
            metadata.columnconfigure(column, weight=1)
        ttk.Label(metadata, textvariable=self.source_text).grid(row=0, column=0, sticky="w")
        ttk.Label(metadata, textvariable=self.sequence_text).grid(row=0, column=1, sticky="w")
        ttk.Label(metadata, textvariable=self.time_text).grid(row=0, column=2, sticky="w")
        ttk.Label(metadata, textvariable=self.packet_text).grid(row=0, column=3, sticky="e")

        command_panel = ttk.LabelFrame(self.root, text="Galileo trust command uplink")
        command_panel.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="ew")
        command_panel.columnconfigure(0, weight=1)
        command_panel.columnconfigure(1, weight=1)
        command_panel.columnconfigure(2, weight=2)

        ttk.Button(
            command_panel,
            text="1 · UPLINK (TC)\nLoad Galileo trust",
            command=lambda: self._send_trust_command(tampered=False),
        ).grid(row=0, column=0, padx=(8, 4), pady=8, sticky="ew")
        ttk.Button(
            command_panel,
            text="2 · TAMPER TEST\nSend a forged key",
            command=lambda: self._send_trust_command(tampered=True),
        ).grid(row=0, column=1, padx=4, pady=8, sticky="ew")
        self.command_result_label = ttk.Label(
            command_panel,
            text="No command sent. Valid trust data is accepted; a forged key returns PROOF_FAILED.",
            padding=8,
            wraplength=390,
        )
        self.command_result_label.grid(row=0, column=2, padx=(4, 8), pady=8, sticky="ew")

        content = ttk.Frame(self.root, padding=(12, 0, 12, 12))
        content.grid(row=3, column=0, sticky="nsew")
        content.columnconfigure(0, weight=3)
        content.columnconfigure(1, weight=2)
        content.rowconfigure(0, weight=1)

        map_frame = ttk.LabelFrame(content, text="Detection area")
        map_frame.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        map_frame.columnconfigure(0, weight=1)
        map_frame.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(map_frame, background="#e0f2fe", highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda _event: self._draw_map())

        satellite_frame = ttk.LabelFrame(content, text="Untrusted Galileo satellites")
        satellite_frame.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
        satellite_frame.columnconfigure(0, weight=1)
        satellite_frame.rowconfigure(0, weight=1)

        self.satellites = ttk.Treeview(
            satellite_frame,
            columns=("id", "signals", "reason", "confidence"),
            show="headings",
            height=12,
        )
        self.satellites.heading("id", text="ID")
        self.satellites.heading("signals", text="Signals")
        self.satellites.heading("reason", text="Reason")
        self.satellites.heading("confidence", text="Confidence")
        self.satellites.column("id", width=48, anchor="center", stretch=False)
        self.satellites.column("signals", width=70, anchor="center")
        self.satellites.column("reason", width=135)
        self.satellites.column("confidence", width=78, anchor="center")
        self.satellites.grid(row=0, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(
            satellite_frame, orient="vertical", command=self.satellites.yview
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.satellites.configure(yscrollcommand=scrollbar.set)

        self.detail_label = ttk.Label(
            satellite_frame,
            text="Waiting for UDP packets on port 10000…",
            padding=10,
            wraplength=300,
        )
        self.detail_label.grid(row=1, column=0, columnspan=2, sticky="ew")

    def _coordinate_to_canvas(self, longitude: float, latitude: float) -> tuple[float, float]:
        width = max(self.canvas.winfo_width(), 2 * CANVAS_PADDING + 1)
        height = max(self.canvas.winfo_height(), 2 * CANVAS_PADDING + 1)
        x = CANVAS_PADDING + (
            (longitude - VIEW_LONGITUDE_MIN)
            / (VIEW_LONGITUDE_MAX - VIEW_LONGITUDE_MIN)
            * (width - 2 * CANVAS_PADDING)
        )
        y = height - CANVAS_PADDING - (
            (latitude - VIEW_LATITUDE_MIN)
            / (VIEW_LATITUDE_MAX - VIEW_LATITUDE_MIN)
            * (height - 2 * CANVAS_PADDING)
        )
        return x, y

    def _draw_map(self) -> None:
        self.canvas.delete("all")
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        if width < 100 or height < 100:
            return

        for index in range(7):
            longitude = VIEW_LONGITUDE_MIN + index * (
                VIEW_LONGITUDE_MAX - VIEW_LONGITUDE_MIN
            ) / 6
            x, _ = self._coordinate_to_canvas(longitude, VIEW_LATITUDE_MIN)
            self.canvas.create_line(
                x, CANVAS_PADDING, x, height - CANVAS_PADDING, fill="#bae6fd"
            )
            self.canvas.create_text(
                x,
                height - CANVAS_PADDING + 18,
                text=f"{longitude:.3f}°E",
                fill="#334155",
            )

        for index in range(6):
            latitude = VIEW_LATITUDE_MIN + index * (
                VIEW_LATITUDE_MAX - VIEW_LATITUDE_MIN
            ) / 5
            _, y = self._coordinate_to_canvas(VIEW_LONGITUDE_MIN, latitude)
            self.canvas.create_line(
                CANVAS_PADDING, y, width - CANVAS_PADDING, y, fill="#bae6fd"
            )
            self.canvas.create_text(
                CANVAS_PADDING - 27,
                y,
                text=f"{latitude:.3f}°N",
                fill="#334155",
            )

        self.canvas.create_rectangle(
            CANVAS_PADDING,
            CANVAS_PADDING,
            width - CANVAS_PADDING,
            height - CANVAS_PADDING,
            outline="#0369a1",
            width=2,
        )
        self.canvas.create_text(
            width / 2,
            CANVAS_PADDING + 18,
            text="GNSS MONITORING AREA",
            fill="#0369a1",
            font=("Segoe UI", 11, "bold"),
        )

        if self.last_report is not None:
            area = self.last_report["area"]
            x1, y1 = self._coordinate_to_canvas(
                area["longitude_min"], area["latitude_min"]
            )
            x2, y2 = self._coordinate_to_canvas(
                area["longitude_max"], area["latitude_max"]
            )
            spoofing = self.last_report["spoofing_detected"]
            color = "#dc2626" if spoofing else "#16a34a"
            self.canvas.create_rectangle(
                min(x1, x2),
                min(y1, y2),
                max(x1, x2),
                max(y1, y2),
                outline=color,
                fill="#fecaca" if spoofing else "#bbf7d0",
                stipple="gray50",
                width=3,
            )
            self.canvas.create_text(
                (x1 + x2) / 2,
                min(y1, y2) - 14,
                text="SPOOFING AREA" if spoofing else "MONITORED AREA",
                fill=color,
                font=("Segoe UI", 10, "bold"),
            )

    def _send_trust_command(self, tampered: bool) -> None:
        command = build_load_trust_command(self.command_sequence, tampered=tampered)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                sender.sendto(command, (self.command_host, self.command_port))
            test_name = "forged key" if tampered else "Galileo trust data"
            self.command_result_label.configure(
                text=(
                    f"Sent TC seq={self.command_sequence} ({test_name}) to "
                    f"{self.command_host}:{self.command_port}; waiting for telemetry result…"
                )
            )
            self.command_sequence = (self.command_sequence + 1) & 0x3FFF
        except OSError as error:
            self.command_result_label.configure(text=f"Uplink failed: {error}")

    def _receive_packets(self) -> None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
                receiver.settimeout(0.25)
                receiver.bind((self.bind_address, self.port))
                self.messages.put(("listening", None))

                while not self.stop_event.is_set():
                    try:
                        packet, sender = receiver.recvfrom(2048)
                    except socket.timeout:
                        continue

                    try:
                        self.messages.put(("report", (parse_packet(packet), sender)))
                    except PacketError as error:
                        self.messages.put(("rejected", (sender, str(error))))
        except OSError as error:
            self.messages.put(("socket_error", str(error)))

    def _process_messages(self) -> None:
        try:
            while True:
                message_type, payload = self.messages.get_nowait()
                if message_type == "report":
                    report, sender = payload
                    self._show_report(report, sender)
                elif message_type == "rejected":
                    self.rejected_count += 1
                    sender, error = payload
                    self.detail_label.configure(
                        text=f"Rejected packet from {sender[0]}:{sender[1]}: {error}"
                    )
                    self._update_packet_counter()
                elif message_type == "socket_error":
                    self.status_text.set("UDP SOCKET ERROR")
                    self.status_label.configure(bg="#b91c1c")
                    self.detail_label.configure(text=str(payload))
                elif message_type == "listening":
                    self.detail_label.configure(
                        text=f"Listening on {self.bind_address}:{self.port}"
                    )
        except queue.Empty:
            pass

        if not self.stop_event.is_set():
            self.root.after(100, self._process_messages)

    def _update_packet_counter(self) -> None:
        self.packet_text.set(
            f"Packets: {self.packet_count}   Rejected: {self.rejected_count}"
        )

    def _show_report(self, report: dict[str, Any], sender: tuple[str, int]) -> None:
        self.packet_count += 1
        self.last_report = report
        self.source_text.set(f"Source: {sender[0]}:{sender[1]}")
        self.sequence_text.set(f"Sequence: {report['sequence']}")
        self.time_text.set(f"Mission time: {report['elapsed_ms'] / 1000:.2f} s")
        self._update_packet_counter()

        spoofing = report["spoofing_detected"]
        self.status_text.set("SPOOFING DETECTED" if spoofing else "SIGNALS NORMAL")
        self.status_label.configure(bg="#b91c1c" if spoofing else "#15803d")

        command_status = report["command_status"]
        if command_status == "ACCEPTED":
            self.command_result_label.configure(
                text=(
                    f"TC seq={report['command_sequence']}: ACCEPTED — "
                    "OSNMA Merkle root and public key loaded."
                )
            )
        elif command_status == "PROOF_FAILED":
            self.command_result_label.configure(
                text=(
                    f"TC seq={report['command_sequence']}: PROOF_FAILED — "
                    "forged key or invalid Merkle proof rejected."
                )
            )

        for item in self.satellites.get_children():
            self.satellites.delete(item)
        for satellite in report["satellites"]:
            self.satellites.insert(
                "",
                "end",
                values=(
                    satellite["id"],
                    ", ".join(satellite["signals"]) or "—",
                    satellite["reason"],
                    f"{satellite['confidence_percent']}%",
                ),
            )

        if report["satellites"]:
            self.detail_label.configure(
                text=f"{len(report['satellites'])} untrusted Galileo satellite(s)"
            )
        else:
            self.detail_label.configure(text="No untrusted Galileo satellites")
        self._draw_map()

    def run(self) -> None:
        receiver_thread = threading.Thread(target=self._receive_packets, daemon=True)
        receiver_thread.start()
        self.root.mainloop()

    def close(self) -> None:
        self.stop_event.set()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default=DEFAULT_BIND_ADDRESS)
    parser.add_argument("--port", type=int, default=DEFAULT_UDP_PORT)
    parser.add_argument("--command-host", default=DEFAULT_COMMAND_HOST)
    parser.add_argument("--command-port", type=int, default=DEFAULT_COMMAND_PORT)
    args = parser.parse_args()
    CCSDSVisualizer(args.bind, args.port, args.command_host, args.command_port).run()


if __name__ == "__main__":
    main()
