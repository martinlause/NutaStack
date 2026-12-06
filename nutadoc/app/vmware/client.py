"""Async vCenter REST client (vSphere Automation API) -- read-only.

Two REST dialects exist and both are handled here, so older vCenters still work:

* modern (vCenter 7.0 U2+): ``POST /api/session`` -> token as a bare JSON string,
  payloads are plain JSON (``/api/...``)
* legacy (vCenter 6.5 - 7.0 U1): ``POST /rest/com/vmware/cis/session`` -> ``{"value": token}``,
  every payload is wrapped in ``{"value": ...}`` (``/rest/...``)

``get()`` takes a modern-style path (``/vcenter/vm``) and picks the dialect prefix;
legacy envelopes are unwrapped, so collectors see the same shape either way.
Only GETs are retried (429/503, bounded backoff) -- nothing here ever writes to vCenter
except creating and deleting its own API session.

ASSUMPTION: endpoint paths and response shapes are written from the vSphere Automation
API reference and have NOT yet been checked against a real vCenter (see
docs/vmware-api-notes.md). Collectors read defensively for that reason.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.vmware.errors import (
    VmwareAuthError,
    VmwareNetworkError,
    VmwareNotFoundError,
    VmwarePermissionError,
    VmwareResponseError,
)

_DEFAULT_TIMEOUT = 30.0
_SESSION_HEADER = "vmware-api-session-id"
_MAX_RETRIES = 3
_RETRY_STATUSES = (429, 503)


@dataclass(frozen=True)
class VmwareCredentials:
    host: str  # hostname or IP, optionally with ":port"; no scheme
    username: str
    password: str
    verify_ssl: bool = False


@dataclass
class VmwareSession:
    """Result of a successful connect()."""

    used_host: str
    api_style: str  # "modern" | "legacy"
    version: str = "unbekannt"
    build: str = ""
    product: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class VmwareClient:
    def __init__(
        self,
        credentials: VmwareCredentials,
        *,
        timeout: float = _DEFAULT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._credentials = credentials
        self._timeout = timeout
        self._client = httpx.AsyncClient(
            verify=credentials.verify_ssl, timeout=timeout, transport=transport
        )
        self._token: str | None = None
        self.api_style = "modern"
        self.base_url: str | None = None  # set by connect()

    @property
    def credentials(self) -> VmwareCredentials:
        """Needed by the optional SOAP collector, which opens its own pyVmomi session."""
        return self._credentials

    async def aclose(self) -> None:
        """Close the vCenter API session (best effort) and the HTTP client."""
        if self._token is not None and self.base_url is not None:
            path = "/api/session" if self.api_style == "modern" else "/rest/com/vmware/cis/session"
            try:
                await self._client.request(
                    "DELETE", f"{self.base_url}{path}", headers={_SESSION_HEADER: self._token}
                )
            except httpx.HTTPError:
                pass  # session expires on its own; never fail a shutdown over it
            self._token = None
        await self._client.aclose()

    # -- low level -----------------------------------------------------------------

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            return await self._client.request(method, url, **kwargs)
        except httpx.ConnectError as exc:
            raise VmwareNetworkError(
                f"Verbindung zum vCenter ({self._credentials.host}) fehlgeschlagen."
            ) from exc
        except httpx.TimeoutException as exc:
            raise VmwareNetworkError(
                f"Zeitüberschreitung beim vCenter ({self._credentials.host}, "
                f"keine Antwort nach {self._timeout:.0f}s)."
            ) from exc

    @staticmethod
    def _raise_for_status(resp: httpx.Response, *, context: str) -> None:
        if resp.status_code == 401:
            raise VmwareAuthError("Das vCenter hat die Zugangsdaten abgelehnt.")
        if resp.status_code == 403:
            raise VmwarePermissionError(
                f"Zugriff verweigert bei {context} -- reicht der Read-only-User nicht aus?"
            )
        if resp.status_code in (404, 501):
            raise VmwareNotFoundError(f"{context} ist auf diesem vCenter nicht verfügbar.")
        if resp.status_code >= 400:
            raise VmwareResponseError(
                f"vCenter antwortete bei {context} mit Status {resp.status_code}.",
                resp.status_code,
            )

    # -- connect -------------------------------------------------------------------

    async def connect(self) -> VmwareSession:
        """Log in (modern dialect first, legacy as fallback) and read the vCenter version."""
        host = self._credentials.host
        base = f"https://{host}"
        auth = (self._credentials.username, self._credentials.password)

        resp = await self._request("POST", f"{base}/api/session", auth=auth)
        if resp.status_code in (404, 405, 501):
            resp = await self._request("POST", f"{base}/rest/com/vmware/cis/session", auth=auth)
            self.api_style = "legacy"
        self._raise_for_status(resp, context="Anmeldung")

        token = resp.json()
        if isinstance(token, dict):
            token = token.get("value")
        if not isinstance(token, str) or not token:
            raise VmwareResponseError("vCenter lieferte kein Session-Token.", resp.status_code)
        self._token = token
        self._client.headers[_SESSION_HEADER] = token
        self.base_url = base

        session = VmwareSession(used_host=host, api_style=self.api_style)
        try:
            version = await self.get("/appliance/system/version")
        except (VmwareNotFoundError, VmwarePermissionError):
            return session  # vCenter for Windows / restricted user: version stays unknown
        if isinstance(version, dict):
            session.version = str(version.get("version") or "unbekannt")
            session.build = str(version.get("build") or "")
            session.product = str(version.get("product") or "")
            session.extra = version
        return session

    # -- reads ---------------------------------------------------------------------

    def _url(self, path: str) -> str:
        if self.base_url is None:
            raise VmwareNetworkError("Abruf vor erfolgreichem connect().")
        prefix = "/api" if self.api_style == "modern" else "/rest"
        return f"{self.base_url}{prefix}{path}"

    def filter_params(self, **filters: str) -> dict[str, str]:
        """Query parameters for a list filter: ``clusters=x`` (modern) / ``filter.clusters=x``
        (legacy). Pass the modern name; the legacy prefix is added here."""
        prefix = "" if self.api_style == "modern" else "filter."
        return {f"{prefix}{name}": value for name, value in filters.items()}

    async def get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        """GET a modern-style path (``/vcenter/vm``); returns the unwrapped JSON body."""
        resp: httpx.Response | None = None
        for attempt in range(_MAX_RETRIES + 1):
            resp = await self._request("GET", self._url(path), params=params)
            if resp.status_code not in _RETRY_STATUSES or attempt == _MAX_RETRIES:
                break
            retry_after = resp.headers.get("Retry-After")
            await asyncio.sleep(
                float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
            )
        assert resp is not None
        self._raise_for_status(resp, context=f"Abruf {path}")
        if not resp.content:
            return None
        body = resp.json()
        if self.api_style == "legacy" and isinstance(body, dict) and "value" in body:
            return body["value"]
        return body
