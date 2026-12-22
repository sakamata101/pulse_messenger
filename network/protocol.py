from __future__ import annotations

import json
import struct
from typing import Any

from ..config import MAX_TCP_FRAME_SIZE

class ProtocolError(ValueError):
    """Raised when a network payload or frame is malformed."""

def dumps(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", 
                                        ":")).encode("utf-8")


def loads(data: bytes) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("Invalid JSON payload") from exc
    if not isinstance(value, dict):
        raise ProtocolError("Payload must be a JSON object")
    return value

def encode_frame(payload: dict[str, Any]) -> bytes:
    body = dumps(payload)
    if len(body) > MAX_TCP_FRAME_SIZE:
        raise ProtocolError("Payload is too large")
    return struct.pack("!I", len(body)) + body


def read_exact(sock, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("Peer close the connection")
        chunks.append(chunk)
        remaining -=len(chunk)
    return b"".join(chunks)

def read_frame(sock) -> dict[str, Any]:
    header = read_exact(sock, 4)
    (length,) = struct.unpack("!I", header)
    if length <= 0 or length > MAX_TCP_FRAME_SIZE:
        raise ProtocolError(f"Invalid frame length: {length}")
    return loads(read_exact(sock, length))