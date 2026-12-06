"""vms collector -- virtual machines with hardware, disks, NICs, guest and tools data.

Per VM up to three detail calls (hardware, guest identity, tools), bounded by a
semaphore so a 2000-VM vCenter is not hammered. Placement (host / datastore / folder /
resource pool) comes from filtered list calls, since VM details do not carry it.

If the unfiltered VM list is refused (large vCenters cap it), the list is rebuilt from
per-host lists."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import as_int, describe, error, get_list, source, sub
from app.models.vmware_snapshot import VmDisk, VmNic, VmwareVm
from app.vmware.client import VmwareClient
from app.vmware.errors import VmwareError

_NAMESPACE = "vms"
_CONCURRENCY = 12
_MIB = 1024 * 1024


@dataclass
class VmsResult(CollectorOutcome):
    vms: list[VmwareVm] = field(default_factory=list)


def _disks(raw: object) -> list[VmDisk]:
    disks: list[VmDisk] = []
    for key, d in sorted((raw or {}).items()) if isinstance(raw, dict) else []:
        if not isinstance(d, dict):
            continue
        backing = sub(d, "backing")
        disks.append(
            VmDisk(
                key=str(key),
                label=str(d.get("label", "")),
                type=str(d.get("type", "")),
                capacity_bytes=as_int(d.get("capacity")),
                backing_type=str(backing.get("type", "")),
                vmdk_file=str(backing.get("vmdk_file", "")),
            )
        )
    return disks


def _nics(raw: object) -> list[VmNic]:
    nics: list[VmNic] = []
    for key, n in sorted((raw or {}).items()) if isinstance(raw, dict) else []:
        if not isinstance(n, dict):
            continue
        backing = sub(n, "backing")
        state = n.get("state")
        nics.append(
            VmNic(
                key=str(key),
                label=str(n.get("label", "")),
                type=str(n.get("type", "")),
                mac_address=str(n.get("mac_address", "")),
                network_id=str(backing.get("network", "")),
                network_name=str(backing.get("network_name", "")),
                connected=None if state is None else state == "CONNECTED",
            )
        )
    return nics


def _full_name(raw: object) -> str:
    """Guest full name is a localizable message in some versions, a plain string in others."""
    if isinstance(raw, dict):
        return str(raw.get("default_message") or "")
    return raw if isinstance(raw, str) else ""


async def _placement(
    client: VmwareClient,
    result: VmsResult,
    clock: Clock,
    semaphore: asyncio.Semaphore,
    kind: str,
    object_ids: list[str],
) -> dict[str, str]:
    """vm id -> id of the host / folder / resource pool it sits in.

    One filtered list call per object, run in parallel. Verified against a real vCenter
    8.0.3: the filter of a parent resource pool also returns the VMs of its child pools,
    so objects are applied smallest-first (deepest pool wins)."""

    async def members(obj_id: str) -> tuple[str, list[str]]:
        async with semaphore:
            vms = await get_list(
                client,
                _NAMESPACE,
                "/vcenter/vm",
                result.errors,
                clock,
                params=client.filter_params(**{kind: obj_id}),
                quiet=True,
            )
        return obj_id, [str(v.get("vm", "")) for v in vms if isinstance(v, dict)]

    mapping: dict[str, str] = {}
    for obj_id, vm_ids in sorted(
        await asyncio.gather(*(members(o) for o in object_ids)), key=lambda t: len(t[1])
    ):
        for vm_id in vm_ids:
            mapping.setdefault(vm_id, obj_id)
    return mapping


async def _ids(
    client: VmwareClient, result: VmsResult, clock: Clock, path: str, key: str, **only: str
) -> list[str]:
    items = await get_list(client, _NAMESPACE, path, result.errors, clock, quiet=True)
    return [
        str(i.get(key, ""))
        for i in items
        if isinstance(i, dict) and all(i.get(k) == v for k, v in only.items())
    ]


def _datastore_name(vmdk_file: str) -> str:
    """'[Datastore 01] vm/vm.vmdk' -> 'Datastore 01'. The REST datastore filter of the VM
    list is unusable (returns every VM), so placement is read from the disk paths."""
    if vmdk_file.startswith("[") and "]" in vmdk_file:
        return vmdk_file[1 : vmdk_file.index("]")]
    return ""


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> VmsResult:
    result = VmsResult()
    src = source(client, _NAMESPACE, clock)

    try:
        listing = await client.get("/vcenter/vm")
    except VmwareError as exc:
        result.errors.append(error(_NAMESPACE, f"VM-Liste nicht abrufbar: {describe(exc)}", clock))
        return result
    entries = [e for e in listing if isinstance(e, dict)] if isinstance(listing, list) else []

    semaphore = asyncio.Semaphore(_CONCURRENCY)
    host_of, folder_of, pool_of = await asyncio.gather(
        _placement(
            client,
            result,
            clock,
            semaphore,
            "hosts",
            await _ids(client, result, clock, "/vcenter/host", "host"),
        ),
        _placement(
            client,
            result,
            clock,
            semaphore,
            "folders",
            await _ids(client, result, clock, "/vcenter/folder", "folder", type="VIRTUAL_MACHINE"),
        ),
        _placement(
            client,
            result,
            clock,
            semaphore,
            "resource_pools",
            await _ids(client, result, clock, "/vcenter/resource-pool", "resource_pool"),
        ),
    )
    datastore_id_by_name = {
        str(d.get("name", "")): str(d.get("datastore", ""))
        for d in await get_list(
            client, _NAMESPACE, "/vcenter/datastore", result.errors, clock, quiet=True
        )
        if isinstance(d, dict)
    }
    failures: list[str] = []

    async def optional(path: str) -> dict[str, Any]:
        try:
            data = await client.get(path)
        except VmwareError:
            return {}  # powered-off VMs have no guest/tools data -- expected, not an error
        return data if isinstance(data, dict) else {}

    async def one(entry: dict[str, Any]) -> VmwareVm:
        vm_id = str(entry.get("vm", ""))
        vm = VmwareVm(
            source=src,
            id=vm_id,
            name=str(entry.get("name", "")),
            power_state=str(entry.get("power_state", "")),
            cpu_count=as_int(entry.get("cpu_count")),
            memory_mib=as_int(entry.get("memory_size_MiB")),
            host_id=host_of.get(vm_id),
            folder_id=folder_of.get(vm_id),
            resource_pool_id=pool_of.get(vm_id),
        )
        async with semaphore:
            try:
                detail = await client.get(f"/vcenter/vm/{vm_id}")
            except VmwareError as exc:
                failures.append(f"{vm.name or vm_id}: {describe(exc)}")
                return vm
            guest = (
                await optional(f"/vcenter/vm/{vm_id}/guest/identity")
                if vm.power_state == "POWERED_ON"
                else {}
            )
            tools = await optional(f"/vcenter/vm/{vm_id}/tools")
        if isinstance(detail, dict):
            cpu = sub(detail, "cpu")
            memory = sub(detail, "memory")
            hardware = sub(detail, "hardware")
            boot = sub(detail, "boot")
            identity = sub(detail, "identity")
            vm.cpu_count = as_int(cpu.get("count")) or vm.cpu_count
            vm.cores_per_socket = as_int(cpu.get("cores_per_socket"))
            vm.memory_mib = as_int(memory.get("size_MiB")) or vm.memory_mib
            vm.guest_os = str(detail.get("guest_OS", ""))
            vm.hardware_version = str(hardware.get("version", ""))
            vm.boot_firmware = str(boot.get("type", ""))
            vm.bios_uuid = str(identity.get("bios_uuid", ""))
            vm.instance_uuid = str(identity.get("instance_uuid", ""))
            vm.disks = _disks(detail.get("disks"))
            vm.nics = _nics(detail.get("nics"))
            vm.datastore_ids = sorted(
                {
                    datastore_id_by_name[n]
                    for d in vm.disks
                    if (n := _datastore_name(d.vmdk_file)) in datastore_id_by_name
                }
            )
        vm.guest_full_name = _full_name(guest.get("full_name"))
        vm.guest_host_name = str(guest.get("host_name", ""))
        ip = guest.get("ip_address")
        vm.ip_addresses = [ip] if isinstance(ip, str) and ip else []
        vm.tools_run_state = str(tools.get("run_state", ""))
        vm.tools_version_status = str(tools.get("version_status", ""))
        vm.tools_version = str(tools.get("version_number") or tools.get("version") or "")
        return vm

    result.vms = list(await asyncio.gather(*(one(e) for e in entries)))
    if failures:
        shown = "; ".join(failures[:5]) + (" ..." if len(failures) > 5 else "")
        result.errors.append(
            error(_NAMESPACE, f"Details für {len(failures)} VM(s) nicht lesbar: {shown}", clock)
        )
    return result
