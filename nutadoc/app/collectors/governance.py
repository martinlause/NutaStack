"""Prism categories and Flow Network Security policy inventory."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import (
    CollectionError,
    PrismCategory,
    SecurityPolicy,
    SecurityRule,
    SourceInfo,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_CATEGORIES = "/api/prism/v4.0/config/categories"
_POLICIES = "/api/microseg/v4.0/config/policies"
_SERVICE_GROUPS = "/api/microseg/v4.0/config/service-groups"


@dataclass
class GovernanceResult(CollectorOutcome):
    categories: list[PrismCategory] = field(default_factory=list)
    security_policies: list[SecurityPolicy] = field(default_factory=list)


def _ports(x: dict[str, Any]) -> list[str]:
    parts = []
    for proto, key in (("TCP", "tcpServices"), ("UDP", "udpServices"), ("ICMP", "icmpServices")):
        for svc in x.get(key) or []:
            start = svc.get("startPort") or svc.get("type") or ""
            end = svc.get("endPort")
            if not start and end == 65535:
                start, end = "", None
            parts.append(
                f"{proto} {start}{('-' + str(end)) if end and end != start else ''}".strip()
            )
    return parts


def _service_label(x: dict[str, Any]) -> str:
    parts = _ports(x)
    return f"{x.get('name', 'Service')} ({', '.join(parts)})" if parts else x.get("name", "Service")


def _refs(spec: dict[str, Any], key: str, names: dict[str, str]) -> list[str]:
    return [names.get(v, v) for v in (spec.get(key) or [])]


def _rule(x: dict[str, Any], categories: dict[str, str], services: dict[str, str]) -> SecurityRule:
    spec = x.get("spec") or {}
    src = _refs(spec, "srcCategoryReferences", categories)
    dst = _refs(spec, "destCategoryReferences", categories)
    # An isolation has two sides of equal rank instead of a source and a destination.
    src += _refs(spec, "firstIsolationGroup", categories)
    dst += _refs(spec, "secondIsolationGroup", categories)
    groups = ((spec.get("spec") or {}).get("isolationGroups")) or []
    secured = _refs(spec, "securedGroupCategoryReferences", categories) + [
        label for g in groups for label in _refs(g, "groupCategoryReferences", categories)
    ]
    if spec.get("srcAllowSpec"):
        src.append(spec["srcAllowSpec"])
    if spec.get("destAllowSpec"):
        dst.append(spec["destAllowSpec"])
    for side, target in (("srcSubnet", src), ("destSubnet", dst)):
        subnet = spec.get(side) or {}
        if subnet.get("value") is not None:
            target.append(f"{subnet['value']}/{subnet.get('prefixLength', 32)}")
    return SecurityRule(
        uuid=x.get("extId", ""),
        rule_type=x.get("type", ""),
        description=x.get("description"),
        logging_enabled=x.get("isLoggingEnabled"),
        secured_groups=secured,
        sources=src,
        destinations=dst,
        services=_refs(spec, "serviceGroupReferences", services) + _ports(spec),
        action=spec.get("securedGroupAction"),
        all_protocols=spec.get("isAllProtocolAllowed"),
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> GovernanceResult:
    errors = []
    categories = []
    policies = []
    source = SourceInfo(namespace="prism", api_version="v4.0", collected_at=clock())
    raw_categories = []
    try:
        raw_categories = await client.get_v4_paginated(_CATEGORIES)
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace="categories",
                message=f"Kategorie-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )
    for x in raw_categories:
        categories.append(
            PrismCategory(
                source=source,
                uuid=x.get("extId", ""),
                key=x.get("key", ""),
                value=x.get("value", ""),
                category_type=x.get("type"),
                description=x.get("description"),
                shared_with_all_projects=x.get("isSharedWithAllProjects"),
                project_uuid=x.get("projectExtId"),
            )
        )
    category_names = {x.uuid: f"{x.key}: {x.value}" for x in categories}
    raw_services = []
    try:
        raw_services = await client.get_v4_paginated(_SERVICE_GROUPS)
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace="microseg",
                message=f"Service-Gruppen-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )
    service_names = {x.get("extId", ""): _service_label(x) for x in raw_services}
    try:
        summaries = await client.get_v4_paginated(_POLICIES)
        for item in summaries:
            raw = await client.get_v4(f"{_POLICIES}/{item.get('extId', '')}")
            policies.append(
                SecurityPolicy(
                    source=SourceInfo(
                        namespace="microseg", api_version="v4.0", collected_at=clock()
                    ),
                    uuid=raw.get("extId", ""),
                    name=raw.get("name", ""),
                    policy_type=raw.get("type", ""),
                    state=raw.get("state", ""),
                    description=raw.get("description"),
                    scope=raw.get("scope"),
                    system_defined=raw.get("isSystemDefined"),
                    created_at=raw.get("creationTime"),
                    updated_at=raw.get("lastUpdateTime"),
                    hitlog_enabled=raw.get("isHitlogEnabled"),
                    ipv4_scope=raw.get("isIpv4AddressScope"),
                    ipv6_scope=raw.get("isIpv6AddressScope"),
                    ipv6_allowed=raw.get("isIpv6TrafficAllowed"),
                    rules=[
                        _rule(r, category_names, service_names) for r in (raw.get("rules") or [])
                    ],
                )
            )
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace="microseg",
                message=f"Policy-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )
    return GovernanceResult(categories=categories, security_policies=policies, errors=errors)
