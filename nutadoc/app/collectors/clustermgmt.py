"""clustermgmt collector -- Cluster, Hosts, CVMs, Storage Container, Disks (see
docs/phasenplan.md Phase 3), plus Phase 3c's Prism-Element-v2-fallback data
(Data Protection, Host-BIOS/BMC/HBA -- see docs/pe-fallbacks.md for why these
live here rather than as their own independent collector).

Live-verified against a real PC: detailed Disks use the PC-wide clustermgmt v4
endpoint, while Host-Hardware and Storage Containers are fetched ONCE, PC-wide,
against the PC's own host (client.pc_host()). The legacy v2 Disk endpoint remains
as a compatibility fallback. None of these calls targets each cluster's own VIP.
Doing it this way sidesteps a real credential-scope wall: hitting a cluster's
own VIP directly requires a user known to
that cluster's *own* local Prism Element user store, not just Prism Central's
centralized RBAC -- confirmed live (401) with the same PC-level credentials
that work fine everywhere else. Data Protection (Protection Domains/Remote
Sites) is the one exception that stays cluster-VIP-only: Prism Central itself
rejects those two v2 paths outright ("This action is not supported on Prism
Central", HTTP 412) when asked directly, live-confirmed -- there is no PC-side
proxy for them, so they still hit the same credential-scope wall with no
workaround short of separate, real per-cluster PE credentials (see
docs/prism-v4-api-notes.md for that open point).

A cluster's own host-listing failing does not stop the other clusters from
being collected -- each failure becomes one CollectionError instead of
aborting the run (Phase 3: "Ein Collector, der scheitert, blockiert nicht
den Rest").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.infrastructure import inventory
from app.collectors.v4 import last_hour, newest
from app.models.snapshot import (
    AhvHa,
    Cluster,
    CollectionError,
    Cvm,
    DataProtection,
    Disk,
    GpuDevice,
    Host,
    HostNic,
    PowerSupply,
    ProtectionDomain,
    ProtectionDomainSchedule,
    RemoteSite,
    SoftwareComponent,
    SourceInfo,
    StorageContainer,
    StoragePool,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError, PrismNotFoundError

_CLUSTERMGMT_NAMESPACE = "clustermgmt"
_STORAGE_NAMESPACE = "storage"
_DATA_PROTECTION_NAMESPACE = "data-protection"
_HOST_HARDWARE_NAMESPACE = "host-hardware"
_LIFECYCLE_NAMESPACE = "lifecycle"
_API_VERSION = "v4.0"
_V2_API_VERSION = "v2.0"

_HOSTS_PATH_TMPL = "/api/clustermgmt/v4.0/config/clusters/{ext_id}/hosts"
_CVMS_PATH_TMPL = "/api/clustermgmt/v4.0/config/clusters/{ext_id}/cvms"
_DISKS_V4_PATH = "/api/clustermgmt/v4.0/config/disks"
_PROTECTION_DOMAINS_PATH = "/protection_domains/"
_REMOTE_SITES_PATH = "/remote_sites/"
# PC-wide v2 endpoints (see module docstring) -- fetched once against
# client.pc_host(), not once per cluster against a cluster's own VIP.
_HOSTS_V2_PATH = "/hosts/"
_DISKS_V2_PATH = "/disks/"
_STORAGE_CONTAINERS_V2_PATH = "/storage_containers/"
_STORAGE_POOLS_V1_PATH = "/storage_pools"
_LIFECYCLE_ENTITIES_PATH = "/api/lifecycle/v4.0/resources/entities"


@dataclass
class ClustermgmtResult(CollectorOutcome):
    clusters: list[Cluster] = field(default_factory=list)
    software_inventory: list[SoftwareComponent] = field(default_factory=list)


def _ipv4_value(obj: dict[str, Any] | None) -> str | None:
    if not obj:
        return None
    ipv4 = obj.get("ipv4") or {}
    return ipv4.get("value")


def _address_value(obj: dict[str, Any] | None) -> str | None:
    """Like _ipv4_value, but also accepts an FQDN-shaped address -- live-verified:
    ntpServerIpList entries can be {"fqdn": {"value": "0.de.pool.ntp.org"}} instead
    of an ipv4 block (e.g. a public NTP pool configured by hostname)."""
    if not obj:
        return None
    ipv4 = _ipv4_value(obj)
    if ipv4:
        return ipv4
    return (obj.get("fqdn") or {}).get("value")


def _is_prism_central_entity_v4(entity: dict[str, Any]) -> bool:
    """Prism Central lists itself as its own "cluster" entity in this v4 endpoint
    too (live-verified) -- same self-entity problem app.prism.client's v3-based
    connect() already filters via service_list, just under a different field for
    this v4 namespace: config.clusterFunction contains "PRISM_CENTRAL" instead of
    status.resources.config.service_list. Left unfiltered, this collector tried to
    list "hosts" for the PC's own entity and got a real HTTP 400 back."""
    cluster_function = (entity.get("config") or {}).get("clusterFunction") or []
    return "PRISM_CENTRAL" in cluster_function


def _cluster_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> Cluster:
    config = entity.get("config") or {}
    network = entity.get("network") or {}
    dns_servers = [v for ns in (network.get("nameServerIpList") or []) if (v := _ipv4_value(ns))]
    ntp_servers = [v for nt in (network.get("ntpServerIpList") or []) if (v := _address_value(nt))]
    return Cluster(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("name", ""),
        aos_version=(config.get("buildInfo") or {}).get("version"),
        redundancy_factor=config.get("redundancyFactor"),
        virtual_ip=_ipv4_value(network.get("externalAddress")),
        dns_servers=dns_servers,
        ntp_servers=ntp_servers,
    )


def _fact(record, *keys):
    for key in keys:
        v = record.get(key)
        if isinstance(v, str) and v.strip().casefold() not in ("", "unknown", "n/a", "none", "not specified", "default string", "to be filled by o.e.m."):
            return v.strip()
    return None


def _server_model(record, *keys):
    for key in keys:
        model = _fact(record, key)
        if model and model.casefold() != "uselayout":
            return model
    return None


def _vendor(record):
    return _fact(record, "hardwareVendor", "hardware_vendor", "systemManufacturer",
                 "system_manufacturer", "blockManufacturer", "block_manufacturer",
                 "nodeManufacturer", "node_manufacturer", "manufacturer", "vendor")


def _host_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> Host:
    hypervisor = entity.get("hypervisor") or {}
    controller_vm = entity.get("controllerVm") or {}
    hypervisor_str = (
        " ".join(p for p in (hypervisor.get("type"), hypervisor.get("version")) if p) or None
    )
    ipmi_ip = ((entity.get("ipmi") or {}).get("ip") or {}).get("ipv4", {}).get("value")
    return Host(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("hostName") or entity.get("name") or "",
        hypervisor=hypervisor_str,
        hypervisor_ip=_ipv4_value(hypervisor.get("externalAddress")),
        cvm_ip=_ipv4_value(controller_vm.get("externalAddress")) or _ipv4_value(controller_vm),
        ipmi_ip=ipmi_ip,
        hardware_vendor=_vendor(entity),
        node_serial=_fact(entity, "nodeSerial", "nodeSerialNumber", "node_serial"),
        model=_server_model(entity, "blockModel", "blockModelName", "hardwareModel", "nodeModel"),
        serial=entity.get("blockSerial"),
        node_position=entity.get("nodePosition") or entity.get("node_position"),
        cpu_model=entity.get("cpuModel"),
        cpu_sockets=entity.get("numberOfCpuSockets"),
        cpu_cores=entity.get("numberOfCpuCores"),
        memory_bytes=entity.get("memorySizeBytes"),
    )


def _cvm_from_host_v4(host_entity: dict[str, Any], *, source: SourceInfo) -> Cvm | None:
    """CVM info is assumed embedded in the host entity, not a separate list -- see
    docs/prism-v4-api-notes.md. Returns None if the host entity carries no CVM
    reference at all (shouldn't normally happen on a real cluster)."""
    controller_vm = host_entity.get("controllerVm") or {}
    cvm_ext_id = controller_vm.get("extId") or controller_vm.get("id")
    ip = _ipv4_value(controller_vm.get("externalAddress")) or _ipv4_value(controller_vm)
    if not cvm_ext_id and not ip:
        return None
    host_name = host_entity.get("hostName") or host_entity.get("name") or ""
    return Cvm(
        source=source,
        uuid=cvm_ext_id or f"{host_entity.get('extId', '')}-cvm",
        name=controller_vm.get("name") or f"CVM-{host_name}",
        ip_addresses=[ip] if ip else [],
    )


def _cvm_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> Cvm:
    ip = _ipv4_value(entity.get("ipAddress"))
    return Cvm(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("name", ""),
        ip_addresses=[ip] if ip else [],
        node_uuid=entity.get("nodeExtId"),
        hypervisor_type=entity.get("hypervisorType"),
        vcpus=entity.get("numVcpus"),
        memory_bytes=entity.get("memorySizeBytes"),
    )


def _disk_from_v2(entity: dict[str, Any], *, source: SourceInfo) -> Disk:
    # Live-verified against a real PC (pc.7.6.0.6): "disk_hardware_config" is the
    # structured sub-object for serial/model, but is null on this test lab's
    # hardware -- same "often just not populated" caveat pe-fallbacks.md already
    # notes for BIOS/BMC/HBA, not a wrong field name (best-effort: serial_number/
    # model key names inside it are unverified since this lab never populates it).
    hw = entity.get("disk_hardware_config") or {}
    return Disk(
        source=source,
        uuid=entity.get("disk_uuid", ""),
        serial=hw.get("serial_number"),
        model=hw.get("model"),
        tier=entity.get("storage_tier_name"),
        capacity_bytes=entity.get("disk_size"),
    )


def _disk_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> Disk:
    advanced = entity.get("diskAdvanceConfig") or {}
    return Disk(
        source=source,
        uuid=entity.get("extId", ""),
        serial=entity.get("serialNumber"),
        vendor=entity.get("vendor"),
        model=entity.get("model"),
        tier=entity.get("storageTier"),
        capacity_bytes=entity.get("diskSizeBytes"),
        physical_capacity_bytes=entity.get("physicalCapacityBytes"),
        firmware_version=entity.get("firmwareVersion"),
        target_firmware_version=entity.get("targetFirmwareVersion"),
        status=entity.get("status"),
        location=entity.get("location"),
        mount_path=entity.get("mountPath"),
        storage_pool_uuid=entity.get("storagePoolExtId"),
        is_boot_disk=advanced.get("isBootDisk"),
        is_online=advanced.get("isOnline"),
        is_mounted=advanced.get("isMounted"),
        is_self_encrypting=advanced.get("isSelfEncryptingDrive"),
        is_marked_for_removal=advanced.get("isMarkedForRemoval"),
        is_unhealthy=advanced.get("isUnhealthy"),
    )


def _protection_domain_from_v2(entity: dict[str, Any], *, source: SourceInfo) -> ProtectionDomain:
    return ProtectionDomain(source=source, name=entity.get("name", ""), active=entity.get("active"))


def _schedules_from_v2(
    entity: dict[str, Any], *, source: SourceInfo
) -> list[ProtectionDomainSchedule]:
    """Assumes cron_schedules is embedded directly in the protection_domain entity
    -- see docs/prism-v4-api-notes.md."""
    pd_name = entity.get("name", "")
    return [
        ProtectionDomainSchedule(
            source=source,
            protection_domain=pd_name,
            schedule_type=sched.get("type"),
            local_max_snapshots=sched.get("local_max_snapshots"),
            remote_retention_policy=sched.get("remote_retention_policy"),
        )
        for sched in (entity.get("cron_schedules") or [])
    ]


def _remote_site_from_v2(entity: dict[str, Any], *, source: SourceInfo) -> RemoteSite:
    remote_ip_ports = entity.get("remote_ip_ports") or {}
    addresses = [f"{ip}:{port}" for ip, port in remote_ip_ports.items()]
    return RemoteSite(
        source=source,
        name=entity.get("name", ""),
        addresses=addresses,
        capabilities=entity.get("capabilities") or [],
        compress_on_write=entity.get("compression_enabled"),
        use_ssh_tunnel=entity.get("ssh_enabled"),
        proxy_enabled=entity.get("proxy_enabled"),
    )


def _raw_power_supplies(hardware: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not hardware:
        return []
    raw = (
        hardware.get("power_supply_list")
        or hardware.get("power_supplies")
        or hardware.get("powerSupplyList")
        or []
    )
    if isinstance(raw, dict):
        raw = raw.get("entities") or raw.get("items") or list(raw.values())
    return [item for item in raw if isinstance(item, dict)]


def _apply_host_hardware(
    host: Host, hardware_by_uuid: dict[str, dict[str, Any]], *, source: SourceInfo | None = None
) -> Host:
    """Merges v2 BIOS/BMC/HBA fields into an already-built v4 Host -- doesn't touch
    `host.source`, which stays attributed to clustermgmt/v4.0 (the primary source
    for the rest of the host's fields); see docs/pe-fallbacks.md on this known
    entity-level SourceInfo granularity limit for mixed-source entities."""
    hardware = hardware_by_uuid.get(host.uuid)
    if not hardware:
        return host
    hba_list = hardware.get("hba_firmwares_list") or []
    first_hba = hba_list[0] if hba_list else {}
    raw_psus = _raw_power_supplies(hardware)
    raw_gpus = hardware.get("gpu_list", hardware.get("gpuList"))
    gpus = (
        [
            GpuDevice(
                source=source,
                name=gpu.get("name"),
                mode=gpu.get("mode"),
                status=gpu.get("status"),
                vendor=gpu.get("vendor"),
            )
            for gpu in raw_gpus if isinstance(gpu, dict)
        ]
        if isinstance(raw_gpus, list) and source else None
    )
    power_supplies = [
        PowerSupply(
            position=str(
                p.get("position")
                or p.get("slot")
                or p.get("index")
                or p.get("power_supply_id")
                or p.get("powerSupplyId")
                or p.get("name")
                or i + 1
            ),
            model=(
                p.get("model")
                or p.get("model_name")
                or p.get("modelName")
                or p.get("part_number")
                or p.get("partNumber")
                or p.get("manufacturer")
            ),
            serial=p.get("serial") or p.get("serial_number") or p.get("serialNumber"),
            firmware_version=(
                p.get("firmware_version") or p.get("firmwareVersion") or p.get("version")
            ),
            status=(
                p.get("status") or p.get("state") or p.get("health_status") or p.get("healthStatus")
            ),
        )
        for i, p in enumerate(raw_psus)
    ]
    return host.model_copy(
        update={
            "hardware_vendor": host.hardware_vendor or _vendor(hardware),
            "model": host.model or _server_model(hardware, "block_model_name", "block_model", "hardware_model", "node_model"),
            "serial": host.serial or _fact(hardware, "block_serial", "block_serial_number"),
            "node_serial": host.node_serial or _fact(hardware, "node_serial", "node_serial_number", "nodeSerial"),
            "node_position": host.node_position or _fact(hardware, "node_position"),
            "bios_version": hardware.get("bios_version"),
            "bios_model": hardware.get("bios_model") or hardware.get("block_model_name"),
            "bmc_version": hardware.get("bmc_version"),
            "bmc_model": hardware.get("bmc_model"),
            "hba_version": first_hba.get("version"),
            "hba_model": first_hba.get("model"),
            "power_supplies": power_supplies,
            "gpus": gpus,
            "secure_boot_enabled": (
                hardware.get("is_secure_booted")
                if isinstance(hardware.get("is_secure_booted"), bool) else None
            ),
            "secure_boot_source": (
                source if isinstance(hardware.get("is_secure_booted"), bool) else None
            ),
        }
    )


def _lifecycle_hardware_by_host(
    entities: list[dict[str, Any]],
) -> dict[str, dict[str, str]]:
    """Index LCM firmware entities by their NODE location UUID.

    The location UUID is the same extId returned by clustermgmt for the host.
    Prefer the regular BIOS/BMC inventory classes over their duplicate Redfish
    variants; both carry the same value on current Prism Central releases.
    """
    field_by_class = {
        "BIOS": ("bios_model", "bios_version"),
        "BMCs": ("bmc_model", "bmc_version"),
        "HBAs": ("hba_model", "hba_version"),
    }
    result: dict[str, dict[str, str]] = {}
    for entity in entities:
        entity_class = entity.get("entityClass")
        fields = field_by_class.get(entity_class) if isinstance(entity_class, str) else None
        location = entity.get("locationInfo") or {}
        host_uuid = location.get("uuid") if location.get("locationType") == "NODE" else None
        if not fields or not host_uuid:
            continue
        model_field, version_field = fields
        values = result.setdefault(host_uuid, {})
        if model := entity.get("entityModel"):
            values[model_field] = model
        if version := entity.get("entityVersion"):
            values[version_field] = version
    return result


def _software_from_lifecycle(entity: dict[str, Any], *, source: SourceInfo) -> SoftwareComponent:
    location = entity.get("locationInfo") or {}
    # LCM displays this value in the PE/PC inventory as the most recent update
    # time. The JSON field is camelCase in the v4 REST API and snake_case in
    # older/SDK-shaped payloads.
    installed_at = (
        entity.get("lastUpdatedTime")
        or entity.get("lastUpdateTime")
        or entity.get("last_updated_time")
    )
    return SoftwareComponent(
        source=source,
        uuid=entity.get("extId", ""),
        product=entity.get("entityClass", ""),
        model=entity.get("entityModel"),
        version=entity.get("entityVersion"),
        target_version=entity.get("targetVersion"),
        entity_type=entity.get("entityType"),
        cluster_uuid=entity.get("clusterExtId"),
        location_type=location.get("locationType"),
        location_uuid=location.get("uuid"),
        installed_at=installed_at,
        inventory_failed=entity.get("hasPreviousInventoryFailed"),
    )


def _apply_lifecycle_hardware(host: Host, lifecycle_by_uuid: dict[str, dict[str, str]]) -> Host:
    hardware = lifecycle_by_uuid.get(host.uuid)
    if not hardware:
        return host
    return host.model_copy(update=hardware)


def _storage_container_from_v2(entity: dict[str, Any], *, source: SourceInfo) -> StorageContainer:
    # Live-verified against a real PC: v2's "storage_containers" fields are
    # "storage_container_uuid"/"max_capacity", not v4-style "extId"/
    # "maxCapacityBytes" -- see module docstring for why this is v2 PC-wide,
    # not v4 (the v4 storage namespace 404s outright on this PC).
    def enabled(value: Any) -> bool | None:
        if value is None:
            return None
        if isinstance(value, str):
            return value.strip().lower() in {"on", "true", "enabled", "yes"}
        return bool(value)

    explicit_reserved = entity.get("total_explicit_reserved_capacity")
    implicit_reserved = entity.get("total_implicit_reserved_capacity")
    reserved = entity.get("reserved_capacity")
    if reserved is None and (explicit_reserved is not None or implicit_reserved is not None):
        reserved = (explicit_reserved or 0) + (implicit_reserved or 0)
    return StorageContainer(
        source=source,
        uuid=entity.get("storage_container_uuid", ""),
        name=entity.get("name", ""),
        capacity_bytes=entity.get("max_capacity"),
        replication_factor=entity.get("replication_factor"),
        storage_pool_uuid=entity.get("storage_pool_uuid"),
        reserved_capacity_bytes=reserved,
        compression_enabled=entity.get("compression_enabled"),
        compression_delay_seconds=entity.get("compression_delay_in_secs"),
        deduplication_enabled=enabled(entity.get("on_disk_dedup")),
        fingerprint_on_write=enabled(entity.get("finger_print_on_write")),
        erasure_coding_enabled=enabled(entity.get("erasure_code")),
        software_encryption_enabled=enabled(
            entity.get("enable_software_encryption", entity.get("software_encryption_enabled"))
        ),
    )


def _storage_container_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> StorageContainer:
    def enabled(value: Any) -> bool | None:
        if not isinstance(value, str) or value.startswith("$"):
            return None
        return value not in {"NONE", "OFF"}

    parts = [
        entity.get("logicalExplicitReservedCapacityBytes"),
        entity.get("logicalImplicitReservedCapacityBytes"),
    ]
    encrypted = [entity.get("isEncrypted"), entity.get("isSoftwareEncryptionEnabled")]
    return StorageContainer(
        source=source,
        uuid=entity.get("containerExtId") or entity.get("extId") or "",
        name=entity.get("name", ""),
        capacity_bytes=entity.get("maxCapacityBytes"),
        replication_factor=entity.get("replicationFactor"),
        storage_pool_uuid=entity.get("storagePoolExtId"),
        reserved_capacity_bytes=sum(p or 0 for p in parts) if any(p is not None for p in parts) else None,
        compression_enabled=entity.get("isCompressionEnabled"),
        compression_delay_seconds=entity.get("compressionDelaySecs"),
        deduplication_enabled=enabled(entity.get("onDiskDedup")),
        erasure_coding_enabled=enabled(entity.get("erasureCode")),
        software_encryption_enabled=(
            True if True in encrypted else False if False in encrypted else None
        ),
    )


def _storage_pools_from_v4(
    disks: list[dict[str, Any]], stats: dict[str, Any], *, source: SourceInfo
) -> list[StoragePool]:
    """v4 has no list of storage pools. The disks name their pool, the cluster its usage.

    The usage is only known for the whole cluster, so it is given to a pool only when
    there is exactly one, which is the normal case.
    """
    pools: dict[str, list[dict[str, Any]]] = {}
    for disk in disks:
        if disk.get("storagePoolExtId"):
            pools.setdefault(disk["storagePoolExtId"], []).append(disk)
    one = len(pools) == 1
    return [
        StoragePool(
            source=source,
            uuid=uid,
            name="Storage Pool" if one else f"Storage Pool {index}",
            capacity_bytes=(newest(stats.get("storageCapacityBytes")) if one else None)
            or sum(d.get("diskSizeBytes") or 0 for d in members) or None,
            used_bytes=newest(stats.get("storageUsageBytes")) if one else None,
            disk_count=len(members),
        )
        for index, (uid, members) in enumerate(sorted(pools.items()), 1)
    ]


def _storage_pool_from_v2(entity: dict[str, Any], *, source: SourceInfo) -> StoragePool:
    # AOS 7.6 returns this object from the legacy PE v1 endpoint using camelCase.
    # Snake-case aliases remain for fixtures and older variants.
    usage = entity.get("usageStats") or entity.get("usage_stats") or {}
    disks = entity.get("diskUuids") or entity.get("disk_list") or entity.get("disks") or []
    return StoragePool(
        source=source,
        uuid=entity.get("storagePoolUuid") or entity.get("storage_pool_uuid", ""),
        name=entity.get("name", ""),
        capacity_bytes=entity.get("capacity") or entity.get("max_capacity"),
        used_bytes=usage.get("storage.usage_bytes") or entity.get("usage_bytes"),
        disk_count=len(disks) if isinstance(disks, list) else None,
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> ClustermgmtResult:
    errors: list[CollectionError] = []

    try:
        raw_clusters = await client.get_v4_paginated(
            await client.v4_path("clustermgmt", "config/clusters")
        )
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_CLUSTERMGMT_NAMESPACE,
                cluster_uuid=None,
                message=f"Cluster-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )
        return ClustermgmtResult(clusters=[], errors=errors)

    # PC-wide v2 fetches (see module docstring for why these three -- unlike Data
    # Protection below -- are fetched once against the PC itself instead of once
    # per cluster against that cluster's own VIP).
    pc_host = client.pc_host()

    hardware_by_uuid: dict[str, dict[str, Any]] = {}
    try:
        raw_v2_hosts = await client.get_v2_entities(pc_host, _HOSTS_V2_PATH)
        hardware_by_uuid = {h["uuid"]: h for h in raw_v2_hosts if h.get("uuid")}
    except PrismNotFoundError:
        pass  # the old API is gone: firmware comes from LCM, the rest from the v4 host
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_HOST_HARDWARE_NAMESPACE,
                cluster_uuid=None,
                message=f"BIOS/BMC/HBA-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )

    lifecycle_by_uuid: dict[str, dict[str, str]] = {}
    software_inventory: list[SoftwareComponent] = []
    try:
        lifecycle_entities = await client.get_v4_paginated(_LIFECYCLE_ENTITIES_PATH)
        lifecycle_by_uuid = _lifecycle_hardware_by_host(lifecycle_entities)
        lifecycle_source = SourceInfo(
            namespace=_LIFECYCLE_NAMESPACE, api_version=_API_VERSION, collected_at=clock()
        )
        software_inventory = [
            _software_from_lifecycle(e, source=lifecycle_source)
            for e in lifecycle_entities
            if e.get("entityType") == "SOFTWARE"
        ]
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_LIFECYCLE_NAMESPACE,
                cluster_uuid=None,
                message=f"LCM-Firmware-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )

    disks_by_host_uuid: dict[str, list[Disk]] = {}
    raw_disks_by_cluster: dict[str, list[dict[str, Any]]] = {}
    try:
        disk_source = SourceInfo(
            namespace=_CLUSTERMGMT_NAMESPACE, api_version=_API_VERSION, collected_at=clock()
        )
        raw_v4_disks = await client.get_v4_paginated(_DISKS_V4_PATH)
        for raw_disk in raw_v4_disks:
            raw_disks_by_cluster.setdefault(raw_disk.get("clusterExtId") or "", []).append(raw_disk)
            node_uuid = raw_disk.get("nodeExtId")
            if node_uuid:
                disks_by_host_uuid.setdefault(node_uuid, []).append(
                    _disk_from_v4(raw_disk, source=disk_source)
                )
    except PrismError as exc:
        try:
            disk_source = SourceInfo(
                namespace=_CLUSTERMGMT_NAMESPACE,
                api_version=_V2_API_VERSION,
                collected_at=clock(),
            )
            raw_v2_disks = await client.get_v2_entities(pc_host, _DISKS_V2_PATH)
            for raw_disk in raw_v2_disks:
                node_uuid = raw_disk.get("node_uuid")
                if node_uuid:
                    disks_by_host_uuid.setdefault(node_uuid, []).append(
                        _disk_from_v2(raw_disk, source=disk_source)
                    )
        except PrismError as fallback_exc:
            errors.append(
                CollectionError(
                    namespace=_CLUSTERMGMT_NAMESPACE,
                    cluster_uuid=None,
                    message=f"Disk-Abruf fehlgeschlagen: {exc} Alte API: {fallback_exc}",
                    occurred_at=clock(),
                )
            )

    # Containers come from v4. Only a Prism Central without this resource is asked
    # through v2, where the same list has other field names.
    containers_by_cluster: dict[str, list[StorageContainer]] = {}
    try:
        path = await client.v4_path("clustermgmt", "config/storage-containers")
        source = SourceInfo(
            namespace=_STORAGE_NAMESPACE, api_version=path.split("/")[3], collected_at=clock()
        )
        for raw in await client.get_v4_paginated(path):
            containers_by_cluster.setdefault(raw.get("clusterExtId") or "", []).append(
                _storage_container_from_v4(raw, source=source)
            )
    except PrismError as v4_error:
        source = SourceInfo(
            namespace=_STORAGE_NAMESPACE, api_version=_V2_API_VERSION, collected_at=clock()
        )
        try:
            for raw in await client.get_v2_entities(pc_host, _STORAGE_CONTAINERS_V2_PATH):
                containers_by_cluster.setdefault(raw.get("cluster_uuid") or "", []).append(
                    _storage_container_from_v2(raw, source=source)
                )
        except PrismError as exc:
            errors.append(
                CollectionError(
                    namespace=_STORAGE_NAMESPACE,
                    cluster_uuid=None,
                    message="Storage-Container-Abruf fehlgeschlagen: "
                    + str(v4_error if isinstance(exc, PrismNotFoundError) else exc),
                    occurred_at=clock(),
                )
            )

    clusters: list[Cluster] = []
    for raw_cluster in raw_clusters:
        if _is_prism_central_entity_v4(raw_cluster):
            continue
        cluster_source = SourceInfo(
            namespace=_CLUSTERMGMT_NAMESPACE, api_version=_API_VERSION, collected_at=clock()
        )
        cluster = _cluster_from_v4(raw_cluster, source=cluster_source)
        ext_id = cluster.uuid

        try:
            raw_hosts = await client.get_v4_paginated(_HOSTS_PATH_TMPL.format(ext_id=ext_id))
        except PrismError as exc:
            errors.append(
                CollectionError(
                    namespace=_CLUSTERMGMT_NAMESPACE,
                    cluster_uuid=ext_id,
                    message=f"Host-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            )
            raw_hosts = []

        # Prism Central's PC-wide v2 /hosts response often omits PSU sensors.
        # In that case, try the same hardware resource directly on Prism Element
        # through the cluster VIP. This is best-effort because environments where
        # the PC account is not also authorized in PE will return 401/403.
        cluster_hardware_by_uuid = dict(hardware_by_uuid)
        missing_psu_ids: set[str] = set()
        for raw_host in raw_hosts:
            host_uuid = raw_host.get("extId")
            if isinstance(host_uuid, str) and not _raw_power_supplies(
                hardware_by_uuid.get(host_uuid)
            ):
                missing_psu_ids.add(host_uuid)
        if cluster.virtual_ip and missing_psu_ids:
            try:
                pe_hosts = await client.get_v2_entities(cluster.virtual_ip, _HOSTS_V2_PATH)
                for pe_host in pe_hosts:
                    host_uuid = pe_host.get("uuid") or pe_host.get("host_uuid")
                    pe_psus = _raw_power_supplies(pe_host)
                    if isinstance(host_uuid, str) and host_uuid in missing_psu_ids:
                        merged = {**pe_host, **cluster_hardware_by_uuid.get(host_uuid, {})}
                        if pe_psus:
                            merged["power_supply_list"] = pe_psus
                        if not _vendor(merged) and _vendor(pe_host):
                            merged["hardware_vendor"] = _vendor(pe_host)
                        cluster_hardware_by_uuid[host_uuid] = merged
            except PrismNotFoundError:
                pass
            except PrismError as exc:
                errors.append(
                    CollectionError(
                        namespace=_HOST_HARDWARE_NAMESPACE,
                        cluster_uuid=ext_id,
                        message=f"Prism-Element-PSU-Abruf fehlgeschlagen: {exc}",
                        occurred_at=clock(),
                    )
                )

        hypervisors = {
            ((raw_host.get("hypervisor") or {}).get("type") or "").upper() for raw_host in raw_hosts
        }
        if cluster.virtual_ip and hypervisors and hypervisors <= {"AHV", "KKVM", "KVM"}:
            try:
                raw_ha = await client.get_v2(cluster.virtual_ip, "/ha/")
                cluster.ahv_ha = AhvHa.model_validate(
                    {
                        **raw_ha,
                        "source": SourceInfo(
                            namespace="ahv-ha", api_version=_V2_API_VERSION, collected_at=clock()
                        ),
                    }
                )
            except PrismNotFoundError:
                pass
            except (PrismError, ValidationError, TypeError) as exc:
                errors.append(
                    CollectionError(
                        namespace="ahv-ha",
                        cluster_uuid=ext_id,
                        message=(
                            str(exc)
                            if isinstance(exc, PrismError)
                            else "Ungültige Prism-Element-HA-Antwort"
                        ),
                        occurred_at=clock(),
                    )
                )

        hosts: list[Host] = []
        embedded_cvms: list[Cvm] = []
        for raw_host in raw_hosts:
            host_source = SourceInfo(
                namespace=_CLUSTERMGMT_NAMESPACE, api_version=_API_VERSION, collected_at=clock()
            )
            host = _host_from_v4(raw_host, source=host_source)

            host = host.model_copy(update={"disks": disks_by_host_uuid.get(host.uuid, [])})
            host = _apply_host_hardware(
                host, cluster_hardware_by_uuid,
                source=SourceInfo(
                    namespace="host-hardware", api_version=_V2_API_VERSION, collected_at=clock()
                ),
            )
            host = _apply_lifecycle_hardware(host, lifecycle_by_uuid)
            if isinstance(raw_host.get("isSecureBooted"), bool):
                host = host.model_copy(update={
                    "secure_boot_enabled": raw_host["isSecureBooted"], "secure_boot_source": host_source,
                })
            if not host.gpus and raw_host.get("gpuList"):
                host = host.model_copy(update={
                    "gpus": [GpuDevice(source=host_source, name=str(g)) for g in raw_host["gpuList"]]
                })
            if ext_id and host.uuid:
                path = _HOSTS_PATH_TMPL.format(ext_id=quote(ext_id, safe=""))
                host.physical_nics = await inventory(
                    client,
                    f"{path}/{quote(host.uuid, safe='')}/host-nics",
                    HostNic,
                    resource="host-nics",
                    errors=errors,
                    clock=clock,
                    cluster_uuid=ext_id,
                )
            hosts.append(host)

            cvm = _cvm_from_host_v4(raw_host, source=host_source)
            if cvm is not None:
                embedded_cvms.append(cvm)

        cvms = embedded_cvms
        try:
            raw_cvms = await client.get_v4_paginated(_CVMS_PATH_TMPL.format(ext_id=ext_id))
            cvm_source = SourceInfo(
                namespace=_CLUSTERMGMT_NAMESPACE, api_version=_API_VERSION, collected_at=clock()
            )
            cvms = [_cvm_from_v4(cvm, source=cvm_source) for cvm in raw_cvms]
        except PrismError as exc:
            if not embedded_cvms:  # otherwise the hosts have already named their CVMs
                errors.append(
                    CollectionError(
                        namespace=_CLUSTERMGMT_NAMESPACE,
                        cluster_uuid=ext_id,
                        message=f"CVM-Ressourcen konnten nicht gelesen werden: {exc}",
                        occurred_at=clock(),
                    )
                )

        storage_containers = containers_by_cluster.get(ext_id, [])
        storage_pools: list[StoragePool] = []
        pool_error: PrismError | None = None
        if cluster.virtual_ip:
            # The names of the pools are only known to the old API of the cluster.
            pool_source = SourceInfo(
                namespace=_STORAGE_NAMESPACE, api_version="v1", collected_at=clock()
            )
            try:
                raw_pools = await client.get_v1_entities(cluster.virtual_ip, _STORAGE_POOLS_V1_PATH)
                storage_pools = [_storage_pool_from_v2(p, source=pool_source) for p in raw_pools]
            except PrismError as exc:
                pool_error = exc
            if not storage_containers:
                try:
                    storage_containers = [
                        _storage_container_from_v2(
                            c, source=pool_source.model_copy(update={"api_version": _V2_API_VERSION})
                        )
                        for c in await client.get_v2_entities(
                            cluster.virtual_ip, _STORAGE_CONTAINERS_V2_PATH
                        )
                    ]
                except PrismError:
                    pass  # the list from Prism Central has already been judged above
        if not storage_pools and raw_disks_by_cluster.get(ext_id):
            stats: dict[str, Any] = {}
            try:
                path = await client.v4_path("clustermgmt", f"stats/clusters/{quote(ext_id, safe='')}")
                answer = await client.get_v4(
                    path,
                    {**last_hour(clock()), "$select": "storageCapacityBytes,storageUsageBytes"},
                )
                stats = answer if isinstance(answer, dict) else {}
            except PrismError as exc:
                pool_error = pool_error or exc
            storage_pools = _storage_pools_from_v4(
                raw_disks_by_cluster[ext_id], stats,
                source=SourceInfo(
                    namespace=_STORAGE_NAMESPACE,
                    api_version=await client.v4_version("clustermgmt"), collected_at=clock(),
                ),
            )
            if all(p.used_bytes is not None for p in storage_pools):
                pool_error = None
        if pool_error is not None:
            errors.append(
                CollectionError(
                    namespace=_STORAGE_NAMESPACE,
                    cluster_uuid=ext_id,
                    message=f"Storage-Pool-Abruf fehlgeschlagen: {pool_error}",
                    occurred_at=clock(),
                )
            )
        if len(storage_pools) == 1:
            pool_uuid = storage_pools[0].uuid
            storage_containers = [
                c if c.storage_pool_uuid else c.model_copy(update={"storage_pool_uuid": pool_uuid})
                for c in storage_containers
            ]

        # Phase 3c: Data Protection (legacy Protection Domains / Remote Sites /
        # Schedules) -- also per-cluster v2, same VIP-targeting rationale as above.
        data_protection: DataProtection | None = None
        if cluster.virtual_ip:
            dp_source = SourceInfo(
                namespace=_DATA_PROTECTION_NAMESPACE,
                api_version=_V2_API_VERSION,
                collected_at=clock(),
            )
            protection_domains: list[ProtectionDomain] = []
            schedules: list[ProtectionDomainSchedule] = []
            remote_sites: list[RemoteSite] = []
            try:
                raw_pds = await client.get_v2_entities(cluster.virtual_ip, _PROTECTION_DOMAINS_PATH)
                protection_domains = [
                    _protection_domain_from_v2(pd, source=dp_source) for pd in raw_pds
                ]
                for pd in raw_pds:
                    schedules.extend(_schedules_from_v2(pd, source=dp_source))
            except PrismNotFoundError:
                pass  # protection domains belong to the old API and end with it
            except PrismError as exc:
                errors.append(
                    CollectionError(
                        namespace=_DATA_PROTECTION_NAMESPACE,
                        cluster_uuid=ext_id,
                        message=f"Protection-Domain-Abruf fehlgeschlagen: {exc}",
                        occurred_at=clock(),
                    )
                )
            try:
                raw_sites = await client.get_v2_entities(cluster.virtual_ip, _REMOTE_SITES_PATH)
                remote_sites = [_remote_site_from_v2(s, source=dp_source) for s in raw_sites]
            except PrismNotFoundError:
                pass  # protection domains belong to the old API and end with it
            except PrismError as exc:
                errors.append(
                    CollectionError(
                        namespace=_DATA_PROTECTION_NAMESPACE,
                        cluster_uuid=ext_id,
                        message=f"Remote-Site-Abruf fehlgeschlagen: {exc}",
                        occurred_at=clock(),
                    )
                )
            data_protection = DataProtection(
                protection_domains=protection_domains,
                remote_sites=remote_sites,
                schedules=schedules,
            )
        else:
            errors.append(
                CollectionError(
                    namespace=_DATA_PROTECTION_NAMESPACE,
                    cluster_uuid=ext_id,
                    message=(
                        "Data Protection uebersprungen: Cluster hat keine bekannte virtuelle IP."
                    ),
                    occurred_at=clock(),
                )
            )

        cluster = cluster.model_copy(
            update={
                "hosts": hosts,
                "cvms": cvms,
                "storage_pools": storage_pools,
                "storage_containers": storage_containers,
                "data_protection": data_protection,
            }
        )
        clusters.append(cluster)

    return ClustermgmtResult(
        clusters=clusters, software_inventory=software_inventory, errors=errors
    )
