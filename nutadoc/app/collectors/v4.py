"""Small helpers for the collectors that read the newer parts of the v4 API."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Any

from app.collectors.base import Clock
from app.models.snapshot import CollectionError
from app.prism.client import PrismClient
from app.prism.errors import PrismError, PrismNotFoundError


class Reader:
    """Reads lists that not every Prism Central has.

    A missing resource is a fact about the version and gives an empty answer. Every
    other failure is kept as a CollectionError, so that the document can name it.
    """

    def __init__(self, client: PrismClient, clock: Clock, *, parallel: int = 6) -> None:
        self.client = client
        self.clock = clock
        self.errors: list[CollectionError] = []
        self._gate = asyncio.Semaphore(parallel)
        self._seen: set[tuple[str, str | None, str]] = set()

    def fail(self, area: str, text: str, cluster_uuid: str | None = None) -> None:
        if (area, cluster_uuid, text) not in self._seen:
            self._seen.add((area, cluster_uuid, text))
            self.errors.append(
                CollectionError(
                    namespace=area, cluster_uuid=cluster_uuid, message=text, occurred_at=self.clock()
                )
            )

    async def _ask(self, call: Callable[[str], Awaitable[Any]], namespace, resource, area, cluster):
        try:
            path = await self.client.v4_path(namespace, resource)
            async with self._gate:
                return await call(path)
        except PrismNotFoundError:
            return None
        except PrismError as exc:
            self.fail(area, str(exc), cluster)
            return None

    async def list(
        self, namespace: str, resource: str, *, area: str, cluster: str | None = None, **paging: Any
    ) -> list[dict[str, Any]] | None:
        """All entries, or None when they could not be read."""
        found = await self._ask(
            lambda path: self.client.get_v4_paginated(path, **{"limit": 100, **paging}),
            namespace, resource, area, cluster,
        )
        return None if found is None else [x for x in found if isinstance(x, dict)]

    async def one(
        self,
        namespace: str,
        resource: str,
        *,
        area: str,
        cluster: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return await self._ask(
            lambda path: self.client.get_v4(path, params), namespace, resource, area, cluster
        )


def enum(value: Any) -> str | None:
    """An enum of the API. Its two placeholders mean that nothing was reported."""
    return value if isinstance(value, str) and value and not value.startswith("$") else None


def address(value: Any) -> str | None:
    if isinstance(value, str):
        return value or None
    if not isinstance(value, dict):
        return None
    if isinstance(value.get("value"), str):
        return value["value"] or None
    for kind in ("ipv4", "ipv6", "fqdn"):
        nested = value.get(kind)
        if isinstance(nested, dict) and isinstance(nested.get("value"), str) and nested["value"]:
            return nested["value"]
    return None


def number(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def text(value: Any, limit: int = 500) -> str:
    return str(value or "").replace("\x00", "").strip()[:limit]


def moment(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def day(value: Any) -> date | None:
    found = moment(value)
    return found.date() if found else None


def newest(series: Any) -> int | None:
    """The last value of a list of measurements."""
    if not isinstance(series, list):
        return number(series)
    rows = [x for x in series if isinstance(x, dict) and number(x.get("value")) is not None]
    return number(max(rows, key=lambda x: str(x.get("timestamp") or ""))["value"]) if rows else None


def last_hour(now: datetime) -> dict[str, Any]:
    form = "%Y-%m-%dT%H:%M:%S.000Z"
    return {
        "$startTime": (now - timedelta(hours=1)).strftime(form),
        "$endTime": now.strftime(form),
        "$samplingInterval": 300,
    }


async def managed_clusters(reader: Reader, area: str) -> list[dict[str, Any]]:
    """The clusters behind this Prism Central, without Prism Central itself."""
    found = await reader.list("clustermgmt", "config/clusters", area=area) or []
    return [
        c for c in found
        if "PRISM_CENTRAL" not in ((c.get("config") or {}).get("clusterFunction") or []) and c.get("extId")
    ]
