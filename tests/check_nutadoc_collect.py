"""NutaDoc against a rebuilt Prism Central: v4 only, an older one, one without v4, one whose
v4 answers with all kinds of errors, and a wrong password.

The answers use the field names of the official Nutanix SDKs. They are no substitute
for a run against a real Prism Central.
"""
import asyncio
import json
import re
import sys
from datetime import UTC, datetime, timedelta

import httpx
from app.collectors import ndb
from app.collectors.orchestrator import run_collection
from app.models.snapshot import Snapshot, SnapshotMetadata
from app.prism.client import PrismClient, PrismCredentials
from app.prism.errors import PrismAuthError, PrismError
from app.renderers.art.facts import replications

NOW = datetime(2027, 1, 2, 8, tzinfo=UTC)
ip = lambda v: {"ipv4": {"value": v}}  # noqa: E731
VERSIONS = {"clustermgmt": "v4.9", "monitoring": "v4.3", "security": "v4.2", "objects": "v4.1", "volumes": "v4.3", "prism": "v4.4", "iam": "v4.0"}


def pem():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "prism.example.test")])
    return (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(7)
        .not_valid_before(NOW).not_valid_after(NOW + timedelta(days=40)).sign(key, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM).decode()
    )


CLUSTERS = [
    {"extId": "pc", "name": "pc-01", "config": {"clusterFunction": ["PRISM_CENTRAL"], "buildInfo": {"version": "7.5"}}},
    {
        "extId": "c1", "name": "NTX-A",
        "config": {
            "clusterFunction": ["AOS"], "buildInfo": {"version": "7.5"}, "redundancyFactor": 2,
            "encryptionOption": ["SOFTWARE"], "encryptionScope": ["CLUSTER"], "encryptionInTransitStatus": "ENABLED",
            "isPasswordRemoteLoginEnabled": False, "isRemoteSupportEnabled": False, "pulseStatus": {"isEnabled": True},
            "authorizedPublicKeyList": [{"name": "admin-laptop", "key": "ssh-rsa GEHEIM"}],
        },
        "network": {
            "externalAddress": ip("192.0.2.20"), "keyManagementServerType": "PRISM_CENTRAL",
            "smtpServer": {"emailAddress": "prism@example.test", "type": "STARTTLS", "server": {"ipAddress": {"fqdn": {"value": "mail.example.test"}}, "port": 587, "username": "relay", "password": "GEHEIM"}},
        },
    },
]
V4 = {
    "clustermgmt/config/clusters": CLUSTERS,
    "clustermgmt/config/clusters/c1/hosts": [{"extId": "h1", "hostName": "AHV1", "hypervisor": {"type": "AHV", "externalAddress": ip("192.0.2.31")}, "controllerVm": {"externalAddress": ip("192.0.2.41")}, "isSecureBooted": True, "gpuList": ["Tesla L4"], "memorySizeBytes": 1 << 39, "numberOfCpuCores": 32}],
    "clustermgmt/config/clusters/c1/hosts/h1/host-nics": [],
    "clustermgmt/config/clusters/c1/cvms": [],
    "clustermgmt/config/disks": [{"extId": f"d{i}", "nodeExtId": "h1", "clusterExtId": "c1", "storagePoolExtId": "sp1", "diskSizeBytes": 10**12, "storageTier": "SSD_PCIE"} for i in range(4)],
    "clustermgmt/config/storage-containers": [{"containerExtId": "sc1", "clusterExtId": "c1", "name": "Produktion", "replicationFactor": 2, "maxCapacityBytes": 10**12, "isCompressionEnabled": True, "onDiskDedup": "OFF", "erasureCode": "ON", "isEncrypted": True}],
    "clustermgmt/stats/clusters/c1": {"storageCapacityBytes": [{"timestamp": "2027-01-02T07:00:00Z", "value": 4 * 10**12}], "storageUsageBytes": [{"timestamp": "2027-01-02T07:00:00Z", "value": 10**12}, {"timestamp": "2027-01-02T07:30:00Z", "value": 2 * 10**12}], "healthCheckScore": [{"timestamp": "2027-01-02T07:00:00Z", "value": 74}]},
    "clustermgmt/config/clusters/c1/snmp": {"isEnabled": True, "transports": [{"protocol": "UDP", "port": 161}], "traps": [{"address": ip("192.0.2.99"), "port": 162, "version": "V3", "protocol": "UDP", "communityString": "GEHEIM"}]},
    "clustermgmt/config/clusters/c1/rsyslog-servers": [{"serverName": "log1", "ipAddress": ip("192.0.2.98"), "port": 6514, "networkProtocol": "TCP"}],
    "clustermgmt/config/clusters/c1/encryption-config": {"lastKeyBackupTime": "2026-12-01T00:00:00Z"},
    "clustermgmt/config/clusters/c1/ssl-certificate": {"publicCertificate": pem(), "privateKey": "GEHEIM"},
    "clustermgmt/config/system-user-passwords": [{"username": "nutanix", "clusterExtId": "c1", "systemType": "AOS", "status": "DEFAULT"}],
    "prism/config/domain-managers": [{"extId": "pc", "config": {"name": "pc-01", "buildInfo": {"version": "pc.7.5"}}}],
    "prism/config/categories": [{"extId": "k1", "key": "KubernetesClusterName", "value": "nkp-prod"}, {"extId": "x", "key": "AppType", "value": "Web"}],
    "security/config/security-profiles": [{"clusterExtId": "c1", "type": "ELEVATED"}],
    "security/report/security-summaries": [{"clusterExtId": "c1", "securityConfigSummary": {"isSecureBootEnabled": True, "isClusterLockdownEnabled": True}, "stigSummary": {"passedCount": 90, "failedCount": 4, "notApplicableCount": 6}, "vulnerabilitiesSummary": {"currentIssueCount": 3}}],
    "security/report/stigs": [{"extId": "s1", "title": "SSH banner", "ruleId": "SV-1", "severity": "HIGH", "status": "APPLICABLE", "affectedClusters": ["c1"]}],
    "security/config/key-management-servers": [{"name": "kms-01", "accessInformation": {"secret": "GEHEIM"}}],
    "monitoring/serviceability/alerts": [{"extId": "a1", "title": "Disk voll", "severity": "CRITICAL", "clusterUUID": "c1", "isResolved": False, "creationTime": "2027-01-02T05:00:00Z", "rootCauseAnalysis": [{"cause": "Zu viele Daten", "resolution": "Platz schaffen"}], "sourceEntity": {"name": "AHV1"}, "kbArticles": ["KB-1540"]}],
    "monitoring/serviceability/alerts/system-defined-policies": [{"title": "NTP-Prüfung", "clusterConfigs": [{"extId": "c1", "isEnabled": False}]}, {"title": "Andere", "clusterConfigs": [{"extId": "c1", "isEnabled": True}]}],
    "monitoring/serviceability/alerts/email-config": {"isEnabled": True, "isEmailDigestEnabled": True, "emailContactList": ["it@example.test"]},
    "iam/authn/directory-services": [{"name": "AD", "url": "ldaps://dc.example.test:636", "domainName": "example.test", "directoryType": "ACTIVE_DIRECTORY", "serviceAccount": {"username": "svc", "password": "GEHEIM"}}],
    "iam/authn/saml-identity-providers": [{"name": "Entra", "entityIssuer": "https://sts.example.test"}],
    "iam/authn/cert-auth-providers": [],
    "vmm/ahv/config/vms": [
        {"extId": "v1", "name": "nkp-prod-x7f2p", "cluster": {"extId": "c1"}, "host": {"extId": "h1"}, "categories": [{"extId": "k1"}], "numSockets": 2, "numCoresPerSocket": 2, "memorySizeBytes": 1 << 34, "powerState": "ON"},
        {"extId": "v2", "name": "nkp-prod-md-0-abc-1", "cluster": {"extId": "c1"}, "categories": [{"extId": "k1"}], "numSockets": 8, "numCoresPerSocket": 1, "memorySizeBytes": 1 << 35, "powerState": "ON"},
        {"extId": "v3", "name": "web", "cluster": {"extId": "c1"}, "categories": [{"extId": "x"}]},
    ],
    "volumes/config/volume-groups": [{"extId": "vg1", "name": "pvc-1", "clusterReference": "c1", "sharingStatus": "NOT_SHARED", "usageType": "USER", "protocol": "ISCSI", "storageFeatures": {"flashMode": {"isEnabled": False}}}, {"extId": "vg2", "name": "versteckt", "isHidden": True}],
    "volumes/config/iscsi-clients": [{"extId": "i1", "iscsiInitiatorName": "iqn.2027-01.test:db", "clientSecret": "GEHEIM"}],
    "volumes/config/volume-groups/vg1/disks": [{"diskSizeBytes": 10**11, "storageContainerId": "sc1"}, {"diskSizeBytes": 10**11, "storageContainerId": "sc1"}],
    "volumes/config/volume-groups/vg1/vm-attachments": [{"extId": "v2"}],
    "volumes/config/volume-groups/vg1/external-iscsi-attachments": [{"extId": "i1"}],
    "objects/config/object-stores": [{"extId": "o1", "name": "objects-01", "domain": "example.test", "state": "OBJECT_STORE_AVAILABLE", "clusterExtId": "c1", "numWorkerNodes": 3, "totalCapacityGiB": 100, "storageUsageBytes": 50 << 30, "objectCount": -1, "publicNetworkIps": [ip("192.0.2.70")]}],
    "objects/config/object-stores/o1/buckets": [{"name": "backup", "versioningState": "ENABLED", "isObjectLockEnabled": True, "objectLockRetentionSecs": 30 * 86400, "storageUsageBytes": 40 << 30, "objectCount": 12}],
}
EMPTY = [
    "lifecycle/resources/entities", "networking/config/subnets", "networking/config/virtual-switches", "networking/config/vpcs",
    "networking/config/uplink-bonds", "prism/management/domain-managers/pc/backup-targets", "microseg/config/service-groups",
    "microseg/config/policies", "files/config/file-servers", "licensing/config/licenses", "vmm/ahv/policies/vm-host-affinity-policies",
    "vmm/ahv/policies/vm-anti-affinity-policies", "datapolicies/config/protection-policies", "datapolicies/config/recovery-plans",
]
V4.update({key: [] for key in EMPTY})
OLD_V4 = {"clustermgmt/config/clusters", "clustermgmt/config/clusters/c1/hosts", "clustermgmt/config/clusters/c1/hosts/h1/host-nics", "clustermgmt/config/clusters/c1/cvms", "clustermgmt/config/disks", "prism/config/domain-managers", "prism/config/categories"}
V2 = {
    "/v2.0/storage_containers/": {"entities": [{"storage_container_uuid": "sc1", "cluster_uuid": "c1", "name": "Produktion", "replication_factor": 2, "max_capacity": 10**12, "erasure_code": "on"}]},
    "/v1/storage_pools": {"entities": [{"storagePoolUuid": "sp1", "name": "pool-alt", "capacity": 4 * 10**12, "usageStats": {"storage.usage_bytes": "2000000000000"}}]},
    "/v2.0/hosts/": {"entities": [{"uuid": "h1", "bios_version": "1.0", "is_secure_booted": False}]},
    "/v2.0/ha/": {"failover_enabled": True, "num_host_failures_to_tolerate": 1},
    "/v2.0/authconfig": {"auth_type_list": ["LOCAL", "DIRECTORY_SERVICE"]},
    "/v2.0/authconfig/directories": {"entities": [{"name": "AD-alt", "directory_type": "ACTIVE_DIRECTORY"}]},
    "/v2.0/alerts/configuration": {"enable": True, "email_contact_list": ["alt@example.test"]},
    "/v2.0/snmp": {"enabled": True}, "/v2.0/smtp": {"address": "x", "server": "mail-alt", "port": 25},
    "/v2.0/protection_domains/": {"entities": [{"name": "PD1", "active": True}]}, "/v2.0/remote_sites/": {"entities": []},
}


def v3(uid, name, resources, cluster=None, **meta):
    status = {"name": name, "resources": resources, **({"cluster_reference": {"kind": "cluster", "uuid": cluster}} if cluster else {})}
    return {"metadata": {"uuid": uid, **meta}, "spec": {"name": name}, "status": status}


V3 = {
    "clusters/list": [
        v3("pc", "pc-01", {"config": {"service_list": ["PRISM_CENTRAL"]}, "network": {"external_ip": "192.0.2.10"}}),
        v3("c1", "NTX-A", {"config": {"service_list": ["AOS"], "redundancy_factor": 2, "software_map": {"NOS": {"version": "6.5"}}}, "network": {"external_ip": "192.0.2.20", "name_server_ip_list": ["192.0.2.5"], "ntp_server_ip_list": ["pool.example.test"]}}),
    ],
    "hosts/list": [v3("h1", "AHV1", {"hypervisor": {"ip": "192.0.2.31", "hypervisor_full_name": "Nutanix 20220304.342"}, "controller_vm": {"ip": "192.0.2.41"}, "ipmi": {"ip": "192.0.2.51"}, "memory_capacity_mib": 524288, "num_cpu_sockets": 2, "num_cpu_cores": 32, "block": {"block_model": "NX-8170"}}, "c1"), v3("hx", "", {}, None)],
    "subnets/list": [v3(f"s{i}", f"VLAN{i}", {"vlan_id": i, "subnet_type": "VLAN", "vswitch_name": "br0", "ip_config": {"subnet_ip": "198.51.100.0", "prefix_length": 24, "default_gateway_ip": "198.51.100.1", "pool_list": [{"range": "198.51.100.10 198.51.100.20"}], "dhcp_options": {"domain_name_server_list": ["192.0.2.5"]}}}, "c1") for i in range(260)],
    "vpcs/list": [v3("vpc1", "Labor", {"external_subnet_list": [{"external_subnet_reference": {"uuid": "s1"}}]})],
    "vms/list": [
        v3("v1", "nkp-prod-x7f2p", {"num_sockets": 2, "num_vcpus_per_socket": 2, "memory_size_mib": 16384, "power_state": "ON", "host_reference": {"uuid": "h1"}, "nic_list": [{"mac_address": "02:00:00:00:00:01", "subnet_reference": {"uuid": "s1"}, "ip_endpoint_list": [{"ip": "198.51.100.11"}]}], "disk_list": [{"uuid": "d", "disk_size_mib": 1024, "device_properties": {"device_type": "DISK", "disk_address": {"adapter_type": "SCSI", "device_index": 0}}}, {"device_properties": {"device_type": "CDROM"}}]}, "c1", categories={"KubernetesClusterName": "nkp-prod"}),
        v3("v2", "nkp-prod-md-0-abc-1", {"num_sockets": 8, "num_vcpus_per_socket": 1}, "c1", categories_mapping={"KubernetesClusterName": ["nkp-prod"]}),
    ],
    "categories/list": [{"name": "KubernetesClusterName"}, {"name": "AppType", "system_defined": True}],
    "categories/KubernetesClusterName/list": [{"name": "KubernetesClusterName", "value": "nkp-prod"}],
    "categories/AppType/list": [{"name": "AppType", "value": "Web", "system_defined": True}],
    "images/list": [v3("i1", "rocky", {"image_type": "DISK_IMAGE", "size_bytes": 5}, creation_time="2026-01-01T00:00:00Z")],
    "service_groups/list": [{"uuid": "g1", "service_group": {"name": "web", "service_list": [{"protocol": "TCP", "tcp_port_range_list": [{"start_port": 443, "end_port": 443}]}]}}],
    "network_security_rules/list": [
        v3("p1", "Web", {"app_rule": {"action": "APPLY", "target_group": {"filter": {"params": {"AppType": ["Web"]}}, "default_internal_policy": "DENY_ALL"}, "inbound_allow_list": [{"peer_specification_type": "IP_SUBNET", "ip_subnet": {"ip": "192.0.2.0", "prefix_length": 24}, "protocol": "TCP", "tcp_port_range_list": [{"start_port": 80, "end_port": 81}], "service_group_list": [{"uuid": "g1"}]}], "outbound_allow_list": [{"peer_specification_type": "ALL"}]}}),
        v3("p2", "Trennung", {"isolation_rule": {"action": "MONITOR", "first_entity_filter": {"params": {"Environment": ["Dev"]}}, "second_entity_filter": {"params": {"Environment": ["Prod"]}}}}),
    ],
    "protection_rules/list": [v3("pr1", "Stündlich", {"category_filter": {"params": {"AppType": ["Web"]}}, "ordered_availability_zone_list": [{"cluster_uuid": "c1"}, {"cluster_uuid": "c2"}], "availability_zone_connectivity_list": [{"source_availability_zone_index": 0, "destination_availability_zone_index": 1, "snapshot_schedule_list": [{"recovery_point_objective_secs": 3600}]}]})],
    "recovery_plans/list": [v3("rp1", "Umschalten", {"parameters": {"availability_zone_list": [{"availability_zone_url": "u/a", "cluster_reference_list": [{"uuid": "c1"}]}, {"availability_zone_url": "u/b", "cluster_reference_list": [{"uuid": "c2"}]}]}})],
    "volume_groups/list": [v3("vg1", "daten", {"sharing_status": "SHARED", "attachment_list": [{"vm_reference": {"uuid": "v2"}}, {"iscsi_initiator_name": "iqn.2027-01.test:db"}], "disk_list": [{"disk_size_mib": 1024, "storage_container_uuid": "sc1"}]}, "c1")],
}
OLDER = {
    "/v2.0/cluster/": {"version": "pc.2022.6"},
    "/v2.0/alerts/": {"entities": [{"id": "a1", "alert_title": "Platte auf {host}", "message": "{host} meldet {size}", "context_types": ["host", "size"], "context_values": ["AHV1", "voll"], "severity": "kCritical", "created_time_stamp_in_usecs": 1767340800000000, "resolved": False, "cluster_uuid": "c1"}, {"id": "a2", "resolved": True}]},
    "/v2.0/hosts/h1/host_nics": [{"uuid": "n1", "name": "eth0", "mac_address": "02:00:00:00:00:02", "link_speed_in_kbps": 25000000, "switch_port_id": "Eth1/1"}],
    "/v1/license": {"category": "Ultimate", "clusterExpiryUsecs": 1798675200000000},
}


def server(mode, seen):
    def answer(request):
        path = request.url.path
        seen.append((request.method, path, dict(request.url.params)))
        if mode == "locked":
            return httpx.Response(401)
        if path.startswith("/api/nutanix/v3/") and mode != "new":
            rows, ask = V3.get(path.removeprefix("/api/nutanix/v3/")), json.loads(request.content)
            if rows is None:
                return httpx.Response(404)
            start = ask.get("offset", 0)
            return httpx.Response(200, json={"entities": rows[start : start + ask["length"]], "metadata": {"total_matches": len(rows)}})
        if mode in {"without", "broken"}:
            if path.startswith("/api/") and "/v4." in path or request.method == "OPTIONS":
                if mode == "without":
                    return httpx.Response(404)
                if "clusters" in path and len(seen) < 4:
                    raise httpx.ReadTimeout("v4 hangs", request=request)
                kind = sum(map(ord, path)) % 5
                if kind == 4:
                    raise httpx.RemoteProtocolError("closed", request=request)
                return httpx.Response([500, 403, 503, 200][kind], text="<html>starting</html>")
            if path == "/lcm/v1.r0.b1/resources/entities/list":
                return httpx.Response(200, json={"data": {"entities": [{"uuid": "l1", "entity_class": "AOS", "entity_type": "software", "version": "6.5", "location_id": "cluster:c1"}]}})
            body = {**V2, **OLDER}.get(path.removeprefix("/PrismGateway/services/rest"))
            return httpx.Response(200, json=body) if body is not None else httpx.Response(404)
        if request.method == "OPTIONS":
            name = path.split("/")[2]
            return httpx.Response(200, json={"data": VERSIONS[name]}) if mode == "new" and name in VERSIONS else httpx.Response(404)
        found = re.fullmatch(r"/api/([a-z]+)/(v4\.\d+)/(.+)", path)
        if found:
            key = f"{found[1]}/{found[3]}"
            if key not in V4 or (mode == "old" and (key not in OLD_V4 or found[2] != "v4.0")):
                return httpx.Response(404)
            data = V4[key]
            if isinstance(data, list):
                size, page = int(request.url.params.get("$limit", 50)), int(request.url.params.get("$page", 0))
                return httpx.Response(200, json={"data": data[page * size : (page + 1) * size], "metadata": {"totalAvailableResults": len(data)}})
            return httpx.Response(200, json={"data": data})
        if mode == "old" and path.startswith("/PrismGateway/services/rest"):
            body = V2.get(path.removeprefix("/PrismGateway/services/rest"))
            return httpx.Response(200, json=body) if body is not None else httpx.Response(404)
        return httpx.Response(404)

    return httpx.MockTransport(answer)


async def collect(mode, **options):
    seen = []
    client = PrismClient(PrismCredentials(host="192.0.2.10", username="read", password="only"), transport=server(mode, seen))
    session = await client.connect()
    snapshot = await run_collection(client, SnapshotMetadata(customer_name="Test", created_at=NOW, created_by="Test", pc_version=session.pc_version), clock=lambda: NOW, **options)
    await client.aclose()
    return session, snapshot, seen


def check(condition, text):
    print("ok  " if condition else "FAIL", text)
    if not condition:
        failed.append(text)


failed = []


async def main():
    session, snap, seen = await collect("new")
    c, h = snap.clusters[0], snap.clusters[0].hosts[0]
    check(session.pc_version == "pc.7.5" and [x["uuid"] for x in session.clusters] == ["c1"], "connects through v4 and leaves Prism Central out")
    check(all(m in {"GET", "OPTIONS"} for m, _, _ in seen), "v4 run only reads")
    check(any("/clustermgmt/v4.4/" in p for _, p, _ in seen) and not any("/clustermgmt/v4.9/" in p for _, p, _ in seen), "speaks the lower of both versions")
    check([(s.name, s.replication_factor, s.erasure_coding_enabled, s.deduplication_enabled, s.software_encryption_enabled) for s in c.storage_containers] == [("Produktion", 2, True, False, True)], "storage containers from v4")
    check([(p.capacity_bytes, p.used_bytes, p.disk_count) for p in c.storage_pools] == [(4 * 10**12, 2 * 10**12, 4)], "storage pool rebuilt from disks and newest usage")
    check(h.secure_boot_enabled is True and h.gpus[0].name == "Tesla L4", "secure boot and GPU from the v4 host")
    check(snap.smtp.server == "mail.example.test" and snap.smtp.port == 587 and snap.snmp.trap_receivers[0].address == "192.0.2.99", "SMTP and SNMP from v4")
    check([d.name for d in snap.authentication.directories] == ["AD", "Entra"] and snap.authentication.directories[0].connection_type == "LDAPS", "directories and SAML from v4")
    check(snap.alerts.email_contacts == ["it@example.test"] and snap.alerts.pulse_enabled is True, "alert mail settings from v4")
    s = snap.security.clusters[0]
    check((s.profile, s.stig_failed, s.lockdown, s.password_login, s.key_server, s.ssh_keys) == ("ELEVATED", 4, True, False, "PRISM_CENTRAL", ["admin-laptop"]), "security of the cluster")
    check(s.syslog_servers[0].address == "192.0.2.98" and s.passwords[0].status == "DEFAULT" and snap.security.stigs[0].cluster_uuids == ["c1"], "syslog, passwords and STIG")
    check(len(snap.certificates) == 1 and snap.certificates[0].subject == "prism.example.test" and snap.certificates[0].valid_until.isoformat() == "2027-02-11", "certificate read from PEM")
    check(snap.operational_logs[0].cluster_uuid == "c1" and snap.operational_logs[0].solution == "Platz schaffen", "open alert with cause, without audit mode")
    check(snap.health.scores == {"c1": 74} and snap.health.checks_total == 2 and [x.title for x in snap.health.checks_disabled] == ["NTP-Prüfung"], "health score and switched-off check")
    k = snap.kubernetes_clusters[0]
    check((k.name, [n.role for n in k.nodes], [n.vcpus for n in k.nodes]) == ("nkp-prod", ["control", "worker"], [4, 8]), "Kubernetes cluster and roles")
    v = snap.volume_groups
    check(len(v) == 1 and v[0].size_bytes == 2 * 10**11 and v[0].vm_uuids == ["v2"] and v[0].clients == ["iqn.2027-01.test:db"], "volume group, hidden one left out")
    o = snap.object_stores[0]
    check(o.object_count is None and o.capacity_bytes == 100 << 30 and o.buckets[0].lock_days == 30, "object store and bucket")
    check(not snap.collection_errors, "a v4-only Prism Central gives no errors: " + "; ".join(f"{e.namespace}: {e.message}" for e in snap.collection_errors))
    text = snap.model_dump_json()
    check("GEHEIM" not in text, "no key, password or community string in the snapshot")
    check(Snapshot.model_validate_json(text) == snap, "snapshot survives saving and loading")

    _, old, _ = await collect("old")
    c = old.clusters[0]
    check(c.storage_containers[0].erasure_coding_enabled is True and c.storage_pools[0].name == "pool-alt", "older version: storage through v2 and v1")
    check(old.authentication.directories[0].name == "AD-alt" and old.alerts.email_contacts == ["alt@example.test"] and old.smtp.server == "mail.example.test" and old.snmp.enabled, "older version: settings through v2, the mail server still through v4")
    check(c.ahv_ha.failover_enabled and c.data_protection.protection_domains[0].name == "PD1", "older version: HA and protection domains")
    wrong = [e for e in old.collection_errors if e.namespace in {"security", "health", "platforms", "volumes", "objects", "kubernetes"}]
    check(not wrong and old.security.clusters[0].stig_failed is None and "object_stores" not in old.model_dump(), "older version: new chapters stay empty without errors")
    check([k.name for k in old.kubernetes_clusters] == ["nkp-prod"] and old.volume_groups[0].source.api_version == "v3", "older version: VMs from v3 meet categories from v4")

    for mode, label in (("without", "no v4 at all"), ("broken", "v4 broken")):
        session, snap, seen = await collect(mode, collect_vms=True, audit_mode=True)
        check(session.pc_version == "pc.2022.6" and [c.name for c in snap.clusters] == ["NTX-A"], f"{label}: connects and finds the cluster")
        check(all(m in {"GET", "OPTIONS"} or p.endswith("/list") for m, p, _ in seen), f"{label}: only reads")
        c, h = snap.clusters[0], snap.clusters[0].hosts[0]
        check((c.aos_version, c.virtual_ip, c.ntp_servers, c.source.api_version) == ("6.5", "192.0.2.20", ["pool.example.test"], "v3"), f"{label}: cluster from v3, and says so")
        check((h.hypervisor, h.cvm_ip, h.ipmi_ip, h.memory_bytes, h.bios_version, h.physical_nics[0].name) == ("AHV Nutanix 20220304.342", "192.0.2.41", "192.0.2.51", 1 << 39, "1.0", "eth0"), f"{label}: host with network card")
        n = snap.networking
        check(len(n.subnets) == 260 and n.subnets[1].ip_prefix == "198.51.100.0/24" and n.subnets[1].ip_pools[0].end_ip == "198.51.100.20" and [s.name for s in n.virtual_switches] == ["br0"] and n.vpcs[0].external_subnet_uuids == ["s1"], f"{label}: networks over several pages")
        vm = snap.vms[0]
        check((vm.vcpus, vm.memory_bytes, vm.ip_addresses, vm.disk_count, vm.disks[0].allocated_bytes, vm.source.api_version) == (4, 1 << 34, ["198.51.100.11"], 1, 1 << 30, "v3"), f"{label}: VMs")
        check([[x.role for x in k.nodes] for k in snap.kubernetes_clusters] == [["control", "worker"]], f"{label}: Kubernetes cluster")
        web, split = snap.security_policies
        check((web.state, web.rules[0].sources, web.rules[0].services, web.rules[1].destinations, web.rules[2].action) == ("ENFORCE", ["192.0.2.0/24"], ["web (TCP 443)", "TCP 80-81"], ["ALL"], "DENY"), f"{label}: application policy")
        check((split.policy_type, split.rules[0].sources, split.rules[0].destinations) == ("ISOLATION", ["Environment: Dev"], ["Environment: Prod"]), f"{label}: isolation policy")
        link = replications(snap)[0]
        check((link.source, link.target, link.rpo, link.plan) == ("c1", "c2", 3600, "Umschalten"), f"{label}: protection and recovery plan")
        g = snap.volume_groups[0]
        check((g.size_bytes, g.vm_uuids, g.clients) == (1 << 30, ["v2"], ["iqn.2027-01.test:db"]), f"{label}: volume group")
        check([(a.title, a.message, a.severity) for a in snap.operational_logs if a.kind == "alert" and not a.resolved] == [("Platte auf AHV1", "AHV1 meldet voll", "CRITICAL")], f"{label}: open alert with its values")
        check(snap.licenses[0].license_type == "Ultimate" and snap.images[0].name == "rocky" and snap.software_inventory[0].version == "6.5", f"{label}: licence, image, software")
        check(snap.alerts.email_contacts == ["alt@example.test"] and snap.smtp.server == "mail-alt" and snap.authentication.directories[0].name == "AD-alt", f"{label}: settings")
        if "-v" in sys.argv:
            print(*(f"{e.namespace}: {e.message}" for e in snap.collection_errors), *snap.operational_logs, sep="\n")
        left = {e.namespace for e in snap.collection_errors}
        print("     v4 only:", sorted(left))
        check(Snapshot.model_validate_json(snap.model_dump_json()) == snap, f"{label}: snapshot survives saving and loading")

    try:
        await collect("locked")
        check(False, "wrong password is refused")
    except PrismAuthError:
        check(True, "wrong password is refused")
    except PrismError as exc:
        check(False, f"wrong password is refused ({exc})")

    def era(request):
        if request.headers["authorization"] != httpx.BasicAuth("db", "pw")._auth_header:
            return httpx.Response(401)
        return httpx.Response(200, json={
            "/era/v0.9/databases": [{"id": "1", "name": "erp", "type": "postgres_database", "status": "READY", "clone": False, "properties": [{"name": "version", "value": "15.6"}, {"name": "db_password", "value": "GEHEIM", "secure": True}], "metric": {"storage": {"size": 200, "unit": "GB"}}, "databaseNodes": [{"dbserverId": "s1"}], "linkedDatabases": [{}, {}], "timeMachine": {"name": "erp_TM", "slaId": "g"}},
                                    {"id": "2", "name": "erp-test", "type": "postgres_database", "clone": True, "timeMachine": {"name": "erp_TM", "slaId": "g"}}],
            "/era/v0.9/slas": [{"id": "g", "name": "GOLD", "continuousRetention": 30, "dailyRetention": 90, "weeklyRetention": 16}],
            "/era/v0.9/clusters": [{"id": "n", "nxClusterUUID": "c1", "password": "GEHEIM"}],
            "/era/v0.9/dbservers": {"dbservers": []} if request.url.params else [{"id": "s1", "name": "pg-01", "nxClusterId": "n"}],
        }[request.url.path])

    def ndb_client(**login):
        return PrismClient(PrismCredentials(host="x", username="a", password="b", **login))

    good = await ndb.collect(ndb_client(ndb_host="ndb.example.test", ndb_username="db", ndb_password="pw"), clock=lambda: NOW, transport=httpx.MockTransport(era))
    first, clone = good.services[0].databases
    check((first.engine, first.version, first.size_bytes, first.servers, first.sla, first.continuous_days, first.cluster_uuid, first.databases) == ("PostgreSQL", "15.6", 200 << 30, ["pg-01"], "GOLD", 30, "c1", 2), "NDB database with protection")
    check(clone.clone and clone.sla is None and not good.errors and "GEHEIM" not in json.dumps([s.model_dump(mode="json") for s in good.services]), "NDB clone, no secrets")
    bad = await ndb.collect(ndb_client(ndb_host="ndb.example.test", ndb_username="db", ndb_password="no"), transport=httpx.MockTransport(era))
    check(not bad.services and "abgelehnt" in bad.errors[0].message, "NDB with a wrong password")
    check(not (await ndb.collect(ndb_client())).errors, "NDB is only asked when a login was entered")


asyncio.run(main())
sys.exit(bool(failed))
