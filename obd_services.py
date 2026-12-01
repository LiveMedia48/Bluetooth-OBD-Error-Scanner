"""Shared standard OBD-II service helpers for ELM327-compatible adapters.

Implements standard powertrain services:
- Mode 03 stored DTCs
- Mode 07 pending DTCs
- Mode 0A permanent DTCs
- Mode 04 clear emissions-related DTCs
- Mode 01 supported live PIDs and decoding

This does not imply access to manufacturer-specific ABS/SRS/TCM modules.
"""
from __future__ import annotations

import re
from typing import Any

from obd_scanner import clean_hex_response, decode_dtc_bytes

DTC_MODES = {
    "stored": ("03", 0x43),
    "pending": ("07", 0x47),
    "permanent": ("0A", 0x4A),
}

# Mode 01 PID labels and SAE scaling formulas. Unsupported PIDs are skipped.
PID_DEFINITIONS: dict[int, tuple[str, str]] = {
    0x04: ("Calculated engine load", "percent"),
    0x05: ("Engine coolant temperature", "celsius"),
    0x06: ("Short term fuel trim bank 1", "percent"),
    0x07: ("Long term fuel trim bank 1", "percent"),
    0x08: ("Short term fuel trim bank 2", "percent"),
    0x09: ("Long term fuel trim bank 2", "percent"),
    0x0A: ("Fuel pressure", "kpa"),
    0x0B: ("Intake manifold absolute pressure", "kpa"),
    0x0C: ("Engine RPM", "rpm"),
    0x0D: ("Vehicle speed", "km_h"),
    0x0E: ("Timing advance", "degrees"),
    0x0F: ("Intake air temperature", "celsius"),
    0x10: ("MAF air flow", "g_s"),
    0x11: ("Throttle position", "percent"),
    0x1F: ("Run time since engine start", "seconds"),
    0x21: ("Distance with MIL on", "km"),
    0x2F: ("Fuel tank level", "percent"),
    0x33: ("Barometric pressure", "kpa"),
    0x42: ("Control module voltage", "volts"),
    0x46: ("Ambient air temperature", "celsius"),
    0x5C: ("Engine oil temperature", "celsius"),
}

def _response_payload(scanner: Any, command: str, positive: int, wait: float = 0.5) -> tuple[bytes, str]:
    response = scanner.command(command, wait)
    if "NODATA" in response.upper():
        return b"", response
    raw = clean_hex_response(response)
    try:
        start = raw.index(positive) + 1
    except ValueError:
        if any(x in response.upper() for x in ("UNABLE TO CONNECT", "CAN ERROR", "BUS ERROR")):
            raise RuntimeError(f"Vehicle did not respond to OBD request {command}: {response}")
        return b"", response
    return raw[start:], response

def read_dtc_mode(scanner: Any, mode: str) -> tuple[list[str], str]:
    """Read and decode DTCs from a supported OBD service."""
    key = mode.lower()
    if key not in DTC_MODES:
        raise ValueError("DTC mode must be stored, pending, or permanent")
    command, positive = DTC_MODES[key]
    payload, response = _response_payload(scanner, command, positive, 1.0)
    return decode_dtc_bytes(payload), response

def clear_dtcs(scanner: Any) -> str:
    """Send Mode 04; this can erase diagnostic evidence and reset monitors."""
    response = scanner.command("04", 1.0)
    upper = response.upper()
    if "?" in upper or "ERROR" in upper or "UNABLE" in upper or "CAN ERROR" in upper:
        raise RuntimeError(f"ECU did not confirm clear-DTC request: {response}")
    if b"\x44" not in clean_hex_response(response):
        # ELM may display a plain OK for adapters that hide protocol bytes.
        if "OK" not in upper:
            raise RuntimeError(f"Clear-DTC acknowledgement was not recognized: {response}")
    return response

def _decode_pid(pid: int, data: bytes) -> float | int | str | None:
    if pid not in PID_DEFINITIONS or not data:
        return None
    a = data[0]
    b = data[1] if len(data) > 1 else 0
    c = data[2] if len(data) > 2 else 0
    d = data[3] if len(data) > 3 else 0
    if pid == 0x04 or pid == 0x11 or pid == 0x2F:
        return round(a * 100 / 255, 1)
    if pid in (0x05, 0x0F, 0x46):
        return a - 40
    if pid in (0x06, 0x07, 0x08, 0x09):
        return round((a - 128) * 100 / 128, 1)
    if pid == 0x0A:
        return a * 3
    if pid == 0x0B or pid == 0x33:
        return a
    if pid == 0x0C:
        return round((a * 256 + b) / 4, 1)
    if pid == 0x0D:
        return a
    if pid == 0x0E:
        return round(a / 2 - 64, 1)
    if pid == 0x10:
        return round((a * 256 + b) / 100, 2)
    if pid == 0x1F:
        return a * 256 + b
    if pid == 0x21:
        return a * 256 + b
    if pid == 0x42:
        return round((a * 256 + b) / 1000, 3)
    if pid == 0x5C:
        return a - 40
    return None

def read_live_pid(scanner: Any, pid: int) -> tuple[str, float | int | str | None, str]:
    """Read one Mode 01 PID; returns label, decoded value, raw response."""
    if not 0 <= pid <= 0xFF:
        raise ValueError("PID must be 0..255")
    payload, response = _response_payload(scanner, f"01{pid:02X}", 0x41, 0.6)
    # Positive response payload starts with PID, then data.
    try:
        offset = payload.index(pid) + 1
    except ValueError:
        return PID_DEFINITIONS.get(pid, (f"PID 0x{pid:02X}", "unknown"))[0], None, response
    data = payload[offset:]
    label = PID_DEFINITIONS.get(pid, (f"PID 0x{pid:02X}", "unknown"))[0]
    return label, _decode_pid(pid, data), response

def read_freeze_frame(scanner: Any, frame: int = 0) -> dict[int, tuple[str, float | int | str | None, str]]:
    """Read common Mode 02 freeze-frame PIDs for one frame number."""
    if not 0 <= frame <= 0xFF:
        raise ValueError("Freeze-frame number must be 0..255")
    pids = (0x04, 0x05, 0x0C, 0x0D, 0x0F, 0x10, 0x11, 0x2F, 0x42)
    result = {}
    for pid in pids:
        payload, response = _response_payload(scanner, f"02{pid:02X}{frame:02X}", 0x42, 0.7)
        if len(payload) < 3 or payload[0] != pid or payload[1] != frame:
            continue
        label = PID_DEFINITIONS.get(pid, (f"PID 0x{pid:02X}", "unknown"))[0]
        result[pid] = (label, _decode_pid(pid, payload[2:]), response)
    return result

def supported_pids(scanner: Any, base_pid: int = 0x00) -> set[int]:
    """Read a supported-PID bitmap (base 00/20/40/60/80/A0/C0)."""
    if base_pid not in (0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0):
        raise ValueError("Supported PID base must be a 0x20 boundary")
    payload, _ = _response_payload(scanner, f"01{base_pid:02X}", 0x41, 0.6)
    if len(payload) < 5 or payload[0] != base_pid:
        return set()
    bitmap = int.from_bytes(payload[1:5], "big")
    result = set()
    for bit in range(32):
        if bitmap & (1 << (31 - bit)):
            result.add(base_pid + bit + 1)
    return result

def read_supported_live_data(scanner: Any) -> dict[int, tuple[str, float | int | str | None, str]]:
    """Read known supported PIDs, bounded to standard Mode 01 data."""
    supported: set[int] = set()
    for base in (0x00, 0x20, 0x40):
        block = supported_pids(scanner, base)
        supported.update(block)
        if base == 0x00 and 0x20 not in block:
            break
        if base == 0x20 and 0x40 not in block:
            break
    result = {}
    for pid in sorted(supported & PID_DEFINITIONS.keys()):
        label, value, raw = read_live_pid(scanner, pid)
        result[pid] = (label, value, raw)
    return result
