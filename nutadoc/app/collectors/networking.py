"""networking collector -- Subnets, virtuelle Switches, VPCs (see
docs/phasenplan.md Phase 3). PC-wide v4 calls; each entity carries its own
`clusterReference`, so this collector never needs another collector's cluster list
(see app/collectors/base.py on why that matters). Field paths are best-effort, NOT
verified against a real Prism Central -- see docs/prism-v4-api-notes.md.

Subnets/switches/VPCs are collected independently: one of the three failing (e.g. a
v4 namespace missing on an older PC) still lets the other two come back with real
data, each failure recorded as its own CollectionError.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.infrastructure import inventory
from app.models.snapshot import (
    CollectionError,
    IpPool,
    NetworkSnapshot,
    SourceInfo,
    Subnet,
    UplinkBond,
    VirtualSwitch,
    VirtualSwitchHostUplinks,
    Vpc,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_NAMESPACE = "networking"
_API_VERSION = "v4.0"

_SUBNETS_PATH = "/api/networking/v4.0/config/subnets"
_VIRTUAL_SWITCHES_PATH = "/api/networking/v4.0/config/virtual-switches"
_VPCS_PATH = "/api/networking/v4.0/config/vpcs"


@dataclass
class NetworkingResult(CollectorOutcome):
    networking: NetworkSnapshot = field(default_factory=NetworkSnapshot)


def _source(clock: Clock) -> SourceInfo:
    return SourceInfo(namespace=_NAMESPACE, api_version=_API_VERSION, collected_at=clock())


def _subnet_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> Subnet:
    # Live-verified against a real PC (pc.7.6.0.6) -- three corrections vs. the
    # original best-effort assumptions:
    # - "clusterReference" is a bare UUID string, not an object with its own
    #   extId (there's also a "clusterReferenceList" -- kept as a fallback for a
    #   PC version that only populates that one).
    # - "ipConfig" is a LIST (one entry observed in practice), not a dict directly
    #   wrapping "ipv4" -- this was the actual crash ('list' object has no
    #   attribute 'get') that took down the whole networking collector.
    # - the IP itself lives at "ipSubnet.ip.value", not "ipSubnet.ipSubnetIp.value".
    # - the VLAN id field is "networkId", not "vlanId" (which doesn't exist here).
    cluster_ref = entity.get("clusterReference")
    if not cluster_ref:
        cluster_ref = next(iter(entity.get("clusterReferenceList") or []), None)
    ip_config_entries = entity.get("ipConfig") or []
    first_ip_config = ip_config_entries[0] if ip_config_entries else {}
    ip_config = first_ip_config.get("ipv4") or {}
    ip_subnet = ip_config.get("ipSubnet") or {}
    subnet_ip = (ip_subnet.get("ip") or {}).get("value")
    prefix_length = ip_subnet.get("prefixLength")
    ip_prefix = f"{subnet_ip}/{prefix_length}" if subnet_ip and prefix_length is not None else None
    gateway_ip = (ip_config.get("defaultGatewayIp") or {}).get("value")
    ip_pools: list[IpPool] = []
    for entry in ip_config_entries:
        ipv4 = entry.get("ipv4") or {}
        for pool in ipv4.get("poolList") or []:
            start = (pool.get("startIp") or {}).get("value")
            end = (pool.get("endIp") or {}).get("value")
            if start and end:
                ip_pools.append(IpPool(start_ip=start, end_ip=end))
    dhcp_options = entity.get("dhcpOptions") or {}

    def address_value(address: Any) -> str | None:
        if not isinstance(address, dict):
            return None
        direct = address.get("value")
        if direct:
            return str(direct)
        for family in ("ipv4", "ipv6"):
            family_value = (address.get(family) or {}).get("value")
            if family_value:
                return str(family_value)
        return None

    domain_name_servers = [
        value
        for address in dhcp_options.get("domainNameServers") or []
        if (value := address_value(address))
    ]
    ntp_servers = [
        value
        for address in dhcp_options.get("ntpServers") or []
        if (value := address_value(address))
    ]
    return Subnet(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("name", ""),
        cluster_uuid=cluster_ref,
        vlan_id=entity.get("networkId"),
        subnet_type=entity.get("subnetType"),
        ip_prefix=ip_prefix,
        gateway_ip=gateway_ip,
        dhcp_server_ip=address_value(ip_config.get("dhcpServerAddress")),
        ip_pools=ip_pools,
        domain_name_servers=domain_name_servers,
        domain_name=dhcp_options.get("domainName"),
        search_domains=dhcp_options.get("searchDomains") or [],
        ntp_servers=ntp_servers,
        tftp_server_name=dhcp_options.get("tftpServerName"),
        boot_file_name=dhcp_options.get("bootFileName"),
    )


def _virtual_switch_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> VirtualSwitch:
    clusters = entity.get("clusters") or []
    host_uplinks = [
        VirtualSwitchHostUplinks(
            cluster_uuid=cluster.get("extId"),
            host_uuid=host.get("extId"),
            uplinks=host.get("hostNics") or [],
            active_uplink=host.get("activeUplink"),
        )
        for cluster in clusters
        for host in cluster.get("hosts") or []
    ]
    first_cluster = clusters[0] if clusters else {}
    first_cluster_uplinks = dict.fromkeys(
        nic for host in first_cluster.get("hosts") or [] for nic in host.get("hostNics") or []
    )
    return VirtualSwitch(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("name", ""),
        cluster_uuid=first_cluster.get("extId"),
        bond_mode=entity.get("bondMode"),
        uplinks=list(first_cluster_uplinks),
        cluster_uuids=[cluster["extId"] for cluster in clusters if cluster.get("extId")],
        host_uplinks=host_uplinks,
    )


def _vpc_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> Vpc:
    external_subnet_uuids = [
        ext_id
        for ext in (entity.get("externalSubnets") or [])
        if (ext_id := (ext.get("subnetReference") or {}).get("extId"))
    ]
    return Vpc(
        source=source,
        uuid=entity.get("extId", ""),
        name=entity.get("name", ""),
        external_subnet_uuids=external_subnet_uuids,
    )


def _map_entities_safely(
    raw_entities: list[dict[str, Any]],
    mapper: Any,
    *,
    clock: Clock,
    label: str,
    errors: list[CollectionError],
) -> list[Any]:
    """Maps entities one at a time so a single malformed entity (unexpected field
    shape the mapper doesn't handle -- exactly what happened live: 'ipConfig' was
    a list, not a dict, and crashed the whole subnet mapping) only drops that one
    entity instead of the entire resource, per the same "a failure doesn't block
    the rest" principle app/collectors/clustermgmt.py already applies per-host."""
    mapped: list[Any] = []
    for entity in raw_entities:
        try:
            mapped.append(mapper(entity, source=_source(clock)))
        except Exception as exc:  # noqa: BLE001 -- one bad entity must not drop the rest
            ext_id = entity.get("extId", "?")
            errors.append(
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"{label} fuer Eintrag {ext_id} fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            )
    return mapped


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> NetworkingResult:
    errors: list[CollectionError] = []

    subnets: list[Subnet] = []
    try:
        raw_subnets = await client.get_v4_paginated(_SUBNETS_PATH)
        subnets = _map_entities_safely(
            raw_subnets, _subnet_from_v4, clock=clock, label="Subnet-Mapping", errors=errors
        )
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_NAMESPACE,
                cluster_uuid=None,
                message=f"Subnet-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )

    virtual_switches: list[VirtualSwitch] = []
    try:
        raw_switches = await client.get_v4_paginated(_VIRTUAL_SWITCHES_PATH)
        virtual_switches = _map_entities_safely(
            raw_switches,
            _virtual_switch_from_v4,
            clock=clock,
            label="Virtual-Switch-Mapping",
            errors=errors,
        )
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_NAMESPACE,
                cluster_uuid=None,
                message=f"Virtual-Switch-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )

    vpcs: list[Vpc] = []
    try:
        raw_vpcs = await client.get_v4_paginated(_VPCS_PATH)
        vpcs = _map_entities_safely(
            raw_vpcs, _vpc_from_v4, clock=clock, label="VPC-Mapping", errors=errors
        )
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_NAMESPACE,
                cluster_uuid=None,
                message=f"VPC-Abruf fehlgeschlagen: {exc}",
                occurred_at=clock(),
            )
        )

    uplink_bonds = await inventory(
        client,
        "/api/networking/v4.0/config/uplink-bonds",
        UplinkBond,
        resource="uplink-bonds",
        errors=errors,
        clock=clock,
    )
    return NetworkingResult(
        networking=NetworkSnapshot(
            subnets=subnets,
            virtual_switches=virtual_switches,
            vpcs=vpcs,
            uplink_bonds=uplink_bonds,
        ),
        errors=errors,
    )
