from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..config import DEVICE_TIMEOUT_SECONDS


@dataclass(slots=True)
class Device:
    """A remote Pulse instance discovered on the local network."""

    device_id: str
    username: str
    hostname: str
    ip: str
    port: int
    last_seen: float = field(default_factory=time.time)

    @property
    def display_name(self) -> str:
        """Return the best human-readable name for this device."""
        return self.username or self.hostname or "Unknown device"

    @property
    def online(self) -> bool:
        """Return True while the last heartbeat is within the timeout."""
        return (time.time() - self.last_seen) <= DEVICE_TIMEOUT_SECONDS

    def touch(self) -> None:
        """Refresh the heartbeat timestamp."""
        self.last_seen = time.time()

    @classmethod
    def from_payload(cls, payload: dict) -> "Device":
        """Create a Device from a decoded heartbeat payload."""
        return cls(
            device_id=str(payload.get("device_id", "")),
            username=str(payload.get("username", "")),
            hostname=str(payload.get("hostname", "")),
            ip=str(payload.get("ip", "")),
            port=int(payload.get("port", 0)),
        )