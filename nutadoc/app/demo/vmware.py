"""A fictitious VMware environment that fills every chapter. No real names, no real addresses."""

# ruff: noqa: E501, E701, E702, E741
from datetime import timedelta
from random import Random

from app.models import snapshot as m
from app.models import vmware_snapshot as v

random = Random(3)
T = "2027-01-02T08:30:00Z"
S_VC = m.SourceInfo(namespace="vc", api_version="v1", collected_at=T)
vmware = v.VmwareSnapshot(
    metadata=v.VmwareSnapshotMetadata(
        customer_name="Musterwerke GmbH",
        created_at=T,
        created_by="NutaDoc Demo",
        vcenter_version="8.0.3",
        site="RZ Nord",
    ),
    vcenter=v.VCenterInfo(
        source=S_VC,
        api_style="modern",
        version="8.0.3",
        hostname="vc-nord.example",
        health=[
            v.ComponentHealth(component="system", status="green"),
            v.ComponentHealth(component="storage", status="yellow"),
        ],
    ),
)
vmware.datacenters.append(v.Datacenter(source=S_VC, id="dc1", name="RZ Nord"))
for n, (nm, vl) in enumerate(
    [("VM Network", 0), ("Server-Prod", 110), ("DMZ", 200), ("vMotion", 300), ("Backup", 310)]
):
    vmware.networks.append(v.VmwareNetwork(source=S_VC, id=f"net{n}", name=nm, type="STANDARD_PORTGROUP"))
for c, (cn, n) in enumerate([("Produktion", 4), ("Management", 3)]):
    vmware.clusters.append(v.VmwareCluster(source=S_VC, id=f"c{c}", name=cn, ha_enabled=c == 0, drs_enabled=True))
    for h in range(n):
        i = f"h{c}{h}"
        vmware.hosts.append(
            v.VmwareHost(
                source=S_VC,
                id=i,
                name=f"esx-{c + 1}{h + 1}.example",
                connection_state="CONNECTED",
                power_state="POWERED_ON",
                cluster_id=f"c{c}",
                datacenter_id="dc1",
            )
        )
        vmware.host_details.append(
            v.VmwareHostDetail(
                source=S_VC,
                host_id=i,
                name=f"esx-{c + 1}{h + 1}.example",
                vendor="Dell",
                model="R760",
                cpu_cores=64,
                cpu_sockets=2,
                memory_bytes=768 << 30,
                esxi_version="8.0.3",
                pnics=[v.HostPnic(device=f"vmnic{k}", link_speed_mbps=25000) for k in range(2)],
                vswitches=[v.HostVswitch(name="vSwitch0", uplinks=["vmnic0", "vmnic1"])],
                portgroups=[
                    v.HostPortgroup(name=x, vswitch="vSwitch0", vlan_id=y)
                    for x, y in [("VM Network", 0), ("Server-Prod", 110), ("DMZ", 200), ("vMotion", 300)]
                ],
                vmkernel=[v.HostVmkernel(device="vmk0", ip_address=f"10.{c}.1.{10 + h}")],
            )
        )
    for d, f in enumerate([0.07, 0.16, 0.44][: 3 - c]):
        vmware.datastores.append(
            v.VmwareDatastore(
                source=S_VC,
                id=f"ds{c}{d}",
                name=f"{cn[:4].lower()}-ds{d + 1}",
                type="VMFS",
                capacity_bytes=20 << 40,
                free_bytes=int((20 << 40) * f),
                accessible=True,
            )
        )
    for k in range(22 - 8 * c):
        net = random.randrange(3)
        vmware.vms.append(
            v.VmwareVm(
                source=S_VC,
                id=f"vm{c}{k}",
                name=f"app-{c + 1}{k:02}",
                power_state="POWERED_ON" if k % 9 else "POWERED_OFF",
                cpu_count=4,
                memory_mib=random.choice([8, 16, 32]) * 1024,
                guest_full_name="Ubuntu 24.04",
                ip_addresses=[f"10.{c}.{net}.{k + 20}"],
                tools_run_state="RUNNING",
                host_id=f"h{c}{k % n}",
                datastore_ids=[f"ds{c}{k % (3 - c)}"],
                nics=[v.VmNic(key="1", network_id=f"net{net}")],
                disks=[v.VmDisk(key="1", label="Disk 1", capacity_bytes=100 << 30)],
            )
        )
vmware.licenses.append(
    v.VmwareLicense(
        source=S_VC, name="vSphere 8 Enterprise Plus", total=448, used=448, unit="cpuCore", expiration="2027-03-20"
    )
)

# Everything below completes the chapters that the plain inventory leaves empty.
meta = vmware.metadata
meta.document_version = "1.4"
meta.document_status = "Zur Prüfung"
meta.project_name = "Plattform 2027"
meta.contact = "IT Betrieb"
meta.reviewer = "J. Beispiel"
meta.approved_by = "K. Muster"
meta.rack_details = "Rack C1 und C2, je HE 10 bis 20"
meta.cabling_notes = "Jeder Host ist mit zwei Kabeln an zwei getrennte Switches angeschlossen."
meta.installation_notes = "Bestand vor dem Umzug auf Nutanix."
meta.operational_notes = "Sicherung täglich ab 22 Uhr. Neue VMs entstehen nur noch auf der Nutanix-Plattform."
meta.maintenance_window = "Jeden zweiten Sonntag, 06:00 bis 10:00 Uhr"
meta.escalation_contact = "Rufbereitschaft IT Betrieb, Telefon 0000 123456"
meta.startup_procedure = "1. Speicher und Switches prüfen. 2. Hosts einschalten. 3. vCenter starten. 4. Domänencontroller, Datenbanken und danach die Anwendungen starten."
meta.shutdown_procedure = (
    "1. Anwendungen beenden. 2. VMs herunterfahren. 3. vCenter zuletzt beenden. 4. Hosts ausschalten."
)
meta.backup_validation_notes = "Einmal im Quartal wird eine Wiederherstellung geprobt."
meta.certificate_notes = "Das Zertifikat des vCenter stellt die Musterwerke CA aus."
vc = vmware.vcenter
vc.product = "VMware vCenter Server"
vc.build = "24322831"
vc.deployment_type = "vCenter Server with an embedded Platform Services Controller"
vc.install_time = "2024-05-13T08:00:00Z"
vc.dns_servers = ["192.0.2.53"]
vc.ntp_servers = ["192.0.2.123"]
vc.time_sync_mode = "NTP"
vc.time_zone = "Europe/Berlin"
vc.services = [
    v.ApplianceService(name=n, description=d, state=s, startup_type=t)
    for n, d, s, t in (
        ("vpxd", "VMware vCenter Server", "STARTED", "AUTOMATIC"),
        ("vsphere-ui", "VMware vSphere Client", "STARTED", "AUTOMATIC"),
        ("vmware-vpostgres", "VMware Postgres", "STARTED", "AUTOMATIC"),
        ("vmware-imagebuilder", "VMware Image Builder Manager", "STOPPED", "MANUAL"),
    )
]
vmware.folders = [
    v.Folder(source=S_VC, id=f"f{i}", name=n, type="VIRTUAL_MACHINE")
    for i, n in enumerate(("Produktion", "Management", "Vorlagen"))
]


def POOL(i, name, level, shares, res):
    return v.VmwareResourcePool(
        source=S_VC,
        id=i,
        name=name,
        cpu=v.ResourceAllocation(
            reservation=res, limit=-1, expandable_reservation=True, shares_level=level, shares=shares
        ),
        memory=v.ResourceAllocation(
            reservation=res * 4, limit=-1, expandable_reservation=True, shares_level=level, shares=shares * 40
        ),
    )


vmware.resource_pools = [POOL("rp0", "Kritisch", "HIGH", 8000, 20000), POOL("rp1", "Standard", "NORMAL", 4000, 0)]
for i, d in enumerate(vmware.host_details):
    d.serial_number = f"DL{i:02}X42"
    d.bios_version = "2.3.5"
    d.cpu_model = "Intel Xeon Gold 6430"
    d.cpu_threads = 128
    d.cpu_mhz = 2100
    d.esxi_build = "24280767"
    d.boot_time = "2026-11-08T07:10:00Z"
    d.maintenance_mode = False
    d.lockdown_mode = "lockdownNormal" if i < 4 else "lockdownDisabled"
    d.ntp_servers = ["192.0.2.123"] if i != 5 else []
    d.dns_servers = ["192.0.2.53"]
    d.domain_name = "musterwerke.test"
    d.lun_count = 6
    d.hbas = [
        v.HostHba(device=f"vmhba{k}", model="Emulex LPe35002", type="FibreChannel", driver="lpfc", status="online")
        for k in (2, 3)
    ]
    d.services = [
        v.HostService(key="ntpd", label="NTP Daemon", running=i != 5, policy="on"),
        v.HostService(key="TSM-SSH", label="SSH", running=i == 2, policy="off"),
    ]
for i, x in enumerate(vmware.vms):
    prod = x.host_id.startswith("h0")
    x.folder_id = "f0" if prod else "f1"
    x.resource_pool_id = "rp0" if prod and i % 3 == 0 else "rp1"
    x.cores_per_socket = 2
    x.guest_os = "UBUNTU_64"
    x.guest_host_name = x.name + ".musterwerke.test"
    x.hardware_version = "VMX_21" if i % 4 else "VMX_13"
    x.boot_firmware = "EFI" if i % 4 else "BIOS"
    x.tools_version = "12352"
    x.tools_version_status = "CURRENT" if i % 5 else "SUPPORTED_OLD"
    for k in x.disks:
        k.type = "SCSI"
        k.backing_type = "VMDK_FILE"
        k.vmdk_file = f"[{'prod' if prod else 'mana'}-ds1] {x.name}/{x.name}.vmdk"
    for k in x.nics:
        k.label = "Network adapter 1"
        k.type = "VMXNET3"
        k.mac_address = f"00:50:56:00:{i // 256:02x}:{i % 256:02x}"
        k.network_name = vmware.networks[int(k.network_id[3:])].name
        k.connected = True
vmware.tag_categories = [
    v.TagCategory(
        source=S_VC,
        id="tc0",
        name="Umgebung",
        description="Einsatzzweck",
        cardinality="SINGLE",
        associable_types=["VirtualMachine"],
    ),
    v.TagCategory(
        source=S_VC,
        id="tc1",
        name="Sicherung",
        description="Sicherungsklasse",
        cardinality="SINGLE",
        associable_types=["VirtualMachine", "Datastore"],
    ),
]
vmware.tags = [
    v.Tag(source=S_VC, id=f"t{i}", name=n, category_id=c, description=d)
    for i, (n, c, d) in enumerate(
        [
            ("Produktion", "tc0", "Geschäftskritisch"),
            ("Test", "tc0", ""),
            ("Täglich", "tc1", "Sicherung jede Nacht"),
            ("Wöchentlich", "tc1", "Sicherung am Samstag"),
        ]
    )
]
vmware.cluster_details = [
    v.VmwareClusterDetail(
        source=S_VC,
        cluster_id=f"c{i}",
        name=n,
        drs_enabled=True,
        drs_behavior=b,
        drs_vmotion_rate=3,
        ha_enabled=i == 0,
        ha_host_monitoring="enabled" if i == 0 else "disabled",
        ha_admission_control=i == 0,
        ha_failover_level=1 if i == 0 else None,
        ha_vm_monitoring="vmMonitoringOnly" if i == 0 else "vmMonitoringDisabled",
        evc_mode="intel-sapphirerapids",
        vsan_enabled=False,
        vm_override_count=2 - i,
    )
    for i, (n, b) in enumerate([("Produktion", "fullyAutomated"), ("Management", "partiallyAutomated")])
]
vmware.distributed_switches = [
    v.VmwareVds(
        source=S_VC,
        id="dvs1",
        name="dvs-Produktion",
        version="8.0.0",
        vendor="VMware",
        mtu=9000,
        host_count=4,
        uplink_names=["Uplink 1", "Uplink 2"],
        portgroups=[
            v.VdsPortgroup(name=n, vlan=x, uplink=u)
            for n, x, u in (
                ("dvs-Uplinks", "0-4094 (trunk)", True),
                ("dv-Server-Prod", "110", False),
                ("dv-DMZ", "200", False),
                ("dv-Backup", "310", False),
            )
        ],
    )
]
vmware.alarms = [
    v.VmwareAlarm(source=S_VC, alarm=a, entity=e, entity_type=k, status=s, time=x, acknowledged=q)
    for a, e, k, s, x, q in (
        ("Datastore usage on disk", "prod-ds1", "Datastore", "red", "2026-12-29T04:12:00Z", False),
        ("Host time synchronization", "esx-22.example", "HostSystem", "yellow", "2026-12-30T07:40:00Z", False),
        ("vSphere HA is disabled", "Management", "ClusterComputeResource", "yellow", "2026-11-02T09:00:00Z", True),
    )
]
vmware.roles = [
    v.VmwareRole(source=S_VC, id=i, name=n, label=l, system=s, privilege_count=c)
    for i, n, l, s, c in (
        (-1, "Admin", "Administrator", True, 412),
        (-2, "ReadOnly", "Read-only", True, 3),
        (101, "Sicherung", "Sicherung", False, 38),
        (102, "Betrieb", "Betrieb", False, 96),
    )
]
vmware.permissions = [
    v.VmwarePermission(source=S_VC, principal=p, is_group=g, role=r, entity=e, entity_type=k, propagate=True)
    for p, g, r, e, k in (
        ("MUSTERWERKE\\vSphere Admins", True, "Admin", "Datacenters", "Folder"),
        ("MUSTERWERKE\\IT Betrieb", True, "Betrieb", "RZ Nord", "Datacenter"),
        ("MUSTERWERKE\\svc-backup", False, "Sicherung", "RZ Nord", "Datacenter"),
        ("MUSTERWERKE\\Revision", True, "ReadOnly", "Datacenters", "Folder"),
    )
]
vmware.licenses.append(
    v.VmwareLicense(
        source=S_VC,
        name="vCenter Server 8 Standard",
        key_masked="*****-A1B2C",
        edition="vc.standard.instance",
        total=1,
        used=1,
        unit="server",
        expiration="",
    )
)
vmware.free_text_blocks = [
    m.FreeTextBlock(
        id="vorwort",
        chapter="Einleitung",
        title="Vorwort",
        order=0,
        content_markdown="Diese Dokumentation beschreibt die VMware-Umgebung von {{customer_name}} mit {{cluster_count}} Clustern und {{vm_count}} VMs.\n\nAlle Namen, Adressen und Werte sind erfunden.",
    )
]
vmware.collection_runs = [
    m.CollectionRun(collector=x, status="completed", finished_at=T)
    for x in ("appliance", "topology", "storage", "networks", "tags", "vms", "soap")
]

vmware = v.VmwareSnapshot.model_validate_json(vmware.model_dump_json(warnings=False))
vmware_base = vmware.model_copy(deep=True)
vmware_base.metadata.created_at = vmware.metadata.created_at - timedelta(days=90)
del vmware_base.vms[-3:]
del vmware_base.hosts[3]
