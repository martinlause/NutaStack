"""Async Prism Central client -- ported from NutaFlow's live-tested Prism Central
import logic (see docs/phasenplan.md Phase 1: "Die bestehende PC-Anbindung aus
NutaFlow übernehmen und als eigenes Modul extrahieren"). Handles Basic Auth,
self-signed certs, HTTP 429 retry-with-backoff on the v4 API, multi-VIP host
fallback for scale-out PC, and translates raw httpx exceptions/status codes into
the clean error types in app.prism.errors.

Only read-only calls are made here -- see architecture guardrail "Schreibende
Operationen gegen Prism [sind] nicht im Scope" (Bewusst nicht im Scope, phasenplan.md).

The connection uses the v4 API. Whenever a v4 question is not answered, for whatever
reason, the same question goes to the older v3, v2 or v1 API (see app.prism.legacy), and
`fallbacks` keeps which resources were read that way.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.prism import legacy
from app.prism.errors import (
    PrismAuthError,
    PrismError,
    PrismNetworkError,
    PrismNotFoundError,
    PrismPermissionError,
    PrismResponseError,
)

_PORT = 9440
_DEFAULT_TIMEOUT = 20.0
_V4_PAGE_LIMIT = 50
_V4_MAX_PAGES = 500
_V3_PAGE_LENGTH = 250
_V2_PAGE_COUNT = 100
_V2_MAX_PAGES = 200
# Live gegen eine echte Prism Central beobachtet (siehe NutaFlow, main.py): mehrere
# v4-Aufrufe hintereinander können ein HTTP 429 auslösen -- kurzer Retry mit Backoff
# statt einen ganzen Collector-Lauf daran scheitern zu lassen.
_V4_MAX_RETRIES_429 = 3
# The newest minor version per namespace whose fields were checked against the
# official SDK (January 2027). A newer server still answers these versions.
_V4_KNOWN = {
    "aiops": 0, "clustermgmt": 4, "datapolicies": 3, "dataprotection": 4, "iam": 0,
    "licensing": 4, "monitoring": 3, "objects": 1, "prism": 4, "security": 2, "volumes": 3,
}


def _is_prism_central_entity(cluster_entity: dict[str, Any]) -> bool:
    """Prism Central registriert sich selbst als eigene "cluster"-Entität in
    /clusters/list -- stabiles Unterscheidungsmerkmal laut Nutanix-API: service_list
    enthält "PRISM_CENTRAL" (ported 1:1 from NutaFlow's main.py)."""
    resources = ((cluster_entity.get("status") or {}).get("resources")) or {}
    config = resources.get("config") or {}
    return "PRISM_CENTRAL" in (config.get("service_list") or [])


def cluster_summary(entity: dict[str, Any]) -> dict[str, Any]:
    """Extract the small subset of a v3 cluster entity the connect() DoD needs
    (uuid/name/AOS version) -- full cluster detail collection is Phase 3's job."""
    spec = entity.get("spec") or {}
    status_block = entity.get("status") or {}
    resources = status_block.get("resources") or {}
    config = resources.get("config") or {}
    nos = (config.get("software_map") or {}).get("NOS") or {}
    return {
        "uuid": (entity.get("metadata") or {}).get("uuid", ""),
        "name": spec.get("name") or status_block.get("name") or "",
        "aos_version": nos.get("version"),
    }


@dataclass(frozen=True)
class PrismCredentials:
    host: str  # may be a comma-separated list for scale-out PC with multiple VIPs
    username: str
    password: str
    verify_ssl: bool = False
    cvm_cli_username: str | None = None
    cvm_cli_password: str | None = None
    ndb_host: str | None = None  # Nutanix Database Service has its own server and login
    ndb_username: str | None = None
    ndb_password: str | None = None


@dataclass
class PrismSession:
    """Result of a successful connect() -- what app.api.prism needs to answer the
    connection-test endpoint and what app.prism.session stores per browser session."""

    pc_version: str
    clusters: list[dict[str, Any]] = field(default_factory=list)
    used_host: str = ""


class PrismClient:
    """One authenticated connection to a Prism Central instance. connect() tries
    each host in `credentials.host` in order and stays on the first one that
    responds -- ported from NutaFlow's multi-VIP scale-out PC fallback."""

    def __init__(
        self,
        credentials: PrismCredentials,
        *,
        timeout: float = _DEFAULT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._credentials = credentials
        self._auth = (credentials.username, credentials.password)
        self._timeout = timeout
        self._client = httpx.AsyncClient(
            verify=credentials.verify_ssl, timeout=timeout, transport=transport
        )
        self._versions: dict[str, asyncio.Future[str]] = {}
        self._v3_lists: dict[str, asyncio.Future[list[dict[str, Any]]]] = {}
        # Resource -> version of the old API that answered instead of v4.
        self.fallbacks: dict[str, str] = {}
        self.base_url: str | None = None  # set by connect(), e.g. "https://10.0.0.1:9440"

    async def aclose(self) -> None:
        await self._client.aclose()

    @property
    def hosts(self) -> list[str]:
        return [h.strip() for h in self._credentials.host.split(",") if h.strip()]

    @property
    def cvm_cli_credentials(self) -> tuple[str, str] | None:
        username = self._credentials.cvm_cli_username
        password = self._credentials.cvm_cli_password
        return (username, password) if username and password else None

    @property
    def credentials(self) -> PrismCredentials:
        return self._credentials

    async def _request(
        self, method: str, host: str, url_path: str, **kwargs: Any
    ) -> httpx.Response:
        url = f"https://{host}:{_PORT}{url_path}"
        try:
            return await self._client.request(method, url, auth=self._auth, **kwargs)
        except httpx.ConnectError as exc:
            raise PrismNetworkError(
                f"Verbindung zu Prism Central ({host}) fehlgeschlagen."
            ) from exc
        except httpx.TimeoutException as exc:
            raise PrismNetworkError(
                f"Zeitüberschreitung bei Prism Central ({host}, "
                f"keine Antwort nach {self._timeout:.0f}s)."
            ) from exc
        except httpx.TransportError as exc:
            raise PrismNetworkError(
                f"Die Verbindung zu Prism Central ({host}) wurde unterbrochen."
            ) from exc

    @staticmethod
    def _json(resp: httpx.Response, *, context: str) -> Any:
        """The body. A proxy or a service that is starting answers with a web page."""
        try:
            return resp.json()
        except ValueError as exc:
            raise PrismResponseError(
                f"Prism Central antwortete bei {context} nicht mit Daten.", resp.status_code
            ) from exc

    @staticmethod
    def _raise_for_status(resp: httpx.Response, *, context: str) -> None:
        if resp.status_code == 401:
            raise PrismAuthError("Prism Central hat die Zugangsdaten abgelehnt.")
        if resp.status_code == 403:
            raise PrismPermissionError(
                f"Zugriff verweigert bei {context} -- reicht der Read-only-User nicht aus?"
            )
        if resp.status_code in (404, 410, 501):
            raise PrismNotFoundError(f"{context} ist auf dieser Prism Central nicht verfügbar.")
        if resp.status_code >= 400:
            raise PrismResponseError(
                f"Prism Central antwortete bei {context} mit Status {resp.status_code}.",
                resp.status_code,
            )

    async def connect(self) -> PrismSession:
        """Validate credentials against the first reachable host and return the PC
        version plus the list of managed PE clusters (Prism Central's own
        self-entity is excluded).

        The v4 API is asked first. Only a Prism Central that does not know it is
        read through the older v3 and v2 calls.

        Only network-level failures (unreachable host, timeout) fall through to try
        the next host in the list -- an auth/permission/response error from a host
        that DID answer is raised immediately, since that's a real answer, not a
        reason to guess at another address.
        """
        last_network_error: PrismNetworkError | None = None
        for host in self.hosts:
            self.base_url = f"https://{host}:{_PORT}"
            try:
                return await self._connect_v4(host)
            except PrismAuthError:
                self.base_url = None
                raise
            except PrismError as v4_error:
                self.base_url = None
                if isinstance(v4_error, PrismNetworkError) and isinstance(
                    v4_error.__cause__, httpx.ConnectError | httpx.ConnectTimeout
                ):
                    last_network_error = v4_error  # nobody there, the old API is no help
                    continue
                try:
                    session = await self._connect_legacy(host)
                except PrismNetworkError as exc:
                    last_network_error = exc
                    continue
                except PrismNotFoundError:
                    if isinstance(v4_error, PrismNetworkError):
                        last_network_error = v4_error
                        continue
                    # Neither API is there. The newer one gives the useful answer.
                    raise v4_error from None
                self.base_url = f"https://{host}:{_PORT}"
                return session
        raise last_network_error or PrismNetworkError(
            "Prism Central war unter keiner der angegebenen Adressen erreichbar."
        )

    async def _connect_v4(self, host: str) -> PrismSession:
        raw = await self._read_v4_pages(
            await self.v4_path("clustermgmt", "config/clusters")
        )
        version = ""
        clusters = []
        for entity in raw:
            config = entity.get("config") or {}
            build = (config.get("buildInfo") or {}).get("version")
            if "PRISM_CENTRAL" in (config.get("clusterFunction") or []):
                version = version or build or ""
                continue
            clusters.append(
                {"uuid": entity.get("extId", ""), "name": entity.get("name") or "", "aos_version": build}
            )
        try:
            managers = await self._read_v4_pages(
                await self.v4_path("prism", "config/domain-managers")
            )
            version = next(
                (
                    found
                    for m in managers
                    if (found := ((m.get("config") or {}).get("buildInfo") or {}).get("version"))
                ),
                version,
            )
        except PrismError:
            pass  # a role without this right can still document the clusters
        return PrismSession(pc_version=version or "unbekannt", clusters=clusters, used_host=host)

    async def _connect_legacy(self, host: str) -> PrismSession:
        clusters_resp = await self._request(
            "POST",
            host,
            "/api/nutanix/v3/clusters/list",
            json={"kind": "cluster", "length": 200},
        )
        self._raise_for_status(clusters_resp, context="Cluster-Abruf")
        version_resp = await self._request(
            "GET", host, "/PrismGateway/services/rest/v2.0/cluster/"
        )
        self._raise_for_status(version_resp, context="Versions-Abruf")
        return PrismSession(
            pc_version=self._json(version_resp, context="Versions-Abruf").get("version", "unbekannt"),
            clusters=[
                cluster_summary(c)
                for c in self._json(clusters_resp, context="Cluster-Abruf").get("entities", [])
                if not _is_prism_central_entity(c)
            ],
            used_host=host,
        )

    async def v4_version(self, namespace: str) -> str:
        """The version this Prism Central speaks in one v4 namespace, asked once.

        The official SDKs do the same: the server names its newest version, and both
        sides then use the lower of the two. Without an answer v4.0 is used, which
        every Prism Central with the released v4 API knows.
        """
        if namespace not in self._versions:
            self._versions[namespace] = asyncio.ensure_future(self._ask_version(namespace))
        return await self._versions[namespace]

    async def _ask_version(self, namespace: str) -> str:
        try:
            resp = await self._request(
                "OPTIONS", self.pc_host(), f"/api/{namespace}/unversioned/info"
            )
            answer = resp.json().get("data") if resp.status_code == 200 else None
        except (PrismNetworkError, ValueError, AttributeError):
            answer = None
        found = re.fullmatch(r"v4\.(\d+)", answer) if isinstance(answer, str) else None
        if not found:
            return "v4.0"
        return f"v4.{min(int(found[1]), _V4_KNOWN.get(namespace, 0))}"

    async def v4_path(self, namespace: str, resource: str) -> str:
        return f"/api/{namespace}/{await self.v4_version(namespace)}/{resource}"

    async def _from_old_api(self, path: str, v4_error: PrismError) -> Any:
        """The answer of the old API in the shape of v4. Without one the v4 error counts."""
        try:
            found = await legacy.answer(self, path)
        except PrismError:
            found = None
        if found is None:
            raise v4_error
        self.fallbacks[legacy.resource_of(path)] = found[0]
        return found[1]

    async def get_v4_paginated(
        self,
        path: str,
        *,
        extra_params: dict[str, Any] | None = None,
        max_items: int | None = None,
        limit: int = _V4_PAGE_LIMIT,
    ) -> list[dict[str, Any]]:
        """A v4 list. If v4 does not answer, or stops halfway, the old API is asked.

        The old API ignores `$filter` and `$orderby`, so callers check entries themselves."""
        try:
            return await self._read_v4_pages(
                path, extra_params=extra_params, max_items=max_items, limit=limit
            )
        except PrismError as exc:
            found = await self._from_old_api(path, exc)
            return found if max_items is None else found[:max_items]

    async def _read_v4_pages(
        self,
        path: str,
        *,
        extra_params: dict[str, Any] | None = None,
        max_items: int | None = None,
        limit: int = _V4_PAGE_LIMIT,
    ) -> list[dict[str, Any]]:
        """Generic paginated v4 GET with 429 retry-with-backoff, for Phase 3
        collectors to build on -- ported 1:1 from NutaFlow's _fetch_v4_paginated.
        Requires a prior successful connect() (uses its base_url/host).

        `extra_params` is merged into the query string on every page (e.g. an
        OData-style `$filter` to scope a PC-wide list to one cluster)."""
        host = self.pc_host()
        items: list[dict[str, Any]] = []
        page = 0
        total_available: int | None = None
        while page < _V4_MAX_PAGES:
            params = {"$page": page, "$limit": limit, **(extra_params or {})}
            resp = await self._get_v4_with_retry(host, path, params)
            self._raise_for_status(resp, context=f"v4-Abruf ({path})")
            body = self._json(resp, context=f"v4-Abruf ({path})")
            page_items = body.get("data") or []
            items.extend(page_items)
            if max_items is not None and len(items) >= max_items:
                return items[:max_items]
            metadata = body.get("metadata") or {}
            if total_available is None:
                total_available = metadata.get("totalAvailableResults")
            pagination_flag = next(
                (
                    flag.get("value")
                    for flag in (metadata.get("flags") or [])
                    if flag.get("name") == "isPaginated"
                ),
                None,
            )
            if pagination_flag is False:
                break
            if not page_items:
                break
            if total_available is not None and len(items) >= total_available:
                break
            page += 1
        return items

    async def get_v4(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """Fetch one v4 object, or a short list without pages, with the same status
        handling as paginated calls."""
        host = self.pc_host()
        try:
            resp = await self._get_v4_with_retry(host, path, params or {})
            self._raise_for_status(resp, context=f"v4-Abruf ({path})")
            return self._json(resp, context=f"v4-Abruf ({path})").get("data") or {}
        except PrismError as exc:
            return await self._from_old_api(path, exc)

    async def get_v3_list(self, kind: str, path: str) -> list[dict[str, Any]]:
        """All entries of one v3 list, read once per connection."""
        if path not in self._v3_lists:
            self._v3_lists[path] = asyncio.ensure_future(self._read_v3_list(kind, path))
        return await asyncio.shield(self._v3_lists[path])

    async def _read_v3_list(self, kind: str, path: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for _ in range(_V2_MAX_PAGES):
            resp = await self._request(
                "POST", self.pc_host(), f"/api/nutanix/v3/{path}",
                json={"kind": kind, "length": _V3_PAGE_LENGTH, "offset": len(items)},
            )
            self._raise_for_status(resp, context=f"v3-Abruf ({path})")
            body = self._json(resp, context=f"v3-Abruf ({path})")
            page = [x for x in body.get("entities") or [] if isinstance(x, dict)]
            items.extend(page)
            total = (body.get("metadata") or {}).get("total_matches")
            if not page or (total is not None and len(items) >= total) or (
                total is None and len(page) < _V3_PAGE_LENGTH
            ):
                break
        return items

    async def get_old_lifecycle(self) -> list[dict[str, Any]]:
        """Firmware and software from the lifecycle API before v4."""
        context = "LCM-Abruf (v1)"
        resp = await self._request(
            "POST", self.pc_host(), "/lcm/v1.r0.b1/resources/entities/list", json={}
        )
        self._raise_for_status(resp, context=context)
        data = self._json(resp, context=context).get("data") or {}
        return [x for x in data.get("entities") or [] if isinstance(x, dict)]

    def pc_host(self) -> str:
        """The host connect() succeeded against -- for callers that need the PC's
        own host explicitly (e.g. PC-level v2 config), as opposed to per-cluster v2
        calls that must target a specific cluster's own VIP (see get_v2*)."""
        if self.base_url is None:
            raise PrismNetworkError("pc_host() aufgerufen, bevor connect() erfolgreich war.")
        return self.base_url.removeprefix("https://").split(":")[0]

    async def get_v2(self, host: str, path: str) -> dict[str, Any]:
        """Single-object v2 PrismGateway GET (e.g. alert/auth config).

        Phase 3c (see docs/phasenplan.md): several legacy admin-config areas
        (Authentication, Data Protection, Alerts) have no known v4 equivalent --
        this is a documented, deliberate Prism-Element fallback (see
        docs/pe-fallbacks.md), not a guess. `host` is explicit and NOT always
        `pc_host()`: per-cluster v2 data (Protection Domains, Remote Sites, host
        BIOS/BMC/HBA) lives on each cluster's own VIP, not proxied PC-wide the way
        v4 is -- callers must pass the right host for what they're asking for.
        """
        resp = await self._request("GET", host, f"/PrismGateway/services/rest/v2.0{path}")
        self._raise_for_status(resp, context=f"v2-Abruf ({path})")
        return self._json(resp, context=f"v2-Abruf ({path})")

    async def get_v2_any(self, host: str, path: str) -> Any:
        """Like get_v2(), for the few v2 resources that answer with a bare list."""
        return await self.get_v2(host, path)

    async def get_v1(self, host: str, path: str) -> dict[str, Any]:
        resp = await self._request("GET", host, f"/PrismGateway/services/rest/v1{path}")
        self._raise_for_status(resp, context=f"v1-Abruf ({path})")
        body = self._json(resp, context=f"v1-Abruf ({path})")
        return body if isinstance(body, dict) else {}

    async def get_v2_entities(
        self, host: str, path: str, *, max_items: int | None = None
    ) -> list[dict[str, Any]]:
        """Paginated v2 PrismGateway GET for entity lists -- v2's own offset/count
        pagination (`metadata.grand_total_entities`), distinct from v4's
        $page/$limit envelope. See get_v2() for the `host` parameter rationale."""
        items: list[dict[str, Any]] = []
        offset = 0
        for _ in range(_V2_MAX_PAGES):
            resp = await self._request(
                "GET",
                host,
                f"/PrismGateway/services/rest/v2.0{path}",
                params={"count": _V2_PAGE_COUNT, "offset": offset},
            )
            self._raise_for_status(resp, context=f"v2-Abruf ({path})")
            body = self._json(resp, context=f"v2-Abruf ({path})")
            page_items = body.get("entities") or []
            if offset and page_items and page_items == items[-len(page_items):]:
                break  # some v2 lists do not know `offset` and repeat themselves
            items.extend(page_items)
            if max_items is not None and len(items) >= max_items:
                return items[:max_items]
            total = (body.get("metadata") or {}).get("grand_total_entities")
            if not page_items or (total is not None and len(items) >= total):
                break
            offset += _V2_PAGE_COUNT
        return items

    async def get_v1_entities(self, host: str, path: str) -> list[dict[str, Any]]:
        """List entities from a legacy Prism Element v1 endpoint.

        AOS 7.6 still exposes storage pools only through v1.  Unlike v2, the
        response metadata uses camelCase and page/count pagination.  Keep this
        small compatibility method explicit so other collectors do not
        accidentally treat v1 and v2 envelopes as interchangeable.
        """
        items: list[dict[str, Any]] = []
        page = 1
        for _ in range(_V2_MAX_PAGES):
            resp = await self._request(
                "GET",
                host,
                f"/PrismGateway/services/rest/v1{path}",
                params={"count": _V2_PAGE_COUNT, "page": page},
            )
            self._raise_for_status(resp, context=f"v1-Abruf ({path})")
            body = self._json(resp, context=f"v1-Abruf ({path})")
            page_items = body.get("entities") or []
            items.extend(page_items)
            metadata = body.get("metadata") or {}
            total = metadata.get("grandTotalEntities")
            if not page_items or (total is not None and len(items) >= total):
                break
            page += 1
        return items

    async def _get_v4_with_retry(
        self, host: str, path: str, params: dict[str, Any]
    ) -> httpx.Response:
        resp: httpx.Response | None = None
        for attempt in range(_V4_MAX_RETRIES_429 + 1):
            resp = await self._request("GET", host, path, params=params)
            if resp.status_code != 429 or attempt == _V4_MAX_RETRIES_429:
                return resp
            retry_after = resp.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
            await asyncio.sleep(delay)
        assert resp is not None  # loop always executes at least once
        return resp
