"""Small standard OBD service layer operating on ELM327Client."""
from __future__ import annotations

import re
from typing import Iterable

from .elm327 import ELM327Client
from .models import DTC, OBDResponse


def response_bytes(raw: str) -> bytes:
    """Extract spaced or compact hexadecimal bytes from ELM responses."""
    cleaned = raw.upper().replace("SEARCHING...", " ")
    cleaned = cleaned.replace(">", " ")

    result = bytearray()
    for line in cleaned.splitlines():
        line = line.strip()
        if not line:
            continue

        compact = re.sub(r"\\s+", "", line)
        if compact and len(compact) % 2 == 0 and re.fullmatch(r"[0-9A-F]+", compact):
            result.extend(bytes.fromhex(compact))
            continue

        tokens = re.findall(r"(?<![A-Z0-9])[0-9A-F]{2}(?![A-Z0-9])", line)
        result.extend(int(token, 16) for token in tokens)

    return bytes(result)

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

# ---------------------------------------------------------------------------
# Mode 09 PID 02 VIN and Mode 02 Freeze Frame decoders
# ---------------------------------------------------------------------------

_VIN_CHARS = set(b"0123456789ABCDEFGHJKLMNPRSTUVWXYZ")


def decode_vin_payload(payload: bytes) -> str | None:
    """Decode and validate a 17-character VIN from a Mode 09 PID 02 reply."""
    if payload.startswith(b"\\x49\\x02"):
        payload = payload[2:]

    # Mode 09 PID 02 includes a message/frame count before the VIN.
    if len(payload) == 18 and payload[0] == 1:
        payload = payload[1:]

    if len(payload) != 17 or any(char not in _VIN_CHARS for char in payload):
        return None
    return payload.decode("ascii")


def decode_freeze_frame_payload(
    payload: bytes,
    pid: int,
    frame: int = 0,
) -> bytes | None:
    """Validate a Mode 02 reply and return its data bytes."""
    if not 0 <= pid <= 0xFF:
        raise ValueError("PID must be between 0 and 255")
    if not 0 <= frame <= 0xFF:
        raise ValueError("Frame must be between 0 and 255")
    if len(payload) < 3:
        return None
    if payload[0] != 0x42 or payload[1] != pid or payload[2] != frame:
        return None
    return payload[3:] or None

