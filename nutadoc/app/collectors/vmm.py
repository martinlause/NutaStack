"""vmm collector -- VMs (see docs/phasenplan.md Phase 3: "standardmäßig aus, per
Flag zuschaltbar"). The "aus/an"-switch itself lives in the orchestrator
(app/collectors/orchestrator.py), which simply doesn't call collect() here unless
asked to -- this module always does its job when invoked, same as every other
collector. Field paths are best-effort, NOT verified against a real Prism Central
-- see docs/prism-v4-api-notes.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import CollectionError, GpuDevice, SourceInfo, VirtualDisk, VirtualMachine
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_NAMESPACE = "vmm"
_API_VERSION = "v4.0"

_VMS_PATH = "/api/vmm/v4.0/ahv/config/vms"


@dataclass
class VmmResult(CollectorOutcome):
    vms: list[VirtualMachine] = field(default_factory=list)


def _vm_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> VirtualMachine:
    cluster_ref = entity.get("cluster") or {}
    num_sockets = entity.get("numSockets")
    cores_per_socket = entity.get("numCoresPerSocket")
    vcpus = (
        num_sockets * cores_per_socket
        if isinstance(num_sockets, int) and isinstance(cores_per_socket, int)
        else None
    )
    nics = entity.get("nics") or []
    ip_addresses = [
        addr.get("value")
        for nic in nics
        for addr in ((nic.get("networkInfo") or {}).get("ipv4Info") or {}).get(
            "learnedIpAddresses", []
        )
        if addr.get("value")
    ]
    raw_disks = entity.get("disks") or []
    disks: list[VirtualDisk] = []
    for position, raw_disk in enumerate(raw_disks):
        backing = raw_disk.get("backingInfo") or raw_disk.get("backing_info") or raw_disk
        address = raw_disk.get("diskAddress") or raw_disk.get("disk_address") or {}
        container = backing.get("storageContainer") or backing.get("storage_container") or {}
        storage_config = backing.get("storageConfig") or backing.get("storage_config") or {}
        allocated = backing.get("diskSizeBytes")
        if allocated is None:
            allocated = backing.get("sizeBytes")
        disks.append(
            VirtualDisk(
                uuid=str(
                    backing.get("diskExtId")
                    or backing.get("disk_ext_id")
                    or raw_disk.get("extId")
                    or ""
                ),
                index=address.get("index") if address.get("index") is not None else position,
                bus_type=address.get("busType")
                or address.get("bus_type")
                or address.get("adapterType"),
                allocated_bytes=int(allocated) if allocated is not None else None,
                storage_container_uuid=container.get("extId") or container.get("ext_id"),
                is_migration_in_progress=backing.get("isMigrationInProgress"),
                is_flash_mode_enabled=storage_config.get("isFlashModeEnabled"),
            )
        )
    category_values = entity.get("categories") or []
    categories = [str(x.get("extId") or x.get("name") or x) for x in category_values]
    raw_gpus = entity.get("gpus")
    gpus = (
        [
            GpuDevice(
                source=source,
                name=gpu.get("name") or (gpu.get("gpuDevice") or {}).get("name"),
                mode=gpu.get("mode"),
                status=gpu.get("status"),
                vendor=gpu.get("vendor"),
            )
            for gpu in raw_gpus if isinstance(gpu, dict)
        ]
        if isinstance(raw_gpus, list) else None
    )
    return VirtualMachine(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("name", ""),
        cluster_uuid=cluster_ref.get("extId"),
        host_uuid=(entity.get("host") or entity.get("hostReference") or {}).get("extId"),
        power_state=entity.get("powerState"),
        vcpus=vcpus,
        memory_bytes=entity.get("memorySizeBytes"),
        ip_addresses=ip_addresses,
        mac_addresses=[
            str(n.get("networkInfo", {}).get("macAddress") or n.get("macAddress"))
            for n in nics
            if n.get("networkInfo", {}).get("macAddress") or n.get("macAddress")
        ],
        subnet_uuids=[
            str((n.get("networkInfo", {}).get("subnet") or n.get("subnet") or {}).get("extId"))
            for n in nics
            if (n.get("networkInfo", {}).get("subnet") or n.get("subnet") or {}).get("extId")
        ],
        categories=categories,
        disks=disks,
        gpus=gpus,
        disk_count=len(disks),
        disk_capacity_bytes=sum(d.allocated_bytes or 0 for d in disks),
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> VmmResult:
    try:
        raw_vms = await client.get_v4_paginated(_VMS_PATH)
    except PrismError as exc:
        return VmmResult(
            vms=[],
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"VM-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            ],
        )

    vms = [
        _vm_from_v4(
            v,
            source=SourceInfo(namespace=_NAMESPACE, api_version=_API_VERSION, collected_at=clock()),
        )
        for v in raw_vms
    ]
    return VmmResult(vms=vms, errors=[])
