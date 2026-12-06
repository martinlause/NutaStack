"""Collect Prism Central configuration and backup state from the Prism v4 API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import (
    CollectionError,
    PrismCentral,
    PrismCentralBackupTarget,
    SourceInfo,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_NAMESPACE = "prism"
_API_VERSION = "v4.0"
_DOMAIN_MANAGERS_PATH = "/api/prism/v4.0/config/domain-managers"
_BACKUP_TARGETS_PATH = "/api/prism/v4.0/management/domain-managers/{ext_id}/backup-targets"


@dataclass
class PrismCentralResult(CollectorOutcome):
    prism_centrals: list[PrismCentral] = field(default_factory=list)


def _address_value(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    if direct := value.get("value"):
        return str(direct)
    for kind in ("ipv4", "ipv6", "fqdn"):
        nested = value.get(kind) or {}
        if nested_value := nested.get("value"):
            return str(nested_value)
    return None


def _backup_target_from_v4(
    entity: dict[str, Any], *, source: SourceInfo
) -> PrismCentralBackupTarget:
    location = entity.get("location") or {}
    config = location.get("config") or {}
    object_type = str(location.get("$objectType") or "")
    target_type = object_type.rsplit(".", 1)[-1].removesuffix("Location") or "UNKNOWN"
    return PrismCentralBackupTarget(
        source=source,
        uuid=entity.get("extId", ""),
        target_type=target_type,
        target_name=config.get("name") or config.get("bucketName"),
        target_uuid=config.get("extId"),
        last_sync_time=entity.get("lastSyncTime"),
        is_paused=entity.get("isBackupPaused"),
    )


def _domain_manager_from_v4(
    entity: dict[str, Any],
    *,
    source: SourceInfo,
    backup_targets: list[PrismCentralBackupTarget],
) -> PrismCentral:
    config = entity.get("config") or {}
    build = config.get("buildInfo") or {}
    resources = config.get("resourceConfig") or {}
    environment = (config.get("bootstrapConfig") or {}).get("environmentInfo") or {}
    network = entity.get("network") or {}
    external_networks = network.get("externalNetworks") or []
    first_external = external_networks[0] if external_networks else {}
    ip_addresses = [
        address
        for raw in external_networks
        for item in (raw.get("ipAddresses") or [])
        if (address := _address_value(item))
    ]
    return PrismCentral(
        source=source,
        uuid=entity.get("extId", ""),
        name=config.get("name") or entity.get("name") or "Prism Central",
        version=build.get("version"),
        size=config.get("size"),
        created_at=entity.get("createdTime"),
        hosting_cluster_uuid=entity.get("hostingClusterExtId"),
        is_registered_with_hosting_cluster=entity.get("isRegisteredWithHostingCluster"),
        high_availability_enabled=entity.get("shouldEnableHighAvailability"),
        node_uuids=entity.get("nodeExtIds") or [],
        vcpus=resources.get("numVcpus"),
        memory_bytes=resources.get("memorySizeBytes"),
        data_disk_size_bytes=resources.get("dataDiskSizeBytes"),
        container_uuids=resources.get("containerExtIds") or [],
        environment_type=environment.get("type"),
        provider_type=environment.get("providerType"),
        provisioning_type=environment.get("provisioningType"),
        ip_addresses=ip_addresses,
        dns_servers=[
            value for raw in (network.get("nameServers") or []) if (value := _address_value(raw))
        ],
        ntp_servers=[
            value for raw in (network.get("ntpServers") or []) if (value := _address_value(raw))
        ],
        default_gateway=_address_value(first_external.get("defaultGateway")),
        subnet_mask=_address_value(first_external.get("subnetMask")),
        backup_targets=backup_targets,
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> PrismCentralResult:
    errors: list[CollectionError] = []
    try:
        domain_managers = await client.get_v4_paginated(_DOMAIN_MANAGERS_PATH)
    except PrismError as exc:
        return PrismCentralResult(
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"Prism-Central-Konfiguration konnte nicht gelesen werden: {exc}",
                    occurred_at=clock(),
                )
            ]
        )

    result: list[PrismCentral] = []
    for entity in domain_managers:
        ext_id = entity.get("extId", "")
        source = SourceInfo(namespace=_NAMESPACE, api_version=_API_VERSION, collected_at=clock())
        backup_targets: list[PrismCentralBackupTarget] = []
        if ext_id:
            try:
                raw_targets = await client.get_v4_paginated(
                    _BACKUP_TARGETS_PATH.format(ext_id=ext_id)
                )
                backup_targets = [
                    _backup_target_from_v4(target, source=source) for target in raw_targets
                ]
            except PrismError as exc:
                errors.append(
                    CollectionError(
                        namespace=_NAMESPACE,
                        cluster_uuid=None,
                        message=f"Prism-Central-Backupziele konnten nicht gelesen werden: {exc}",
                        occurred_at=clock(),
                    )
                )
        result.append(_domain_manager_from_v4(entity, source=source, backup_targets=backup_targets))
    return PrismCentralResult(prism_centrals=result, errors=errors)
