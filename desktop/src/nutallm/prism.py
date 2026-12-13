"""Schlanker Prism-Central-Client (v3-API, nur Lesezugriffe) mit verständlichen Fehlern."""

from __future__ import annotations

import ipaddress
import ssl
from typing import Any
from urllib.parse import urlencode

import httpx

from .config import Settings
from .tools import ToolError


class PrismClient:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
        *,
        host: str | None = None,
        user: str | None = None,
        password: str | None = None,
        api_key: str | None = None,
        verify_tls: bool | None = None,
    ) -> None:
        """Ohne Overrides: der in der Konfiguration eingestellte Standard-Cluster. Mit Overrides: ein vom Benutzer verbundener."""
        self.host = host or settings.prism_host
        key = (
            settings.prism_api_key.get_secret_value() if api_key is None and host is None else (api_key or "")
        )
        self._uses_api_key = bool(key)
        self._mcp_auth = (
            {"PC_HOST": self.host, "PC_API_KEY": key}
            if key
            else {
                "PC_HOST": self.host,
                "PC_USERNAME": user if user is not None else settings.prism_user,
                "PC_PASSWORD": password
                if password is not None
                else settings.prism_password.get_secret_value(),
            }
        )
        verify = settings.prism_verify_tls if verify_tls is None else verify_tls
        self._mcp_auth["PC_INSECURE"] = "false" if verify else "true"
        if verify and settings.prism_ca_file:
            self._mcp_auth["SSL_CERT_FILE"] = settings.prism_ca_file
        if verify and settings.prism_ca_file:
            verify = ssl.create_default_context(cafile=settings.prism_ca_file)
        self._client = httpx.AsyncClient(
            base_url=f"https://{self.host}:9440" if ":" not in self.host else f"https://{self.host}",
            auth=None
            if key
            else (
                user if user is not None else settings.prism_user,
                password if password is not None else settings.prism_password.get_secret_value(),
            ),
            verify=verify,
            transport=transport,
            timeout=httpx.Timeout(settings.prism_timeout_seconds, connect=10.0),
            headers={"Accept": "application/json", **({"X-ntnx-api-key": key} if key else {})},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, path: str, body: dict | None = None) -> dict[str, Any]:
        try:
            r = await self._client.request(method, path, json=body)
        except httpx.ConnectError as exc:
            raise ToolError(
                f"Prism Central ({self.host}) ist nicht erreichbar ({exc}). Netz/VPN oder Adresse prüfen."
            ) from exc
        except httpx.TimeoutException as exc:
            raise ToolError(f"Prism Central ({self.host}) antwortet nicht rechtzeitig.") from exc
        except httpx.HTTPError as exc:
            raise ToolError(f"Verbindung zu Prism Central abgebrochen ({type(exc).__name__}).") from exc
        if r.status_code == 401:
            raise ToolError(
                "Prism Central lehnt Benutzername/Passwort ab oder der API-Schlüssel ist ungültig (HTTP 401)."
            )
        if r.status_code == 403:
            raise ToolError(
                "Dem Benutzer fehlt das Recht für diese Abfrage (HTTP 403). Er braucht mindestens eine Lese-/Viewer-Rolle."
            )
        if r.status_code >= 400:
            raise ToolError(f"Prism Central meldet HTTP {r.status_code} bei {path}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError as exc:
            raise ToolError("Prism Central hat keine gültige JSON-Antwort geliefert.") from exc

    async def _call_cluster(self, host: str, path: str) -> dict[str, Any]:
        """Read-only Prism Element request, restricted to private cluster VIPs discovered via PC."""
        if self._uses_api_key:
            raise ToolError(
                "Prism-Element-Abfrage mit Prism-Central-API-Schlüssel nicht verfügbar; getrennten Zugang verwenden."
            )
        try:
            ip = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ToolError("Prism-Element-Ziel ist keine gültige IP-Adresse.") from exc
        if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
            raise ToolError("Prism-Element-Zugriff ist nur zu privaten Cluster-VIPs erlaubt.")
        url = f"https://{ip}:9440/PrismGateway/services/rest/{path.lstrip('/')}"
        try:
            response = await self._client.get(url)
        except httpx.ConnectError as exc:
            raise ToolError(f"Prism Element ({ip}) ist nicht erreichbar ({type(exc).__name__}).") from exc
        except httpx.HTTPError as exc:
            raise ToolError(
                f"Prism-Element-Verbindung zu {ip} fehlgeschlagen ({type(exc).__name__})."
            ) from exc
        if response.status_code == 401:
            raise ToolError(f"Prism Element {ip} lehnt die Prism-Zugangsdaten ab (HTTP 401).")
        if response.status_code == 403:
            raise ToolError(f"Für Prism Element {ip} fehlen Leserechte (HTTP 403).")
        if response.status_code >= 400:
            raise ToolError(f"Prism Element {ip} meldet HTTP {response.status_code} bei {path}.")
        try:
            return response.json()
        except ValueError as exc:
            raise ToolError(f"Prism Element {ip} hat ungültiges JSON geliefert.") from exc

    async def v2_list_at(self, host: str, resource: str, *, length: int = 100) -> list[dict[str, Any]]:
        """Read paginated v2 data from one Prism Element VIP."""
        count = max(1, min(int(length), 100))
        items: list[dict[str, Any]] = []
        offset = 0
        while len(items) < count:
            page_count = min(100, count - len(items))
            query = urlencode({"count": page_count, "offset": offset})
            data = await self._call_cluster(host, f"v2.0/{resource.lstrip('/')}?{query}")
            page = data.get("entities") or []
            items.extend(page[:page_count])
            if len(page) < page_count:
                break
            offset += page_count
        return items

    async def v1_list_at(self, host: str, resource: str, *, length: int = 100) -> list[dict[str, Any]]:
        """Read paginated v1 data from one Prism Element VIP."""
        count = max(1, min(int(length), 100))
        query = urlencode({"count": count, "page": 1})
        data = await self._call_cluster(host, f"v1/{resource.lstrip('/')}?{query}")
        return data.get("entities", [])[:count]

    async def list(
        self,
        kind: str,
        *,
        length: int = 100,
        filter: str | None = None,
        sort: str | None = None,
        offset: int = 0,
    ) -> list[dict]:
        """Eine Seite einer v3-Liste (kind: vm, host, cluster, subnet, image, alert, task)."""
        body: dict[str, Any] = {"kind": kind, "length": length}
        if offset:
            body["offset"] = offset
        if filter:
            body["filter"] = filter
        if sort:
            body["sort_attribute"], body["sort_order"] = sort, "DESCENDING"
        data = await self._call("POST", f"/api/nutanix/v3/{kind}s/list", body)
        return data.get("entities", [])

    async def get(self, kind: str, uuid: str) -> dict:
        return await self._call("GET", f"/api/nutanix/v3/{kind}s/{uuid}")

    async def list_all(
        self, kind: str, *, length: int = 500, filter: str | None = None, sort: str | None = None
    ) -> list[dict]:
        """Read every v3 page; fail rather than present a partial inventory as complete."""
        result: list[dict] = []
        for page_number in range(200):
            body: dict[str, Any] = {"kind": kind, "length": length, "offset": len(result)}
            if filter:
                body["filter"] = filter
            if sort:
                body["sort_attribute"], body["sort_order"] = sort, "DESCENDING"
            response = await self._call("POST", f"/api/nutanix/v3/{kind}s/list", body)
            page = response.get("entities") or []
            if page_number and page and page == result[-len(page) :]:
                raise ToolError("Prism liefert wiederholt dieselbe Seite; das Ergebnis wäre unvollständig.")
            result.extend(page)
            total = (response.get("metadata") or {}).get("total_matches")
            if isinstance(total, int) and len(result) < total:
                if not page:
                    raise ToolError(
                        "Prism meldet weitere Einträge, liefert aber keine Seite; Ergebnis unvollständig."
                    )
                continue
            if isinstance(total, int) or len(page) < length:
                return result
        raise ToolError("Prism-Abfrage überschreitet die Sicherheitsgrenze; Ergebnis wäre unvollständig.")

    async def create(self, kind: str, body: dict) -> dict:
        return await self._call("POST", f"/api/nutanix/v3/{kind}s", body)

    async def put(self, kind: str, uuid: str, body: dict) -> dict:
        return await self._call("PUT", f"/api/nutanix/v3/{kind}s/{uuid}", body)

    async def delete(self, kind: str, uuid: str) -> dict:
        return await self._call("DELETE", f"/api/nutanix/v3/{kind}s/{uuid}")

    async def groups(self, body: dict) -> dict:
        return await self._call("POST", "/api/nutanix/v3/groups", body)

    async def v4_list(
        self, namespace: str, version: str, resource: str, *, limit: int = 100
    ) -> dict[str, Any]:
        """Read all v4 pages. The caller's limit is the page size, not a silent total cap."""
        items: list[Any] = []
        response: dict[str, Any] = {}
        for page_number in range(1000):
            response = await self._call(
                "GET",
                f"/api/{namespace}/{version}/{resource}?{urlencode({'$page': page_number, '$limit': limit})}",
            )
            page = response.get("data", [])
            if not isinstance(page, list):
                raise ToolError("Prism lieferte ein unerwartetes Listenformat; Ergebnis wäre unvollständig.")
            if page_number and page and page == items[-len(page) :]:
                raise ToolError("Prism liefert wiederholt dieselbe Seite; das Ergebnis wäre unvollständig.")
            items.extend(page)
            total = (response.get("metadata") or {}).get("totalAvailableResults")
            if isinstance(total, int) and len(items) < total:
                if not page:
                    raise ToolError(
                        "Prism meldet weitere Einträge, liefert aber keine Seite; Ergebnis unvollständig."
                    )
                continue
            if isinstance(total, int):
                return {**response, "data": items}
            if len(page) < limit:
                return {**response, "data": items}
        raise ToolError("Prism-Abfrage überschreitet die Sicherheitsgrenze; Ergebnis wäre unvollständig.")

    async def v4_get(self, namespace: str, version: str, resource: str, ext_id: str) -> dict[str, Any]:
        return await self._call("GET", f"/api/{namespace}/{version}/{resource}/{ext_id}")

    async def v4_query(
        self, namespace: str, version: str, resource: str, params: dict[str, str]
    ) -> dict[str, Any]:
        return await self._call("GET", f"/api/{namespace}/{version}/{resource}?{urlencode(params)}")

    async def v2_get(self, resource: str) -> dict[str, Any]:
        """Read-only Prism Gateway v2 resource on the connected Prism Central."""
        path = resource.lstrip("/")
        return await self._call("GET", f"/PrismGateway/services/rest/v2.0/{path}")

    async def v2_list(self, resource: str, *, length: int = 100) -> list[dict[str, Any]]:
        """Paginated legacy Prism Gateway v2 list on Prism Central."""
        count = max(1, min(int(length), 100))
        items: list[dict[str, Any]] = []
        offset = 0
        while len(items) < count:
            page_count = min(100, count - len(items))
            path = resource.lstrip("/")
            data = await self._call(
                "GET",
                f"/PrismGateway/services/rest/v2.0/{path}?{urlencode({'count': page_count, 'offset': offset})}",
            )
            page = data.get("entities") or []
            items.extend(page[:page_count])
            if len(page) < page_count:
                break
            offset += page_count
        return items
