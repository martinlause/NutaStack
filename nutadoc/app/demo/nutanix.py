"""A fictitious Nutanix environment that fills every chapter. No real names, no real addresses."""

# ruff: noqa: E501, E701, E702, E731, E741, F841, E402, I001, B023, C408
from datetime import date, timedelta
from random import Random

from app.models import snapshot as m

random = Random(4)
T = "2027-01-02T08:30:00Z"


def S(n, v="v4.0"):
    return m.SourceInfo(namespace=n, api_version=v, collected_at=T)


cm = S("clustermgmt")
net = S("networking")
snap = m.Snapshot(
    metadata=m.SnapshotMetadata(
        customer_name="Musterwerke GmbH",
        created_at=T,
        created_by="NutaDoc Demo",
        pc_version="pc.2024.3",
        site="RZ Nord, Raum 2.14",
        rack_details="Rack A1 HE 10-16, Rack B1 HE 10-16",
        project_name="Plattform 2027",
        contact="IT Betrieb",
    ),
    prism_centrals=[
        m.PrismCentral(
            source=cm,
            name="pc-nord-01",
            uuid="pc",
            version="pc.2024.3",
            ip_addresses=["192.0.2.10"],
            vcpus=10,
            memory_bytes=44 << 30,
            high_availability_enabled=False,
        )
    ],
)
vs = m.VirtualSwitch(source=net, uuid="vs0", name="vs0", bond_mode="ACTIVE_BACKUP")
snap.networking.virtual_switches.append(vs)
for ci, (site, n, used) in enumerate([("RZ-NORD", 4, 0.71), ("RZ-SUED", 4, 0.83), ("EDGE-HH", 3, 0.38)]):
    c = m.Cluster(
        source=cm,
        uuid=site,
        name=f"NTX-{site}",
        virtual_ip=f"192.0.2.{20 + ci}",
        redundancy_factor=2,
        aos_version=["7.0.1", "7.0.1", "6.10.1"][ci],
        dns_servers=["192.0.2.53"],
        ntp_servers=["192.0.2.123"],
    )
    c.ahv_ha = m.AhvHa(source=cm, failover_enabled=True, reservation_type="HA_RESERVE", num_host_failures_to_tolerate=1)
    snap.clusters.append(c)
    for h in range(n):
        name = f"{site}-AHV{h + 1}"
        nics = [
            m.HostNic(
                source=net,
                uuid=f"{name}-e{k}",
                name=f"eth{k}",
                interface_status="UP" if k < 2 else "DOWN",
                link_speed_kbps=25_000_000 if k < 2 else None,
                discovery_protocol="LLDP" if k < 2 else None,
                switch_device_id=(f"sw-{site.lower()}-{'ab'[k]}" if k < 2 else None),
                switch_port_id=(f"Eth1/{h + 1}" if k < 2 else None),
            )
            for k in range(4)
        ]
        c.hosts.append(
            m.Host(
                source=cm,
                uuid=name,
                name=name,
                model="NX-3060-G9",
                serial=f"23SM{ci}{h}0042",
                hypervisor="AHV 10.0.1",
                hypervisor_ip=f"10.{ci}.1.{10 + h}",
                cvm_ip=f"10.{ci}.1.{20 + h}",
                ipmi_ip=f"10.{ci}.9.{10 + h}",
                cpu_model="Intel Xeon Gold 6442Y",
                cpu_sockets=2,
                cpu_cores=48,
                memory_bytes=1024 << 30,
                physical_nics=nics,
                disks=[
                    m.Disk(
                        source=cm,
                        uuid=f"{name}-d{d}",
                        serial=f"S{ci}{h}{d}",
                        model="NVMe 7.68 TB",
                        tier="SSD-NVMe",
                        capacity_bytes=7_680_000_000_000,
                        location=d + 1,
                        is_online=True,
                        storage_pool_uuid=site,
                    )
                    for d in range(6)
                ],
            )
        )
        vs.host_uplinks.append(m.VirtualSwitchHostUplinks(cluster_uuid=site, host_uuid=name, uplinks=["eth0", "eth1"]))
    cap = n * 6 * 7_680_000_000_000
    c.storage_pools.append(
        m.StoragePool(
            source=cm,
            uuid=site,
            name="default-storage-pool",
            capacity_bytes=cap,
            used_bytes=int(cap * used),
            disk_count=n * 6,
        )
    )
    for k in ["default-container", "Produktion", "Backup", "Images"]:
        c.storage_containers.append(
            m.StorageContainer(
                source=cm,
                uuid=site + k,
                name=k,
                storage_pool_uuid=site,
                replication_factor=2,
                capacity_bytes=cap // 2,
                compression_enabled=True,
            )
        )
    for j, (nn, v) in enumerate([("Management", 10), ("Server-Prod", 110), ("DMZ", 200), ("Backup", 300)]):
        snap.networking.subnets.append(
            m.Subnet(
                source=net,
                uuid=f"{site}{v}",
                name=nn,
                vlan_id=v,
                subnet_type="VLAN",
                cluster_uuid=site,
                ip_prefix=f"10.{ci}.{v % 250}.0/24",
            )
        )
    for v in range(20):
        snap.vms.append(
            m.VirtualMachine(
                source=S("vmm"),
                uuid=f"{site}v{v}",
                name=f"srv-{site.lower()}-{v:02}",
                cluster_uuid=site,
                host_uuid=f"{site}-AHV{v % n + 1}",
                power_state="ON",
                vcpus=random.choice([2, 4, 8]),
                memory_bytes=random.choice([8, 16, 32]) << 30,
            )
        )
    snap.licenses.append(
        m.License(
            source=S("licensing"),
            cluster_uuid=site,
            category="NCI",
            license_type="Ultimate" if ci < 2 else "Pro",
            is_compliant=True,
            expiry_date=date(2027, 3, 1 + ci),
        )
    )
c = snap.clusters[0]
pe = S("prism_element", "v2.0")
c.data_protection = m.DataProtection(
    protection_domains=[m.ProtectionDomain(source=pe, name="PD-Prod", active=True)],
    remote_sites=[m.RemoteSite(source=pe, name="NTX-RZ-SUED", addresses=["192.0.2.21"])],
)

random.seed(9)
by = {c.uuid: c for c in snap.clusters}
N, Sd, H = by["RZ-NORD"], by["RZ-SUED"], by["EDGE-HH"]
for c in snap.clusters:
    for h in c.hosts:
        h.hardware_vendor = "Nutanix"
        h.secure_boot_enabled = c.uuid != "EDGE-HH"
        h.secure_boot_source = cm
        h.bios_version = "PU30.001"
        h.bmc_version = "08.02.03"
# one missing path
n = Sd.hosts[2].physical_nics[1]
n.switch_device_id = n.switch_port_id = None
n.interface_status = "DOWN"
# NICs all: uplinks
devs = []
cabs = []
for ci, (c, rack) in enumerate([(N, "A1"), (Sd, "B1"), (H, "HH-1")]):
    env = "Nutanix"
    u = 10
    for h in c.hosts:
        devs.append(m.NutaFlowRackDevice(environment=env, name=h.name, rack=rack, start=str(u), height="2"))
        u += 2
    for k in "ab":
        devs.append(
            m.NutaFlowRackDevice(
                environment=env, name=f"sw-{c.uuid.lower()}-{k}", rack=rack, start=str(u + 3), height="1"
            )
        )
        u += 2
    devs.append(m.NutaFlowRackDevice(environment=env, name="USV", rack=rack, start="2", height="3"))
snap.nutaflow = m.NutaFlowData(
    source=S("nutaflow", "1"), project_id="p", project_name="Musterwerke", rack_devices=devs, rack_cables=cabs
)
subs = {c.uuid: [s for s in snap.networking.subnets if s.cluster_uuid == c.uuid] for c in snap.clusters}
for i, v in enumerate(snap.vms):
    ss = subs[v.cluster_uuid]
    s = random.choices(ss, [1, 6, 3, 1])[0]
    v.subnet_uuids = [s.uuid]
    v.ip_addresses = [s.ip_prefix.rsplit(".", 1)[0] + f".{20 + i}"]
    v.memory_bytes = random.choice([32, 64, 96, 128]) << 30
    v.name = ["sap-app", "sql", "web", "file", "dc", "erp", "mes", "jump", "mail", "print"][
        i % 10
    ] + f"-{i // 3 + 1:02}"
    v.disk_capacity_bytes = random.choice([200, 500, 1200]) << 30
    v.power_state = "ON" if i % 11 else "OFF"
for c in snap.clusters:
    for h in c.hosts:
        c.cvms.append(
            m.Cvm(
                source=cm,
                uuid=h.name + "-cvm",
                name=f"NTNX-{h.serial}-CVM",
                ip_addresses=[h.cvm_ip],
                node_uuid=h.uuid,
                vcpus=12,
                memory_bytes=48 << 30,
            )
        )
dp = S("dataprotection", "v4.0")


def loc(l, u, p=False):
    return {"label": l, "domainManagerExtId": "pc", "isPrimary": p, "replicationSubLocation": {"clusterExtIds": [u]}}


def conf(a, b, rpo, t="CRASH_CONSISTENT"):
    return {
        "sourceLocationLabel": a,
        "remoteLocationLabel": b,
        "schedule": {"recoveryPointType": t, "recoveryPointObjectiveTimeSeconds": rpo},
    }


snap.infrastructure_policies = m.InfrastructurePolicies(
    protection_policies=[
        m.ProtectionPolicy(
            source=dp,
            uuid="pp1",
            name="Gold",
            replication_locations=[loc("a", "RZ-NORD", True), loc("b", "RZ-SUED")],
            replication_configurations=[conf("a", "b", 0), conf("b", "a", 0)],
        ),
        m.ProtectionPolicy(
            source=dp,
            uuid="pp2",
            name="Außenstelle",
            replication_locations=[loc("a", "EDGE-HH", True), loc("b", "RZ-NORD")],
            replication_configurations=[conf("a", "b", 3600)],
        ),
    ],
    recovery_plans=[
        m.RecoveryPlan(
            source=dp,
            uuid="rp1",
            name="Ausfall RZ Nord",
            primary_location=loc("a", "RZ-NORD"),
            recovery_location=loc("b", "RZ-SUED"),
        )
    ],
    vm_host_affinity=[],
    vm_anti_affinity=[],
)
mic = S("microseg", "v4.0")


def R(i, src, dst, svc, act="ALLOW"):
    return m.SecurityRule(
        uuid=f"r{i}",
        rule_type="APPLICATION",
        secured_groups=["AppTier: Web"],
        sources=src,
        destinations=dst,
        services=svc,
        action=act,
    )


snap.security_policies = [
    m.SecurityPolicy(
        source=mic,
        uuid="sp1",
        name="ERP",
        policy_type="APPLICATION",
        state="ENFORCE",
        rules=[
            R(1, ["DMZ Proxy"], ["ERP Web"], ["TCP 443"]),
            R(2, ["ERP Web"], ["ERP App"], ["TCP 8080", "TCP 8443"]),
            R(3, ["ERP App"], ["SQL"], ["TCP 1433"]),
            R(4, ["Clients"], ["ERP Web"], ["TCP 443"]),
        ],
    ),
    m.SecurityPolicy(
        source=mic,
        uuid="sp2",
        name="Management",
        policy_type="APPLICATION",
        state="MONITOR",
        rules=[
            R(5, ["Jump Host"], ["SQL"], ["TCP 1433", "TCP 22"]),
            R(6, ["Jump Host"], ["ERP App"], ["TCP 22"]),
            R(7, ["Backup"], ["SQL"], ["TCP 10006"]),
        ],
    ),
    m.SecurityPolicy(
        source=mic,
        uuid="sp3",
        name="Quarantäne",
        policy_type="QUARANTINE",
        state="ENFORCE",
        rules=[R(8, ["Any"], ["Quarantäne"], ["ALL"], "DENY")],
    ),
]
snap.software_inventory = []
for c in snap.clusters:
    for p, v, t in [
        ("AOS", c.aos_version, "7.3"),
        ("AHV", "10.0.1", "10.3"),
        ("NCC", "5.1.0", "5.2.1"),
        ("LCM", "3.1", "3.1"),
    ]:
        snap.software_inventory.append(
            m.SoftwareComponent(
                source=S("lifecycle"),
                uuid=c.uuid + p,
                product=p,
                version=v,
                target_version=t if t != v else None,
                entity_type="SOFTWARE",
                cluster_uuid=c.uuid,
                installed_at="2026-0%d-11T10:00:00Z" % (3 + len(c.uuid) % 4),
            )
        )
snap.licenses[1].expiry_date = date(2027, 1, 24)
snap.licenses[2].expiry_date = date(2027, 9, 30)
snap.licenses[0].expiry_date = date(2028, 3, 31)
snap.prism_centrals[0].backup_targets = [
    m.PrismCentralBackupTarget(
        source=pe, uuid="bt", target_type="CLUSTER", target_name="NTX-RZ-SUED", is_paused=False, last_sync_time=T
    )
]
snap.operational_logs = [
    m.OperationalLogEntry(
        source=S("monitoring"),
        uuid=f"a{i}",
        kind="alert",
        title=t,
        severity=s,
        cluster_uuid=c,
        created_at="2026-12-%02dT0%d:12:00Z" % (20 + i % 9, i % 9),
        resolved=r,
    )
    for i, (t, s, c, r) in enumerate(
        [
            ("CVM reboot erkannt", "WARNING", "RZ-NORD", True),
            ("Uplink eth1 getrennt", "CRITICAL", "RZ-SUED", False),
            ("Speicherpool über 80 Prozent", "WARNING", "RZ-SUED", False),
            ("NTP nicht synchron", "WARNING", "EDGE-HH", False),
            ("Lizenz läuft ab", "INFO", "RZ-SUED", False),
        ]
    )
]
for e, (ent, cause, fix, kb) in zip(
    snap.operational_logs,
    [
        (None,) * 4,
        ("RZ-SUED-AHV3", "Kabel, SFP oder Switch-Port defekt", "Kabel und Port am Switch prüfen", "KB-2566"),
        (
            "default-storage-pool",
            "Wachstum der Sicherungen",
            "Kapazität erweitern oder alte Snapshots löschen",
            "KB-1523",
        ),
        ("EDGE-HH-AHV2", "Zeitserver nicht erreichbar", "Firewall für UDP 123 prüfen", "KB-4519"),
        (None,) * 4,
    ],
):
    e.entity, e.cause, e.solution, e.kb_articles = ent, cause, fix, [kb] if kb else []
sec = S("clustermgmt", "v4.0")
new = S("security", "v4.0")


def CS(c, **k):
    return m.ClusterSecurity(source=sec, cluster_uuid=c.uuid, name=c.name, **k)


def PW(u, system, status, days=None):
    return m.SystemPassword(
        username=u,
        system=system,
        status=status,
        expires_at=snap.metadata.created_at + timedelta(days=days) if days else None,
    )


log = [m.SyslogServer(name="syslog-01", address="192.0.2.61", port=6514, protocol="TCP")]
snap.security = m.SecurityInventory(
    clusters=[
        CS(
            N,
            profile="ELEVATED",
            encryption_options=["SOFTWARE"],
            encryption_scope=["CLUSTER"],
            encryption_in_transit=True,
            key_server="EXTERNAL",
            key_backup_at=T,
            password_login=False,
            remote_support=False,
            lockdown=True,
            log_forwarding=True,
            consent_banner=True,
            secure_boot=True,
            ssh_keys=["betrieb-01", "betrieb-02"],
            syslog_servers=log,
            passwords=[PW("nutanix", "AOS", "SECURE"), PW("root", "AHV", "SECURE"), PW("ADMIN", "IPMI", "SECURE")],
            stig_passed=141,
            stig_failed=3,
            stig_not_applicable=12,
            vulnerabilities=4,
            refreshed_at=T,
        ),
        CS(
            Sd,
            profile="DEFAULT",
            encryption_options=["SOFTWARE"],
            encryption_scope=["CONTAINER"],
            encryption_in_transit=False,
            key_server="EXTERNAL",
            key_backup_at=T,
            password_login=True,
            remote_support=False,
            lockdown=False,
            log_forwarding=True,
            consent_banner=True,
            secure_boot=True,
            ssh_keys=["betrieb-01"],
            syslog_servers=log,
            passwords=[PW("nutanix", "AOS", "SECURE", 21), PW("root", "AHV", "SECURE"), PW("ADMIN", "IPMI", "SECURE")],
            stig_passed=128,
            stig_failed=16,
            stig_not_applicable=12,
            vulnerabilities=9,
            refreshed_at=T,
        ),
        CS(
            H,
            profile="DEFAULT",
            encryption_in_transit=False,
            password_login=True,
            remote_support=True,
            lockdown=False,
            log_forwarding=False,
            consent_banner=False,
            secure_boot=False,
            passwords=[PW("nutanix", "AOS", "SECURE"), PW("root", "AHV", "DEFAULT"), PW("ADMIN", "IPMI", "DEFAULT")],
            stig_passed=104,
            stig_failed=40,
            stig_not_applicable=12,
            vulnerabilities=21,
            refreshed_at=T,
        ),
    ],
    key_servers=["kms-nord-01", "kms-sued-01"],
    approval_policies=["Löschen nur zu zweit"],
    stigs=[
        m.StigFinding(source=new, rule_id=r, title=t, severity=s, status="APPLICABLE", fix=f, cluster_uuids=cl)
        for r, t, s, f, cl in [
            (
                "NTX-01-0001",
                "Anmeldung mit Kennwort über SSH ist erlaubt",
                "HIGH",
                "Cluster Lockdown einschalten und nur Schlüssel zulassen.",
                ["RZ-SUED", "EDGE-HH"],
            ),
            (
                "NTX-01-0014",
                "Protokolle werden nicht an einen Server gesendet",
                "MEDIUM",
                "Syslog-Server in Prism eintragen.",
                ["EDGE-HH"],
            ),
            ("NTX-01-0027", "Hinweistext vor der Anmeldung fehlt", "LOW", "Banner in Prism einschalten.", ["EDGE-HH"]),
        ]
    ],
)
snap.certificates = [
    m.Certificate(
        source=sec,
        cluster_uuid=u,
        subject=n,
        issuer=i,
        purpose="Prism",
        key="RSA 2048",
        valid_from=date(2025, 2, 1),
        valid_until=d,
    )
    for u, n, i, d in [
        ("RZ-NORD", "prism-nord.musterwerke.test", "Musterwerke CA", date(2027, 11, 20)),
        ("RZ-SUED", "prism-sued.musterwerke.test", "Musterwerke CA", date(2027, 2, 8)),
        ("EDGE-HH", "Nutanix Self Signed", "Nutanix Self Signed", date(2031, 6, 1)),
    ]
]
snap.health = m.HealthInventory(
    source=S("monitoring"),
    checks_total=412,
    scores={"RZ-NORD": 98, "RZ-SUED": 24, "EDGE-HH": 74},
    checks_disabled=[
        m.HealthCheck(title="NTP-Dienst auf den CVMs", clusters=["NTX-EDGE-HH"]),
        m.HealthCheck(title="Temperatur der Netzteile", clusters=["NTX-RZ-NORD", "NTX-RZ-SUED"]),
    ],
)
snap.alerts = m.AlertConfig(
    source=S("monitoring"),
    alerts_enabled=True,
    email_digest_enabled=True,
    pulse_enabled=True,
    email_contacts=["betrieb@musterwerke.test"],
)


def KN(c, name, role, i, host, cpu, ram):
    return m.KubernetesNode(
        uuid=f"{name}{i}",
        name=f"{name}-{i:02}",
        role=role,
        vcpus=cpu,
        memory_bytes=ram << 30,
        host_uuid=c.hosts[host].uuid,
        power_state="ON",
        ip_addresses=[f"10.0.110.{(200 if role == 'control' else 210) + i + (20 if c is Sd else 0)}"],
    )


snap.kubernetes_clusters = [
    m.KubernetesCluster(
        source=S("vmm"),
        name="nkp-prod",
        cluster_uuid="RZ-NORD",
        nodes=[KN(N, "nkp-prod-cp", "control", i + 1, i, 4, 16) for i in range(3)]
        + [KN(N, "nkp-prod-md-0", "worker", i + 1, i % 4, 8, 32) for i in range(6)],
    ),
    m.KubernetesCluster(
        source=S("vmm"),
        name="nkp-test",
        cluster_uuid="RZ-SUED",
        nodes=[KN(Sd, "nkp-test-cp", "control", 1, 1, 4, 16)]
        + [KN(Sd, "nkp-test-md-0", "worker", i + 1, 1 + i % 2, 8, 32) for i in range(3)],
    ),
]


def VG(c, i, name, gb, n, vms=(), clients=(), **k):
    return m.VolumeGroup(
        source=S("volumes"),
        uuid=f"vg{i}",
        name=name,
        cluster_uuid=c.uuid,
        disk_count=n,
        size_bytes=gb << 30,
        storage_container_uuids=[c.uuid + "Produktion"],
        vm_uuids=list(vms),
        clients=list(clients),
        protocol="ISCSI",
        **k,
    )


snap.volume_groups = [
    VG(
        N, 1, "sql-cluster-daten", 2048, 4, ["RZ-NORDv1", "RZ-NORDv11"], sharing="SHARED", usage="USER", flash_mode=True
    ),
    VG(N, 2, "sql-cluster-quorum", 10, 1, ["RZ-NORDv1", "RZ-NORDv11"], sharing="SHARED", usage="USER"),
    VG(
        N,
        3,
        "oracle-rac-daten",
        6144,
        8,
        clients=["iqn.1994-05.test:ora-01", "iqn.1994-05.test:ora-02"],
        sharing="SHARED",
        usage="USER",
        authentication="CHAP",
    ),
    VG(N, 4, "archiv-alt", 500, 1, sharing="NOT_SHARED", usage="USER"),
    *[
        VG(
            N,
            10 + i,
            f"pvc-{i:04x}7c1e",
            [20, 50, 100, 8][i % 4],
            1,
            [f"nkp-prod-md-0{i % 6 + 1}"],
            sharing="NOT_SHARED",
            usage="USER",
        )
        for i in range(14)
    ],
    *[
        VG(Sd, 40 + i, f"pvc-{i:04x}91aa", 20, 1, [f"nkp-test-md-0{i % 3 + 1}"], sharing="NOT_SHARED", usage="USER")
        for i in range(4)
    ],
]


def B(n, gb, o, **k):
    return m.Bucket(name=n, used_bytes=gb << 30, objects=o, **k)


snap.object_stores = [
    m.ObjectStore(
        source=S("objects"),
        uuid="obj1",
        name="objects-nord",
        version="5.1",
        domain="s3.musterwerke.test",
        state="OBJECT_STORE_AVAILABLE",
        cluster_uuid="RZ-NORD",
        workers=3,
        capacity_bytes=60 << 40,
        used_bytes=33 << 40,
        object_count=4_812_400,
        bucket_count=6,
        public_ips=["192.0.2.71", "192.0.2.72"],
        buckets=[
            B(
                "veeam-backup",
                19 << 10,
                1_900_000,
                versioning="ENABLED",
                object_lock=True,
                lock_days=30,
                replicated=True,
            ),
            B("log-archiv", 6100, 2_400_000, versioning="SUSPENDED", object_lock=True, lock_days=365),
            B("dms-belege", 4200, 410_000, versioning="ENABLED", replicated=True),
            B("nkp-prod-velero", 1800, 88_000, versioning="ENABLED"),
            B("austausch", 620, 14_100, nfs=True),
            B("webseite", 12, 300, website=True),
        ],
    )
]


def DB(i, name, engine, v, gb, servers, sla=None, clone=False, **k):
    return m.DatabaseInstance(
        uuid=f"db{i}",
        name=name,
        engine=engine,
        version=v,
        status="READY",
        clone=clone,
        servers=servers,
        size_bytes=gb << 30,
        time_machine=f"{name}_TM" if sla else None,
        sla=sla,
        cluster_uuid="RZ-NORD",
        **k,
    )


snap.database_services = [
    m.DatabaseService(
        source=S("ndb", "v0.9"),
        address="192.0.2.81",
        version="2.7",
        databases=[
            DB(
                1,
                "erp-prod",
                "PostgreSQL",
                "15.6",
                820,
                ["pg-prod-01", "pg-prod-02", "pg-prod-03"],
                "GOLD",
                clustered=True,
                databases=3,
                continuous_days=30,
                daily=90,
                weekly=16,
                monthly=12,
                quarterly=7,
                yearly=3,
            ),
            DB(
                2,
                "mes-prod",
                "Microsoft SQL Server",
                "2022",
                1400,
                ["sql-prod-01", "sql-prod-02"],
                "SILVER",
                clustered=True,
                databases=5,
                continuous_days=14,
                daily=60,
                weekly=12,
                monthly=12,
            ),
            DB(3, "portal", "MySQL", "8.0", 95, ["my-01"], "BRONZE", daily=30, weekly=4, continuous_days=7),
            DB(4, "lager", "PostgreSQL", "14.11", 60, ["pg-lager-01"]),
            DB(5, "erp-test", "PostgreSQL", "15.6", 820, ["pg-test-01"], clone=True),
            DB(6, "erp-schulung", "PostgreSQL", "15.6", 820, ["pg-test-02"], clone=True),
        ],
    )
]
snap.metadata.decision_reasons = {
    "replication": "Die Produktion darf laut Betriebsvereinbarung keine Buchung verlieren. Die Leitung zwischen den Räumen hat unter 1 ms Laufzeit."
}

# Everything below completes the chapters that the plain inventory leaves empty.
meta = snap.metadata
meta.document_version = "2.1"
meta.document_status = "Zur Prüfung"
meta.reviewer = "J. Beispiel"
meta.approved_by = "K. Muster"
meta.approval_date = date(2027, 1, 2)
meta.cabling_notes = "Jeder Host ist mit zwei Kabeln an zwei getrennte Switches angeschlossen. Blaue Kabel gehen an Switch A, gelbe an Switch B."
meta.installation_notes = (
    "Racks und Strom wurden vor der Lieferung geprüft. Beide Stromwege laufen über getrennte USV-Anlagen."
)
meta.operational_notes = "Sicherung täglich ab 22 Uhr. Änderungen an der Produktion nur im Wartungsfenster."
meta.maintenance_window = "Jeden zweiten Sonntag, 06:00 bis 10:00 Uhr"
meta.escalation_contact = "Rufbereitschaft IT Betrieb, Telefon 0000 123456"
meta.startup_procedure = "1. Switches und USV prüfen. 2. Hosts über IPMI einschalten. 3. Warten, bis alle CVMs laufen. 4. Cluster starten und Status prüfen. 5. Domänencontroller, Datenbanken und danach die Anwendungen starten."
meta.shutdown_procedure = "1. Anwendungen und Datenbanken beenden. 2. Alle VMs herunterfahren. 3. Cluster stoppen. 4. CVMs herunterfahren. 5. Hosts ausschalten."
meta.backup_validation_notes = (
    "Einmal im Quartal wird eine Wiederherstellung von ERP und Dateidienst geprobt. Die letzte Probe war ohne Befund."
)
meta.certificate_notes = "Zertifikate stellt die Musterwerke CA aus. Zuständig ist das Team Plattform, die Erneuerung beginnt 30 Tage vor Ablauf."
meta.management_summary = "Die Plattform trägt an drei Standorten 60 virtuelle Maschinen. Die Produktion in RZ Nord ist gut geschützt und wird ohne Datenverlust nach RZ Süd gespiegelt. Handlungsbedarf gibt es in RZ Süd: Dort fehlt einem Host der zweite Netzwerkweg, und der Speicher ist zu mehr als 80 Prozent belegt."
meta.decision_reasons["replication"] = (
    "Die Produktion darf laut Betriebsvereinbarung keine Buchung verlieren. Die Leitung zwischen den Räumen hat unter 1 ms Laufzeit."
)

pc = snap.prism_centrals[0]
pc.size = "LARGE"
pc.hosting_cluster_uuid = "RZ-NORD"
pc.is_registered_with_hosting_cluster = True
pc.data_disk_size_bytes = 2500 << 30
pc.dns_servers = ["192.0.2.53"]
pc.ntp_servers = ["192.0.2.123"]
pc.default_gateway = "192.0.2.1"
pc.subnet_mask = "255.255.255.0"
pc.environment_type = "ONPREM"
pc.created_at = "2025-02-03T09:00:00Z"

for c in snap.clusters:
    for h in c.hosts:
        h.node_serial = f"NS{h.serial[2:]}"
        h.node_position = "A"
        h.hba_model = "Broadcom 9500"
        h.hba_version = "26.00.00.00"
        h.bios_model = "PNOR"
        h.bmc_model = "AST2600"
        h.power_supplies = [
            m.PowerSupply(position=str(k + 1), model="PWS-2K04F", serial=f"P{h.serial[2:]}{k}", status="OK")
            for k in range(2)
        ]
    for s in c.storage_containers:
        s.deduplication_enabled = False
        s.erasure_coding_enabled = s.name == "Backup"
        s.software_encryption_enabled = c.uuid != "EDGE-HH"
        s.compression_delay_seconds = 0
for h in H.hosts[:2]:
    h.gpus = [m.GpuDevice(source=cm, name="NVIDIA L4", mode="VIRTUAL", status="IN_USE", vendor="NVIDIA")]


def PD(name, sites, addr, kind, n):
    return m.DataProtection(
        protection_domains=[m.ProtectionDomain(source=pe, name=name, active=True)],
        remote_sites=[
            m.RemoteSite(
                source=pe, name=s, addresses=[a], capabilities=["BACKUP", "DISASTER_RECOVERY"], compress_on_write=True
            )
            for s, a in zip(sites, addr)
        ],
        schedules=[
            m.ProtectionDomainSchedule(
                source=pe,
                protection_domain=name,
                schedule_type=kind,
                local_max_snapshots=n,
                remote_retention_policy="14",
            )
        ],
    )


N.data_protection = PD("PD-Prod", ["NTX-RZ-SUED"], ["192.0.2.21"], "HOURLY", 24)
Sd.data_protection = PD("PD-Test", ["NTX-RZ-NORD"], ["192.0.2.20"], "DAILY", 7)
H.data_protection = PD("PD-Edge", ["NTX-RZ-NORD"], ["192.0.2.20"], "HOURLY", 12)

gov = S("prism")


def CAT(k, v, d=None):
    return m.PrismCategory(source=gov, uuid=f"cat-{k}-{v}", key=k, value=v, category_type="USER", description=d)


snap.categories = [
    CAT("AppTier", "Web"),
    CAT("AppTier", "App"),
    CAT("AppTier", "Datenbank"),
    CAT("Umgebung", "Produktion", "Geschützt mit der Richtlinie Gold"),
    CAT("Umgebung", "Test"),
    CAT("Schutz", "Gold", "Synchron nach RZ Süd"),
    CAT("Schutz", "Außenstelle", "Stündlich nach RZ Nord"),
    CAT("Lizenz", "SQL", "Nur auf den lizenzierten Hosts"),
    CAT("Host", "SQL lizenziert"),
    CAT("Dienst", "Domänencontroller"),
]
for v in snap.vms:
    v.categories = [
        "cat-Umgebung-Produktion" if v.cluster_uuid == "RZ-NORD" else "cat-Umgebung-Test",
        {"web": "cat-AppTier-Web", "sql": "cat-AppTier-Datenbank"}.get(v.name.split("-")[0], "cat-AppTier-App"),
    ]
pol = snap.infrastructure_policies
for p, k in zip(pol.protection_policies, ("Gold", "Außenstelle")):
    p.category_uuids = [f"cat-Schutz-{k}"]
    p.description = "Gilt für alle VMs mit der Kategorie Schutz: " + k
pol.vm_host_affinity = [
    m.AffinityPolicy(
        source=S("vmm"),
        uuid="af1",
        name="SQL auf lizenzierten Hosts",
        description="Hält die Datenbanken auf zwei lizenzierten Hosts.",
        vm_categories=[{"extId": "cat-Lizenz-SQL"}],
        host_categories=[{"extId": "cat-Host-SQL lizenziert"}],
    )
]
pol.vm_anti_affinity = [
    m.AffinityPolicy(
        source=S("vmm"),
        uuid="aa1",
        name="Domänencontroller getrennt",
        description="Zwei Domänencontroller laufen nie auf demselben Host.",
        vm_categories=[{"extId": "cat-Dienst-Domänencontroller"}],
    )
]
for p, t in zip(
    snap.security_policies,
    (
        "Schützt das ERP vom Zugang der Anwender bis zur Datenbank.",
        "Wartungszugänge vom Jump Host und von der Sicherung.",
        "Trennt eine auffällige VM sofort vom Netz.",
    ),
):
    p.description = t
    p.hitlog_enabled = True
    p.scope = "ALL_VLAN"
    p.created_at = "2026-04-08T10:00:00Z"
    p.updated_at = "2026-12-10T10:00:00Z"

for s in snap.networking.subnets:
    net24 = s.ip_prefix.rsplit(".", 1)[0]
    s.gateway_ip = net24 + ".1"
    s.domain_name_servers = ["192.0.2.53"]
    s.domain_name = "musterwerke.test"
    if s.name == "Server-Prod":
        s.ip_pools = [m.IpPool(start_ip=net24 + ".20", end_ip=net24 + ".200")]
        s.dhcp_server_ip = net24 + ".2"
snap.networking.subnets += [
    m.Subnet(
        source=net,
        uuid="vpc-web",
        name="Entwicklung-Web",
        subnet_type="OVERLAY",
        cluster_uuid="RZ-SUED",
        ip_prefix="172.20.1.0/24",
        gateway_ip="172.20.1.1",
    ),
    m.Subnet(
        source=net,
        uuid="vpc-db",
        name="Entwicklung-DB",
        subnet_type="OVERLAY",
        cluster_uuid="RZ-SUED",
        ip_prefix="172.20.2.0/24",
        gateway_ip="172.20.2.1",
    ),
]
snap.networking.vpcs = [m.Vpc(source=net, uuid="vpc1", name="VPC Entwicklung", external_subnet_uuids=["RZ-SUED200"])]
vs.cluster_uuids = [c.uuid for c in snap.clusters]
snap.networking.uplink_bonds = [
    m.UplinkBond(
        source=net,
        uuid=f"{h.uuid}-bond",
        name="br0-up",
        cluster_uuid=c.uuid,
        host_uuid=h.uuid,
        host_nic_uuids=[f"{h.uuid}-e0", f"{h.uuid}-e1"],
        bond_type="ACTIVE_BACKUP",
    )
    for c in snap.clusters
    for h in c.hosts
]

fl = S("files")


def SH(i, name, proto, **k):
    return m.FileShare(
        source=fl,
        uuid=f"sh{i}",
        file_server_uuid="fs1",
        name=name,
        path="/" + name,
        protocol=proto,
        state="AVAILABLE",
        **k,
    )


snap.file_servers = [
    m.FileServer(
        source=fl,
        uuid="fs1",
        name="files-nord",
        version="5.1",
        ip_addresses=["192.0.2.91", "192.0.2.92", "192.0.2.93"],
        shares=[
            SH(
                1,
                "Abteilungen",
                "SMB",
                share_type="DISTRIBUTED",
                description="Gemeinsame Ablage aller Abteilungen",
                max_size_gb=20480,
                compression_enabled=True,
                previous_version_enabled=True,
                access_based_enumeration=True,
                smb3_encryption=True,
                continuous_availability=True,
                share_acl=[
                    m.FileShareAce(
                        principal="MUSTERWERKE\\Mitarbeitende", permission_type="ALLOW", access_type="CHANGE"
                    ),
                    m.FileShareAce(
                        principal="MUSTERWERKE\\IT Betrieb", permission_type="ALLOW", access_type="FULL_CONTROL"
                    ),
                ],
            ),
            SH(
                2,
                "Profile",
                "SMB",
                share_type="DISTRIBUTED",
                description="Profile der virtuellen Arbeitsplätze",
                max_size_gb=8192,
                compression_enabled=True,
                continuous_availability=True,
                smb3_encryption=True,
                share_acl=[
                    m.FileShareAce(
                        principal="MUSTERWERKE\\Mitarbeitende", permission_type="ALLOW", access_type="CHANGE"
                    )
                ],
            ),
            SH(
                3,
                "konstruktion",
                "NFS",
                share_type="STANDARD",
                description="CAD-Daten der Konstruktion",
                max_size_gb=12288,
                compression_enabled=True,
                nfs_access_type="READ_WRITE",
                nfs_authentication_type="SYSTEM",
                nfs_squash_type="ROOT_SQUASH",
                client_exceptions=[m.FileClientException(clients="10.0.110.0/24", access_type="READ_WRITE")],
            ),
        ],
    )
]

au = S("iam")
snap.authentication = m.AuthenticationConfig(
    source=au,
    authentication_types=["LOCAL", "DIRECTORY_SERVICE", "SAML"],
    directories=[
        m.DirectoryService(
            source=au,
            name="Musterwerke AD",
            directory_type="ACTIVE_DIRECTORY",
            connection_type="LDAP",
            directory_url="ldaps://dc.musterwerke.test:636",
            domain="musterwerke.test",
        )
    ],
    local_accounts=[
        m.LocalPrismAccount(
            source=au, cluster_uuid=c.uuid, cluster_name=c.name, username=u, display_name=d, roles=r, enabled="Ja"
        )
        for c in snap.clusters
        for u, d, r in (("admin", "Notfallzugang", ["Cluster Admin"]), ("monitoring", "Überwachung", ["Viewer"]))
    ],
    local_accounts_status="erfasst",
)
nt = S("clustermgmt")
snap.snmp = m.SnmpConfig(
    source=nt,
    enabled=True,
    transport="UDP 161",
    community_configured=False,
    trap_receivers=[m.SnmpTrapReceiver(address="192.0.2.62", port=162, version="V3", protocol="UDP")],
)
snap.smtp = m.SmtpConfig(
    source=nt,
    server="mail.musterwerke.test",
    port=587,
    secure_mode="STARTTLS",
    from_address="prism@musterwerke.test",
    username="prism-versand",
)
snap.images = [
    m.Image(
        source=S("vmm"),
        uuid=f"img{i}",
        name=n,
        image_type=t,
        size_bytes=g << 30,
        state="COMPLETE",
        created_at="2026-08-04T09:00:00Z",
    )
    for i, (n, t, g) in enumerate(
        [
            ("Windows Server 2025", "DISK_IMAGE", 40),
            ("Ubuntu 24.04", "DISK_IMAGE", 20),
            ("VirtIO 1.2.4", "ISO_IMAGE", 1),
        ]
    )
]

nf = snap.nutaflow
nf.environment_name = "Produktion"
nf.saved_at = T
FLOWS = [
    (
        "Prism Zugriff",
        "Admin-Netz",
        "VLAN 20",
        "Prism Central",
        "VLAN 10",
        "10.9.20.0/24",
        "192.0.2.10",
        "TCP",
        "9440",
        "HTTPS",
        "Prism Central",
    ),
    (
        "Verwaltung",
        "Prism Central",
        "VLAN 10",
        "CVM",
        "VLAN 10",
        "192.0.2.10",
        "10.0.1.20-23",
        "TCP",
        "9440",
        "Prism API",
        "AOS",
    ),
    (
        "Replikation",
        "CVM Nord",
        "VLAN 10",
        "CVM Süd",
        "VLAN 10",
        "10.0.1.20-23",
        "10.1.1.20-23",
        "TCP",
        "2020, 2030, 2036, 2073, 2090",
        "Replikation",
        "AOS",
    ),
    ("Namen", "CVM", "VLAN 10", "DNS", "VLAN 50", "10.0.1.20-23", "192.0.2.53", "UDP", "53", "DNS", "AOS"),
    ("Zeit", "CVM", "VLAN 10", "NTP", "VLAN 50", "10.0.1.20-23", "192.0.2.123", "UDP", "123", "NTP", "AOS"),
    (
        "Dateien",
        "Clients",
        "VLAN 30",
        "Files",
        "VLAN 110",
        "10.9.30.0/24",
        "192.0.2.91-93",
        "TCP",
        "445",
        "SMB",
        "Files",
    ),
    (
        "Objekte",
        "Backup",
        "VLAN 300",
        "Objects",
        "VLAN 110",
        "10.0.50.0/24",
        "192.0.2.71-72",
        "TCP",
        "443",
        "S3",
        "Objects",
    ),
    (
        "Fernwartung",
        "Jump Host",
        "VLAN 20",
        "IPMI",
        "VLAN 90",
        "10.9.20.5",
        "10.0.9.10-13",
        "TCP",
        "443",
        "IPMI Web",
        "Hardware",
    ),
]
nf.firewall_matrix = [
    m.FirewallMatrixRow(
        product=x[10],
        product_id=x[10].lower(),
        source=x[5],
        source_type=x[1],
        src_vlan=x[2],
        destination=x[6],
        destination_type=x[3],
        dst_vlan=x[4],
        protocol=x[7],
        port=x[8],
        service=x[9],
        notes=x[0],
    )
    for x in FLOWS
]
nf.firewall_matrix_vlan = [
    m.FirewallMatrixVlanRow(
        src_vlan=x[2],
        src_service=x[1],
        dst_vlan=x[4],
        dst_service=x[3],
        protocol=x[7],
        port=x[8],
        service=x[9],
        product=x[10],
        notes=x[0],
    )
    for x in FLOWS
]
cabs.extend(
    m.NutaFlowRackCable(
        environment="Nutanix",
        node=h.name,
        source=f"eth{k}",
        target=f"sw-{c.uuid.lower()}-{'ab'[k]}",
        port=f"Eth1/{i + 1}",
        speed="25G",
        status="Geprüft" if h.physical_nics[k].interface_status == "UP" else "Offen",
    )
    for c in snap.clusters
    for i, h in enumerate(c.hosts)
    for k in range(2)
)
nf.rack_cables = cabs


def TB(i, chapter, title, order, text):
    return m.FreeTextBlock(id=i, chapter=chapter, title=title, order=order, content_markdown=text)


snap.free_text_blocks = [
    TB(
        "vorwort",
        "Einleitung",
        "Vorwort",
        0,
        "Diese Dokumentation beschreibt die Nutanix-Umgebung von {{customer_name}}. Sie umfasst {{cluster_count}} Cluster mit zusammen {{node_count}} Nodes.\n\nAlle Namen, Adressen und Werte sind erfunden. Das Dokument zeigt, was NutaDoc aus einer vollständig erfassten Umgebung macht.",
    ),
    TB(
        "betriebshinweise",
        "Betrieb",
        "Betriebshinweise",
        10,
        "Änderungen an Netzwerk, Speicher und Lizenzen werden vorab mit dem Team Plattform abgestimmt. Die Cluster-Prüfungen (NCC) laufen jede Nacht.",
    ),
    TB(
        "ansprechpartner",
        "Betrieb",
        "Ansprechpartner",
        20,
        "Plattform und Prism: Team Plattform\n\nNetzwerk und Firewall: Team Netz\n\nSicherung: Team Backup",
    ),
]
snap.collection_runs = [
    m.CollectionRun(collector=x, status="completed", finished_at=T)
    for x in [
        "clustermgmt",
        "networking",
        "infrastructure-policies",
        "prism-central",
        "governance",
        "files",
        "licensing",
        "authentication",
        "alerts",
        "notifications",
        "security",
        "health",
        "platforms",
        "ndb",
        "vmm",
        "images",
        "monitoring-logs",
    ]
]
snap = m.Snapshot.model_validate_json(snap.model_dump_json(warnings=False))  # plain texts above become dates
base = snap.model_copy(deep=True)
base.metadata.created_at = base.metadata.created_at - timedelta(days=90)
bb = {c.uuid: c for c in base.clusters}
for u, d in [("RZ-NORD", 0.05), ("RZ-SUED", 0.09), ("EDGE-HH", 0.01)]:
    p = bb[u].storage_pools[0]
    p.used_bytes = int(p.used_bytes - p.capacity_bytes * d)
bb["RZ-NORD"].aos_version = "6.10.1"
bb["RZ-NORD"].hosts = bb["RZ-NORD"].hosts[:3]
base.vms = [v for i, v in enumerate(base.vms) if i not in (3, 7, 22, 41)]
gone = base.vms[5].model_copy(update={"uuid": "old1", "name": "alt-print-01"})
base.vms.append(gone)
gone = base.vms[30].model_copy(update={"uuid": "old2", "name": "test-07"})
base.vms.append(gone)
base.networking.subnets = [s for s in base.networking.subnets if s.uuid != "RZ-SUED200"]


def _history():
    """Twenty nights with a few changes, as the scheduled collection would leave them."""
    from app.models.snapshot import HistoryEntry, HistoryItem

    nights = {
        3: [("vm", "web-07", "added"), ("vm", "web-08", "added")],
        6: [("subnet", "VLAN-140-Kasse", "added"), ("security_policy", "Kasse", "changed")],
        9: [
            ("software", "AOS", "changed"),
            ("cluster", "NTX-RZ-NORD", "changed"),
            ("host", "RZ-NORD-AHV1", "changed"),
            ("host", "RZ-NORD-AHV2", "changed"),
            ("host", "RZ-NORD-AHV3", "changed"),
            ("host", "RZ-NORD-AHV4", "changed"),
        ],
        13: [("vm", "test-alt-01", "removed"), ("volume_group", "archiv-alt", "changed")],
        17: [("kubernetes_node", "nkp-prod-md-0-06", "added")],
        19: [("certificate", "prism-nord.musterwerke.test", "changed")],
    }
    found = []
    for i in range(20):
        items = [HistoryItem(kind=k, name=n, status=s) for k, n, s in nights.get(i, [])]
        found.append(
            HistoryEntry(
                at=snap.metadata.created_at - timedelta(days=19 - i),
                status="failed" if i == 11 else "ok",
                items=items,
                **{key: sum(x.status == key for x in items) for key in ("added", "removed", "changed")},
            )
        )
    return found


snap.history = _history()
