"""In-memory session handling for suppliers."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Optional

from .config import _normalize_phone


@dataclass
class SessionData:
    object_name: str
    expires_at: float


class SessionStore:
    """Stores supplier sessions with TTL semantics."""

    def __init__(self, ttl_seconds: int = 3600):
        self._ttl = ttl_seconds
        self._data: Dict[str, SessionData] = {}

    def set_object(self, phone: str, object_name: str) -> None:
        normalized = _normalize_phone(phone)
        self._data[normalized] = SessionData(
            object_name=object_name,
            expires_at=time.time() + self._ttl,
        )

    def get_object(self, phone: str) -> Optional[str]:
        normalized = _normalize_phone(phone)
        entry = self._data.get(normalized)
        if not entry:
            return None
        if entry.expires_at < time.time():
            self._data.pop(normalized, None)
            return None
        return entry.object_name

    def clear(self, phone: str) -> None:
        self._data.pop(_normalize_phone(phone), None)

    def clear_all(self) -> None:
        self._data.clear()

    def clear_expired(self) -> None:
        now = time.time()
        expired = [phone for phone, entry in self._data.items() if entry.expires_at < now]
        for phone in expired:
            self._data.pop(phone, None)


__all__ = ["SessionStore"]
