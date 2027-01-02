"""The snapshot schema -- see docs/phasenplan.md Phase 2. This is the ONLY interface
between collecting (app/collectors/, Phase 3) and rendering (app/renderers/, Phase 6):
renderers never see a Prism API, only a validated Snapshot (architecture guardrail
"Collect -> Snapshot -> Render, strikt getrennt").

A Snapshot is also the tool's only persistence format -- "Kein State in einer DB als
Voraussetzung": everything NutaDoc can do must work from just this JSON document, so
nothing outside this file may be required to reconstruct one.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_serializer

CURRENT_SCHEMA_VERSION = 1


class SourceInfo(BaseModel):
    """Where one entity in the snapshot came from -- which Prism namespace, which API
    version, and when it was collected. Tracked per entity, not once for the whole
    snapshot, because Phase 3's Prism-Element fallback means two clusters in the same
    snapshot can legitimately come from different API versions."""

    namespace: str  # e.g. "clustermgmt", "networking", "licensing", "vmm", "prism_element"
    api_version: str  # e.g. "v4.0", "v3", "v2.0"
    collected_at: datetime


class Disk(BaseModel):
    source: SourceInfo
    uuid: str
    serial: str | None = None
    vendor: str | None = None
    model: str | None = None
    tier: str | None = None  # e.g. "SSD", "HDD"
    capacity_bytes: int | None = None
    physical_capacity_bytes: int | None = None
    firmware_version: str | None = None
    target_firmware_version: str | None = None
    status: str | None = None
    location: int | None = None
    mount_path: str | None = None
    storage_pool_uuid: str | None = None
    is_boot_disk: bool | None = None
    is_online: bool | None = None
    is_mounted: bool | None = None
    is_self_encrypting: bool | None = None
    is_marked_for_removal: bool | None = None
    is_unhealthy: bool | None = None


class Cvm(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    ip_addresses: list[str] = Field(default_factory=list)
    node_uuid: str | None = None
    hypervisor_type: str | None = None
    vcpus: int | None = None
    memory_bytes: int | None = None


class PowerSupply(BaseModel):
    position: str | None = None
    model: str | None = None
    serial: str | None = None
    firmware_version: str | None = None
    status: str | None = None


class HostNic(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source: SourceInfo
    uuid: str = Field("", validation_alias="extId")
    name: str = ""
    mac_address: str | None = Field(None, validation_alias="macAddress")
    interface_status: str | None = Field(None, validation_alias="interfaceStatus")
    link_speed_kbps: int | None = Field(None, validation_alias="linkSpeedInKbps")
    mtu_bytes: int | None = Field(None, validation_alias="mtuInBytes")
    discovery_protocol: str | None = Field(None, validation_alias="discoveryProtocol")
    switch_device_id: str | None = Field(None, validation_alias="switchDeviceId")
    switch_port_id: str | None = Field(None, validation_alias="switchPortId")
    switch_vendor_info: str | None = Field(None, validation_alias="switchVendorInfo")
    switch_vlan_id: str | int | None = Field(None, validation_alias="switchVlanId")
    switch_management_ip: dict[str, JsonValue] | None = Field(
        None, validation_alias="switchManagementIp"
    )
    switch_mac_address: str | None = Field(None, validation_alias="switchMacAddress")
    attached_switch_interfaces: list[dict[str, JsonValue]] | None = Field(
        None, validation_alias="attachedSwitchInterfaceList"
    )


class AhvHa(BaseModel):
    source: SourceInfo
    failover_enabled: bool | None = None
    reservation_type: str | None = None
    num_host_failures_to_tolerate: int | None = None
    ha_state: str | None = None
    reserved_host_uuids: list[str] | None = None


class GpuDevice(BaseModel):
    source: SourceInfo
    name: str | None = None
    mode: str | None = None
    status: str | None = None
    vendor: str | None = None


class Host(BaseModel):
    physical_nics: list[HostNic] | None = None
    gpus: list[GpuDevice] | None = None
    secure_boot_enabled: bool | None = None
    secure_boot_source: SourceInfo | None = None
    source: SourceInfo
    uuid: str
    name: str
    hypervisor: str | None = None  # e.g. "AHV 10.1"
    hypervisor_ip: str | None = None
    cvm_ip: str | None = None
    ipmi_ip: str | None = None
    hardware_vendor: str | None = None
    node_serial: str | None = None
    model: str | None = None  # hardware model, e.g. "NX-8170-G9"
    serial: str | None = None
    cpu_model: str | None = None
    cpu_sockets: int | None = None
    cpu_cores: int | None = None
    memory_bytes: int | None = None
    disks: list[Disk] = Field(default_factory=list)
    # Host firmware comes primarily from PC-wide LCM v4 inventory, with the
    # Prism-Element-v2 host record retained as a compatibility fallback.
    bios_version: str | None = None
    bios_model: str | None = None
    bmc_version: str | None = None
    bmc_model: str | None = None
    hba_version: str | None = None
    hba_model: str | None = None
    node_position: str | None = None
    power_supplies: list[PowerSupply] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize_discovery(self, handler):
        data = handler(self)
        for key in ("hardware_vendor", "node_serial"):
            if getattr(self, key) is None:
                data.pop(key, None)
        if self.physical_nics is None:
            data.pop("physical_nics", None)
        if self.gpus is None:
            data.pop("gpus", None)
        if self.secure_boot_enabled is None:
            data.pop("secure_boot_enabled", None)
        if self.secure_boot_source is None:
            data.pop("secure_boot_source", None)
        return data


class StoragePool(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    capacity_bytes: int | None = None
    used_bytes: int | None = None
    disk_count: int | None = None


class StorageContainer(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    capacity_bytes: int | None = None
    replication_factor: int | None = None
    storage_pool_uuid: str | None = None
    reserved_capacity_bytes: int | None = None
    compression_enabled: bool | None = None
    compression_delay_seconds: int | None = None
    deduplication_enabled: bool | None = None
    fingerprint_on_write: bool | None = None
    erasure_coding_enabled: bool | None = None
    software_encryption_enabled: bool | None = None


class SnmpTrapReceiver(BaseModel):
    address: str
    port: int | None = None
    version: str | None = None
    protocol: str | None = None


class SnmpConfig(BaseModel):
    source: SourceInfo
    enabled: bool | None = None
    transport: str | None = None
    community_configured: bool | None = None
    trap_receivers: list[SnmpTrapReceiver] = Field(default_factory=list)


class SmtpConfig(BaseModel):
    source: SourceInfo
    server: str | None = None
    port: int | None = None
    secure_mode: str | None = None
    from_address: str | None = None
    username: str | None = None


class ProtectionDomain(BaseModel):
    """Phase 3c -- the legacy async-DR model (see docs/pe-fallbacks.md on why this,
    not the newer Leap/Protection-Policies model)."""

    source: SourceInfo
    name: str
    active: bool | None = None


class RemoteSite(BaseModel):
    source: SourceInfo
    name: str
    addresses: list[str] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)
    compress_on_write: bool | None = None
    use_ssh_tunnel: bool | None = None
    proxy_enabled: bool | None = None


class ProtectionDomainSchedule(BaseModel):
    source: SourceInfo
    protection_domain: str
    schedule_type: str | None = None
    local_max_snapshots: int | None = None
    remote_retention_policy: str | None = None


class DataProtection(BaseModel):
    protection_domains: list[ProtectionDomain] = Field(default_factory=list)
    remote_sites: list[RemoteSite] = Field(default_factory=list)
    schedules: list[ProtectionDomainSchedule] = Field(default_factory=list)


class Cluster(BaseModel):
    ahv_ha: AhvHa | None = None
    source: SourceInfo
    uuid: str
    name: str
    aos_version: str | None = None
    redundancy_factor: int | None = None
    virtual_ip: str | None = None
    dns_servers: list[str] = Field(default_factory=list)
    ntp_servers: list[str] = Field(default_factory=list)
    hosts: list[Host] = Field(default_factory=list)
    cvms: list[Cvm] = Field(default_factory=list)
    storage_pools: list[StoragePool] = Field(default_factory=list)
    storage_containers: list[StorageContainer] = Field(default_factory=list)
    # Phase 3c -- Prism-Element-v2-Fallback, per-cluster (see docs/pe-fallbacks.md).
    data_protection: DataProtection | None = None

    @model_serializer(mode="wrap")
    def _serialize_discovery(self, handler):
        data = handler(self)
        if self.ahv_ha is None:
            data.pop("ahv_ha", None)
        return data


class IpPool(BaseModel):
    start_ip: str
    end_ip: str


class Subnet(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    cluster_uuid: str | None = None
    vlan_id: int | None = None
    subnet_type: str | None = None  # e.g. "VLAN", "OVERLAY"
    ip_prefix: str | None = None  # CIDR, e.g. "10.0.0.0/24"
    gateway_ip: str | None = None
    dhcp_server_ip: str | None = None
    ip_pools: list[IpPool] = Field(default_factory=list)
    domain_name_servers: list[str] = Field(default_factory=list)
    domain_name: str | None = None
    search_domains: list[str] = Field(default_factory=list)
    ntp_servers: list[str] = Field(default_factory=list)
    tftp_server_name: str | None = None
    boot_file_name: str | None = None


class VirtualSwitchHostUplinks(BaseModel):
    cluster_uuid: str | None = None
    host_uuid: str | None = None
    uplinks: list[str] = Field(default_factory=list)
    active_uplink: str | None = None


class UplinkBond(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source: SourceInfo
    uuid: str = Field("", validation_alias="extId")
    name: str = ""
    cluster_uuid: str | None = Field(None, validation_alias="clusterReference")
    host_uuid: str | None = Field(None, validation_alias="hostReference")
    host_nic_uuids: list[str] | None = Field(None, validation_alias="hostNicReferences")
    bond_type: str | None = Field(None, validation_alias="type")
    lacp_status: JsonValue = Field(None, validation_alias="lacpStatus")
    virtual_switch_info: dict[str, JsonValue] | None = Field(
        None, validation_alias="virtualSwitchInfo"
    )


class VirtualSwitch(BaseModel):
    cluster_uuids: list[str] = Field(default_factory=list)
    host_uplinks: list[VirtualSwitchHostUplinks] = Field(default_factory=list)
    source: SourceInfo
    uuid: str
    name: str
    cluster_uuid: str | None = None
    bond_mode: str | None = None
    uplinks: list[str] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize_discovery(self, handler):
        data = handler(self)
        if not self.cluster_uuids:
            data.pop("cluster_uuids", None)
        if not self.host_uplinks:
            data.pop("host_uplinks", None)
        return data


class Vpc(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    external_subnet_uuids: list[str] = Field(default_factory=list)


class NetworkSnapshot(BaseModel):
    uplink_bonds: list[UplinkBond] | None = None
    subnets: list[Subnet] = Field(default_factory=list)
    virtual_switches: list[VirtualSwitch] = Field(default_factory=list)
    vpcs: list[Vpc] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize_discovery(self, handler):
        data = handler(self)
        if self.uplink_bonds is None:
            data.pop("uplink_bonds", None)
        return data


class PrismCentralBackupTarget(BaseModel):
    source: SourceInfo
    uuid: str
    target_type: str
    target_name: str | None = None
    target_uuid: str | None = None
    last_sync_time: datetime | None = None
    is_paused: bool | None = None


class PrismCentral(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    version: str | None = None
    size: str | None = None
    created_at: datetime | None = None
    hosting_cluster_uuid: str | None = None
    is_registered_with_hosting_cluster: bool | None = None
    high_availability_enabled: bool | None = None
    node_uuids: list[str] = Field(default_factory=list)
    vcpus: int | None = None
    memory_bytes: int | None = None
    data_disk_size_bytes: int | None = None
    container_uuids: list[str] = Field(default_factory=list)
    environment_type: str | None = None
    provider_type: str | None = None
    provisioning_type: str | None = None
    ip_addresses: list[str] = Field(default_factory=list)
    dns_servers: list[str] = Field(default_factory=list)
    ntp_servers: list[str] = Field(default_factory=list)
    default_gateway: str | None = None
    subnet_mask: str | None = None
    backup_targets: list[PrismCentralBackupTarget] = Field(default_factory=list)


class SoftwareComponent(BaseModel):
    source: SourceInfo
    uuid: str
    product: str
    model: str | None = None
    version: str | None = None
    target_version: str | None = None
    entity_type: str | None = None
    cluster_uuid: str | None = None
    location_type: str | None = None
    location_uuid: str | None = None
    installed_at: datetime | None = None
    inventory_failed: bool | None = None


class PrismCategory(BaseModel):
    source: SourceInfo
    uuid: str
    key: str
    value: str
    category_type: str | None = None
    description: str | None = None
    shared_with_all_projects: bool | None = None
    project_uuid: str | None = None


class SecurityRule(BaseModel):
    uuid: str
    rule_type: str
    description: str | None = None
    logging_enabled: bool | None = None
    secured_groups: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    destinations: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    action: str | None = None
    all_protocols: bool | None = None


class SecurityPolicy(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    policy_type: str
    state: str
    description: str | None = None
    scope: str | None = None
    system_defined: bool | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    hitlog_enabled: bool | None = None
    ipv4_scope: bool | None = None
    ipv6_scope: bool | None = None
    ipv6_allowed: bool | None = None
    rules: list[SecurityRule] = Field(default_factory=list)


class FileShareAce(BaseModel):
    principal: str
    sid: str | None = None
    permission_type: str | None = None
    access_type: str | None = None


class FileClientException(BaseModel):
    clients: str
    access_type: str | None = None


class FileShare(BaseModel):
    source: SourceInfo
    uuid: str
    file_server_uuid: str
    name: str
    path: str | None = None
    description: str | None = None
    protocol: str | None = None
    secondary_protocols: list[str] = Field(default_factory=list)
    share_type: str | None = None
    workload_type: str | None = None
    consumer_type: str | None = None
    state: str | None = None
    status: str | None = None
    max_size_gb: int | None = None
    compression_enabled: bool | None = None
    previous_version_enabled: bool | None = None
    read_only: bool | None = None
    long_name_enabled: bool | None = None
    access_based_enumeration: bool | None = None
    continuous_availability: bool | None = None
    smb3_encryption: bool | None = None
    share_acl: list[FileShareAce] = Field(default_factory=list)
    nfs_access_type: str | None = None
    nfs_authentication_type: str | None = None
    nfs_squash_type: str | None = None
    nfs_tls_type: str | None = None
    nfs_v4_acl_enabled: bool | None = None
    nfs_anonymous_uid: int | None = None
    nfs_anonymous_gid: int | None = None
    client_exceptions: list[FileClientException] = Field(default_factory=list)


class FileServer(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    version: str | None = None
    ip_addresses: list[str] = Field(default_factory=list)
    shares: list[FileShare] = Field(default_factory=list)


class DirectoryService(BaseModel):
    source: SourceInfo
    name: str
    directory_type: str
    connection_type: str
    directory_url: str
    domain: str


class LocalPrismAccount(BaseModel):
    """Read-only local Prism Element account inventory; intentionally excludes credential fields."""

    source: SourceInfo
    cluster_uuid: str
    cluster_name: str
    username: str
    display_name: str | None = None
    roles: list[str] = Field(default_factory=list)
    enabled: str | None = None


class AuthenticationConfig(BaseModel):
    """Phase 3c -- PC-wide setting (see docs/pe-fallbacks.md on why authentication is
    treated as PC-level rather than per-cluster, unlike DataProtection)."""

    source: SourceInfo
    authentication_types: list[str] = Field(default_factory=list)
    directories: list[DirectoryService] = Field(default_factory=list)
    local_accounts: list[LocalPrismAccount] = Field(default_factory=list)
    local_accounts_status: str = ""

    @model_serializer(mode="wrap")
    def _serialize_new_optional_inventory(self, handler):
        data = handler(self)
        # Keep pre-feature snapshots byte-for-byte stable when the optional SSH
        # collection was not requested/configured.
        if not self.local_accounts:
            data.pop("local_accounts", None)
        if not self.local_accounts_status:
            data.pop("local_accounts_status", None)
        return data


class AlertConfig(BaseModel):
    """Phase 3c -- PC-wide setting, same rationale as AuthenticationConfig."""

    source: SourceInfo
    alerts_enabled: bool | None = None
    email_digest_enabled: bool | None = None
    pulse_enabled: bool | None = None
    email_contacts: list[str] = Field(default_factory=list)


class License(BaseModel):
    source: SourceInfo
    cluster_uuid: str | None = None
    category: str  # e.g. "AOS", "Files", "Flow"
    license_type: str  # e.g. "Ultimate", "Pro", "Starter"
    is_compliant: bool | None = None
    expiry_date: date | None = None


class VirtualDisk(BaseModel):
    uuid: str = ""
    index: int | None = None
    bus_type: str | None = None
    allocated_bytes: int | None = None
    storage_container_uuid: str | None = None
    is_migration_in_progress: bool | None = None
    is_flash_mode_enabled: bool | None = None


class VirtualMachine(BaseModel):
    """Only present when the vmm collector is explicitly enabled -- see Phase 3:
    "vmm -- VMs, standardmäßig aus, per Flag zuschaltbar"."""

    source: SourceInfo
    uuid: str
    name: str
    host_uuid: str | None = None
    cluster_uuid: str | None = None
    power_state: str | None = None
    vcpus: int | None = None
    memory_bytes: int | None = None
    ip_addresses: list[str] = Field(default_factory=list)
    mac_addresses: list[str] = Field(default_factory=list)
    subnet_uuids: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    disks: list[VirtualDisk] = Field(default_factory=list)
    gpus: list[GpuDevice] | None = None
    disk_count: int | None = None
    disk_capacity_bytes: int | None = None

    @model_serializer(mode="wrap")
    def _serialize_audit_inventory(self, handler):
        data = handler(self)
        for name in ("mac_addresses", "subnet_uuids", "categories", "disks"):
            if not data[name]:
                data.pop(name)
        for name in ("disk_count", "disk_capacity_bytes"):
            if data[name] is None:
                data.pop(name)
        if self.gpus is None:
            data.pop("gpus", None)
        return data


class Image(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    image_type: str | None = None
    size_bytes: int | None = None
    state: str | None = None
    checksum: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AuditCoverage(BaseModel):
    area: str
    status: Literal["complete", "partial", "failed", "not_available"]
    collector: str
    records: int = 0
    note: str = ""


class AuditProfile(BaseModel):
    requested: bool = True
    profile_version: str = "1.0"
    generated_at: datetime
    scope: list[str] = Field(default_factory=list)
    coverage: list[AuditCoverage] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class OperationalLogEntry(BaseModel):
    source: SourceInfo
    uuid: str
    kind: Literal["alert", "event", "audit"]
    title: str = ""
    message: str = ""
    severity: str = ""
    status: str = ""
    cluster_uuid: str | None = None
    username: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    classifications: list[str] = Field(default_factory=list)
    impact_types: list[str] = Field(default_factory=list)
    acknowledged: bool | None = None
    resolved: bool | None = None
    entity: str | None = None
    cause: str | None = None
    solution: str | None = None
    kb_articles: list[str] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize_details(self, handler):
        data = handler(self)
        for name in ("entity", "cause", "solution", "kb_articles"):
            if not data[name]:
                data.pop(name)
        return data


class SyslogServer(BaseModel):
    name: str = ""
    address: str = ""
    port: int | None = None
    protocol: str | None = None


class SystemPassword(BaseModel):
    """State of one built-in account. The password itself is never read."""

    username: str
    system: str = ""  # PC, AOS, AHV, IPMI
    address: str = ""
    status: str = ""  # DEFAULT, SECURE, NOPASSWD, MULTIPLE_ISSUES
    expires_at: datetime | None = None


class ClusterSecurity(BaseModel):
    """What one cluster reports about its own hardening. Empty fields were not reported."""

    source: SourceInfo
    cluster_uuid: str = ""
    name: str = ""
    profile: str | None = None
    encryption_options: list[str] = Field(default_factory=list)
    encryption_scope: list[str] = Field(default_factory=list)
    encryption_in_transit: bool | None = None
    key_server: str | None = None  # LOCAL, PRISM_CENTRAL, EXTERNAL
    key_backup_at: datetime | None = None
    password_login: bool | None = None
    remote_support: bool | None = None
    lockdown: bool | None = None
    log_forwarding: bool | None = None
    consent_banner: bool | None = None
    secure_boot: bool | None = None
    ssh_keys: list[str] = Field(default_factory=list)  # names only
    syslog_servers: list[SyslogServer] = Field(default_factory=list)
    passwords: list[SystemPassword] = Field(default_factory=list)
    stig_passed: int | None = None
    stig_failed: int | None = None
    stig_not_applicable: int | None = None
    vulnerabilities: int | None = None
    refreshed_at: datetime | None = None


class StigFinding(BaseModel):
    source: SourceInfo
    rule_id: str = ""
    title: str = ""
    severity: str = ""
    status: str = ""
    fix: str = ""
    cluster_uuids: list[str] = Field(default_factory=list)


class HistoryItem(BaseModel):
    kind: str
    name: str = ""
    status: str = ""  # added, removed, changed
    fields: list[str] = Field(default_factory=list)


class HistoryEntry(BaseModel):
    """One scheduled collection and what had changed since the one before."""

    at: datetime
    status: str = "ok"  # ok, partial, failed
    added: int = 0
    removed: int = 0
    changed: int = 0
    items: list[HistoryItem] = Field(default_factory=list)


class SecurityInventory(BaseModel):
    clusters: list[ClusterSecurity] = Field(default_factory=list)
    stigs: list[StigFinding] = Field(default_factory=list)
    key_servers: list[str] = Field(default_factory=list)
    approval_policies: list[str] = Field(default_factory=list)


class Certificate(BaseModel):
    source: SourceInfo
    cluster_uuid: str | None = None
    subject: str = ""
    issuer: str = ""
    purpose: str = ""
    key: str = ""
    valid_from: date | None = None
    valid_until: date | None = None


class HealthCheck(BaseModel):
    """A built-in check that was switched off, or runs without an alert."""

    title: str
    clusters: list[str] = Field(default_factory=list)


class HealthInventory(BaseModel):
    source: SourceInfo
    checks_total: int | None = None
    checks_disabled: list[HealthCheck] = Field(default_factory=list)
    # Result of the Nutanix cluster checks (NCC) per cluster uuid, as Prism reports it:
    # good 100, info 98, warning 74, critical 24, error 13.
    scores: dict[str, int] = Field(default_factory=dict)


class KubernetesNode(BaseModel):
    uuid: str
    name: str
    role: str = ""  # control, worker
    vcpus: int | None = None
    memory_bytes: int | None = None
    host_uuid: str | None = None
    power_state: str | None = None
    ip_addresses: list[str] = Field(default_factory=list)


class KubernetesCluster(BaseModel):
    """Found through the category that the Nutanix Cluster API provider puts on its VMs."""

    source: SourceInfo
    name: str
    cluster_uuid: str | None = None
    nodes: list[KubernetesNode] = Field(default_factory=list)


class VolumeGroup(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    description: str | None = None
    cluster_uuid: str | None = None
    sharing: str | None = None
    usage: str | None = None
    protocol: str | None = None
    target: str | None = None
    authentication: str | None = None
    flash_mode: bool | None = None
    disk_count: int | None = None
    size_bytes: int | None = None
    storage_container_uuids: list[str] = Field(default_factory=list)
    vm_uuids: list[str] = Field(default_factory=list)
    clients: list[str] = Field(default_factory=list)  # external initiators


class Bucket(BaseModel):
    name: str
    versioning: str | None = None
    object_lock: bool | None = None
    lock_days: int | None = None
    nfs: bool | None = None
    website: bool | None = None
    objects: int | None = None
    used_bytes: int | None = None
    tiered_bytes: int | None = None
    replicated: bool | None = None


class ObjectStore(BaseModel):
    source: SourceInfo
    uuid: str
    name: str
    version: str | None = None
    domain: str | None = None
    state: str | None = None
    cluster_uuid: str | None = None
    workers: int | None = None
    capacity_bytes: int | None = None
    used_bytes: int | None = None
    object_count: int | None = None
    bucket_count: int | None = None
    public_ips: list[str] = Field(default_factory=list)
    message: str | None = None
    buckets: list[Bucket] = Field(default_factory=list)


class DatabaseInstance(BaseModel):
    uuid: str
    name: str
    engine: str = ""
    version: str | None = None
    status: str | None = None
    clone: bool = False
    clustered: bool = False
    servers: list[str] = Field(default_factory=list)
    databases: int | None = None
    size_bytes: int | None = None
    time_machine: str | None = None
    sla: str | None = None
    continuous_days: int | None = None  # every point in time within these days
    daily: int | None = None
    weekly: int | None = None
    monthly: int | None = None
    quarterly: int | None = None
    yearly: int | None = None
    cluster_uuid: str | None = None


class DatabaseService(BaseModel):
    """Nutanix Database Service (NDB). It has its own server and its own login."""

    source: SourceInfo
    address: str = ""
    version: str | None = None
    databases: list[DatabaseInstance] = Field(default_factory=list)


class FreeTextBlock(BaseModel):
    """A colleague-authored chapter block -- filled in starting Phase 5 (see
    app/textblocks/). The field lives in the schema from Phase 2 onward (see
    phasenplan.md Phase 2 content list) so the snapshot format doesn't need
    another breaking migration once Phase 5 lands.

    `content_markdown` holds the RAW block text, placeholders (`{{cluster_name}}`
    etc.) unresolved -- resolution is a render-time concern (app/textblocks/
    placeholders.py), not baked into the stored snapshot, so the same block stays
    correct if the snapshot is re-collected later with different values."""

    id: str
    chapter: str
    title: str | None = None
    content_markdown: str = ""
    order: int = 0
    visible: bool = True


class FirewallMatrixRow(BaseModel):
    """One expanded IP-level rule row from a NutaFlow project's computed firewall
    matrix (Phase 3b, see docs/phasenplan.md) -- field shape mirrors NutaFlow's own
    `buildMatrix()` row (see NutaDoc's app/nutaflow/client.py for the exact mapping),
    translated into our own snake_case convention."""

    product: str
    product_id: str
    source: str
    source_type: str
    src_vlan: str
    destination: str
    destination_type: str
    dst_vlan: str
    protocol: str
    port: str
    service: str
    notes: str


class FirewallMatrixVlanRow(BaseModel):
    """One VLAN-level summary row from NutaFlow's `buildVlanMatrix()` -- coarser
    than FirewallMatrixRow (VLAN-to-VLAN, not IP-to-IP), better suited for a
    document appendix than the full expanded matrix."""

    src_vlan: str
    src_service: str
    dst_vlan: str
    dst_service: str
    protocol: str
    port: str
    service: str
    product: str
    notes: str


class FlowRulePeer(BaseModel):
    kind: str
    label: str


class FlowRule(BaseModel):
    """One interpreted Nutanix Flow Network Security Policy rule, as NutaFlow's own
    Flow-Discovery feature already normalized it (see NutaFlow's normalizeFlowRule())
    -- NutaDoc deliberately doesn't re-interpret the raw v4 policy spec itself, see
    app/nutaflow/client.py."""

    policy_name: str
    policy_type: str
    policy_state: str
    secured_group: str
    protocol: str
    direction: str
    peer: FlowRulePeer
    action: str
    interpreted: bool
    ports: str = ""
    is_bidirectional: bool = False
    policy_id: str = ""
    rule_id: str = ""


class FlowPolicy(BaseModel):
    id: str = ""
    name: str = ""
    policy_type: str = ""
    state: str = ""
    description: str = ""


class FlowCategory(BaseModel):
    id: str = ""
    key: str = ""
    value: str = ""
    is_default: bool = False


class FlowGroup(BaseModel):
    id: str = ""
    name: str = ""
    details: str = ""
    is_default: bool = False


class NutaFlowDiagram(BaseModel):
    title: str
    product: str = ""
    png_base64: str
    width: int
    height: int


class NutaFlowRackDevice(BaseModel):
    environment: str = ""
    name: str
    rack: str = ""
    start: str = ""
    height: str = ""
    nodes: list[str] = Field(default_factory=list)  # hosts inside a shared chassis


class NutaFlowRackCable(BaseModel):
    environment: str = ""
    node: str
    source: str = ""
    target: str = ""
    port: str = ""
    speed: str = ""
    status: str = ""


class NutaFlowData(BaseModel):
    """Firewall matrix + Flow Discovery data pulled from one NutaFlow project --
    Phase 3b. Only ever populated in `server` mode (see app/nutaflow/). Deliberately
    narrow: only matrix/flow fields are ever copied out of a NutaFlow project, never
    its raw data blob, which also carries IPMI/cluster credentials NutaFlow itself
    stores by design (architecture guardrail "Credentials nur im RAM" applies here
    just as much as to Prism Central's own credentials)."""

    source: SourceInfo
    project_id: str
    project_name: str
    firewall_matrix: list[FirewallMatrixRow] = Field(default_factory=list)
    firewall_matrix_vlan: list[FirewallMatrixVlanRow] = Field(default_factory=list)
    flow_policy_count: int = 0
    flow_rules: list[FlowRule] = Field(default_factory=list)
    flow_unrecognized_count: int = 0
    flow_policies: list[FlowPolicy] = Field(default_factory=list)
    flow_categories: list[FlowCategory] = Field(default_factory=list)
    flow_service_groups: list[FlowGroup] = Field(default_factory=list)
    flow_address_groups: list[FlowGroup] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    diagrams: list[NutaFlowDiagram] = Field(default_factory=list)
    rack_devices: list[NutaFlowRackDevice] = Field(default_factory=list)
    rack_cables: list[NutaFlowRackCable] = Field(default_factory=list)
    environment_name: str = ""
    saved_at: str = ""


class CollectionError(BaseModel):
    """One collector's namespace failed without blocking the rest of the run -- see
    Phase 3: "Ein Collector, der scheitert, blockiert nicht den Rest. Der Snapshot
    bekommt eine collection_errors-Liste."."""

    namespace: str
    cluster_uuid: str | None = None
    message: str
    occurred_at: datetime


class CollectionRun(BaseModel):
    """Collector-level execution evidence, also retained for empty results."""

    collector: str
    status: Literal["completed", "with_errors", "failed", "not_requested"]
    finished_at: datetime | None = None
    error_namespaces: list[str] = Field(default_factory=list)


class ActionTracking(BaseModel):
    owner: str = ""
    status: Literal["Offen", "In Arbeit", "Erledigt", "Zurückgestellt"] = "Offen"


class SnapshotMetadata(BaseModel):
    customer_name: str
    created_at: datetime
    created_by: str
    pc_version: str
    # Phase 8: "Version im UI sichtbar und im Snapshot hinterlegt" -- which NutaDoc
    # build produced this snapshot. Default "" (not the real app.__version__) so a
    # snapshot from before this field existed, or a hand-built one, still validates
    # -- callers that actually collect/build a snapshot always set it explicitly.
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
    action_tracking: dict[str, ActionTracking] = Field(default_factory=dict)
    decision_reasons: dict[str, str] = Field(default_factory=dict)  # why it was built this way
    management_summary: str = ""

    @model_serializer(mode="wrap")
    def _serialize_tracking(self, handler):
        data = handler(self)
        if not self.decision_reasons:
            data.pop("decision_reasons", None)
        if not self.management_summary:
            data.pop("management_summary", None)
        if not self.action_tracking:
            data.pop("action_tracking", None)
        return data


class InfrastructurePolicy(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source: SourceInfo
    uuid: str = Field("", validation_alias="extId")
    name: str = ""
    description: str | None = None


class AffinityPolicy(InfrastructurePolicy):
    vm_categories: list[dict[str, JsonValue]] | None = Field(None, validation_alias="vmCategories")
    host_categories: list[dict[str, JsonValue]] | None = Field(
        None, validation_alias="hostCategories"
    )
    host_references: list[JsonValue] | None = Field(None, validation_alias="hostReferences")
    cluster_references: list[JsonValue] | None = Field(None, validation_alias="clusterReferences")


class ProtectionPolicy(InfrastructurePolicy):
    category_uuids: list[str] | None = Field(None, validation_alias="categoryIds")
    replication_locations: list[dict[str, JsonValue]] | None = Field(
        None, validation_alias="replicationLocations"
    )
    replication_configurations: list[dict[str, JsonValue]] | None = Field(
        None, validation_alias="replicationConfigurations"
    )


class RecoveryPlan(InfrastructurePolicy):
    primary_location: dict[str, JsonValue] | None = Field(None, validation_alias="primaryLocation")
    recovery_location: dict[str, JsonValue] | None = Field(
        None, validation_alias="recoveryLocation"
    )
    witness: dict[str, JsonValue] | None = None


class InfrastructurePolicies(BaseModel):
    vm_host_affinity: list[AffinityPolicy] | None = None
    vm_anti_affinity: list[AffinityPolicy] | None = None
    protection_policies: list[ProtectionPolicy] | None = None
    recovery_plans: list[RecoveryPlan] | None = None


class Snapshot(BaseModel):
    infrastructure_policies: InfrastructurePolicies | None = None
    schema_version: int = CURRENT_SCHEMA_VERSION
    metadata: SnapshotMetadata
    clusters: list[Cluster] = Field(default_factory=list)
    networking: NetworkSnapshot = Field(default_factory=NetworkSnapshot)
    prism_centrals: list[PrismCentral] = Field(default_factory=list)
    software_inventory: list[SoftwareComponent] = Field(default_factory=list)
    categories: list[PrismCategory] = Field(default_factory=list)
    security_policies: list[SecurityPolicy] = Field(default_factory=list)
    file_servers: list[FileServer] = Field(default_factory=list)
    licenses: list[License] = Field(default_factory=list)
    vms: list[VirtualMachine] = Field(default_factory=list)
    images: list[Image] = Field(default_factory=list)
    audit: AuditProfile | None = None
    operational_logs: list[OperationalLogEntry] = Field(default_factory=list)
    free_text_blocks: list[FreeTextBlock] = Field(default_factory=list)
    collection_errors: list[CollectionError] = Field(default_factory=list)
    collection_runs: list[CollectionRun] = Field(default_factory=list)
    nutaflow: NutaFlowData | None = None
    authentication: AuthenticationConfig | None = None
    alerts: AlertConfig | None = None
    snmp: SnmpConfig | None = None
    smtp: SmtpConfig | None = None
    security: SecurityInventory | None = None
    certificates: list[Certificate] = Field(default_factory=list)
    health: HealthInventory | None = None
    kubernetes_clusters: list[KubernetesCluster] = Field(default_factory=list)
    volume_groups: list[VolumeGroup] = Field(default_factory=list)
    object_stores: list[ObjectStore] = Field(default_factory=list)
    database_services: list[DatabaseService] = Field(default_factory=list)
    history: list[HistoryEntry] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize_optional_audit(self, handler):
        data = handler(self)
        for name in (
            "security", "certificates", "health", "kubernetes_clusters", "volume_groups",
            "object_stores", "database_services", "history",
        ):
            if not data[name]:
                data.pop(name)
        if self.infrastructure_policies is None:
            data.pop("infrastructure_policies", None)
        if not self.images:
            data.pop("images", None)
        if self.audit is None:
            data.pop("audit", None)
        if not self.operational_logs:
            data.pop("operational_logs", None)
        return data
