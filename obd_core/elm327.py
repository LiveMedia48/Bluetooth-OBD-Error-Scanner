"""ELM327 command engine independent of a concrete Bluetooth transport."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional

from .models import AdapterInfo, OBDResponse, ProtocolInfo
from .transport import OBDTransport, TransportError, TransportTimeout


@dataclass(frozen=True)
class ELM327Config:
    command_timeout: float = 2.0
    init_retries: int = 2
    retry_backoff: float = 0.25
    line_ending: bytes = b"\r"
    prompt: bytes = b">"
    echo_off: bool = True
    linefeeds_off: bool = True
    spaces_off: bool = True
    headers_on: bool = False
    automatic_protocol: bool = True


class ELM327Client:
    """Serializes ELM commands and classifies common adapter responses."""

    def __init__(self, transport: OBDTransport, config: Optional[ELM327Config] = None):
        self.transport = transport
        self.config = config or ELM327Config()
        self.initialized = False

    def command(self, command: str, timeout: Optional[float] = None) -> OBDResponse:
        normalized = command.strip().upper().replace(" ", "")
        if not normalized or not re.fullmatch(r"[A-Z0-9@]+", normalized):
            raise ValueError("ELM command must contain only letters and digits")
        self.transport.write(normalized.encode("ascii") + self.config.line_ending)
        raw_bytes = self.transport.read_until(
            self.config.prompt, self.config.command_timeout if timeout is None else timeout
        )
        raw = raw_bytes.decode("ascii", errors="replace").replace(">", "").strip()
        upper = raw.upper()
        status = "ok"
        if "SEARCHING" in upper:
            status = "searching"
        if "BUS INIT" in upper:
            status = "bus_init"
        if "NO DATA" in upper or "NODATA" in upper:
            status = "no_data"
        if "CAN ERROR" in upper:
            status = "can_error"
        elif "BUS ERROR" in upper:
            status = "bus_error"
        elif "BUFFER FULL" in upper:
            status = "buffer_full"
        elif "UNABLE TO CONNECT" in upper:
            status = "unable_to_connect"
        elif "STOPPED" in upper:
            status = "stopped"
        elif "?" in upper:
            status = "unsupported_command"
        return OBDResponse(command=normalized, raw=raw, status=status)

    def initialize(self) -> None:
        sequence = ["ATZ", "ATE0", "ATL0", "ATS0"]
        if self.config.headers_on:
            sequence.append("ATH1")
        else:
            sequence.append("ATH0")
        sequence.append("ATSP0" if self.config.automatic_protocol else "ATDPN")

        last_error: Optional[Exception] = None
        for attempt in range(self.config.init_retries + 1):
            try:
                for cmd in sequence:
                    response = self.command(cmd, timeout=max(self.config.command_timeout, 3.0))
                    if response.status == "unsupported_command":
                        raise TransportError(f"Adapter rejected {cmd}: {response.raw}")
                self.initialized = True
                return
            except (TransportError, TransportTimeout) as exc:
                last_error = exc
                if attempt < self.config.init_retries:
                    time.sleep(self.config.retry_backoff * (2 ** attempt))
        raise TransportError(f"ELM327 initialization failed: {last_error}") from last_error

    def adapter_info(self) -> AdapterInfo:
        def query(command: str) -> Optional[str]:
            try:
                result = self.command(command, timeout=self.config.command_timeout)
                return result.raw or None
            except (TransportError, TransportTimeout):
                return None
        return AdapterInfo(
            identifier=query("ATI"),
            description=query("AT@1"),
            voltage=query("ATRV"),
        )

    def protocol_info(self) -> ProtocolInfo:
        try:
            number = self.command("ATDPN").raw
            description = self.command("ATDP").raw
            return ProtocolInfo(number=number or None, description=description or None)
        except (TransportError, TransportTimeout):
            return ProtocolInfo()
