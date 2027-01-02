"""Prism Central v4 in der Form, die die Werkzeuge kennen.

Die Werkzeuge lesen `status`, `resources` und `metadata`, wie v3 sie liefert. Dieses Modul sagt,
welche v4-Liste zu welcher Art gehört, und übersetzt die Einträge. Fehlt v4 auf einem Prism Central,
fragt der Client v3 und braucht keine Übersetzung. Feldnamen nach den offiziellen Nutanix-SDKs.
Recovery Plans, Aufgaben einzeln und alle Änderungen laufen weiter über v3.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

Row = dict[str, Any]

# Neueste Unterversion je Bereich, deren Felder am SDK geprüft sind (Januar 2027). Ein neuerer
# Prism Central beantwortet auch diese. Dieselbe Liste steht in nutapi-web/catalog.js.
NEWEST = {
    "clustermgmt": 4, "dataprotection": 4, "files": 0, "lifecycle": 4, "microseg": 3, "monitoring": 3,
    "networking": 4, "prism": 4, "vmm": 4, "volumes": 3,
}  # fmt: skip
FILTERS = {None: None, "resolved==false": "isResolved eq false"}
_MIB = 1024 * 1024


def pick_version(answer: Any, namespace: str, fallback: str) -> str:
    """Die niedrigere der beiden Versionen, wie in den offiziellen SDKs. Ohne Auskunft gilt `fallback`."""
    found = re.fullmatch(r"v4\.(\d+)", answer) if isinstance(answer, str) else None
    return f"v4.{min(int(found[1]), NEWEST.get(namespace, 0))}" if found else fallback


def _dict(value: Any) -> Row:
    return value if isinstance(value, dict) else {}


def _rows(value: Any) -> list[Row]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _ip(value: Any) -> str | None:
    address = _dict(value)
    return (_dict(address.get("ipv4")) or _dict(address.get("ipv6")) or address).get("value")


def _ref(uuid: Any, name: Any = None) -> Row:
    return {"uuid": uuid, **({"name": name} if name else {})} if uuid else {}


def _mib(value: Any) -> int | None:
    return value // _MIB if isinstance(value, int) else None


def _entity(row: Row, name: Any, resources: Row, *, cluster: Row | None = None, **metadata: Any) -> Row:
    status = {"name": name or "", "resources": resources, **({"cluster_reference": cluster} if cluster else {})}
    return {"metadata": {"uuid": row.get("extId") or "", **metadata}, "status": status}


def cluster(row: Row, names: dict[str, Any]) -> Row:
    config, network = _dict(row.get("config")), _dict(row.get("network"))
    return _entity(row, row.get("name"), {
        "config": {
            "service_list": config.get("clusterFunction") or [],
            "build": {"version": _dict(config.get("buildInfo")).get("version") or "?"},
            "redundancy_factor": config.get("redundancyFactor"),
        },
        "network": {"external_ip": _ip(network.get("externalAddress"))},
        "nodes": [{"uuid": n.get("nodeUuid"), "cvm": _ip(n.get("controllerVmIp"))} for n in _rows(_dict(row.get("nodes")).get("nodeList"))],
    })  # fmt: skip


def host(row: Row, names: dict[str, Any]) -> Row:
    home = _dict(row.get("cluster"))
    return _entity(row, row.get("hostName"), {
        "controller_vm": {"ip": _ip(_dict(row.get("controllerVm")).get("externalAddress"))},
        "hypervisor": {"ip": _ip(_dict(row.get("hypervisor")).get("externalAddress"))},
        "num_cpu_cores": row.get("numberOfCpuCores") or "?",
        "memory_capacity_mib": _mib(row.get("memorySizeBytes")),
        "gpu_list": [{"name": g} for g in row.get("gpuList") or []],
    }, cluster=_ref(home.get("uuid"), home.get("name")))  # fmt: skip


def manager_hosts(clusters: list[Row], hosts: list[Row]) -> list[Row]:
    """Die VMs von Prism Central. v3 führt sie als Hosts ohne Namen, v4 nur als Knoten des Clusters.

    Ohne sie hielte die CLI eine zweite Prism-Central-VM für eine CVM und nähme die falschen Zugangsdaten."""
    known = {h["metadata"]["uuid"] for h in hosts}
    return [
        {"metadata": {"uuid": n["uuid"]}, "status": {
            "name": "", "cluster_reference": _ref(c["metadata"]["uuid"], c["status"]["name"]),
            "resources": {"controller_vm": {"ip": n["cvm"]}}}}
        for c in clusters if "PRISM_CENTRAL" in c["status"]["resources"]["config"]["service_list"]
        for n in c["status"]["resources"]["nodes"] if n["cvm"] and n["uuid"] not in known
    ]  # fmt: skip


def _nic(nic: Row, names: dict[str, Any]) -> Row:
    # Ab v4.1 heißt das Feld nicNetworkInfo, das alte bleibt daneben bestehen.
    info = _dict(nic.get("nicNetworkInfo")) or _dict(nic.get("networkInfo"))
    fixed, learned = _dict(info.get("ipv4Config")), _dict(info.get("ipv4Info"))
    found = [fixed.get("ipAddress"), *_rows(fixed.get("secondaryIpAddressList")), *_rows(learned.get("learnedIpAddresses"))]
    subnet = _dict(info.get("subnet")).get("extId")
    return {
        "subnet_reference": _ref(subnet, _dict(names.get("subnet")).get(subnet) or subnet),
        "ip_endpoint_list": [{"ip": ip} for ip in dict.fromkeys(_ip(x) for x in found) if ip],
    }


def _disk(disk: Row, kind: str) -> Row:
    place = _dict(disk.get("diskAddress"))
    return {
        "device_properties": {"device_type": kind, "disk_address": {"adapter_type": place.get("busType") or "?", "device_index": place.get("index", "?")}},
        "disk_size_bytes": _dict(disk.get("backingInfo")).get("diskSizeBytes"),
    }


def vm(row: Row, names: dict[str, Any]) -> Row:
    boot = _dict(row.get("bootConfig"))
    kind = str(boot.get("$objectType") or "")
    script = _dict(_dict(row.get("guestCustomization")).get("config"))
    at = _dict(row.get("host")).get("extId")
    categories: dict[str, str] = {}
    for item in _rows(row.get("categories")):
        if pair := _dict(names.get("category")).get(item.get("extId")) or (item.get("extId") and (item["extId"], "?")):
            categories[pair[0]] = f"{categories[pair[0]]}, {pair[1]}" if pair[0] in categories else pair[1]
    return _entity(row, row.get("name"), {
        "power_state": row.get("powerState"),
        "num_sockets": row.get("numSockets") or 1,
        "num_vcpus_per_socket": row.get("numCoresPerSocket") or 1,
        "memory_size_mib": _mib(row.get("memorySizeBytes")),
        "host_reference": _ref(at, _dict(names.get("host")).get(at) or at),
        "nic_list": [_nic(n, names) for n in _rows(row.get("nics"))],
        "disk_list": [_disk(d, "DISK") for d in _rows(row.get("disks"))] + [_disk(d, "CDROM") for d in _rows(row.get("cdRoms"))],
        "gpu_list": [{"name": g.get("name"), "mode": g.get("mode")} for g in _rows(row.get("gpus"))],
        "boot_config": {"boot_type": "UEFI" if "Uefi" in kind else "LEGACY" if "Legacy" in kind else "?",
                        "boot_device_order_list": boot.get("bootOrder")},
        "guest_customization": {"cloud_init": True} if "CloudInit" in str(script.get("$objectType") or "") else None,
    }, cluster=_ref(_dict(row.get("cluster")).get("extId")), categories=categories)  # fmt: skip


def image(row: Row, names: dict[str, Any]) -> Row:
    found = _entity(row, row.get("name"), {"image_type": row.get("type") or "?", "size_bytes": row.get("sizeBytes")})
    found["status"]["state"] = "COMPLETE"  # v4 führt nur fertige Images
    return found


def subnet(row: Row, names: dict[str, Any]) -> Row:
    config = _dict(next((x.get("ipv4") for x in _rows(row.get("ipConfig")) if x.get("ipv4")), None))
    net = _dict(config.get("ipSubnet"))
    address = _ip(net.get("ip"))
    return _entity(row, row.get("name"), {
        "vlan_id": row.get("networkId"), "subnet_type": row.get("subnetType"),
        "ip_config": {"subnet_ip": address, "prefix_length": net.get("prefixLength"), "default_gateway_ip": _ip(config.get("defaultGatewayIp"))} if address else {},
    }, cluster=_ref(row.get("clusterReference"), row.get("clusterName")))  # fmt: skip


def alert(row: Row, names: dict[str, Any]) -> Row:
    values = {
        str(p.get("paramName")): next((v for k, v in _dict(p.get("paramValue")).items() if not k.startswith("$")), None)
        for p in _rows(row.get("parameters"))
    }
    entities = [x for x in (_dict(row.get("sourceEntity")), *_rows(row.get("affectedEntities"))) if x]
    return _entity(row, row.get("title"), {
        "severity": str(row.get("severity") or "?").lower(), "creation_time": row.get("creationTime"),
        "title": row.get("title") or "", "parameters": {k: v for k, v in values.items() if v is not None},
        "affected_entity_list": [{"name": x.get("name"), "type": x.get("type") or ""} for x in entities],
        "cluster_reference": _ref(row.get("clusterUUID"), row.get("clusterName")),
    })  # fmt: skip


def task(row: Row, names: dict[str, Any]) -> Row:
    problem = next((str(m["message"]) for m in _rows(row.get("errorMessages")) if m.get("message")), None)
    return {
        # v4 setzt den Dienst vor die UUID: "ZXJnb24=:<uuid>"
        "uuid": str(row.get("extId") or "").rpartition(":")[2],
        "operation_type": row.get("operationDescription") or row.get("operation"),
        "status": {"CANCELED": "ABORTED"}.get(str(row.get("status")), row.get("status") or "?"),
        "percentage_complete": row.get("progressPercentage", "?"), "creation_time": row.get("createdTime"),
        "progress_message": problem or row.get("legacyErrorMessage"),
    }


# Art -> Bereich, Ressource, Übersetzer, Sortierfeld
KINDS: dict[str, tuple[str, str, Callable[[Row, dict[str, Any]], Row], str | None]] = {
    "vm": ("vmm", "ahv/config/vms", vm, None),
    "host": ("clustermgmt", "config/hosts", host, None),
    "cluster": ("clustermgmt", "config/clusters", cluster, None),
    "subnet": ("networking", "config/subnets", subnet, None),
    "image": ("vmm", "content/images", image, None),
    "alert": ("monitoring", "serviceability/alerts", alert, "creationTime"),
    "task": ("prism", "config/tasks", task, "createdTime"),
}


def old_policy(entity: Row) -> Row:
    """Eine Flow-Policy aus v3 in der Form von v4, mit dem, was flow_policies_list zeigt."""
    status, meta = _dict(entity.get("status")), _dict(entity.get("metadata"))
    found = _dict(status.get("resources")) or _dict(_dict(entity.get("spec")).get("resources"))
    kind, body = "?", {}
    for key, title in (("app_rule", "APPLICATION"), ("ad_rule", "APPLICATION"), ("quarantine_rule", "QUARANTINE"), ("isolation_rule", "ISOLATION")):
        if isinstance(found.get(key), dict):
            kind, body = title, found[key]
            break
    action = str(body.get("action") or "?")
    return {
        "extId": meta.get("uuid"), "name": status.get("name") or _dict(entity.get("spec")).get("name"), "type": kind,
        "state": {"APPLY": "ENFORCE"}.get(action, action), "lastUpdateTime": meta.get("last_update_time"),
        "rules": _rows(body.get("inbound_allow_list")) + _rows(body.get("outbound_allow_list")),
        "securedGroups": [1] if body.get("target_group") else [],
    }


def old_container(row: Row) -> Row:
    """Ein Storage Container aus v2 in der Form von v4."""
    return {
        "containerExtId": row.get("storage_container_uuid"), "name": row.get("name"), "clusterName": None,
        "maxCapacityBytes": row.get("max_capacity"), "replicationFactor": row.get("replication_factor"),
    }
