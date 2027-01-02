"""Schlanker Prism-Central-Client mit verständlichen Fehlern.

Listen kommen aus der API v4. Kann Prism Central sie nicht liefern, antwortet die alte API v3.
Änderungen laufen über v3. Werkzeuge, die etwas ändern, lesen deshalb mit `old=True` auch dort:
Vorschau und Änderung sollen dieselbe Sicht haben."""

from __future__ import annotations

import asyncio
import ipaddress
import ssl
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from . import prism_v4
from .config import Settings
from .tools import ToolError


_REMEMBER = 600  # Sekunden, die Version, Namen und fehlende v4-Bereiche gelten


class PrismError(ToolError):
    """Fehler mit HTTP-Status. `status` ist None, wenn Prism Central gar nicht erreichbar ist."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

    @property
    def old_api_may_help(self) -> bool:
        """Nicht bei 401: ein zweiter Versuch mit falschem Passwort kann das Konto sperren."""
        return self.status not in (None, 401, 429)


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
        self._versions: dict[str, tuple[float, str | None]] = {}
        self._version_lock = asyncio.Lock()
        self._names: dict[str, tuple[float, dict[str, Any]]] = {}
        self._without_v4: dict[str, float] = {}
        self.read_by: dict[str, str] = {}  # Art -> API, die zuletzt geantwortet hat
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
            raise PrismError(
                f"Prism Central ({self.host}) ist nicht erreichbar ({exc}). Netz/VPN oder Adresse prüfen."
            ) from exc
        except httpx.ConnectTimeout as exc:
            raise PrismError(f"Prism Central ({self.host}) ist nicht erreichbar (Zeitüberschreitung).") from exc
        except httpx.TimeoutException as exc:
            raise PrismError(f"Prism Central ({self.host}) antwortet nicht rechtzeitig.", 408) from exc
        except httpx.HTTPError as exc:
            raise PrismError(f"Verbindung zu Prism Central abgebrochen ({type(exc).__name__}).") from exc
        if r.status_code == 401:
            raise PrismError(
                "Prism Central lehnt Benutzername/Passwort ab oder der API-Schlüssel ist ungültig (HTTP 401).",
                401,
            )
        if r.status_code == 403:
            raise PrismError(
                "Dem Benutzer fehlt das Recht für diese Abfrage (HTTP 403). Er braucht mindestens eine Lese-/Viewer-Rolle.",
                403,
            )
        if r.status_code >= 400:
            raise PrismError(f"Prism Central meldet HTTP {r.status_code} bei {path}: {r.text[:200]}", r.status_code)
        try:
            found = r.json() if r.content or method != "DELETE" else {}
        except ValueError as exc:
            raise PrismError("Prism Central hat keine gültige JSON-Antwort geliefert.", 502) from exc
        if not isinstance(found, dict):
            raise PrismError("Prism Central hat eine unerwartete Antwort geliefert.", 502)
        return found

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

    async def v4_version(self, namespace: str, fallback: str = "v4.0") -> str:
        """Die v4-Version, die dieser Prism Central für den Bereich spricht, höchstens die geprüfte."""
        async with self._version_lock:
            seen, found = self._versions.get(namespace, (-_REMEMBER, None))
            if time.monotonic() - seen >= _REMEMBER:
                try:
                    found = (await self._call("OPTIONS", f"/api/{namespace}/unversioned/info")).get("data")
                except PrismError as exc:
                    if not exc.old_api_may_help:
                        raise
                    found = None
                self._versions[namespace] = (time.monotonic(), found)
        return prism_v4.pick_version(found, namespace, fallback)

    async def _names_of(self, what: str) -> dict[str, Any]:
        """UUID -> Name. Fehlt das Recht dafür, zeigen die Werkzeuge die UUID."""
        seen, found = self._names.get(what, (-_REMEMBER, {}))
        if time.monotonic() - seen < _REMEMBER:
            return found
        area, resource, name = {
            "host": ("clustermgmt", "config/hosts", lambda x: x.get("hostName")),
            "subnet": ("networking", "config/subnets", lambda x: x.get("name")),
            "category": ("prism", "config/categories", lambda x: (x.get("key"), x.get("value"))),
        }[what]
        try:
            rows = (await self.v4_list(area, "v4.0", resource))["data"]
            found = {x["extId"]: name(x) for x in rows if x.get("extId")}
        except PrismError as exc:
            if not exc.old_api_may_help:
                raise
            found = {}
        self._names[what] = (time.monotonic(), found)
        return found

    async def _list_v4(self, kind: str, filter: str | None, sort: str | None, most: int | None) -> list[dict]:
        area, resource, convert, order = prism_v4.KINDS[kind]
        params = {"$filter": prism_v4.FILTERS[filter], "$orderby": f"{order} desc" if sort and order else None}
        rows = (await self.v4_list(area, "v4.0", resource, params=params, most=most))["data"]
        names = {what: await self._names_of(what) for what in ("host", "subnet", "category")} if kind == "vm" and rows else {}
        found = [convert(row, names) for row in rows]
        if kind == "host":
            found += prism_v4.manager_hosts(await self._list_v4("cluster", None, None, None), found)
        return found

    async def _list(self, kind: str, filter: str | None, sort: str | None, most: int | None) -> list[dict] | None:
        """Über v4. None heißt: die alte API fragen."""
        if kind not in prism_v4.KINDS or filter not in prism_v4.FILTERS:
            return None
        if time.monotonic() - self._without_v4.get(kind, -_REMEMBER) < _REMEMBER:
            return None
        try:
            found = await self._list_v4(kind, filter, sort, most)
        except PrismError as exc:
            if not exc.old_api_may_help:
                raise
            if exc.status == 404:
                self._without_v4[kind] = time.monotonic()
            return None
        self.read_by[kind] = "v4"
        return found

    async def list(
        self,
        kind: str,
        *,
        length: int = 100,
        filter: str | None = None,
        sort: str | None = None,
        offset: int = 0,
        old: bool = False,
    ) -> list[dict]:
        """Höchstens `length` Einträge (kind: vm, host, cluster, subnet, image, alert, task), ab `offset` nur über v3."""
        if not old and not offset and (found := await self._list(kind, filter, sort, length)) is not None:
            return found
        body: dict[str, Any] = {"kind": kind, "length": length}
        if offset:
            body["offset"] = offset
        if filter:
            body["filter"] = filter
        if sort:
            body["sort_attribute"], body["sort_order"] = sort, "DESCENDING"
        data = await self._call("POST", f"/api/nutanix/v3/{self._plural(kind)}/list", body)
        if not old:
            self.read_by[kind] = "v3"
        return data.get("entities", [])

    @staticmethod
    def _plural(kind: str) -> str:
        return "categories" if kind == "category" else f"{kind}s"

    async def get(self, kind: str, uuid: str) -> dict:
        return await self._call("GET", f"/api/nutanix/v3/{kind}s/{uuid}")

    async def list_all(
        self, kind: str, *, length: int = 500, filter: str | None = None, sort: str | None = None, old: bool = False
    ) -> list[dict]:
        """Read every page; fail rather than present a partial inventory as complete."""
        if not old and (found := await self._list(kind, filter, sort, None)) is not None:
            return found
        result: list[dict] = []
        for page_number in range(200):
            body: dict[str, Any] = {"kind": kind, "length": length, "offset": len(result)}
            if filter:
                body["filter"] = filter
            if sort:
                body["sort_attribute"], body["sort_order"] = sort, "DESCENDING"
            response = await self._call("POST", f"/api/nutanix/v3/{self._plural(kind)}/list", body)
            if not old:
                self.read_by[kind] = "v3"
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
        self, namespace: str, version: str, resource: str, *, limit: int = 100,
        params: dict[str, str | None] | None = None, most: int | None = None,
    ) -> dict[str, Any]:
        """Read all v4 pages. `limit` is the page size, not a silent total cap; `most` is the total cap.

        `version` is what counts if Prism Central does not say which version it speaks."""
        version = await self.v4_version(namespace, version)
        extra = {k: x for k, x in (params or {}).items() if x}
        items: list[Any] = []
        response: dict[str, Any] = {}
        for page_number in range(1000):
            response = await self._call(
                "GET",
                f"/api/{namespace}/{version}/{resource}?{urlencode({'$page': page_number, '$limit': limit, **extra})}",
            )
            page = response.get("data") or []
            if not isinstance(page, list):
                raise PrismError("Prism lieferte ein unerwartetes Listenformat; Ergebnis wäre unvollständig.", 502)
            if page_number and page and page == items[-len(page) :]:
                raise ToolError("Prism liefert wiederholt dieselbe Seite; das Ergebnis wäre unvollständig.")
            items.extend(page)
            if most is not None and len(items) >= most:
                return {**response, "data": items[:most]}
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
        version = await self.v4_version(namespace, version)
        return await self._call("GET", f"/api/{namespace}/{version}/{resource}/{ext_id}")

    async def v4_query(
        self, namespace: str, version: str, resource: str, params: dict[str, str]
    ) -> dict[str, Any]:
        version = await self.v4_version(namespace, version)
        return await self._call("GET", f"/api/{namespace}/{version}/{resource}?{urlencode(params)}")

    async def v1_get(self, resource: str) -> dict[str, Any]:
        """Read-only Prism Gateway v1 resource on the connected Prism Central."""
        return await self._call("GET", f"/PrismGateway/services/rest/v1/{resource.lstrip('/')}")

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
