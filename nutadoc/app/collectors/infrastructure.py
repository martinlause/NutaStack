"""Read-only inventory of optional Nutanix infrastructure resources."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import (
    AffinityPolicy,
    CollectionError,
    InfrastructurePolicies,
    ProtectionPolicy,
    RecoveryPlan,
    SourceInfo,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError


async def inventory[ModelT: BaseModel](
    client: PrismClient,
    path: str,
    model: type[ModelT],
    *,
    resource: str,
    errors: list[CollectionError],
    clock: Clock,
    cluster_uuid: str | None = None,
) -> list[ModelT] | None:
    namespace, version = path.split("/")[2:4]
    source = SourceInfo(namespace=namespace, api_version=version, collected_at=clock())
    try:
        entities = await client.get_v4_paginated(path)
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=resource,
                cluster_uuid=cluster_uuid,
                message=f"{path}: {exc}",
                occurred_at=clock(),
            )
        )
        return None

    records = []
    for index, entity in enumerate(entities, 1):
        try:
            if not isinstance(entity, dict):
                raise ValueError("JSON-Objekt erwartet")
            records.append(model.model_validate({**entity, "source": source}))
        except (ValidationError, ValueError):
            errors.append(
                CollectionError(
                    namespace=resource,
                    cluster_uuid=cluster_uuid,
                    message=f"{path}: ungültiger Eintrag {index}",
                    occurred_at=clock(),
                )
            )
    return records if records or not entities else None


@dataclass
class InfrastructureResult(CollectorOutcome):
    policies: InfrastructurePolicies = field(default_factory=InfrastructurePolicies)


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> InfrastructureResult:
    errors: list[CollectionError] = []
    host_affinity, anti_affinity, protection, recovery = await asyncio.gather(
        inventory(
            client,
            "/api/vmm/v4.2/ahv/policies/vm-host-affinity-policies",
            AffinityPolicy,
            resource="vm-host-affinity",
            errors=errors,
            clock=clock,
        ),
        inventory(
            client,
            "/api/vmm/v4.2/ahv/policies/vm-anti-affinity-policies",
            AffinityPolicy,
            resource="vm-anti-affinity",
            errors=errors,
            clock=clock,
        ),
        inventory(
            client,
            "/api/datapolicies/v4.0/config/protection-policies",
            ProtectionPolicy,
            resource="protection-policies",
            errors=errors,
            clock=clock,
        ),
        inventory(
            client,
            "/api/datapolicies/v4.2/config/recovery-plans",
            RecoveryPlan,
            resource="recovery-plans",
            errors=errors,
            clock=clock,
        ),
    )
    return InfrastructureResult(
        errors=errors,
        policies=InfrastructurePolicies(
            vm_host_affinity=host_affinity,
            vm_anti_affinity=anti_affinity,
            protection_policies=protection,
            recovery_plans=recovery,
        ),
    )
