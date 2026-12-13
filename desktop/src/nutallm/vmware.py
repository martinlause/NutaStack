"""Kurzlebiger, benutzerspezifischer vCenter-REST-Client.

Kennwörter und Session-Token bleiben im Speicher und werden weder geloggt noch
an das Modell ausgegeben. Unterstützt die moderne vSphere-API sowie den
Legacy-REST-Pfad älterer vCenter-Versionen.
"""

from __future__ import annotations

from typing import Any

import httpx

from .tools import ToolError


class VmwareClient:
    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        verify_tls: bool = False,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.host = host
        self.username = username
        self._password = password
        self.verify_tls = verify_tls
        self._http = httpx.AsyncClient(verify=verify_tls, timeout=30, transport=transport)
        self._token: str | None = None
        self.legacy = False
        self.version = "unbekannt"

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return await self._http.request(method, f"https://{self.host}{path}", **kwargs)
        except httpx.TimeoutException as exc:
            raise ToolError(f"Zeitüberschreitung beim vCenter {self.host}.") from exc
        except httpx.HTTPError as exc:
            raise ToolError(
                f"Verbindung zum vCenter {self.host} fehlgeschlagen ({type(exc).__name__})."
            ) from exc

    @staticmethod
    def _check(response: httpx.Response, path: str) -> None:
        if response.status_code == 401:
            raise ToolError("Das vCenter hat die Zugangsdaten abgelehnt oder die Sitzung ist abgelaufen.")
        if response.status_code == 403:
            raise ToolError(f"vCenter verweigert den Zugriff auf {path}; Berechtigungen prüfen.")
        if response.status_code == 404:
            raise ToolError(f"vCenter-Endpunkt nicht verfügbar: {path}.")
        if response.status_code >= 400:
            detail = ""
            try:
                detail = str(response.json().get("messages", ""))[:240]
            except (ValueError, AttributeError):
                pass
            raise ToolError(f"vCenter-Fehler {response.status_code} bei {path}. {detail}".strip())

    async def connect(self) -> None:
        auth = (self.username, self._password)
        response = await self._request("POST", "/api/session", auth=auth)
        if response.status_code in (404, 405, 501):
            response = await self._request("POST", "/rest/com/vmware/cis/session", auth=auth)
            self.legacy = True
        self._check(response, "Anmeldung")
        token = response.json()
        if isinstance(token, dict):
            token = token.get("value")
        if not isinstance(token, str) or not token:
            raise ToolError("vCenter hat kein gültiges Sitzungstoken geliefert.")
        self._token = token
        self._http.headers["vmware-api-session-id"] = token
        try:
            version = await self.get("/appliance/system/version")
            if isinstance(version, dict):
                self.version = str(version.get("version") or "unbekannt")
        except ToolError:
            # Eingeschränkte Konten sowie vCenter für Windows dürfen die Appliance-API nicht sehen.
            pass
        # Der für die Kernfunktion erforderliche Lesezugriff wird beim Verbinden geprüft.
        await self.get("/vcenter/vm")

    def _path(self, path: str) -> str:
        prefix = "/rest" if self.legacy else "/api"
        return prefix + path

    async def get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        response = await self._request("GET", self._path(path), params=params)
        self._check(response, path)
        if not response.content:
            return None
        result = response.json()
        return (
            result.get("value") if self.legacy and isinstance(result, dict) and "value" in result else result
        )

    async def post(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        response = await self._request("POST", self._path(path), params=params)
        self._check(response, path)
        return response.json() if response.content else None

    async def patch(self, path: str, payload: dict[str, Any]) -> Any:
        response = await self._request("PATCH", self._path(path), json=payload)
        self._check(response, path)
        return response.json() if response.content else None

    async def aclose(self) -> None:
        if self._token:
            path = "/rest/com/vmware/cis/session" if self.legacy else "/api/session"
            try:
                await self._request("DELETE", path)
            except ToolError:
                pass
            self._token = None
        await self._http.aclose()
