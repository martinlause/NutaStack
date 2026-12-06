"""In-memory vCenter session store -- the VMware twin of app.prism.session.

Same rules: credentials live only in RAM behind an opaque id (signed cookie or the
X-NutaDoc-Session header of the file:// standalone page), idle sessions expire after the
TTL, closing a session also logs out of the vCenter API session.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from app.vmware.client import VmwareClient

SESSION_COOKIE_KEY = "vmware_session_id"


@dataclass
class VmwareSessionEntry:
    client: VmwareClient
    version: str
    clusters: list[dict[str, Any]] = field(default_factory=list)
    expires_at: float = 0.0


class VmwareSessionStore:
    def __init__(self, ttl_seconds: float) -> None:
        self._ttl_seconds = ttl_seconds
        self._entries: dict[str, VmwareSessionEntry] = {}

    def create(self, client: VmwareClient, version: str, clusters: list[dict[str, Any]]) -> str:
        session_id = secrets.token_urlsafe(32)
        self._entries[session_id] = VmwareSessionEntry(
            client=client,
            version=version,
            clusters=clusters,
            expires_at=time.monotonic() + self._ttl_seconds,
        )
        return session_id

    def get(self, session_id: str) -> VmwareSessionEntry | None:
        entry = self._entries.get(session_id)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            del self._entries[session_id]
            return None
        entry.expires_at = time.monotonic() + self._ttl_seconds
        return entry

    async def remove(self, session_id: str) -> None:
        entry = self._entries.pop(session_id, None)
        if entry is not None:
            await entry.client.aclose()

    def __len__(self) -> int:
        return len(self._entries)
