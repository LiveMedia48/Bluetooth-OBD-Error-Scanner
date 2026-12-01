"""Small standard OBD service layer operating on ELM327Client."""
from __future__ import annotations

import re
from typing import Iterable

from .elm327 import ELM327Client
from .models import DTC, OBDResponse


def response_bytes(raw: str) -> bytes:
    """Extract byte tokens from ELM text without parsing status words as hex."""
    cleaned = raw.upper().replace("SEARCHING...", " ").replace(">", " ")
    tokens = re.findall(r"(?<![A-Z0-9])[0-9A-F]{2}(?![A-Z0-9])", cleaned)
    return bytes(int(token, 16) for token in tokens)


def decode_dtc_payload(payload: bytes, status: str = "stored") -> list[DTC]:
    codes: list[DTC] = []
    for offset in range(0, len(payload) - 1, 2):
        first, second = payload[offset], payload[offset + 1]
        if first == 0 and second == 0:
            continue
        prefix = "PCBU"[(first >> 6) & 0x03]
        digit = (first >> 4) & 0x03
        code = f"{prefix}{digit:X}{first & 0x0F:X}{second:02X}"
        codes.append(DTC(code=code, status=status))
    return codes


def read_dtc(client: ELM327Client, mode: str = "stored") -> tuple[list[DTC], OBDResponse]:
    modes = {"stored": ("03", 0x43), "pending": ("07", 0x47), "permanent": ("0A", 0x4A)}
    try:
        command, positive = modes[mode.lower()]
    except KeyError as exc:
        raise ValueError("mode must be stored, pending, or permanent") from exc
    response = client.command(command, timeout=5.0)
    raw = response_bytes(response.raw)
    try:
        index = raw.index(positive)
    except ValueError:
        return [], response
    return decode_dtc_payload(raw[index + 1:], mode.lower()), response


def clear_dtcs(client: ELM327Client) -> OBDResponse:
    """Send Mode 04; caller must obtain explicit user confirmation first."""
    response = client.command("04", timeout=5.0)
    if response.status not in ("ok", "no_data"):
        raise RuntimeError(f"Clear request failed: {response.raw}")
    if 0x44 not in response_bytes(response.raw) and "OK" not in response.raw.upper():
        raise RuntimeError(f"Clear acknowledgement not recognized: {response.raw}")
    return response


def supported_pid_bitmap(client: ELM327Client, base: int = 0x00) -> set[int]:
    if base not in (0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0):
        raise ValueError("base must be a supported-PID bitmap boundary")
    response = client.command(f"01{base:02X}", timeout=3.0)
    raw = response_bytes(response.raw)
    for index in range(len(raw) - 4):
        if raw[index] == 0x41 and raw[index + 1] == base:
            bitmap = int.from_bytes(raw[index + 2:index + 6], "big")
            return {base + bit + 1 for bit in range(32) if bitmap & (1 << (31 - bit))}
    return set()
