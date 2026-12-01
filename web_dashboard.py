#!/usr/bin/env python3
"""Local browser dashboard for live OBD-II monitoring over SPP serial adapters.

The HTTP server binds to localhost by default. Vehicle values are read from the
connected ECU; unsupported or unavailable PIDs are omitted, never simulated.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from obd_scanner import ELM327
from obd_services import read_dtc_mode, read_live_pid, read_supported_live_data

WEB_ROOT = Path(__file__).resolve().parent / "web"


class DashboardSession:
    def __init__(self, baudrate: int = 38400, refresh_seconds: float = 1.5):
        self.baudrate = baudrate
        self.refresh_seconds = max(0.5, refresh_seconds)
        self.lock = threading.RLock()
        self.scanner: ELM327 | None = None
        self.state: dict[str, Any] = {
            "connected": False,
            "connection_type": None,
            "port": None,
            "adapter": None,
            "vin": None,
            "protocol": None,
            "dtcs": [],
            "live_data": [],
            "last_update": None,
            "error": None,
        }
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._monitor, daemon=True)
        self._thread.start()

    def ports(self) -> list[dict[str, str]]:
        try:
            from serial.tools import list_ports
            return [
                {"device": item.device, "description": item.description or "Serial device"}
                for item in list_ports.comports()
            ]
        except ImportError:
            return []

    def connect(self, port: str) -> dict[str, Any]:
        if not port or len(port) > 256:
            raise ValueError("A valid serial port is required.")
        candidate = ELM327(port, self.baudrate)
        try:
            candidate.initialize()
            info = candidate.identify_adapter()
            # Probe the ECU before reporting a vehicle connection.
            initial_live = read_supported_live_data(candidate)
            stored, _ = read_dtc_mode(candidate, "stored")
            pending, _ = read_dtc_mode(candidate, "pending")
            permanent, _ = read_dtc_mode(candidate, "permanent")
            try:
                vin = candidate.read_vin()
            except Exception:
                vin = None
            supported = [
                {"pid": pid, "label": label, "value": value}
                for pid, (label, value, _raw) in initial_live.items()
                if value is not None
            ]
            with self.lock:
                old = self.scanner
                self.scanner = candidate
                self.state.update({
                    "connected": True,
                    "connection_type": "Bluetooth Classic SPP / serial",
                    "port": port,
                    "adapter": info.get("adapter") or info.get("description"),
                    "vin": vin,
                    "protocol": info.get("protocol"),
                    "dtcs": sorted(set(stored + pending + permanent)),
                    "live_data": supported,
                    "last_update": time.time(),
                    "error": None,
                })
            if old:
                old.close()
            return self.snapshot()
        except Exception:
            candidate.close()
            raise

    def disconnect(self) -> dict[str, Any]:
        with self.lock:
            scanner, self.scanner = self.scanner, None
            self.state.update({
                "connected": False,
                "connection_type": None,
                "port": None,
                "live_data": [],
                "last_update": None,
            })
        if scanner:
            scanner.close()
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return dict(self.state)

    def _monitor(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            with self.lock:
                scanner = self.scanner
                pids = [item["pid"] for item in self.state["live_data"]]
                if scanner:
                    try:
                        refreshed = []
                        for pid in pids:
                            label, value, _raw = read_live_pid(scanner, pid)
                            if value is not None:
                                refreshed.append({"pid": pid, "label": label, "value": value})
                        self.state["live_data"] = refreshed
                        self.state["last_update"] = time.time()
                        self.state["error"] = None
                    except Exception as exc:
                        self.state["error"] = str(exc)
                        self.state["connected"] = False
                        try:
                            scanner.close()
                        finally:
                            self.scanner = None
                            self.state["live_data"] = []
            elapsed = time.monotonic() - started
            self._stop.wait(max(0.1, self.refresh_seconds - elapsed))

    def close(self) -> None:
        self._stop.set()
        self.disconnect()
        self._thread.join(timeout=2)


class DashboardHandler(BaseHTTPRequestHandler):
    session: DashboardSession

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: Any) -> None:
        self._send(status, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path == "/api/status":
            self._json(200, self.session.snapshot())
        elif self.path == "/api/ports":
            self._json(200, {"ports": self.session.ports()})
        elif self.path in ("/", "/index.html"):
            try:
                self._send(200, (WEB_ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
            except OSError:
                self._json(500, {"error": "Dashboard HTML file is missing."})
        else:
            self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 8192:
            self._json(413, {"error": "Request too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/connect":
                result = self.session.connect(str(payload.get("port", "")))
            elif self.path == "/api/disconnect":
                result = self.session.disconnect()
            else:
                self._json(404, {"error": "Not found"})
                return
            self._json(200, result)
        except Exception as exc:
            self._json(400, {"error": str(exc)})


def main() -> int:
    parser = argparse.ArgumentParser(description="Open a local real-time OBD-II HTML dashboard.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: localhost only)")
    parser.add_argument("--port", type=int, default=8765, help="Web port (default: 8765)")
    parser.add_argument("--baud", type=int, default=38400, help="SPP serial baud rate")
    parser.add_argument("--refresh", type=float, default=1.5, help="Live-data polling interval in seconds")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.refresh <= 0:
        parser.error("--refresh must be greater than zero")

    session = DashboardSession(args.baud, args.refresh)
    handler = type("BoundDashboardHandler", (DashboardHandler,), {"session": session})
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print("OBD-II Web Dashboard")
    print(f"Dashboard: http://{args.host}:{args.port}/")
    print("Transport in this first dashboard milestone: Bluetooth Classic SPP serial")
    print("Pair the adapter first; connect it from the browser dashboard.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard...")
    finally:
        server.shutdown()
        server.server_close()
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
