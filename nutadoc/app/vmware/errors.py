"""vCenter connection error types -- the VMware counterpart of app.prism.errors.

Callers catch `VmwareError` and translate it into an HTTP response / CLI message;
a raw httpx exception or undecoded status code must never reach them.
"""

from __future__ import annotations


class VmwareError(Exception):
    """Base class for all vCenter connection errors."""


class VmwareAuthError(VmwareError):
    """Credentials were rejected (HTTP 401)."""


class VmwarePermissionError(VmwareError):
    """Credentials were accepted but lack permission for this call (HTTP 403)."""


class VmwareNotFoundError(VmwareError):
    """The requested API or object does not exist on this vCenter version
    (HTTP 404/501) -- e.g. an endpoint introduced after the installed release."""


class VmwareNetworkError(VmwareError):
    """Host unreachable, connection refused, or timed out before vCenter answered."""


class VmwareResponseError(VmwareError):
    """vCenter responded, but with an unexpected status code."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code
