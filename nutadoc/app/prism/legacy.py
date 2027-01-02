"""The old API in the shape of the new one.

Every v4 question goes through PrismClient.get_v4 and get_v4_paginated. When v4 does not
answer, whatever the reason, the client asks here. Each function below reads the older
v3, v2 or v1 API and returns what v4 would have said, so no collector needs a second
mapping. What the old API never had (STIG, security profiles, health checks, uplink
bonds) has no entry, and the v4 error stays visible.

Field names of v3 come from the structures of the Terraform provider 1.9.5. v2, v1 and
the old lifecycle API are read carefully: a missing field stays empty.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, unquote

from app.prism.errors import PrismError, PrismNotFoundError

if TYPE_CHECKING:
    from app.prism.client import PrismClient

Row = dict[str, Any]
Answer = tuple[str, Any]  # version of the old API, data in the shape of v4
_MIB = 1024 * 1024


def _dict(value: Any) -> Row:
    return value if isinstance(value, dict) else {}


def _rows(value: Any) -> list[Row]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _ip(value: Any) -> Row | None:
    return {"ipv4": {"value": str(value)}} if value else None


def _name_or_ip(value: Any) -> Row | None:
    if not value:
        return None
    plain = re.fullmatch(r"[\d.]+", str(value))
    return {"ipv4" if plain else "fqdn": {"value": str(value)}}


def _flat(entity: Row) -> tuple[str, str, Row, Row]:
    """Uuid, name, resources and metadata of a v3 entity."""
    status, spec, meta = (_dict(entity.get(k)) for k in ("status", "spec", "metadata"))
    resources = {**_dict(spec.get("resources")), **_dict(status.get("resources"))}
    return str(meta.get("uuid") or ""), str(status.get("name") or spec.get("name") or ""), resources, meta


def _cluster_of(entity: Row) -> str | None:
    for part in ("status", "spec"):
        if uid := _dict(_dict(entity.get(part)).get("cluster_reference")).get("uuid"):
            return str(uid)
    return None


def _note(entity: Row) -> str | None:
    return _dict(entity.get("status")).get("description") or _dict(entity.get("spec")).get("description")


def _usecs(value: Any) -> str | None:
    try:
        return datetime.fromtimestamp(int(value) / 1_000_000, UTC).isoformat() if value and int(value) > 0 else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _is_manager(resources: Row) -> bool:
    return "PRISM_CENTRAL" in (_dict(resources.get("config")).get("service_list") or [])


# Clusters and hosts ------------------------------------------------------------


async def _clusters(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("cluster", "clusters/list"):
        uid, name, resources, _ = _flat(entity)
        config, network = _dict(resources.get("config")), _dict(resources.get("network"))
        mail = _dict(network.get("smtp_server"))
        relay = _dict(mail.get("server"))
        at = _dict(relay.get("address"))
        found.append({
            "extId": uid, "name": name,
            "config": {
                "clusterFunction": ["PRISM_CENTRAL" if _is_manager(resources) else "AOS"],
                "buildInfo": {"version": _dict(_dict(config.get("software_map")).get("NOS")).get("version")},
                "redundancyFactor": config.get("redundancy_factor"),
                "authorizedPublicKeyList": [{"name": k.get("name")} for k in _rows(config.get("authorized_public_key_list"))],
            },
            "network": {
                "externalAddress": _ip(network.get("external_ip")),
                "nameServerIpList": [_ip(x) for x in network.get("name_server_ip_list") or []],
                "ntpServerIpList": [_name_or_ip(x) for x in network.get("ntp_server_ip_list") or []],
                "smtpServer": {
                    "emailAddress": mail.get("email_address"), "type": mail.get("type"),
                    "server": {"ipAddress": _name_or_ip(at.get("ip") or at.get("fqdn")), "port": at.get("port")},
                } if at.get("ip") or at.get("fqdn") else None,
            },
        })
    return "v3", found


async def _managers(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("cluster", "clusters/list"):
        uid, name, resources, _ = _flat(entity)
        if not _is_manager(resources):
            continue
        network = _dict(resources.get("network"))
        try:
            version = (await client.get_v2(client.pc_host(), "/cluster/")).get("version")
        except PrismError:
            version = _dict(_dict(_dict(resources.get("config")).get("software_map")).get("NOS")).get("version")
        found.append({
            "extId": uid, "config": {"name": name, "buildInfo": {"version": version}},
            "network": {
                "externalNetworks": [{"ipAddresses": [_ip(network["external_ip"])]}] if network.get("external_ip") else [],
                "nameServers": [_ip(x) for x in network.get("name_server_ip_list") or []],
                "ntpServers": [_name_or_ip(x) for x in network.get("ntp_server_ip_list") or []],
            },
        })
    return "v3", found


async def _hosts(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("host", "hosts/list"):
        uid, name, r, _ = _flat(entity)
        if not uid or _cluster_of(entity) != unquote(match[1]):
            continue
        hypervisor, block = _dict(r.get("hypervisor")), _dict(r.get("block"))
        full = str(hypervisor.get("hypervisor_full_name") or "")
        kind = next((t for t, mark in (("AHV", "nutanix"), ("ESX", "esx"), ("HYPERV", "hyper")) if mark in full.casefold()), None)
        memory = r.get("memory_capacity_mib")
        found.append({
            "extId": uid, "hostName": name,
            "hypervisor": {"type": kind, "version": full or None, "externalAddress": _ip(hypervisor.get("ip"))},
            "controllerVm": {"externalAddress": _ip(_dict(r.get("controller_vm")).get("ip"))},
            "ipmi": {"ip": _ip(_dict(r.get("ipmi")).get("ip")) or {}},
            "blockModel": block.get("block_model"), "blockSerial": block.get("block_serial_number"),
            "nodeSerial": r.get("serial_number"), "cpuModel": r.get("cpu_model"),
            "numberOfCpuSockets": r.get("num_cpu_sockets"), "numberOfCpuCores": r.get("num_cpu_cores"),
            "memorySizeBytes": memory * _MIB if isinstance(memory, int) else None,
            "gpuList": [g["name"] for g in _rows(r.get("gpu_list")) if g.get("name")],
        })
    return "v3", found


async def _host_nics(client: PrismClient, match: re.Match[str]) -> Answer:
    path = f"/hosts/{match[2]}/host_nics"
    body = await client.get_v2_any(client.pc_host(), path)
    fields = {
        "extId": "uuid", "name": "name", "macAddress": "mac_address", "interfaceStatus": "interface_status",
        "linkSpeedInKbps": "link_speed_in_kbps", "mtuInBytes": "mtu_in_bytes",
        "discoveryProtocol": "discovery_protocol", "switchDeviceId": "switch_device_id",
        "switchPortId": "switch_port_id", "switchVendorInfo": "switch_vendor_info", "switchVlanId": "switch_vlan_id",
        "switchMacAddress": "switch_mac_address",
    }
    rows = _rows(body.get("entities") if isinstance(body, dict) else body)
    return "v2.0", [{new: n[old] for new, old in fields.items() if n.get(old) not in (None, "")} for n in rows]


async def _lifecycle(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for e in await client.get_old_lifecycle():
        place = _dict(e.get("location_info"))
        kind, _, uid = str(e.get("location_id") or "").partition(":")
        found.append({
            "extId": e.get("uuid") or "", "entityClass": e.get("entity_class"), "entityModel": e.get("entity_model"),
            "entityType": str(e.get("entity_type") or "").upper() or None, "entityVersion": e.get("version"),
            "clusterExtId": e.get("cluster_uuid"),
            "locationInfo": {
                "locationType": str(place.get("location_type") or kind).upper() or None, "uuid": place.get("uuid") or uid or None,
            },
        })
    return "v1", found


# Network -----------------------------------------------------------------------


async def _subnets(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("subnet", "subnets/list"):
        uid, name, r, _ = _flat(entity)
        ip, options = _dict(r.get("ip_config")), _dict(_dict(r.get("ip_config")).get("dhcp_options"))
        pools = [str(p.get("range") or "").split() for p in _rows(ip.get("pool_list"))]
        dhcp = ip.get("dhcp_server_address")
        found.append({
            "extId": uid, "name": name, "clusterReference": _cluster_of(entity),
            "networkId": r.get("vlan_id"), "subnetType": r.get("subnet_type"),
            "ipConfig": [{"ipv4": {
                "ipSubnet": {"ip": {"value": ip.get("subnet_ip")}, "prefixLength": ip.get("prefix_length")},
                "defaultGatewayIp": {"value": ip.get("default_gateway_ip")},
                "dhcpServerAddress": {"value": dhcp.get("ip") if isinstance(dhcp, dict) else dhcp},
                "poolList": [{"startIp": {"value": p[0]}, "endIp": {"value": p[-1]}} for p in pools if p],
            }}] if ip else [],
            "dhcpOptions": {
                "domainNameServers": [x for v in options.get("domain_name_server_list") or [] if (x := _ip(v))],
                "domainName": options.get("domain_name"), "searchDomains": options.get("domain_search_list") or [],
                "tftpServerName": options.get("tftp_server_name"), "bootFileName": options.get("boot_file_name"),
            },
        })
    return "v3", found


async def _switches(client: PrismClient, match: re.Match[str]) -> Answer:
    """The old API has no list of virtual switches. Its networks name the one they use."""
    found: dict[tuple[str, str], Row] = {}
    for entity in await client.get_v3_list("subnet", "subnets/list"):
        name, cluster = _flat(entity)[2].get("vswitch_name"), _cluster_of(entity)
        if name and cluster:
            found[name, cluster] = {"extId": f"{cluster}:{name}", "name": str(name), "clusters": [{"extId": cluster}]}
    return "v3", [found[key] for key in sorted(found)]


async def _vpcs(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("vpc", "vpcs/list"):
        uid, name, r, _ = _flat(entity)
        nets = [_dict(x.get("external_subnet_reference")).get("uuid") for x in _rows(r.get("external_subnet_list"))]
        found.append({"extId": uid, "name": name, "externalSubnets": [{"subnetReference": {"extId": n}} for n in nets if n]})
    return "v3", found


# Virtual machines, images, categories ------------------------------------------


def _labels(meta: Row) -> list[str]:
    """Categories of a v3 entity. They have no uuid there, so "key:value" serves as one."""
    mapping = _dict(meta.get("categories_mapping"))
    pairs = [(k, v) for k, values in mapping.items() for v in (values if isinstance(values, list) else [values])]
    return [f"{k}:{v}" for k, v in pairs or _dict(meta.get("categories")).items()]


async def _vms(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("vm", "vms/list"):
        uid, name, r, meta = _flat(entity)
        memory = r.get("memory_size_mib")
        disks = []
        for disk in _rows(r.get("disk_list")):
            props, storage = _dict(disk.get("device_properties")), _dict(disk.get("storage_config"))
            place = _dict(props.get("disk_address"))
            if props.get("device_type") == "CDROM":
                continue
            size = disk.get("disk_size_bytes")
            if size is None and isinstance(disk.get("disk_size_mib"), int):
                size = disk["disk_size_mib"] * _MIB
            disks.append({
                "extId": disk.get("uuid"), "diskAddress": {"index": place.get("device_index"), "busType": place.get("adapter_type")},
                "backingInfo": {
                    "diskSizeBytes": size, "storageContainer": {"extId": _dict(storage.get("storage_container_reference")).get("uuid")},
                    "storageConfig": {"isFlashModeEnabled": {"ENABLED": True, "DISABLED": False}.get(storage.get("flash_mode"))},
                },
            })
        found.append({
            "extId": uid, "name": name, "cluster": {"extId": _cluster_of(entity)},
            "host": {"extId": _dict(r.get("host_reference")).get("uuid")}, "powerState": r.get("power_state"),
            "numSockets": r.get("num_sockets"), "numCoresPerSocket": r.get("num_vcpus_per_socket"),
            "memorySizeBytes": memory * _MIB if isinstance(memory, int) else None,
            "nics": [
                {"networkInfo": {
                    "macAddress": n.get("mac_address"), "subnet": {"extId": _dict(n.get("subnet_reference")).get("uuid")},
                    "ipv4Info": {"learnedIpAddresses": [{"value": x.get("ip")} for x in _rows(n.get("ip_endpoint_list")) if x.get("ip")]},
                }}
                for n in _rows(r.get("nic_list"))
            ],
            "disks": disks, "gpus": [{"name": g.get("name"), "mode": g.get("mode"), "vendor": g.get("vendor")} for g in _rows(r.get("gpu_list"))],
            "categories": [{"extId": label} for label in _labels(meta)],
        })
    return "v3", found


async def _images(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("image", "images/list"):
        uid, name, r, meta = _flat(entity)
        checksum = _dict(r.get("checksum"))
        found.append({
            "extId": uid, "name": name, "type": r.get("image_type"), "sizeBytes": r.get("size_bytes"),
            "state": _dict(entity.get("status")).get("state"), "checksum": checksum.get("checksum_value"),
            "creationTime": meta.get("creation_time"), "lastUpdateTime": meta.get("last_update_time"),
        })
    return "v3", found


async def _categories(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for key in await client.get_v3_list("category", "categories/list"):
        name = str(key.get("name") or "")
        if not name:
            continue
        for value in await client.get_v3_list("category", f"categories/{quote(name, safe='')}/list"):
            found.append({
                "extId": f"{name}:{value.get('value')}", "key": name, "value": str(value.get("value") or ""),
                "type": "SYSTEM" if value.get("system_defined") or key.get("system_defined") else "USER",
                "description": value.get("description") or key.get("description"),
            })
    return "v3", found


# Flow --------------------------------------------------------------------------


def _filter(value: Any) -> list[str]:
    return [f"{k}: {v}" for k, values in _dict(_dict(value).get("params")).items() for v in values or []]


def _services(rule: Row) -> Row:
    def ports(key: str) -> list[Row]:
        return [{"startPort": p.get("start_port"), "endPort": p.get("end_port")} for p in _rows(rule.get(key))]

    codes = [{"type": c.get("type"), "code": c.get("code")} for c in _rows(rule.get("icmp_type_code_list"))]
    every = {"startPort": 0, "endPort": 65535}
    protocol = rule.get("protocol")
    return {
        "tcpServices": ports("tcp_port_range_list") or ([every] if protocol == "TCP" else []),
        "udpServices": ports("udp_port_range_list") or ([every] if protocol == "UDP" else []),
        "icmpServices": codes or ([{"isAllAllowed": True}] if protocol == "ICMP" else []),
    }


def _application_rules(body: Row, secured: list[str]) -> list[Row]:
    rules = []
    for side, key in (("src", "inbound_allow_list"), ("dest", "outbound_allow_list")):
        for entry in _rows(body.get(key)):
            subnet = _dict(entry.get("ip_subnet"))
            everyone = entry.get("peer_specification_type") == "ALL"
            rules.append({"type": "APPLICATION", "description": entry.get("description"), "spec": {
                "securedGroupCategoryReferences": secured,
                f"{side}CategoryReferences": _filter(entry.get("filter"))
                + [x["name"] for x in _rows(entry.get("address_group_inclusion_list")) if x.get("name")],
                **({f"{side}AllowSpec": "ALL"} if everyone else {}),
                **({f"{side}Subnet": {"value": subnet["ip"], "prefixLength": subnet.get("prefix_length", 32)}} if subnet.get("ip") else {}),
                "serviceGroupReferences": [str(x.get("uuid")) for x in _rows(entry.get("service_group_list"))],
                "isAllProtocolAllowed": True if entry.get("protocol") == "ALL" else None, **_services(entry),
            }})
    inner = _dict(body.get("target_group")).get("default_internal_policy")
    if inner:
        rules.append({"type": "INTRA_GROUP", "spec": {
            "securedGroupCategoryReferences": secured,
            "securedGroupAction": {"ALLOW_ALL": "ALLOW", "DENY_ALL": "DENY"}.get(inner, inner),
        }})
    return rules


def _policy(entity: Row) -> Row:
    uid, name, r, meta = _flat(entity)
    kind, body, rules = "", {}, []
    for key, title in (("app_rule", "APPLICATION"), ("ad_rule", "APPLICATION"), ("quarantine_rule", "QUARANTINE")):
        if isinstance(r.get(key), dict):
            kind, body = title, r[key]
            rules = _application_rules(body, _filter(_dict(body.get("target_group")).get("filter")))
            break
    if isinstance(r.get("isolation_rule"), dict):
        kind, body = "ISOLATION", r["isolation_rule"]
        rules = [{"type": "TWO_ENV_ISOLATION", "spec": {
            "firstIsolationGroup": _filter(body.get("first_entity_filter")),
            "secondIsolationGroup": _filter(body.get("second_entity_filter")),
        }}]
    return {
        "extId": uid, "name": name, "type": kind, "description": _note(entity),
        "state": {"APPLY": "ENFORCE"}.get(str(body.get("action")), str(body.get("action") or "")),
        "creationTime": meta.get("creation_time"), "lastUpdateTime": meta.get("last_update_time"),
        "isHitlogEnabled": r.get("is_policy_hitlog_enabled"), "isIpv6TrafficAllowed": r.get("allow_ipv6_traffic"),
        "rules": [{"extId": f"{uid}:{i}", **rule} for i, rule in enumerate(rules, 1)],
    }


async def _policies(client: PrismClient, match: re.Match[str]) -> Answer:
    found = [_policy(e) for e in await client.get_v3_list("network_security_rule", "network_security_rules/list")]
    if match[1] is None:
        return "v3", found
    single = next((p for p in found if p["extId"] == unquote(match[1])), None)
    if single is None:
        raise PrismNotFoundError("Security Policy ist in der alten API nicht vorhanden.")
    return "v3", single


async def _service_groups(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("service_group", "service_groups/list"):
        group = _dict(entity.get("service_group"))
        merged: Row = {"tcpServices": [], "udpServices": [], "icmpServices": []}
        for entry in _rows(group.get("service_list")):
            for key, values in _services(entry).items():
                merged[key] += values
        found.append({"extId": str(entity.get("uuid") or ""), "name": group.get("name") or "", **merged})
    return "v3", found


# Protection --------------------------------------------------------------------


def _place(zone: Row) -> Row:
    """A v3 availability zone, with the cluster in the place where v4 keeps it."""
    url = str(zone.get("availability_zone_url") or "")
    return {
        "domainManagerExtId": url.rstrip("/").rsplit("/", 1)[-1] or None,
        **({"replicationSubLocation": {"clusterExtIds": {"clusterExtIds": [zone["cluster_uuid"]]}}} if zone.get("cluster_uuid") else {}),
    }


async def _protection(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("protection_rule", "protection_rules/list"):
        uid, name, r, _ = _flat(entity)
        params = _dict(_dict(r.get("category_filter")).get("params"))
        found.append({
            "extId": uid, "name": name, "description": _note(entity),
            "categoryIds": [f"{k}:{v}" for k, values in params.items() for v in values or []],
            "replicationLocations": [
                {"label": str(i), "isPrimary": i == 0, **_place(zone)}
                for i, zone in enumerate(_rows(r.get("ordered_availability_zone_list")))
            ],
            "replicationConfigurations": [
                {
                    "sourceLocationLabel": str(link.get("source_availability_zone_index") or 0),
                    "remoteLocationLabel": str(link["destination_availability_zone_index"]),
                    "schedule": {
                        "recoveryPointObjectiveTimeSeconds": plan.get("recovery_point_objective_secs"),
                        "recoveryPointType": plan.get("snapshot_type"),
                    },
                }
                for link in _rows(r.get("availability_zone_connectivity_list"))
                if link.get("destination_availability_zone_index") is not None
                for plan in _rows(link.get("snapshot_schedule_list")) or [{}]
            ],
        })
    return "v3", found


async def _recovery(client: PrismClient, match: re.Match[str]) -> Answer:
    found = []
    for entity in await client.get_v3_list("recovery_plan", "recovery_plans/list"):
        uid, name, r, _ = _flat(entity)
        parameters = _dict(r.get("parameters"))
        zones = _rows(parameters.get("availability_zone_list"))
        first = parameters.get("primary_location_index")
        first = first if isinstance(first, int) and first < len(zones) else 0

        def place(zone: Row) -> Row:
            uuids = [c["uuid"] for c in _rows(zone.get("cluster_reference_list")) if c.get("uuid")]
            return _place({**zone, "cluster_uuid": uuids[0] if uuids else None})

        others = [z for i, z in enumerate(zones) if i != first]
        found.append({
            "extId": uid, "name": name, "description": _note(entity),
            "primaryLocation": place(zones[first]) if zones else None, "recoveryLocation": place(others[0]) if others else None,
        })
    return "v3", found


# Volumes, licences, alerts -----------------------------------------------------


async def _volume_groups(client: PrismClient, match: re.Match[str]) -> Answer:
    wanted, part = match[1], match[2]
    found = []
    for entity in await client.get_v3_list("volume_group", "volume_groups/list"):
        uid, name, r, _ = _flat(entity)
        links = _rows(r.get("attachment_list"))
        if wanted is None:
            found.append({
                "extId": uid, "name": name, "description": _note(entity), "clusterReference": _cluster_of(entity),
                "sharingStatus": r.get("sharing_status"), "targetName": r.get("iscsi_target_prefix"),
                "storageFeatures": {"flashMode": {"isEnabled": {"ENABLED": True, "DISABLED": False}.get(r.get("flash_mode"))}},
            })
        elif uid == unquote(wanted):
            if part == "disks":
                return "v3", [
                    {
                        "extId": d.get("vmdisk_uuid"), "storageContainerId": d.get("storage_container_uuid"),
                        "diskSizeBytes": d["disk_size_mib"] * _MIB if isinstance(d.get("disk_size_mib"), int) else d.get("disk_size_bytes"),
                    }
                    for d in _rows(r.get("disk_list"))
                ]
            if part == "vm-attachments":
                return "v3", [{"extId": u} for a in links if (u := _dict(a.get("vm_reference")).get("uuid"))]
            return "v3", [{"extId": a["iscsi_initiator_name"]} for a in links if a.get("iscsi_initiator_name")]
    return "v3", found


async def _licences(client: PrismClient, match: re.Match[str]) -> Answer:
    body = await client.get_v1(client.pc_host(), "/license")
    expiry = _usecs(body.get("clusterExpiryUsecs") or body.get("expiryUsecs"))
    if not body.get("category"):
        raise PrismNotFoundError("Die alte Lizenz-API nennt keine Lizenz.")
    return "v1", [{"category": "AOS", "type": str(body["category"]), "expiryDate": expiry}]


_SEVERITY = {"kCritical": "CRITICAL", "kWarning": "WARNING", "kInfo": "INFO", "kAudit": "INFO"}


def _filled(message: str, names: Any, values: Any) -> str:
    """"{ip} is down" with the values that come along in two lists."""
    known = dict(zip(names or [], values or [], strict=False))
    return re.sub(r"\{(\w+)\}", lambda m: str(known.get(m[1], m[0])), message)


async def _alerts(client: PrismClient, match: re.Match[str]) -> Answer:
    event = match[1] == "events"
    found = []
    for a in await client.get_v2_entities(client.pc_host(), "/events/" if event else "/alerts/", max_items=500):
        known = dict(zip(a.get("context_types") or [], a.get("context_values") or [], strict=False))
        causes = [
            {"cause": str(c.get("cause") or ""), "resolution": str(c.get("actions") or c.get("resolution") or "")}
            for c in _rows(a.get("possible_causes"))
        ]
        message = _filled(str(a.get("message") or a.get("detailed_message") or ""), a.get("context_types"), a.get("context_values"))
        entities = _rows(a.get("affected_entities"))
        found.append({
            "extId": str(a.get("id") or a.get("uuid") or ""),
            "title": _filled(str(a.get("alert_title") or a.get("event_title") or message), a.get("context_types"), a.get("context_values")),
            "message": message, "severity": _SEVERITY.get(str(a.get("severity")), str(a.get("severity") or "")),
            "clusterUUID": a.get("cluster_uuid"), "creationTime": _usecs(a.get("created_time_stamp_in_usecs")),
            "lastUpdatedTime": _usecs(a.get("last_occurrence_time_stamp_in_usecs")),
            "isResolved": a.get("resolved"), "isAcknowledged": a.get("acknowledged"),
            "classifications": a.get("classifications") or [], "impactTypes": a.get("impact_types") or [],
            "rootCauseAnalysis": causes,
            "sourceEntity": {"name": next((e.get("entity_name") for e in entities if e.get("entity_name")), None)
                             or known.get("vm_name") or known.get("host_name")},
        })
    return "v2.0", found


Reader = Callable[["PrismClient", "re.Match[str]"], Awaitable[Answer]]

# The resource behind /api/<namespace>/v4.x/ and who answers it in the old API.
_KNOWN: list[tuple[re.Pattern[str], Reader]] = [
    (re.compile(pattern), reader)
    for pattern, reader in (
        (r"clustermgmt/config/clusters", _clusters),
        (r"clustermgmt/config/clusters/([^/]+)/hosts", _hosts),
        (r"clustermgmt/config/clusters/([^/]+)/hosts/([^/]+)/host-nics", _host_nics),
        (r"prism/config/domain-managers", _managers),
        (r"prism/config/categories", _categories),
        (r"lifecycle/resources/entities", _lifecycle),
        (r"networking/config/subnets", _subnets),
        (r"networking/config/virtual-switches", _switches),
        (r"networking/config/vpcs", _vpcs),
        (r"vmm/ahv/config/vms", _vms),
        (r"vmm/content/images", _images),
        (r"microseg/config/policies(?:/([^/]+))?", _policies),
        (r"microseg/config/service-groups", _service_groups),
        (r"datapolicies/config/protection-policies", _protection),
        (r"datapolicies/config/recovery-plans", _recovery),
        (r"volumes/config/volume-groups(?:/([^/]+)/(disks|vm-attachments|external-iscsi-attachments))?", _volume_groups),
        (r"licensing/config/licenses", _licences),
        (r"monitoring/serviceability/(alerts|events)", _alerts),
    )
]


def resource_of(path: str) -> str:
    """"/api/vmm/v4.1/ahv/config/vms" becomes "vmm/ahv/config/vms"."""
    return re.sub(r"^/api/([^/]+)/v4\.[^/]+/", r"\1/", path)


async def answer(client: PrismClient, path: str) -> Answer | None:
    """What the old API knows about a v4 path, or None when it has nothing like it."""
    resource = resource_of(path)
    for pattern, reader in _KNOWN:
        if found := pattern.fullmatch(resource):
            return await reader(client, found)
    return None
