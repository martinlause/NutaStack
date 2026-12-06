"""Prism Central/Element error types, ported from NutaFlow's live-tested Prism
Central import logic (see docs/phasenplan.md Phase 1: "wird portiert ... Was dort
schon gelöst ist -- Auth, self-signed Certs, Retry, Fehlerbehandlung").

Callers should catch `PrismError` and translate it into an HTTP response -- never
let a raw httpx exception or an undecoded status code reach an API caller (see
Phase 1 DoD: "ein falsches Passwort liefert eine verständliche Fehlermeldung statt
eines Stacktrace").
"""

from __future__ import annotations


class PrismError(Exception):
    """Base class for all Prism Central/Element connection errors."""


class PrismAuthError(PrismError):
    """Credentials were rejected (HTTP 401)."""


class PrismPermissionError(PrismError):
    """Credentials were accepted but lack permission for this call (HTTP 403) -- see
    architecture guardrail "Read-only-Rechte reichen aus. Wenn ein Call mehr braucht,
    fliegt er raus" (Phase 3); Phase 1 only needs the error type to exist."""


class PrismNotFoundError(PrismError):
    """The requested API/namespace doesn't exist on this Prism Central version
    (HTTP 404/501) -- e.g. a v4 namespace not yet present on an older PC."""


class PrismNetworkError(PrismError):
    """Host unreachable, connection refused, or timed out before Prism Central
    could even respond with a status code."""


class PrismResponseError(PrismError):
    """Prism Central responded, but with an unexpected status code."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code
