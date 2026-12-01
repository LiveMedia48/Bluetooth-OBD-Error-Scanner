#!/usr/bin/env python3
"""Local browser dashboard for live OBD-II monitoring over SPP serial adapters.

The HTTP server binds to localhost by default. Vehicle values are read from the
connected ECU; unsupported or unavailable PIDs are never simulated.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from obd_scanner import ELM327
from obd_services import (
    PID_DEFINITIONS,
    read_dtc_mode,
    read_freeze_frame,
    read_live_pid,
    read_supported_live_data,
)

def _read_windows_connected_bluetooth() -> list[str]:
    """Return names of Bluetooth Classic devices Windows reports as connected."""
    script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Devices.Bluetooth.BluetoothDevice, Windows.Devices.Bluetooth, ContentType=WindowsRuntime]
$null = [Windows.Devices.Enumeration.DeviceInformation, Windows.Devices.Enumeration, ContentType=WindowsRuntime]
function Wait-WinRT($operation) {
    $resultType = $operation.GetType().GenericTypeArguments[0]
    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object {
            $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
            $_.GetParameters().Count -eq 1 -and
            $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
        } | Select-Object -First 1
    if (-not $method) { throw 'Could not resolve WinRT asynchronous operation.' }
    $task = $method.MakeGenericMethod($resultType).Invoke($null, @($operation))
    return $task.GetAwaiter().GetResult()
}
$selector = [Windows.Devices.Bluetooth.BluetoothDevice]::GetDeviceSelectorFromConnectionStatus(
    [Windows.Devices.Bluetooth.BluetoothConnectionStatus]::Connected
)
$operation = [Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync($selector)
$devices = Wait-WinRT $operation
$names = @($devices | ForEach-Object { if ($_.Name) { $_.Name } })
ConvertTo-Json -InputObject $names -Compress
"""
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(detail or "Windows Bluetooth status query failed.")
    output = result.stdout.strip()
    if not output:
        return []
    decoded = json.loads(output)
    if isinstance(decoded, str):
        decoded = [decoded]
    if not isinstance(decoded, list):
        raise RuntimeError("Unexpected Windows Bluetooth status response.")
    return sorted({str(name).strip() for name in decoded if str(name).strip()})


WEB_ROOT = Path(__file__).resolve().parent / "web"
HISTORY_LIMIT = 120


class DashboardSession:
    def __init__(
        self,
        baudrate: int = 38400,
        refresh_seconds: float = 1.5,
        history_limit: int = HISTORY_LIMIT,
    ):
        self.baudrate = baudrate
        self.refresh_seconds = max(0.5, refresh_seconds)
        self.history_limit = max(2, history_limit)
        self.lock = threading.RLock()
        self.scanner: ELM327 | None = None
        self.history: dict[int, list[dict[str, float | int]]] = {}
        self.state: dict[str, Any] = {
            "connected": False,
            "bluetooth": {
                "available": False,
                "connected": False,
                "devices": [],
                "error": "Windows Bluetooth status has not been checked yet.",
            },
            "connection_type": None,
            "port": None,
            "device_name": None,
            "adapter": None,
            "vin": None,
            "protocol": None,
            "dtcs": [],
            "live_data": [],
            "history": {},
            "history_limit": self.history_limit,
            "last_update": None,
            "error": None,
        }
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._monitor, daemon=True)
        self._bluetooth_thread = threading.Thread(target=self._monitor_bluetooth, daemon=True)
        self._thread.start()
        self._bluetooth_thread.start()

    @staticmethod
    def _unit_for_pid(pid: int) -> str:
        return PID_DEFINITIONS.get(pid, ("Unknown", "unknown"))[1]

    def _make_live_item(
        self, pid: int, label: str, value: float | int | str, timestamp: float
    ) -> dict[str, Any]:
        return {
            "pid": pid,
            "label": label,
            "value": value,
            "unit": self._unit_for_pid(pid),
            "updated_at": timestamp,
        }

    def _record_live_data(
        self, values: dict[int, tuple[str, float | int | str | None, str]]
    ) -> None:
        timestamp = time.time()
        live_data = []
        for pid, (label, value, _raw) in sorted(values.items()):
            if value is None:
                continue
            live_data.append(self._make_live_item(pid, label, value, timestamp))
            samples = self.history.setdefault(pid, [])
            samples.append({"timestamp": timestamp, "value": value})
            if len(samples) > self.history_limit:
                del samples[:-self.history_limit]
        self.state["live_data"] = live_data
        self.state["history"] = {str(pid): list(samples) for pid, samples in self.history.items()}
        self.state["last_update"] = timestamp

    def ports(self) -> list[dict[str, str]]:
        try:
            from serial.tools import list_ports
            return [
                {"device": item.device, "description": item.description or "Serial device"}
                for item in list_ports.comports()
            ]
        except ImportError:
            return []

    def connect(self, port: str, device_name: str | None = None) -> dict[str, Any]:
        if not port or len(port) > 256:
            raise ValueError("A valid serial port is required.")
        candidate = ELM327(port, self.baudrate)
        try:
            candidate.initialize()
            info = candidate.identify_adapter()
            initial_live = read_supported_live_data(candidate)
            stored, _ = read_dtc_mode(candidate, "stored")
            pending, _ = read_dtc_mode(candidate, "pending")
            permanent, _ = read_dtc_mode(candidate, "permanent")
            try:
                vin = candidate.read_vin()
            except Exception:
                vin = None
            with self.lock:
                old = self.scanner
                self.scanner = candidate
                self.history.clear()
                self.state.update({
                    "connected": True,
                    "connection_type": "Bluetooth Classic SPP / serial",
                    "port": port,
                    "device_name": (device_name or "").strip()[:256] or info.get("adapter") or info.get("description") or port,
                    "adapter": info.get("adapter") or info.get("description"),
                    "vin": vin,
                    "protocol": info.get("protocol"),
                    "dtcs": sorted(set(stored + pending + permanent)),
                    "history": {},
                    "error": None,
                })
                self._record_live_data(initial_live)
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
                "device_name": None,
                "live_data": [],
                "history": {},
                "last_update": None,
            })
            self.history.clear()
        if scanner:
            scanner.close()
        return self.snapshot()

    def freeze_frame(self, frame: int = 0) -> dict[str, Any]:
        if not 0 <= frame <= 0xFF:
            raise ValueError("Freeze-frame number must be 0..255")
        with self.lock:
            if not self.scanner or not self.state["connected"]:
                raise RuntimeError("Connect to a vehicle ECU before reading freeze-frame data.")
            result = read_freeze_frame(self.scanner, frame)
            timestamp = time.time()
            return {
                "frame": frame,
                "timestamp": timestamp,
                "data": [
                    self._make_live_item(pid, label, value, timestamp)
                    for pid, (label, value, _raw) in sorted(result.items())
                    if value is not None
                ],
            }

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return copy.deepcopy(self.state)

    def _monitor_bluetooth(self) -> None:
        """Poll Windows Bluetooth independently from the OBD ECU serial session."""
        while not self._stop.is_set():
            try:
                devices = _read_windows_connected_bluetooth()
                bluetooth_state = {
                    "available": True,
                    "connected": bool(devices),
                    "devices": devices,
                    "error": None,
                }
            except Exception as exc:
                bluetooth_state = {
                    "available": False,
                    "connected": False,
                    "devices": [],
                    "error": str(exc)[:500],
                }
            with self.lock:
                self.state["bluetooth"] = bluetooth_state
            self._stop.wait(3.0)

    def _monitor(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            with self.lock:
                scanner = self.scanner
                pids = [item["pid"] for item in self.state["live_data"]]
                if scanner:
                    try:
                        refreshed = {}
                        for pid in pids:
                            label, value, raw = read_live_pid(scanner, pid)
                            refreshed[pid] = (label, value, raw)
                        self._record_live_data(refreshed)
                        self.state["error"] = None
                    except Exception as exc:
                        self.state["error"] = str(exc)
                        self.state["connected"] = False
                        self.state["connection_type"] = None
                        try:
                            scanner.close()
                        finally:
                            self.scanner = None
                            self.state["live_data"] = []
                            self.state["history"] = {}
                            self.history.clear()
            elapsed = time.monotonic() - started
            self._stop.wait(max(0.1, self.refresh_seconds - elapsed))

    def close(self) -> None:
        self._stop.set()
        self.disconnect()
        self._thread.join(timeout=2)
        self._bluetooth_thread.join(timeout=2)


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
        parsed = urlsplit(self.path)
        if parsed.path == "/api/status":
            self._json(200, self.session.snapshot())
        elif parsed.path == "/api/ports":
            self._json(200, {"ports": self.session.ports()})
        elif parsed.path == "/api/freeze-frame":
            try:
                params = parse_qs(parsed.query)
                frame = int(params.get("frame", ["0"])[0])
                self._json(200, self.session.freeze_frame(frame))
            except Exception as exc:
                self._json(400, {"error": str(exc)})
        elif parsed.path in ("/", "/index.html"):
            try:
                self._send(200, (WEB_ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
            except OSError:
                self._json(500, {"error": "Dashboard HTML file is missing."})
        else:
            self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Invalid Content-Length"})
            return
        if length > 8192:
            self._json(413, {"error": "Request too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                raise ValueError("JSON request body must be an object.")
            if self.path == "/api/connect":
                result = self.session.connect(str(payload.get("port", "")), str(payload.get("device_name", "")))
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
