"""Reusable OBD-II core, independent from CLI and UI frontends."""
from .elm327 import ELM327Client, ELM327Config
from .models import AdapterInfo, DTC, OBDResponse, PIDValue, ProtocolInfo
from .transport import OBDTransport, TransportError, TransportTimeout
from .testing import MockTransport, ReplayTransport

__all__ = [
    "AdapterInfo", "DTC", "ELM327Client", "ELM327Config", "OBDResponse",
    "OBDTransport", "PIDValue", "ProtocolInfo", "TransportError", "MockTransport", "ReplayTransport",
    "TransportTimeout",
]
