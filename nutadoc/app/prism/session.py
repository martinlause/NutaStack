"""In-memory Prism Central session store, keyed by an opaque id living in a signed
cookie -- the credentials themselves never reach the frontend/browser, only this id
does (see Phase 1: "Credentials leben in einer Server-Session mit TTL, nicht im
Frontend" and the architecture guardrail "Credentials nur im RAM. Nie auf Platte,
nie im Snapshot, nie im Log.").

Idle for longer than the TTL and the session is gone -- the browser has to
reconnect and re-enter credentials. Not shared across processes/replicas by
design, consistent with "Kein State in einer DB als Voraussetzung": a `server`-mode
deployment with more than one replica needs sticky sessions (see Phase 8 packaging),
the same limitation NutaSwap already carries for its own per-user session cookies.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from app.prism.client import PrismClient

# Shared by app/api/prism.py and app/api/collection.py -- one browser session's
# Prism connection is looked up under this cookie key from both routers.
SESSION_COOKIE_KEY = "prism_session_id"


@dataclass
class PrismSessionEntry:
    client: PrismClient
    pc_version: str
    clusters: list[dict[str, Any]] = field(default_factory=list)
    expires_at: float = 0.0


class PrismSessionStore:
    """Not safe for use from multiple event loops/threads -- fine here, FastAPI runs
    one event loop per worker process and this store is only ever touched from
    request handlers on that loop."""

    def __init__(self, ttl_seconds: float) -> None:
        self._ttl_seconds = ttl_seconds
        self._entries: dict[str, PrismSessionEntry] = {}

    def create(self, client: PrismClient, pc_version: str, clusters: list[dict[str, Any]]) -> str:
        session_id = secrets.token_urlsafe(32)
        self._entries[session_id] = PrismSessionEntry(
            client=client,
            pc_version=pc_version,
            clusters=clusters,
            expires_at=time.monotonic() + self._ttl_seconds,
        )
        return session_id

    def get(self, session_id: str) -> PrismSessionEntry | None:
        entry = self._entries.get(session_id)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            del self._entries[session_id]
            return None
        entry.expires_at = time.monotonic() + self._ttl_seconds  # touch: refresh TTL on access
        return entry

    async def remove(self, session_id: str) -> None:
        entry = self._entries.pop(session_id, None)
        if entry is not None:
            await entry.client.aclose()

    def __len__(self) -> int:
        return len(self._entries)
