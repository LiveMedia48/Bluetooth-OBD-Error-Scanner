"""Typed, frontend-independent OBD data models."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class AdapterInfo:
    identifier: Optional[str] = None
    description: Optional[str] = None
    voltage: Optional[str] = None


@dataclass(frozen=True)
class ProtocolInfo:
    number: Optional[str] = None
    description: Optional[str] = None


@dataclass(frozen=True)
class OBDResponse:
    command: str
    raw: str
    payload: bytes = b""
    positive: bool = False
    status: str = "unknown"


@dataclass(frozen=True)
class DTC:
    code: str
    status: str = "stored"
    source: Optional[str] = None
    confidence: str = "unverified"


@dataclass(frozen=True)
class PIDValue:
    pid: int
    name: str
    value: float
    unit: str
    raw: bytes = field(default_factory=bytes)
