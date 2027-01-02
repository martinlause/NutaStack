"""Services on top of the clusters: Kubernetes (NKP), Volumes and Objects."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.v4 import Reader, address, enum, flag, number, text
from app.models.snapshot import (
    Bucket,
    KubernetesCluster,
    KubernetesNode,
    ObjectStore,
    SourceInfo,
    VirtualMachine,
    VolumeGroup,
)
from app.prism.client import PrismClient

# The Nutanix provider for the Cluster API puts this category on every VM of a
# Kubernetes cluster (DefaultCAPICategoryKeyForName in cluster-api-provider-nutanix).
KUBERNETES_CATEGORY = "KubernetesClusterName"
_MAX_GROUPS = 400


@dataclass
class PlatformsResult(CollectorOutcome):
    kubernetes_clusters: list[KubernetesCluster] = field(default_factory=list)
    volume_groups: list[VolumeGroup] = field(default_factory=list)
    object_stores: list[ObjectStore] = field(default_factory=list)


def kubernetes_from_vms(
    vms: list[VirtualMachine], categories: dict[str, str], source: SourceInfo
) -> list[KubernetesCluster]:
    """Group the VMs by their Kubernetes category. Roles come from the names."""
    groups: dict[tuple[str, str | None], list[VirtualMachine]] = defaultdict(list)
    for vm in vms:
        name = next((categories[c] for c in vm.categories if c in categories), None)
        if name:
            groups[name, vm.cluster_uuid].append(vm)
    found = []
    for (name, cluster_uuid), members in sorted(groups.items(), key=lambda e: (e[0][0], e[0][1] or "")):
        roles = {}
        for vm in members:
            rest = vm.name.casefold().removeprefix(name.casefold())
            if any(mark in rest for mark in ("control-plane", "controlplane", "-cp-", "master")):
                roles[vm.uuid] = "control"
            elif any(mark in rest for mark in ("-md-", "worker", "node-pool", "nodepool", "-np-")):
                roles[vm.uuid] = "worker"
        if "worker" in roles.values() and "control" not in roles.values():
            # The Cluster API names workers after their machine deployment and leaves
            # the control plane without a mark.
            roles = {vm.uuid: roles.get(vm.uuid, "control") for vm in members}
        found.append(
            KubernetesCluster(
                source=source, name=name, cluster_uuid=cluster_uuid,
                nodes=[
                    KubernetesNode(
                        uuid=vm.uuid, name=vm.name, role=roles.get(vm.uuid, ""), vcpus=vm.vcpus,
                        memory_bytes=vm.memory_bytes, host_uuid=vm.host_uuid,
                        power_state=vm.power_state, ip_addresses=vm.ip_addresses,
                    )
                    for vm in sorted(members, key=lambda v: (roles.get(v.uuid) != "control", v.name))
                ],
            )
        )
    return found


async def _kubernetes(reader: Reader) -> list[KubernetesCluster]:
    from app.collectors.vmm import _VMS_PATH, _vm_from_v4
    from app.prism.errors import PrismError

    found = await reader.list(
        "prism", "config/categories", area="kubernetes",
        extra_params={"$filter": f"key eq '{KUBERNETES_CATEGORY}'"},
    )
    categories = {
        str(x["extId"]): text(x.get("value"), 200)
        for x in found or [] if x.get("key") == KUBERNETES_CATEGORY and x.get("extId")
    }
    if not categories:
        return []
    # A VM that was read through the old API names the category instead of its id.
    categories |= {f"{KUBERNETES_CATEGORY}:{value}": value for value in categories.values()}
    source = SourceInfo(namespace="vmm", api_version="v4.0", collected_at=reader.clock())
    try:
        raw = await reader.client.get_v4_paginated(_VMS_PATH, limit=100)
    except PrismError as exc:
        reader.fail("kubernetes", str(exc))
        return []
    return kubernetes_from_vms([_vm_from_v4(x, source=source) for x in raw], categories, source)


async def _volumes(reader: Reader) -> list[VolumeGroup]:
    raw = await reader.list("volumes", "config/volume-groups", area="volumes", max_items=_MAX_GROUPS)
    if not raw:
        return []
    if len(raw) == _MAX_GROUPS:
        reader.fail("volumes", f"Nur die ersten {_MAX_GROUPS} Volume Groups wurden gelesen.")
    version = await reader.client.v4_version("volumes")
    source = SourceInfo(namespace="volumes", api_version=version, collected_at=reader.clock())
    clients = {
        str(c.get("extId")): text(c.get("iscsiInitiatorName") or address(c.get("iscsiInitiatorNetworkId")), 300)
        for c in await reader.list("volumes", "config/iscsi-clients", area="volumes") or []
    }

    async def one(entity: dict[str, Any]) -> VolumeGroup:
        uid = str(entity.get("extId") or "")
        base = f"config/volume-groups/{quote(uid, safe='')}"
        disks, vms, external = await asyncio.gather(
            reader.list("volumes", f"{base}/disks", area="volumes"),
            reader.list("volumes", f"{base}/vm-attachments", area="volumes"),
            reader.list("volumes", f"{base}/external-iscsi-attachments", area="volumes"),
        )
        sizes = [number(d.get("diskSizeBytes")) for d in disks or []]
        return VolumeGroup(
            source=source, uuid=uid, name=text(entity.get("name")),
            description=text(entity.get("description")) or None,
            cluster_uuid=entity.get("clusterReference"), sharing=enum(entity.get("sharingStatus")),
            usage=enum(entity.get("usageType")), protocol=enum(entity.get("protocol")),
            target=text(entity.get("targetName"), 300) or None,
            authentication=enum(entity.get("enabledAuthentications")),
            flash_mode=flag(((entity.get("storageFeatures") or {}).get("flashMode") or {}).get("isEnabled")),
            disk_count=None if disks is None else len(disks),
            size_bytes=sum(sizes) if disks is not None and None not in sizes else None,
            storage_container_uuids=sorted({str(d["storageContainerId"]) for d in disks or [] if d.get("storageContainerId")}),
            vm_uuids=[str(v["extId"]) for v in vms or [] if v.get("extId")],
            clients=[clients.get(str(c.get("extId")), str(c.get("extId") or "")) for c in external or []],
        )

    return list(await asyncio.gather(*(one(x) for x in raw if not x.get("isHidden"))))


def _count(value: Any) -> int | None:
    """Objects answers -1 when it does not know a number."""
    found = number(value)
    return None if found is None or found < 0 else found


async def _objects(reader: Reader) -> list[ObjectStore]:
    raw = await reader.list("objects", "config/object-stores", area="objects")
    if not raw:
        return []
    version = await reader.client.v4_version("objects")
    source = SourceInfo(namespace="objects", api_version=version, collected_at=reader.clock())

    async def one(entity: dict[str, Any]) -> ObjectStore:
        uid = str(entity.get("extId") or "")
        buckets = await reader.list(
            "objects", f"config/object-stores/{quote(uid, safe='')}/buckets", area="objects"
        )
        size = number(entity.get("totalCapacityGiB"))
        return ObjectStore(
            source=source, uuid=uid, name=text(entity.get("name")),
            version=text(entity.get("deploymentVersion"), 80) or None,
            domain=text(entity.get("domain"), 255) or None, state=enum(entity.get("state")),
            cluster_uuid=entity.get("clusterExtId"), workers=number(entity.get("numWorkerNodes")),
            capacity_bytes=size * 2**30 if size else None, used_bytes=_count(entity.get("storageUsageBytes")),
            object_count=_count(entity.get("objectCount")), bucket_count=_count(entity.get("bucketCount")),
            public_ips=[x for ip in entity.get("publicNetworkIps") or [] if (x := address(ip))],
            message=text(entity.get("errorMessage")) or None,
            buckets=[
                Bucket(
                    name=text(b.get("name"), 120), versioning=enum(b.get("versioningState")),
                    object_lock=flag(b.get("isObjectLockEnabled")),
                    lock_days=round(seconds / 86400) if (seconds := number(b.get("objectLockRetentionSecs"))) else None,
                    nfs=flag(b.get("isMultiProtocolAccessEnabled")), website=flag(b.get("isStaticWebsiteEnabled")),
                    objects=_count(b.get("objectCount")), used_bytes=_count(b.get("storageUsageBytes")),
                    tiered_bytes=_count(b.get("tieredUsageBytes")),
                    replicated=any(
                        r.get("isReplicationSource") for r in b.get("replicationRelations") or [] if isinstance(r, dict)
                    ),
                )
                for b in buckets or []
            ],
        )

    return list(await asyncio.gather(*(one(x) for x in raw)))


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> PlatformsResult:
    reader = Reader(client, clock)
    kubernetes, volumes, objects = await asyncio.gather(
        _kubernetes(reader), _volumes(reader), _objects(reader)
    )
    return PlatformsResult(
        kubernetes_clusters=kubernetes, volume_groups=volumes, object_stores=objects, errors=reader.errors
    )
