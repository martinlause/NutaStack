"""networks collector -- port groups / opaque networks as the vCenter REST API lists them.

(vSwitch/vDS configuration, VLAN IDs and VMkernel adapters are not in REST -- Phase V5.)"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import get_list, source
from app.models.vmware_snapshot import VmwareNetwork
from app.vmware.client import VmwareClient

_NAMESPACE = "networks"


@dataclass
class NetworksResult(CollectorOutcome):
    networks: list[VmwareNetwork] = field(default_factory=list)


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> NetworksResult:
    result = NetworksResult()
    src = source(client, _NAMESPACE, clock)
    for item in await get_list(client, _NAMESPACE, "/vcenter/network", result.errors, clock):
        result.networks.append(
            VmwareNetwork(
                source=src,
                id=str(item.get("network", "")),
                name=str(item.get("name", "")),
                type=str(item.get("type", "")),
            )
        )
    return result
