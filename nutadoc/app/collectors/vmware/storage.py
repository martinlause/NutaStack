"""storage collector -- datastores (type, capacity, free space, accessibility)."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import as_bool, as_int, describe, error, get_list, source
from app.models.vmware_snapshot import VmwareDatastore
from app.vmware.client import VmwareClient
from app.vmware.errors import VmwareError

_NAMESPACE = "storage"


@dataclass
class StorageResult(CollectorOutcome):
    datastores: list[VmwareDatastore] = field(default_factory=list)


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> StorageResult:
    result = StorageResult()
    src = source(client, _NAMESPACE, clock)
    for item in await get_list(client, _NAMESPACE, "/vcenter/datastore", result.errors, clock):
        ds_id = str(item.get("datastore", ""))
        ds = VmwareDatastore(
            source=src,
            id=ds_id,
            name=str(item.get("name", "")),
            type=str(item.get("type", "")),
            capacity_bytes=as_int(item.get("capacity")),
            free_bytes=as_int(item.get("free_space")),
        )
        try:
            detail = await client.get(f"/vcenter/datastore/{ds_id}")
            if isinstance(detail, dict):
                ds.accessible = as_bool(detail.get("accessible"))
                ds.multiple_host_access = as_bool(detail.get("multiple_host_access"))
                ds.thin_provisioning_supported = as_bool(detail.get("thin_provisioning_supported"))
        except VmwareError as exc:
            result.errors.append(
                error(
                    _NAMESPACE, f"Details zu Datastore {ds.name or ds_id}: {describe(exc)}", clock
                )
            )
        result.datastores.append(ds)
    return result
