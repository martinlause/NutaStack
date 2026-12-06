"""Error types for the NutaFlow integration -- Phase 3b (see docs/phasenplan.md)."""

from __future__ import annotations


class NutaFlowError(Exception):
    """Base class for all NutaFlow-integration errors."""


class NutaFlowAuthError(NutaFlowError):
    """NutaFlow rejected the forwarded user (HTTP 401) -- shouldn't normally happen
    since NutaDoc only forwards a header the shared ingress already set."""


class NutaFlowNotFoundError(NutaFlowError):
    """The requested project doesn't exist (HTTP 404)."""


class NutaFlowNetworkError(NutaFlowError):
    """NutaFlow's internal service was unreachable or timed out."""


class NutaFlowResponseError(NutaFlowError):
    """NutaFlow responded, but with an unexpected status code."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code
