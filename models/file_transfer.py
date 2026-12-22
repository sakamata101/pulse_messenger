from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class FileTransfer:
    """State for one outgoing or incoming LAN file transfer."""

    file_id: str
    conversation_id: str
    name: str
    size: int
    direction: str
    group_id: str | None = None
    peer_id: str | None = None
    status: str = "pending"
    progress: int = 0
    total_chunks: int = 0
    temp_path: str | None = None
    received_path: str | None = None
    expected_members: set[str] = field(default_factory=set)
    acks: set[str] = field(default_factory=set)
    ack_results: dict[str, str] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
