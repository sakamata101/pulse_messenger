from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

@dataclass(slots=True)
class Message:
    contact_id: str
    content: str
    outgoing: bool
    timestamp: float = field(default_factory=time.time)
    msg_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    delivered: bool=False
    read: bool=False
    failed: bool=False

    def payload(self, sender_id: str) -> dict:
        return {
            'type': 'message',
            'msg_id': self.msg_id,
            'from_id': sender_id,
            'content': self.content,
            'timestamp': self.timestamp,
        }