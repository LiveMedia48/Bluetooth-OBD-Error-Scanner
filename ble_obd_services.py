"""Async OBD-II service functions for BLE ELM327 transports."""
from __future__ import annotations

from typing import Any
from obd_scanner import clean_hex_response, decode_dtc_bytes
from obd_services import DTC_MODES, PID_DEFINITIONS, _decode_pid

async def _payload(scanner: Any, command: str, positive: int, wait: float = 0.6) -> tuple[bytes, str]:
    response = await scanner.command(command, wait)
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

async def read_dtc_mode(scanner: Any, mode: str) -> tuple[list[str], str]:
    key = mode.lower()
    if key not in DTC_MODES:
        raise ValueError("DTC mode must be stored, pending, or permanent")
    command, positive = DTC_MODES[key]
    payload, response = await _payload(scanner, command, positive, 1.0)
    return decode_dtc_bytes(payload), response

async def clear_dtcs(scanner: Any) -> str:
    response = await scanner.command("04", 1.0)
    upper = response.upper()
    if any(x in upper for x in ("?", "ERROR", "UNABLE", "CAN ERROR")):
        raise RuntimeError(f"ECU did not confirm clear-DTC request: {response}")
    if b"\x44" not in clean_hex_response(response) and "OK" not in upper:
        raise RuntimeError(f"Clear-DTC acknowledgement was not recognized: {response}")
    return response

async def read_freeze_frame(scanner: Any, frame: int = 0):
    if not 0 <= frame <= 0xFF:
        raise ValueError("Freeze-frame number must be 0..255")
    pids = (0x04, 0x05, 0x0C, 0x0D, 0x0F, 0x10, 0x11, 0x2F, 0x42)
    result = {}
    for pid in pids:
        payload, response = await _payload(scanner, f"02{pid:02X}{frame:02X}", 0x42, 0.7)
        if len(payload) < 3 or payload[0] != pid or payload[1] != frame:
            continue
        label = PID_DEFINITIONS.get(pid, (f"PID 0x{pid:02X}", "unknown"))[0]
        result[pid] = (label, _decode_pid(pid, payload[2:]), response)
    return result

async def supported_pids(scanner: Any, base_pid: int = 0x00) -> set[int]:
    if base_pid not in (0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0):
        raise ValueError("Supported PID base must be a 0x20 boundary")
    payload, _ = await _payload(scanner, f"01{base_pid:02X}", 0x41, 0.6)
    if len(payload) < 5 or payload[0] != base_pid:
        return set()
    bitmap = int.from_bytes(payload[1:5], "big")
    return {base_pid + bit + 1 for bit in range(32) if bitmap & (1 << (31 - bit))}

async def read_live_pid(scanner: Any, pid: int):
    payload, response = await _payload(scanner, f"01{pid:02X}", 0x41, 0.6)
    try:
        offset = payload.index(pid) + 1
    except ValueError:
        return PID_DEFINITIONS.get(pid, (f"PID 0x{pid:02X}", "unknown"))[0], None, response
    label = PID_DEFINITIONS.get(pid, (f"PID 0x{pid:02X}", "unknown"))[0]
    return label, _decode_pid(pid, payload[offset:]), response

async def read_supported_live_data(scanner: Any):
    supported: set[int] = set()
    for base in (0x00, 0x20, 0x40):
        block = await supported_pids(scanner, base)
        supported.update(block)
        if base == 0x00 and 0x20 not in block:
            break
        if base == 0x20 and 0x40 not in block:
            break
    result = {}
    for pid in sorted(supported.intersection(PID_DEFINITIONS)):
        result[pid] = await read_live_pid(scanner, pid)
    return result
