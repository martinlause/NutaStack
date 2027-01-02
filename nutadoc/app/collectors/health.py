"""Open alerts, switched-off checks and the health score of every cluster."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.monitoring import entry_from_v4
from app.collectors.v4 import Reader, last_hour, managed_clusters, newest, text
from app.models.snapshot import HealthCheck, HealthInventory, OperationalLogEntry, SourceInfo
from app.prism.client import PrismClient

_MAX_ALERTS = 300


@dataclass
class HealthResult(CollectorOutcome):
    health: HealthInventory | None = None
    alerts: list[OperationalLogEntry] = field(default_factory=list)


def switched_off(policies: list[dict[str, Any]], names: dict[str, str]) -> list[HealthCheck]:
    found = []
    for policy in policies:
        off = [
            str(config.get("extId") or "")
            for config in policy.get("clusterConfigs") or []
            if isinstance(config, dict) and config.get("isEnabled") is False
        ]
        if off:
            # Whether the id of this entry is the cluster is not documented by Nutanix.
            found.append(HealthCheck(
                title=text(policy.get("title") or policy.get("name"), 200),
                clusters=sorted({names[uid] for uid in off if uid in names}),
            ))
    return sorted(found, key=lambda c: c.title.casefold())


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> HealthResult:
    reader = Reader(client, clock)
    source = SourceInfo(
        namespace="monitoring", api_version=await client.v4_version("monitoring"), collected_at=clock()
    )
    clusters, alerts, policies = await asyncio.gather(
        managed_clusters(reader, "health"),
        reader.list(
            "monitoring", "serviceability/alerts", area="alerts-open", max_items=_MAX_ALERTS,
            extra_params={"$filter": "isResolved eq false", "$orderby": "creationTime desc"},
        ),
        reader.list("monitoring", "serviceability/alerts/system-defined-policies", area="health"),
    )
    names = {c["extId"]: text(c.get("name")) for c in clusters}
    stats = await asyncio.gather(*(
        reader.one(
            "clustermgmt", f"stats/clusters/{quote(uid, safe='')}", area="health", cluster=uid,
            params={**last_hour(clock()), "$select": "healthCheckScore"},
        )
        for uid in names
    ))
    scores = {}
    for uid, answer in zip(names, stats, strict=True):
        score = newest((answer or {}).get("healthCheckScore")) if isinstance(answer, dict) else None
        if score is not None and score >= 0:
            scores[uid] = min(100, score)
    return HealthResult(
        errors=reader.errors,
        alerts=[entry_from_v4("alert", item, source) for item in alerts or [] if not item.get("isResolved")],
        health=HealthInventory(
            source=source, checks_total=None if policies is None else len(policies),
            checks_disabled=switched_off(policies or [], names), scores=scores,
        ) if policies is not None or scores else None,
    )
