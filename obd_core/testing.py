"""Deterministic transports for tests, demos and recorded ELM sessions."""
from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from typing import Iterable, Union

from .transport import TransportError, TransportTimeout

Reply = Union[bytes, str, Exception]


class MockTransport:
    """Queue-driven transport that records writes and returns queued replies."""

    def __init__(self, replies: Iterable[Reply] = ()):
        self._replies = deque(replies)
        self.writes: list[bytes] = []
        self.closed = False

    def write(self, data: bytes) -> None:
        if self.closed:
            raise TransportError("Mock transport is closed")
        self.writes.append(bytes(data))

    def read_until(self, terminator: bytes, timeout: float) -> bytes:
        if self.closed:
            raise TransportError("Mock transport is closed")
        if not self._replies:
            raise TransportTimeout("No mock reply is queued")
        reply = self._replies.popleft()
        if isinstance(reply, Exception):
            raise reply
        data = reply.encode("ascii") if isinstance(reply, str) else bytes(reply)
        if terminator not in data:
            raise TransportTimeout(
                f"Mock reply did not contain terminator {terminator!r}"
            )
        return data

    def queue_reply(self, reply: Reply) -> None:
        self._replies.append(reply)

    @property
    def pending_replies(self) -> int:
        return len(self._replies)

    def close(self) -> None:
        self.closed = True


class ReplayTransport(MockTransport):
    """Load a simple JSON session containing ordered command/reply pairs."""

    def __init__(self, session_path: str | Path):
        path = Path(session_path)
        try:
            session = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot load replay session {path}: {exc}") from exc
        if not isinstance(session, list):
            raise ValueError("Replay session must be a JSON array")
        replies: list[str] = []
        self.expected_commands: deque[str] = deque()
        for index, item in enumerate(session):
            if not isinstance(item, dict) or not isinstance(item.get("command"), str) or not isinstance(item.get("response"), str):
                raise ValueError(f"Invalid replay entry at index {index}")
            self.expected_commands.append(item["command"].strip().upper())
            replies.append(item["response"])
        super().__init__(replies)

    def write(self, data: bytes) -> None:
        super().write(data)
        actual = data.decode("ascii", errors="replace").strip().upper()
        if not self.expected_commands:
            raise TransportError(f"Unexpected command during replay: {actual}")
        expected = self.expected_commands.popleft()
        if actual != expected:
            raise TransportError(
                f"Replay command mismatch: expected {expected!r}, received {actual!r}"
            )
