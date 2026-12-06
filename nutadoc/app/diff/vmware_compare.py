"""VMware snapshot comparison -- same engine as the Nutanix diff (app.diff.compare), applied
to the vCenter inventory. Entities are matched by their managed-object id (`vm-123`,
`datastore-45`, ...), which is stable for the life of the object.

Runtime values are suppressed by default ("Rauschen unterdrücken", docs/phasenplan.md Phase 7):
power state, VMware Tools run state, free datastore space, the host a VM currently runs on
(vMotion/DRS moves it constantly) and guest-reported names/IPs. The effective ignore list is
returned in the result, so "no noise" is verifiable. Disk and NIC lists are compared as
sorted summary strings, because the generic engine skips nested lists.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.diff.compare import DEFAULT_IGNORED_FIELDS, _diff_entity_list
from app.diff.models import EntityDiff, FieldChange, SnapshotDiff
from app.models.vmware_snapshot import VmwareSnapshot, VmwareVm

VMWARE_RUNTIME_FIELDS: frozenset[str] = frozenset(
    {
        "power_state",
        "tools_run_state",
        "tools_version_status",
        "free_bytes",
        "host_id",
        "ip_addresses",
        "guest_host_name",
        "guest_full_name",
        "datastore_ids",
    }
)


def _disk_lines(vm: VmwareVm) -> list[str]:
    return sorted(f"{d.label}: {d.capacity_bytes} B {d.vmdk_file}" for d in vm.disks)


def _nic_lines(vm: VmwareVm) -> list[str]:
    return sorted(f"{n.label}: {n.type} {n.mac_address} {n.network_id}" for n in vm.nics)


def _vm_nested_changes(
    before: list[VmwareVm], after: list[VmwareVm]
) -> dict[str, list[FieldChange]]:
    after_by_id = {v.id: v for v in after}
    changes: dict[str, list[FieldChange]] = {}
    for old in before:
        new = after_by_id.get(old.id)
        if new is None:
            continue
        found = [
            FieldChange(field=name, before=old_lines, after=new_lines)
            for name, old_lines, new_lines in (
                ("disks", _disk_lines(old), _disk_lines(new)),
                ("nics", _nic_lines(old), _nic_lines(new)),
            )
            if old_lines != new_lines
        ]
        if found:
            changes[old.id] = found
    return changes


def compare_vmware_snapshots(
    before: VmwareSnapshot,
    after: VmwareSnapshot,
    *,
    extra_ignored_fields: Iterable[str] = (),
) -> SnapshotDiff:
    ignored = DEFAULT_IGNORED_FIELDS | VMWARE_RUNTIME_FIELDS | frozenset(extra_ignored_fields)
    entities: list[EntityDiff] = []

    def pair(entity_type: str, old: list, new: list, key=lambda e: e.id, label=lambda e: e.name):  # type: ignore[no-untyped-def]
        entities.extend(
            _diff_entity_list(
                entity_type, old, new, key_fn=key, label_fn=label, ignored_fields=ignored
            )
        )

    pair("datacenter", before.datacenters, after.datacenters)
    pair("cluster", before.clusters, after.clusters)
    pair("host", before.hosts, after.hosts)
    pair("datastore", before.datastores, after.datastores)
    pair("network", before.networks, after.networks)
    pair("resource_pool", before.resource_pools, after.resource_pools)
    pair("vm", before.vms, after.vms)
    pair("tag_category", before.tag_categories, after.tag_categories)
    pair("tag", before.tags, after.tags)

    nested = _vm_nested_changes(before.vms, after.vms)
    by_key = {e.key: e for e in entities if e.entity_type == "vm"}
    names = {v.id: v.name for v in after.vms}
    for vm_id, extra in nested.items():
        existing = by_key.get(vm_id)
        if existing is not None:
            existing.changes.extend(extra)
        else:
            entities.append(
                EntityDiff(
                    entity_type="vm", key=vm_id, label=names[vm_id], status="changed", changes=extra
                )
            )

    return SnapshotDiff(
        from_customer=before.metadata.customer_name,
        from_created_at=before.metadata.created_at.isoformat(),
        to_customer=after.metadata.customer_name,
        to_created_at=after.metadata.created_at.isoformat(),
        entities=sorted(entities, key=lambda e: (e.entity_type, e.label.lower())),
        ignored_fields=sorted(ignored),
    )
