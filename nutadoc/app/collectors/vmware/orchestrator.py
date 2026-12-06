"""Runs all vCenter collectors in parallel and assembles the VmwareSnapshot -- the
VMware counterpart of app.collectors.orchestrator, with the same failure isolation:
a collector that raises unexpectedly costs only its own contribution plus one
CollectionError."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware import appliance, networks, soap, storage, tags, topology, vms
from app.models.snapshot import CollectionError, CollectionRun
from app.models.vmware_snapshot import VmwareSnapshot, VmwareSnapshotMetadata
from app.vmware.client import VmwareClient

ProgressCallback = Callable[[str], None]

_COLLECTORS: dict[str, Callable[[VmwareClient], Awaitable[CollectorOutcome]]] = {
    "appliance": appliance.collect,
    "topology": topology.collect,
    "storage": storage.collect,
    "networks": networks.collect,
    "tags": tags.collect,
}


def collector_names(*, collect_vms: bool, collect_soap: bool = True) -> list[str]:
    return [*_COLLECTORS, *(["vms"] if collect_vms else []), *(["soap"] if collect_soap else [])]


async def run_collection(
    client: VmwareClient,
    metadata: VmwareSnapshotMetadata,
    *,
    collect_vms: bool = True,
    collect_soap: bool = True,
    clock: Clock = utcnow,
    on_progress: ProgressCallback | None = None,
) -> VmwareSnapshot:
    collectors = dict(_COLLECTORS)
    if collect_vms:
        collectors["vms"] = vms.collect
    if collect_soap:
        collectors["soap"] = soap.collect

    results: dict[str, Any] = {}
    errors: list[CollectionError] = []
    runs: dict[str, CollectionRun] = {}

    async def run_one(name: str, fn: Callable[[VmwareClient], Awaitable[CollectorOutcome]]) -> None:
        try:
            results[name] = await fn(client)
        except Exception as exc:  # noqa: BLE001 -- one collector must never take the run down
            errors.append(
                CollectionError(
                    namespace=name,
                    message=f"Collector unerwartet fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            )
        finally:
            result = results.get(name)
            runs[name] = CollectionRun(
                collector=name,
                status=(
                    "failed" if result is None else "with_errors" if result.errors else "completed"
                ),
                finished_at=clock(),
                error_namespaces=sorted({e.namespace for e in result.errors}) if result else [name],
            )
            if on_progress is not None:
                on_progress(name)

    await asyncio.gather(*(run_one(n, f) for n, f in collectors.items()))
    for result in results.values():
        errors.extend(result.errors)

    appliance_r = results.get("appliance")
    topology_r = results.get("topology")
    storage_r = results.get("storage")
    networks_r = results.get("networks")
    tags_r = results.get("tags")
    vms_r = results.get("vms")
    soap_r = results.get("soap")
    return VmwareSnapshot(
        metadata=metadata,
        vcenter=appliance_r.vcenter if appliance_r else None,
        datacenters=topology_r.datacenters if topology_r else [],
        folders=topology_r.folders if topology_r else [],
        clusters=topology_r.clusters if topology_r else [],
        hosts=topology_r.hosts if topology_r else [],
        resource_pools=topology_r.resource_pools if topology_r else [],
        datastores=storage_r.datastores if storage_r else [],
        networks=networks_r.networks if networks_r else [],
        tag_categories=tags_r.categories if tags_r else [],
        tags=tags_r.tags if tags_r else [],
        vms=vms_r.vms if vms_r else [],
        host_details=soap_r.host_details if soap_r else [],
        cluster_details=soap_r.cluster_details if soap_r else [],
        distributed_switches=soap_r.distributed_switches if soap_r else [],
        alarms=soap_r.alarms if soap_r else [],
        roles=soap_r.roles if soap_r else [],
        permissions=soap_r.permissions if soap_r else [],
        licenses=soap_r.licenses if soap_r else [],
        collection_errors=errors,
        collection_runs=[runs[n] for n in collectors]
        + ([] if collect_vms else [CollectionRun(collector="vms", status="not_requested")])
        + ([] if collect_soap else [CollectionRun(collector="soap", status="not_requested")]),
    )
