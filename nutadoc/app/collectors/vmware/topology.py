"""topology collector -- datacenters, folders, clusters, hosts, resource pools.

Host -> cluster/datacenter assignment comes from filtered list calls (one per cluster /
datacenter), because the host list itself does not say where a host lives."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import as_bool, as_int, describe, error, get_list, source, sub
from app.models.snapshot import CollectionError
from app.models.vmware_snapshot import (
    Datacenter,
    Folder,
    ResourceAllocation,
    VmwareCluster,
    VmwareHost,
    VmwareResourcePool,
)
from app.vmware.client import VmwareClient
from app.vmware.errors import VmwareError

_NAMESPACE = "topology"


@dataclass
class TopologyResult(CollectorOutcome):
    datacenters: list[Datacenter] = field(default_factory=list)
    folders: list[Folder] = field(default_factory=list)
    clusters: list[VmwareCluster] = field(default_factory=list)
    hosts: list[VmwareHost] = field(default_factory=list)
    resource_pools: list[VmwareResourcePool] = field(default_factory=list)


def _allocation(raw: object) -> ResourceAllocation | None:
    if not isinstance(raw, dict):
        return None
    shares = sub(raw, "shares")
    return ResourceAllocation(
        reservation=as_int(raw.get("reservation")),
        limit=as_int(raw.get("limit")),
        expandable_reservation=as_bool(raw.get("expandable_reservation")),
        shares_level=shares.get("level") if isinstance(shares.get("level"), str) else None,
        shares=as_int(shares.get("shares")),
    )


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> TopologyResult:
    result = TopologyResult()
    src = source(client, _NAMESPACE, clock)
    errors = result.errors

    for item in await get_list(client, _NAMESPACE, "/vcenter/datacenter", errors, clock):
        result.datacenters.append(
            Datacenter(
                source=src, id=str(item.get("datacenter", "")), name=str(item.get("name", ""))
            )
        )
    for item in await get_list(client, _NAMESPACE, "/vcenter/folder", errors, clock):
        result.folders.append(
            Folder(
                source=src,
                id=str(item.get("folder", "")),
                name=str(item.get("name", "")),
                type=str(item.get("type", "")),
            )
        )

    for item in await get_list(client, _NAMESPACE, "/vcenter/cluster", errors, clock):
        cluster_id = str(item.get("cluster", ""))
        pool_id: str | None = None
        try:
            detail = await client.get(f"/vcenter/cluster/{cluster_id}")
            if isinstance(detail, dict):
                pool_id = detail.get("resource_pool")
        except VmwareError as exc:
            errors.append(_detail_error(f"Cluster {cluster_id}", exc, clock))
        result.clusters.append(
            VmwareCluster(
                source=src,
                id=cluster_id,
                name=str(item.get("name", "")),
                ha_enabled=as_bool(item.get("ha_enabled")),
                drs_enabled=as_bool(item.get("drs_enabled")),
                resource_pool_id=pool_id if isinstance(pool_id, str) else None,
            )
        )

    host_cluster: dict[str, str] = {}
    for cluster in result.clusters:
        for item in await get_list(
            client,
            _NAMESPACE,
            "/vcenter/host",
            errors,
            clock,
            params=client.filter_params(clusters=cluster.id),
        ):
            host_cluster[str(item.get("host", ""))] = cluster.id
    host_datacenter: dict[str, str] = {}
    for dc in result.datacenters:
        for item in await get_list(
            client,
            _NAMESPACE,
            "/vcenter/host",
            errors,
            clock,
            params=client.filter_params(datacenters=dc.id),
        ):
            host_datacenter[str(item.get("host", ""))] = dc.id
    for item in await get_list(client, _NAMESPACE, "/vcenter/host", errors, clock):
        host_id = str(item.get("host", ""))
        result.hosts.append(
            VmwareHost(
                source=src,
                id=host_id,
                name=str(item.get("name", "")),
                connection_state=str(item.get("connection_state", "")),
                power_state=str(item.get("power_state", "")),
                cluster_id=host_cluster.get(host_id),
                datacenter_id=host_datacenter.get(host_id),
            )
        )

    for item in await get_list(client, _NAMESPACE, "/vcenter/resource-pool", errors, clock):
        pool_id = str(item.get("resource_pool", ""))
        pool = VmwareResourcePool(source=src, id=pool_id, name=str(item.get("name", "")))
        try:
            detail = await client.get(f"/vcenter/resource-pool/{pool_id}")
            if isinstance(detail, dict):
                pool.cpu = _allocation(detail.get("cpu_allocation"))
                pool.memory = _allocation(detail.get("memory_allocation"))
                pool.child_ids = [str(c) for c in detail.get("resource_pools") or []]
        except VmwareError as exc:
            errors.append(_detail_error(f"Ressourcenpool {pool_id}", exc, clock))
        result.resource_pools.append(pool)
    return result


def _detail_error(what: str, exc: VmwareError, clock: Clock) -> CollectionError:
    return error(_NAMESPACE, f"Details zu {what} nicht lesbar: {describe(exc)}", clock)
