"""Transport abstraction shared by serial SPP, BLE, Wi-Fi and test doubles."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


class TransportError(RuntimeError):
    """Base exception for adapter transport failures."""


class TransportTimeout(TransportError):
    """The adapter did not return a complete response before timeout."""


@runtime_checkable
class OBDTransport(Protocol):
    """Byte-oriented request/response transport.

    Implementations must serialize transactions so responses cannot be
    accidentally consumed by another concurrent request.
    """

    def write(self, data: bytes) -> None:
        """Write bytes to the adapter."""

    def read_until(self, terminator: bytes, timeout: float) -> bytes:
        """Read through terminator or raise TransportTimeout."""

    def close(self) -> None:
        """Release the underlying connection."""
