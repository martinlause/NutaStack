"""The practice cluster: the demo environment as a Prism Central would answer it over API v4.

NutAPI simulates its queries against it. It is built from the demo document, so both always
show the same clusters, hosts and VMs. Field names follow the official Nutanix SDKs.
After a change to the demo document: PYTHONPATH=nutadoc python -m app.demo.lab nutapi-web/lab.js
"""

from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.demo.nutanix import snap

Row = dict[str, Any]


def uid(value: str | None) -> str | None:
    return str(uuid5(NAMESPACE_URL, f"nutastack-lab/{value}")) if value else None


def _ip(value: str | None) -> Row | None:
    return {"ipv4": {"value": value, "prefixLength": 32}} if value else None


def _time(value: Any) -> str | None:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value else None


def _clean(value: Any) -> Any:
    """Prism leaves unset fields out."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v is not None}
    return [_clean(v) for v in value] if isinstance(value, list) else value


def _services(names: list[str]) -> Row:
    tcp = [int(n.removeprefix("TCP ")) for n in names if n.startswith("TCP ")]
    return {"isAllProtocolAllowed": names == ["ALL"], "tcpServices": [{"startPort": p, "endPort": p} for p in tcp]}


def build() -> dict[str, list[Row]]:
    """Answers by the resource names of nutapi-web/catalog.js."""
    now = snap.metadata.created_at
    names = {c.uuid: c.name for c in snap.clusters}
    hosts = [(c, h) for c in snap.clusters for h in c.hosts]
    vms = {v.uuid: v for v in snap.vms}
    categories = {c.uuid: c for c in snap.categories}
    pc = snap.prism_centrals[0]
    by_label = {f"{c.key}: {c.value}": uid(c.uuid) for c in snap.categories}

    clusters = [{
        "extId": uid(pc.uuid), "name": pc.name, "nodes": {"numberOfNodes": 1, "nodeList": [
            {"nodeUuid": uid(pc.uuid + "-node"), "controllerVmIp": _ip(pc.ip_addresses[0])}]},
        "config": {"clusterFunction": ["PRISM_CENTRAL"], "buildInfo": {"version": pc.version}},
        "network": {"externalAddress": _ip(pc.ip_addresses[0])},
    }]
    for c in snap.clusters:
        clusters.append({
            "extId": uid(c.uuid), "name": c.name, "vmCount": sum(v.cluster_uuid == c.uuid for v in snap.vms),
            "nodes": {"numberOfNodes": len(c.hosts), "nodeList": [
                {"nodeUuid": uid(h.uuid), "controllerVmIp": _ip(h.cvm_ip), "hostIp": _ip(h.hypervisor_ip)} for h in c.hosts]},
            "config": {"clusterFunction": ["AOS"], "hypervisorTypes": ["AHV"], "buildInfo": {"version": c.aos_version},
                       "redundancyFactor": c.redundancy_factor, "isAvailable": True},
            "network": {"externalAddress": _ip(c.virtual_ip), "nameServerIpList": [_ip(x) for x in c.dns_servers],
                        "ntpServerIpList": [_ip(x) for x in c.ntp_servers]},
        })

    tasks = _tasks(now, names, vms)
    protected = [v for v in snap.vms if any(categories[x].key == "Schutz" for x in v.categories)] or [
        v for v in snap.vms if "cat-Umgebung-Produktion" in v.categories]
    points = [(v, now - timedelta(hours=h)) for v in protected for h in (1, 25)]

    return _clean({
        "vms": [{
            "extId": uid(v.uuid), "name": v.name, "powerState": v.power_state, "numSockets": v.vcpus, "numCoresPerSocket": 1,
            "memorySizeBytes": v.memory_bytes, "cluster": {"extId": uid(v.cluster_uuid)},
            # A VM that is switched off runs on no host.
            "host": {"extId": uid(v.host_uuid)} if v.power_state == "ON" else None,
            "categories": [{"extId": uid(x)} for x in v.categories],
            "disks": [{"extId": uid(v.uuid + "-disk"), "diskAddress": {"busType": "SCSI", "index": 0}, "backingInfo": {
                "$objectType": "vmm.v4.ahv.config.VmDisk", "diskSizeBytes": v.disk_capacity_bytes,
                "storageContainer": {"extId": uid(f"{v.cluster_uuid}Produktion")}}}],
            "nics": [{"extId": uid(f"{v.uuid}-nic{i}"), "networkInfo": {
                "nicType": "NORMAL_NIC", "subnet": {"extId": uid(subnet)},
                "ipv4Info": {"learnedIpAddresses": [{"value": x, "prefixLength": 32} for x in v.ip_addresses[i : i + 1]]}}}
                for i, subnet in enumerate(v.subnet_uuids or [])],
            "bootConfig": {"$objectType": "vmm.v4.ahv.config.UefiBoot"},
        } for v in snap.vms],
        "clusters": clusters,
        "hosts": [{
            "extId": uid(h.uuid), "hostName": h.name, "cluster": {"uuid": uid(c.uuid), "name": c.name},
            "hypervisor": {"type": "AHV", "fullName": h.hypervisor, "externalAddress": _ip(h.hypervisor_ip),
                           "numberOfVms": sum(v.host_uuid == h.uuid and v.power_state == "ON" for v in snap.vms)},
            "controllerVm": {"externalAddress": _ip(h.cvm_ip)}, "ipmi": {"ip": _ip(h.ipmi_ip)},
            "blockModel": h.model, "blockSerial": h.serial, "nodeSerial": h.node_serial, "cpuModel": h.cpu_model,
            "numberOfCpuSockets": h.cpu_sockets, "numberOfCpuCores": h.cpu_cores, "memorySizeBytes": h.memory_bytes,
            "isSecureBooted": h.secure_boot_enabled, "nodeStatus": "NORMAL",
        } for c, h in hosts],
        "subnets": [{
            "extId": uid(s.uuid), "name": s.name, "subnetType": s.subnet_type, "networkId": s.vlan_id, "ipPrefix": s.ip_prefix,
            "clusterReference": uid(s.cluster_uuid), "clusterName": names.get(s.cluster_uuid or ""),
            "ipConfig": [{"ipv4": {
                "ipSubnet": {"ip": {"value": s.ip_prefix.split("/")[0]}, "prefixLength": int(s.ip_prefix.split("/")[1])},
                "defaultGatewayIp": {"value": s.gateway_ip} if s.gateway_ip else None,
                "poolList": [{"startIp": {"value": p.start_ip}, "endIp": {"value": p.end_ip}} for p in s.ip_pools],
            }}] if s.ip_prefix else [],
        } for s in snap.networking.subnets],
        "images": [{"extId": uid(i.uuid), "name": i.name, "type": i.image_type, "sizeBytes": i.size_bytes, "createTime": _time(i.created_at),
                    "clusterLocationExtIds": [uid(c.uuid) for c in snap.clusters]} for i in snap.images],
        "storage": [{
            "containerExtId": uid(s.uuid), "name": s.name, "clusterExtId": uid(c.uuid), "clusterName": c.name,
            "storagePoolExtId": uid(s.storage_pool_uuid), "maxCapacityBytes": s.capacity_bytes, "replicationFactor": s.replication_factor,
            "isCompressionEnabled": s.compression_enabled, "erasureCode": "ON" if s.erasure_coding_enabled else "OFF",
        } for c in snap.clusters for s in c.storage_containers],
        "categories": [{"extId": uid(c.uuid), "key": c.key, "value": c.value, "type": c.category_type} for c in snap.categories],
        "tasks": tasks,
        "alerts": [{
            "extId": uid(a.uuid), "title": a.title, "severity": a.severity, "isResolved": bool(a.resolved), "clusterUUID": uid(a.cluster_uuid),
            "clusterName": names.get(a.cluster_uuid or ""), "creationTime": _time(a.created_at),
            "sourceEntity": {"name": a.entity} if a.entity else None, "kbArticles": a.kb_articles or None,
            "rootCauseAnalysis": [{"cause": a.cause, "resolution": a.solution}] if a.cause else None,
        } for a in snap.operational_logs if a.kind == "alert"],
        "recovery": [{
            "extId": uid(f"{v.uuid}-{at}"), "name": f"{v.name}-{at:%Y%m%d-%H%M}", "status": "COMPLETE",
            "recoveryPointType": "CRASH_CONSISTENT", "creationTime": _time(at), "expirationTime": _time(at + timedelta(days=7)),
            "vmRecoveryPoints": [{"extId": uid(f"{v.uuid}-{at}-vm"), "vmExtId": uid(v.uuid)}],
        } for v, at in points],
        "volumes": [{"extId": uid(g.uuid), "name": g.name, "clusterReference": uid(g.cluster_uuid), "sharingStatus": g.sharing,
                     "usageType": g.usage, "protocol": g.protocol} for g in snap.volume_groups],
        "files": [{"extId": uid(f.uuid), "name": f.name} for f in snap.file_servers],
        "policies": [{
            "extId": uid(p.uuid), "name": p.name, "type": p.policy_type, "state": p.state, "description": p.description, "scope": p.scope,
            "isSystemDefined": False, "isHitlogEnabled": p.hitlog_enabled, "creationTime": _time(p.created_at), "lastUpdateTime": _time(p.updated_at),
            "securedGroups": sorted({by_label[g] for r in p.rules for g in r.secured_groups if g in by_label}),
            "rules": [{"extId": uid(r.uuid), "type": r.rule_type, "description": f"{', '.join(r.sources)} → {', '.join(r.destinations)}",
                       "spec": {"securedGroupCategoryReferences": [by_label[g] for g in r.secured_groups if g in by_label],
                                "securedGroupAction": r.action, **_services(r.services)}} for r in p.rules],
        } for p in snap.security_policies],
        "lcm": [{"extId": uid(s.uuid), "entityModel": s.product, "entityVersion": s.version, "targetVersion": s.target_version,
                 "entityType": s.entity_type, "clusterExtId": uid(s.cluster_uuid)} for s in snap.software_inventory],
    })


def _tasks(now, names, vms) -> list[Row]:
    """What happened in the last hours. The demo document has no tasks, they fit its VMs and alerts."""
    on = [v for v in vms.values() if v.power_state == "ON"]
    off = next(v for v in vms.values() if v.power_state == "OFF")
    south = next(v for v in on if v.cluster_uuid == "RZ-SUED")
    rows = [
        (4, "LcmInventory", "LCM inventory", "RUNNING", 60, "RZ-NORD", None),
        (12, "MigrateVm", "Migrate VM", "FAILED", 35, "RZ-SUED", south),
        (40, "PowerOffVm", "Power off VM", "SUCCEEDED", 100, off.cluster_uuid, off),
        (65, "CreateRecoveryPoint", "Create recovery point", "SUCCEEDED", 100, on[0].cluster_uuid, on[0]),
        (90, "UpdateVm", "Update VM", "SUCCEEDED", 100, on[1].cluster_uuid, on[1]),
        (180, "CreateVm", "Create VM", "SUCCEEDED", 100, on[-1].cluster_uuid, on[-1]),
        (200, "CreateImage", "Create image", "SUCCEEDED", 100, "RZ-NORD", None),
        (1500, "CreateSubnet", "Create subnet", "SUCCEEDED", 100, "RZ-SUED", None),
    ]
    found = []
    for minutes, operation, text, status, percent, cluster, vm in rows:
        start = now - timedelta(minutes=minutes)
        found.append({
            "extId": f"ZXJnb24=:{uid(operation)}", "operation": operation, "operationDescription": text, "status": status,
            "progressPercentage": percent, "createdTime": _time(start), "startedTime": _time(start),
            "completedTime": None if status == "RUNNING" else _time(start + timedelta(minutes=1)),
            "clusterExtIds": [uid(cluster)],
            "entitiesAffected": [{"extId": uid(vm.uuid), "rel": "vmm:ahv:config:vm", "name": vm.name}] if vm else [],
            "errorMessages": [{"message": "Der Ziel-Host ist über eth1 nicht erreichbar."}] if status == "FAILED" else None,
        })
    return found


def script() -> str:
    """The data as a script, so the website can load it without a server."""
    data = json.dumps({"created": f"{snap.metadata.created_at:%Y-%m-%d}", "data": build()}, ensure_ascii=False, separators=(",", ":"))
    return "/* Generated by nutadoc/app/demo/lab.py from the demo document. Invented data. */\nglobalThis.NutapiLab = " + data + ";\n"


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(script(), encoding="utf-8")
