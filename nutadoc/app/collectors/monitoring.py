"""Bounded monitoring log collection for audit snapshots.

Only normalized metadata is persisted. Parameters, payloads and arbitrary raw API
objects are deliberately excluded so secrets cannot leak into the export.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import CollectionError, OperationalLogEntry, SourceInfo
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_PATHS = {
    "alert": "/api/monitoring/v4.0/serviceability/alerts",
    "event": "/api/monitoring/v4.0/serviceability/events",
    "audit": "/api/monitoring/v4.0/serviceability/audits",
}
_MAX_PER_KIND = 500


@dataclass
class MonitoringResult(CollectorOutcome):
    logs: list[OperationalLogEntry] = field(default_factory=list)


def _text(value: Any, limit: int = 2000) -> str:
    return str(value or "").replace("\x00", "")[:limit]


def _entry(kind: str, item: dict[str, Any], source: SourceInfo) -> OperationalLogEntry:
    user = item.get("userReference") or item.get("user") or {}
    return OperationalLogEntry(
        source=source,
        uuid=_text(item.get("extId")),
        kind=kind,
        title=_text(item.get("title") or item.get("operationType"), 500),
        message=_text(item.get("message") or item.get("description")),
        severity=_text(item.get("severity"), 80),
        status=_text(item.get("status") or item.get("operationStatus"), 80),
        cluster_uuid=item.get("clusterUuid") or item.get("originatingClusterUuid"),
        username=_text(user.get("username") or user.get("name"), 255) or None,
        created_at=item.get("creationTime") or item.get("createdTime"),
        updated_at=item.get("lastUpdatedTime") or item.get("updatedTime"),
        classifications=[_text(v, 100) for v in item.get("classifications") or []],
        impact_types=[_text(v, 100) for v in item.get("impactTypes") or []],
        acknowledged=item.get("isAcknowledged", item.get("acknowledged")),
        resolved=item.get("isResolved", item.get("resolved")),
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> MonitoringResult:
    logs: list[OperationalLogEntry] = []
    errors: list[CollectionError] = []
    source = SourceInfo(namespace="monitoring", api_version="v4.0", collected_at=clock())
    for kind, path in _PATHS.items():
        try:
            items = await client.get_v4_paginated(
                path, extra_params={"$orderby": "creationTime desc"}, max_items=_MAX_PER_KIND
            )
            logs.extend(_entry(kind, item, source) for item in items)
        except PrismError as exc:
            errors.append(
                CollectionError(
                    namespace=f"monitoring-{kind}",
                    message=f"{kind.title()}-Log nicht verfügbar: {exc}",
                    occurred_at=clock(),
                )
            )
    return MonitoringResult(logs=logs, errors=errors)
