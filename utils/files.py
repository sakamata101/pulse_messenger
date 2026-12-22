from __future__ import annotations

import base64
import mimetypes
import re
from pathlib import Path

from ..config import DOWNLOAD_DIR_NAME, MAX_FILE_SIZE


def downloads_dir() -> Path:
    path = Path.home() / DOWNLOAD_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def sanitize_filename(name: str) -> str:
    cleaned = Path(name or "file").name
    cleaned = re.sub(r"[\\/:*?\"<>|]", "_", cleaned).strip(" .")
    return cleaned or "file"


def unique_download_path(name: str) -> Path:
    target_dir = downloads_dir()
    safe_name = sanitize_filename(name)
    target = target_dir / safe_name
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    index = 1
    while True:
        candidate = target_dir / f"{stem} ({index}){suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def format_size(size: int) -> str:
    value = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def encode_chunk(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def decode_chunk(data: str) -> bytes:
    return base64.b64decode(data.encode("ascii"), validate=True)


def guess_mime(path: str) -> str:
    mime, _ = mimetypes.guess_type(path)
    return mime or "application/octet-stream"
