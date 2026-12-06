"""The VMware snapshot schema -- a separate, self-contained format next to
app.models.snapshot (Nutanix). The only interface between the vCenter collectors
(app/collectors/vmware/) and the VMware renderers; renderers never see an API.

`platform` is the discriminator: a JSON file with `"platform": "vmware"` is a
VmwareSnapshot, a file without the field is a (legacy) Nutanix Snapshot. Metadata
field names deliberately match SnapshotMetadata (customer_name, document_status,
free-text notes, ...) so export, text blocks and the UI can treat both alike.

Every entity records where it came from (SourceInfo, re-used from the Nutanix schema --
namespace / API version / collected_at), because a vCenter can answer from the modern
`/api` or the legacy `/rest` dialect, or (Phase V5) from SOAP.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.snapshot import CollectionError, CollectionRun, FreeTextBlock, SourceInfo

VMWARE_SCHEMA_VERSION = 1


class VmwareSnapshotMetadata(BaseModel):
    customer_name: str
    created_at: datetime
    created_by: str
    vcenter_version: str
    nutadoc_version: str = ""
    document_version: str = "1.0"
    document_status: str = "Entwurf"
    site: str = ""
    project_name: str = ""
    contact: str = ""
    rack_details: str = ""
    cabling_notes: str = ""
    installation_notes: str = ""
    operational_notes: str = ""
    reviewer: str = ""
    approved_by: str = ""
    approval_date: date | None = None
    maintenance_window: str = ""
    escalation_contact: str = ""
    startup_procedure: str = ""
    shutdown_procedure: str = ""
    backup_validation_notes: str = ""
    certificate_notes: str = ""


class ApplianceService(BaseModel):
    name: str
    description: str = ""
    state: str = ""  # STARTED | STOPPED
    startup_type: str | None = None


class ComponentHealth(BaseModel):
    component: str  # system | load | mem | storage | swap | database-storage | softwarepackages
    status: str  # green | yellow | orange | red | gray | unknown


class VCenterInfo(BaseModel):
    source: SourceInfo
    api_style: Literal["modern", "legacy"]
    product: str = ""
    version: str = ""
    build: str = ""
    deployment_type: str = ""
    summary: str = ""
    release_date: str = ""
    install_time: str = ""
    hostname: str = ""
    dns_servers: list[str] = Field(default_factory=list)
    ntp_servers: list[str] = Field(default_factory=list)
    time_sync_mode: str = ""
    time_zone: str = ""
    health: list[ComponentHealth] = Field(default_factory=list)
    services: list[ApplianceService] = Field(default_factory=list)


class Datacenter(BaseModel):
    source: SourceInfo
    id: str
    name: str


class Folder(BaseModel):
    source: SourceInfo
    id: str
    name: str
    type: str = ""  # VIRTUAL_MACHINE | HOST | DATASTORE | NETWORK | DATACENTER


class VmwareCluster(BaseModel):
    source: SourceInfo
    id: str
    name: str
    ha_enabled: bool | None = None
    drs_enabled: bool | None = None
    resource_pool_id: str | None = None


class VmwareHost(BaseModel):
    source: SourceInfo
    id: str
    name: str
    connection_state: str = ""  # CONNECTED | DISCONNECTED | NOT_RESPONDING
    power_state: str = ""  # POWERED_ON | POWERED_OFF | STANDBY
    cluster_id: str | None = None
    datacenter_id: str | None = None


class VmwareDatastore(BaseModel):
    source: SourceInfo
    id: str
    name: str
    type: str = ""  # VMFS | NFS | NFS41 | CIFS | VSAN | VFFS | VVOL
    capacity_bytes: int | None = None
    free_bytes: int | None = None
    accessible: bool | None = None
    multiple_host_access: bool | None = None
    thin_provisioning_supported: bool | None = None


class VmwareNetwork(BaseModel):
    source: SourceInfo
    id: str
    name: str
    type: str = ""  # STANDARD_PORTGROUP | DISTRIBUTED_PORTGROUP | OPAQUE_NETWORK


class ResourceAllocation(BaseModel):
    reservation: int | None = None
    limit: int | None = None
    expandable_reservation: bool | None = None
    shares_level: str | None = None
    shares: int | None = None


class VmwareResourcePool(BaseModel):
    source: SourceInfo
    id: str
    name: str
    cpu: ResourceAllocation | None = None
    memory: ResourceAllocation | None = None
    child_ids: list[str] = Field(default_factory=list)


class VmDisk(BaseModel):
    key: str
    label: str = ""
    type: str = ""  # IDE | SCSI | SATA | NVME
    capacity_bytes: int | None = None
    backing_type: str = ""
    vmdk_file: str = ""


class VmNic(BaseModel):
    key: str
    label: str = ""
    type: str = ""  # VMXNET3 | E1000E | ...
    mac_address: str = ""
    network_id: str = ""
    network_name: str = ""
    connected: bool | None = None


class VmwareVm(BaseModel):
    source: SourceInfo
    id: str
    name: str
    power_state: str = ""
    cpu_count: int | None = None
    cores_per_socket: int | None = None
    memory_mib: int | None = None
    guest_os: str = ""  # configured guest OS id, e.g. WINDOWS_SERVER_2022
    guest_full_name: str = ""  # reported by VMware Tools
    guest_host_name: str = ""
    ip_addresses: list[str] = Field(default_factory=list)
    hardware_version: str = ""
    boot_firmware: str = ""  # BIOS | EFI
    bios_uuid: str = ""
    instance_uuid: str = ""
    tools_run_state: str = ""
    tools_version_status: str = ""
    tools_version: str = ""
    disks: list[VmDisk] = Field(default_factory=list)
    nics: list[VmNic] = Field(default_factory=list)
    host_id: str | None = None
    folder_id: str | None = None
    resource_pool_id: str | None = None
    datastore_ids: list[str] = Field(default_factory=list)


class TagCategory(BaseModel):
    source: SourceInfo
    id: str
    name: str
    description: str = ""
    cardinality: str = ""  # SINGLE | MULTIPLE
    associable_types: list[str] = Field(default_factory=list)


class Tag(BaseModel):
    source: SourceInfo
    id: str
    name: str
    description: str = ""
    category_id: str = ""


# ---- Extended inventory (Phase V5, SOAP via the optional pyVmomi extra) ----------------
# Everything below is filled only when pyVmomi is installed; otherwise the lists stay empty
# and the run records a CollectionError saying so (see app.collectors.vmware.soap).


class HostPnic(BaseModel):
    device: str
    mac: str = ""
    driver: str = ""
    link_speed_mbps: int | None = None  # None = link down / unknown


class HostVswitch(BaseModel):
    name: str
    mtu: int | None = None
    uplinks: list[str] = Field(default_factory=list)
    portgroups: list[str] = Field(default_factory=list)


class HostPortgroup(BaseModel):
    name: str
    vswitch: str = ""
    vlan_id: int | None = None


class HostVmkernel(BaseModel):
    device: str
    ip_address: str = ""
    netmask: str = ""
    mtu: int | None = None
    portgroup: str = ""  # standard portgroup name or "dvs:<switch>/<portgroup key>"


class HostHba(BaseModel):
    device: str
    model: str = ""
    type: str = ""  # FibreChannel | iSCSI | Block (SCSI/SAS/SATA) ...
    driver: str = ""
    status: str = ""


class HostService(BaseModel):
    key: str
    label: str = ""
    running: bool | None = None
    policy: str = ""  # on | off | automatic


class VmwareHostDetail(BaseModel):
    source: SourceInfo
    host_id: str  # same managed-object id as VmwareHost.id (e.g. host-123)
    name: str
    vendor: str = ""
    model: str = ""
    serial_number: str = ""
    bios_version: str = ""
    cpu_model: str = ""
    cpu_sockets: int | None = None
    cpu_cores: int | None = None
    cpu_threads: int | None = None
    cpu_mhz: int | None = None
    memory_bytes: int | None = None
    esxi_version: str = ""
    esxi_build: str = ""
    boot_time: str = ""
    maintenance_mode: bool | None = None
    lockdown_mode: str = ""
    ntp_servers: list[str] = Field(default_factory=list)
    dns_servers: list[str] = Field(default_factory=list)
    domain_name: str = ""
    pnics: list[HostPnic] = Field(default_factory=list)
    vswitches: list[HostVswitch] = Field(default_factory=list)
    portgroups: list[HostPortgroup] = Field(default_factory=list)
    vmkernel: list[HostVmkernel] = Field(default_factory=list)
    hbas: list[HostHba] = Field(default_factory=list)
    services: list[HostService] = Field(default_factory=list)
    lun_count: int | None = None


class VmwareClusterDetail(BaseModel):
    source: SourceInfo
    cluster_id: str
    name: str
    drs_enabled: bool | None = None
    drs_behavior: str = ""  # manual | partiallyAutomated | fullyAutomated
    drs_vmotion_rate: int | None = None
    ha_enabled: bool | None = None
    ha_host_monitoring: str = ""
    ha_admission_control: bool | None = None
    ha_failover_level: int | None = None
    ha_vm_monitoring: str = ""
    evc_mode: str = ""
    vsan_enabled: bool | None = None
    vm_override_count: int | None = None


class VdsPortgroup(BaseModel):
    name: str
    vlan: str = ""  # "128", "0-4094 (trunk)" or "private VLAN 12"
    uplink: bool = False


class VmwareVds(BaseModel):
    source: SourceInfo
    id: str
    name: str
    version: str = ""
    vendor: str = ""
    mtu: int | None = None
    host_count: int | None = None
    uplink_names: list[str] = Field(default_factory=list)
    portgroups: list[VdsPortgroup] = Field(default_factory=list)


class VmwareAlarm(BaseModel):
    source: SourceInfo
    alarm: str
    entity: str = ""
    entity_type: str = ""
    status: str = ""  # red | yellow
    time: str = ""
    acknowledged: bool | None = None


class VmwareRole(BaseModel):
    source: SourceInfo
    id: int
    name: str
    label: str = ""
    system: bool | None = None
    privilege_count: int = 0


class VmwarePermission(BaseModel):
    source: SourceInfo
    principal: str
    is_group: bool | None = None
    role: str = ""
    entity: str = ""
    entity_type: str = ""
    propagate: bool | None = None


class VmwareLicense(BaseModel):
    source: SourceInfo
    name: str
    key_masked: str = ""  # only the last 5 characters of the key are kept
    edition: str = ""
    total: int | None = None
    used: int | None = None
    unit: str = ""
    expiration: str = ""


class VmwareSnapshot(BaseModel):
    platform: Literal["vmware"] = "vmware"
    schema_version: int = VMWARE_SCHEMA_VERSION
    metadata: VmwareSnapshotMetadata
    vcenter: VCenterInfo | None = None
    datacenters: list[Datacenter] = Field(default_factory=list)
    folders: list[Folder] = Field(default_factory=list)
    clusters: list[VmwareCluster] = Field(default_factory=list)
    hosts: list[VmwareHost] = Field(default_factory=list)
    datastores: list[VmwareDatastore] = Field(default_factory=list)
    networks: list[VmwareNetwork] = Field(default_factory=list)
    resource_pools: list[VmwareResourcePool] = Field(default_factory=list)
    vms: list[VmwareVm] = Field(default_factory=list)
    tag_categories: list[TagCategory] = Field(default_factory=list)
    tags: list[Tag] = Field(default_factory=list)
    host_details: list[VmwareHostDetail] = Field(default_factory=list)
    cluster_details: list[VmwareClusterDetail] = Field(default_factory=list)
    distributed_switches: list[VmwareVds] = Field(default_factory=list)
    alarms: list[VmwareAlarm] = Field(default_factory=list)
    roles: list[VmwareRole] = Field(default_factory=list)
    permissions: list[VmwarePermission] = Field(default_factory=list)
    licenses: list[VmwareLicense] = Field(default_factory=list)
    free_text_blocks: list[FreeTextBlock] = Field(default_factory=list)
    collection_errors: list[CollectionError] = Field(default_factory=list)
    collection_runs: list[CollectionRun] = Field(default_factory=list)
