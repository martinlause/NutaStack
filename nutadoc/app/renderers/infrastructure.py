"""Inventory tables shared by the report and the workbook."""

from __future__ import annotations

import json
from collections.abc import Iterator

from pydantic import BaseModel

from app.models.snapshot import Snapshot


def _row(record: BaseModel, **context: str) -> dict[str, object]:
    data = record.model_dump(mode="json", exclude={"source"}, exclude_none=True)
    return {
        **context,
        **{
            key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
            for key, value in data.items()
        },
    }


def inventory_tables(
    snapshot: Snapshot, *, include_host_nics: bool = True,
) -> Iterator[tuple[str, str, str, list[dict[str, object]]]]:
    if include_host_nics:
        yield (
            "netzwerk",
            "Physische Host-NICs",
            "Physical Host NICs",
            [
                _row(nic, cluster=cluster.name, host=host.name)
                for cluster in snapshot.clusters
                for host in cluster.hosts
                for nic in host.physical_nics or []
            ],
        )
    yield (
        "netzwerk",
        "Virtual-Switch-Uplinks je Host",
        "Virtual Switch Host Uplinks",
        [
            _row(uplink, virtual_switch=switch.name)
            for switch in snapshot.networking.virtual_switches
            for uplink in switch.host_uplinks
        ],
    )
    yield (
        "netzwerk",
        "Uplink-Bonds und LACP",
        "Uplink Bonds and LACP",
        [_row(bond) for bond in snapshot.networking.uplink_bonds or []],
    )
    yield (
        "cluster",
        "AHV-Hochverfügbarkeit",
        "AHV High Availability",
        [
            _row(cluster.ahv_ha, cluster=cluster.name)
            for cluster in snapshot.clusters
            if cluster.ahv_ha is not None
        ],
    )
    policies = snapshot.infrastructure_policies
    if policies is not None:
        yield (
            "cluster",
            "VM-Host-Affinity",
            "VM-Host Affinity",
            [_row(policy) for policy in policies.vm_host_affinity or []],
        )
        yield (
            "cluster",
            "VM-VM-Anti-Affinity",
            "VM-VM Anti-Affinity",
            [_row(policy) for policy in policies.vm_anti_affinity or []],
        )
        yield (
            "datensicherung",
            "Protection Policies",
            "Protection Policies",
            [_row(policy) for policy in policies.protection_policies or []],
        )
        yield (
            "datensicherung",
            "Recovery Plans",
            "Recovery Plans",
            [_row(plan) for plan in policies.recovery_plans or []],
        )
