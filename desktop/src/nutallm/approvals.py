"""Freigaben für ändernde Aktionen. Jede Aktion braucht eine eigene, ausdrückliche Entscheidung des Benutzers, der
sie im Chat ausgelöst hat; es gibt kein "immer erlauben". Offene Freigaben leben nur im Arbeitsspeicher und verfallen
mit der Verbindung oder nach dem Zeitlimit."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any

from .tools import ToolError


@dataclass
class Approval:
    id: str
    user: str
    tool: str
    arguments: dict[str, Any]
    preview: str
    audit_id: int
    future: asyncio.Future = field(default_factory=lambda: asyncio.get_running_loop().create_future())


class ApprovalBroker:
    def __init__(self, timeout_seconds: float = 600.0, max_pending_per_user: int = 3) -> None:
        self.timeout = timeout_seconds
        self.max_pending = max_pending_per_user
        self._pending: dict[str, Approval] = {}

    def create(self, user: str, tool: str, arguments: dict, preview: str, audit_id: int) -> Approval:
        if sum(1 for a in self._pending.values() if a.user == user) >= self.max_pending:
            raise ToolError(
                "Es warten schon mehrere Freigaben auf deine Entscheidung. Erst diese bestätigen oder ablehnen."
            )
        a = Approval(uuid.uuid4().hex, user, tool, arguments, preview, audit_id)
        self._pending[a.id] = a
        return a

    def decide(self, user: str, approval_id: str, approve: bool) -> bool:
        """True, wenn die Entscheidung angenommen wurde. Nur der auslösende Benutzer darf entscheiden."""
        a = self._pending.get(approval_id)
        if a is None or a.user != user or a.future.done():
            return False
        a.future.set_result(approve)
        return True

    def drop(self, approval_id: str) -> None:
        self._pending.pop(approval_id, None)

    def pending_for(self, user: str) -> list[str]:
        return [a.id for a in self._pending.values() if a.user == user and not a.future.done()]
