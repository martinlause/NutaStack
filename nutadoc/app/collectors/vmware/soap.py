"""soap collector -- the vCenter data the REST API does not expose (Phase V5).

Host hardware and networking, cluster HA/DRS/EVC settings, distributed switches, triggered
alarms, roles and permissions, licenses. Uses pyVmomi (the vSphere Web Services / SOAP API),
which is an OPTIONAL dependency (extra `vmware-soap`): without it this collector records one
CollectionError and returns nothing, so a bare `httpx` + `pydantic` install keeps working.

pyVmomi is blocking, so the whole collection runs in a worker thread. Bulk data comes from one
PropertyCollector call per object type -- not from per-attribute access, which would be one
network round trip each. Every section is isolated: a missing privilege (this account may not
read licenses, for example) costs only that section.

Strictly read-only: only login, property retrieval and logout.
"""

from __future__ import annotations

import asyncio
import importlib.util
import ssl
from dataclasses import dataclass, field
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.vmware._common import error
from app.models.snapshot import SourceInfo
from app.models.vmware_snapshot import (
    HostHba,
    HostPnic,
    HostPortgroup,
    HostService,
    HostVmkernel,
    HostVswitch,
    VdsPortgroup,
    VmwareAlarm,
    VmwareClusterDetail,
    VmwareHostDetail,
    VmwareLicense,
    VmwarePermission,
    VmwareRole,
    VmwareVds,
)
from app.vmware.client import VmwareClient, VmwareCredentials

_NAMESPACE = "soap"

INSTALL_HINT = (
    "pyVmomi ist nicht installiert -- erweiterte Erfassung (Host-Hardware, Host-Netzwerk, "
    "HA/DRS/EVC, vDS, Alarme, Rollen, Berechtigungen, Lizenzen) übersprungen. "
    "Installation: pip install pyvmomi"
)


@dataclass
class SoapResult(CollectorOutcome):
    host_details: list[VmwareHostDetail] = field(default_factory=list)
    cluster_details: list[VmwareClusterDetail] = field(default_factory=list)
    distributed_switches: list[VmwareVds] = field(default_factory=list)
    alarms: list[VmwareAlarm] = field(default_factory=list)
    roles: list[VmwareRole] = field(default_factory=list)
    permissions: list[VmwarePermission] = field(default_factory=list)
    licenses: list[VmwareLicense] = field(default_factory=list)


def available() -> bool:
    return importlib.util.find_spec("pyVmomi") is not None


def _s(value: Any) -> str:
    return "" if value is None else str(value)


def _i(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _b(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _short_type(obj: Any) -> str:
    """Managed-object / data-object type without its vim namespace, e.g.
    'dvs.DistributedVirtualPortgroup' -> 'DistributedVirtualPortgroup' (the PowerShell collector
    reports the same names)."""
    return type(obj).__name__.rsplit(".", 1)[-1]


def _retrieve(si: Any, obj_type: Any, paths: list[str]) -> list[tuple[Any, dict[str, Any]]]:
    """All objects of `obj_type` with the given property paths, in one PropertyCollector call."""
    from pyVmomi import vim, vmodl

    content = si.content
    view = content.viewManager.CreateContainerView(content.rootFolder, [obj_type], True)
    try:
        traversal = vmodl.query.PropertyCollector.TraversalSpec(
            name="traverseView", type=vim.view.ContainerView, path="view", skip=False
        )
        object_spec = vmodl.query.PropertyCollector.ObjectSpec(
            obj=view, skip=True, selectSet=[traversal]
        )
        prop_spec = vmodl.query.PropertyCollector.PropertySpec(
            type=obj_type, pathSet=paths, all=False
        )
        filter_spec = vmodl.query.PropertyCollector.FilterSpec(
            objectSet=[object_spec], propSet=[prop_spec]
        )
        collector = content.propertyCollector
        result = collector.RetrievePropertiesEx(
            [filter_spec], vmodl.query.PropertyCollector.RetrieveOptions()
        )
        rows: list[tuple[Any, dict[str, Any]]] = []
        while result is not None:
            rows += [(o.obj, {p.name: p.val for p in o.propSet or []}) for o in result.objects]
            if not result.token:
                break
            result = collector.ContinueRetrievePropertiesEx(result.token)
        return rows
    finally:
        view.Destroy()


def _host(obj: Any, p: dict[str, Any], src: Any) -> VmwareHostDetail:
    sysinfo = p.get("hardware.systemInfo")
    cpu = p.get("hardware.cpuInfo")
    pkgs = p.get("hardware.cpuPkg") or []
    bios = p.get("hardware.biosInfo")
    product = p.get("summary.config.product")
    network = p.get("config.network")
    storage = p.get("config.storageDevice")
    time_info = p.get("config.dateTimeInfo")
    service_info = p.get("config.service")
    serial = ""
    for ident in getattr(sysinfo, "otherIdentifyingInfo", None) or []:
        if _s(getattr(getattr(ident, "identifierType", None), "key", "")) == "ServiceTag":
            serial = _s(ident.identifierValue)
    detail = VmwareHostDetail(
        source=src,
        host_id=obj._moId,
        name=_s(p.get("name")),
        vendor=_s(getattr(sysinfo, "vendor", "")),
        model=_s(getattr(sysinfo, "model", "")),
        serial_number=serial,
        bios_version=_s(getattr(bios, "biosVersion", "")),
        cpu_model=_s(getattr(pkgs[0], "description", "")).strip() if pkgs else "",
        cpu_sockets=_i(getattr(cpu, "numCpuPackages", None)),
        cpu_cores=_i(getattr(cpu, "numCpuCores", None)),
        cpu_threads=_i(getattr(cpu, "numCpuThreads", None)),
        cpu_mhz=_i(getattr(cpu, "hz", 0) // 1_000_000) if cpu is not None else None,
        memory_bytes=_i(p.get("hardware.memorySize")),
        esxi_version=_s(getattr(product, "version", "")),
        esxi_build=_s(getattr(product, "build", "")),
        boot_time=_s(p.get("runtime.bootTime")),
        maintenance_mode=_b(p.get("runtime.inMaintenanceMode")),
        lockdown_mode=_s(p.get("config.lockdownMode")),
        ntp_servers=list(getattr(getattr(time_info, "ntpConfig", None), "server", None) or []),
    )
    if network is not None:
        dns = getattr(network, "dnsConfig", None)
        detail.dns_servers = list(getattr(dns, "address", None) or [])
        detail.domain_name = _s(getattr(dns, "domainName", ""))
        detail.pnics = [
            HostPnic(
                device=_s(n.device),
                mac=_s(n.mac),
                driver=_s(n.driver),
                link_speed_mbps=_i(n.linkSpeed.speedMb) if n.linkSpeed else None,
            )
            for n in network.pnic or []
        ]
        detail.vswitches = [
            HostVswitch(
                name=_s(v.name),
                mtu=_i(v.mtu),
                uplinks=[_s(k).rsplit("-", 1)[-1] for k in v.pnic or []],
                portgroups=[_s(k).rsplit("-", 1)[-1] for k in v.portgroup or []],
            )
            for v in network.vswitch or []
        ]
        detail.portgroups = [
            HostPortgroup(
                name=_s(g.spec.name), vswitch=_s(g.spec.vswitchName), vlan_id=_i(g.spec.vlanId)
            )
            for g in network.portgroup or []
        ]
        for v in network.vnic or []:
            dvport = getattr(v.spec, "distributedVirtualPort", None)
            detail.vmkernel.append(
                HostVmkernel(
                    device=_s(v.device),
                    ip_address=_s(getattr(v.spec.ip, "ipAddress", "")),
                    netmask=_s(getattr(v.spec.ip, "subnetMask", "")),
                    mtu=_i(v.spec.mtu),
                    portgroup=(
                        f"dvs:{dvport.switchUuid}/{dvport.portgroupKey}"
                        if dvport is not None
                        else _s(v.portgroup)
                    ),
                )
            )
    if storage is not None:
        detail.hbas = [
            HostHba(
                device=_s(h.device),
                model=_s(h.model),
                type=_short_type(h).removeprefix("host.").removesuffix("HostBusAdapter"),
                driver=_s(h.driver),
                status=_s(h.status),
            )
            for h in storage.hostBusAdapter or []
        ]
        mp = getattr(storage, "multipathInfo", None)
        detail.lun_count = len(mp.lun) if mp is not None else None
    if service_info is not None:
        detail.services = [
            HostService(
                key=_s(sv.key), label=_s(sv.label), running=_b(sv.running), policy=_s(sv.policy)
            )
            for sv in service_info.service or []
        ]
    return detail


def _cluster(obj: Any, p: dict[str, Any], src: Any) -> VmwareClusterDetail:
    cfg = p.get("configurationEx")
    drs = getattr(cfg, "drsConfig", None)
    das = getattr(cfg, "dasConfig", None)
    vsan = getattr(cfg, "vsanConfigInfo", None)
    return VmwareClusterDetail(
        source=src,
        cluster_id=obj._moId,
        name=_s(p.get("name")),
        drs_enabled=_b(getattr(drs, "enabled", None)),
        drs_behavior=_s(getattr(drs, "defaultVmBehavior", "")),
        drs_vmotion_rate=_i(getattr(drs, "vmotionRate", None)),
        ha_enabled=_b(getattr(das, "enabled", None)),
        ha_host_monitoring=_s(getattr(das, "hostMonitoring", "")),
        ha_admission_control=_b(getattr(das, "admissionControlEnabled", None)),
        ha_failover_level=_i(getattr(das, "failoverLevel", None)),
        ha_vm_monitoring=_s(getattr(das, "vmMonitoring", "")),
        evc_mode=_s(getattr(p.get("summary"), "currentEVCModeKey", "")),
        vsan_enabled=_b(getattr(vsan, "enabled", None)),
        vm_override_count=len(getattr(cfg, "drsVmConfig", None) or [])
        + len(getattr(cfg, "dasVmConfig", None) or [])
        if cfg is not None
        else None,
    )


def _vlan_text(spec: Any) -> str:
    if spec is None:
        return ""
    kind = type(spec).__name__
    if kind.endswith("TrunkVlanSpec"):
        parts = [
            f"{r.start}" if r.start == r.end else f"{r.start}-{r.end}"
            for r in getattr(spec, "vlanId", None) or []
        ]
        return ", ".join(parts) + " (trunk)"
    if kind.endswith("PvlanSpec"):
        return f"private VLAN {getattr(spec, 'pvlanId', '')}"
    vlan = getattr(spec, "vlanId", None)
    return "" if vlan is None else str(vlan)


def _vds(si: Any, src: Any) -> list[VmwareVds]:
    from pyVmomi import vim

    switches = _retrieve(si, vim.DistributedVirtualSwitch, ["name", "uuid", "config", "portgroup"])
    groups = _retrieve(
        si,
        vim.dvs.DistributedVirtualPortgroup,
        ["name", "config.defaultPortConfig", "config.uplink", "config.distributedVirtualSwitch"],
    )
    by_switch: dict[str, list[VdsPortgroup]] = {}
    for _obj, p in groups:
        owner = p.get("config.distributedVirtualSwitch")
        by_switch.setdefault(getattr(owner, "_moId", ""), []).append(
            VdsPortgroup(
                name=_s(p.get("name")),
                vlan=_vlan_text(getattr(p.get("config.defaultPortConfig"), "vlan", None)),
                uplink=bool(p.get("config.uplink")),
            )
        )
    result = []
    for obj, p in switches:
        cfg = p.get("config")
        policy = getattr(cfg, "uplinkPortPolicy", None)
        result.append(
            VmwareVds(
                source=src,
                id=obj._moId,
                name=_s(p.get("name")),
                version=_s(getattr(getattr(cfg, "productInfo", None), "version", "")),
                vendor=_s(getattr(getattr(cfg, "productInfo", None), "vendor", "")),
                mtu=_i(getattr(cfg, "maxMtu", None)),
                host_count=len(getattr(cfg, "host", None) or []) if cfg is not None else None,
                uplink_names=list(getattr(policy, "uplinkPortName", None) or []),
                portgroups=sorted(by_switch.get(obj._moId, []), key=lambda g: g.name),
            )
        )
    return result


def _alarms(si: Any, src: Any) -> list[VmwareAlarm]:
    alarm_names: dict[str, str] = {}
    entities: dict[str, tuple[str, str]] = {}
    out = []
    for state in si.content.rootFolder.triggeredAlarmState or []:
        alarm_id = state.alarm._moId
        if alarm_id not in alarm_names:
            alarm_names[alarm_id] = _s(state.alarm.info.name)
        entity_id = state.entity._moId
        if entity_id not in entities:
            entities[entity_id] = (_s(state.entity.name), _short_type(state.entity))
        out.append(
            VmwareAlarm(
                source=src,
                alarm=alarm_names[alarm_id],
                entity=entities[entity_id][0],
                entity_type=entities[entity_id][1],
                status=_s(state.overallStatus),
                time=_s(state.time),
                acknowledged=_b(state.acknowledged),
            )
        )
    return out


def _auth(si: Any, src: Any) -> tuple[list[VmwareRole], list[VmwarePermission]]:
    manager = si.content.authorizationManager
    roles = {r.roleId: r for r in manager.roleList or []}
    role_models = [
        VmwareRole(
            source=src,
            id=r.roleId,
            name=_s(r.name),
            label=_s(getattr(r.info, "label", "")),
            system=_b(r.system),
            privilege_count=len(r.privilege or []),
        )
        for r in roles.values()
    ]
    entity_cache: dict[str, tuple[str, str]] = {}
    perms = []
    for perm in manager.RetrieveAllPermissions() or []:
        key = perm.entity._moId if perm.entity is not None else ""
        if key not in entity_cache:
            entity_cache[key] = (
                (_s(perm.entity.name), _short_type(perm.entity))
                if perm.entity is not None
                else ("", "")
            )
        perms.append(
            VmwarePermission(
                source=src,
                principal=_s(perm.principal),
                is_group=_b(perm.group),
                role=_s(roles[perm.roleId].name) if perm.roleId in roles else str(perm.roleId),
                entity=entity_cache[key][0],
                entity_type=entity_cache[key][1],
                propagate=_b(perm.propagate),
            )
        )
    return role_models, perms


def _licenses(si: Any, src: Any) -> list[VmwareLicense]:
    out = []
    for lic in si.content.licenseManager.licenses or []:
        key = _s(lic.licenseKey)
        props = {kv.key: kv.value for kv in lic.properties or []}
        out.append(
            VmwareLicense(
                source=src,
                name=_s(lic.name),
                key_masked="*****-" + key[-5:] if key else "",
                edition=_s(lic.editionKey),
                total=_i(lic.total),
                used=_i(lic.used),
                unit=_s(props.get("costUnit", "")),
                expiration=_s(props.get("expirationDate", "")),
            )
        )
    return out


def _collect_blocking(credentials: VmwareCredentials, timeout: float, clock: Clock) -> SoapResult:
    from pyVim.connect import Disconnect, SmartConnect
    from pyVmomi import vim

    result = SoapResult()
    src = SourceInfo(namespace=_NAMESPACE, api_version="vsphere-soap", collected_at=clock())
    host, _, port = credentials.host.partition(":")
    context = (
        ssl.create_default_context() if credentials.verify_ssl else ssl._create_unverified_context()  # noqa: SLF001 -- opt-out is the documented default
    )
    try:
        si = SmartConnect(
            host=host,
            port=int(port or 443),
            user=credentials.username,
            pwd=credentials.password,
            sslContext=context,
            connectionPoolTimeout=int(timeout),
        )
    except Exception as exc:  # noqa: BLE001 -- pyVmomi raises many unrelated types
        result.errors.append(error(_NAMESPACE, f"SOAP-Anmeldung fehlgeschlagen: {exc}", clock))
        return result

    def section(name: str, fn: Any) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 -- isolate each section
            privilege = getattr(exc, "privilegeId", None)
            reason = f"Recht {privilege} fehlt" if privilege else f"{type(exc).__name__}: {exc}"
            result.errors.append(error(_NAMESPACE, f"{name} nicht lesbar ({reason}).", clock))

    def hosts() -> None:
        paths = [
            "name", "hardware.systemInfo", "hardware.cpuInfo", "hardware.cpuPkg",
            "hardware.memorySize", "hardware.biosInfo", "summary.config.product",
            "runtime.bootTime", "runtime.inMaintenanceMode", "config.network",
            "config.storageDevice", "config.dateTimeInfo", "config.service", "config.lockdownMode",
        ]  # fmt: skip
        result.host_details = [_host(o, p, src) for o, p in _retrieve(si, vim.HostSystem, paths)]

    def clusters() -> None:
        result.cluster_details = [
            _cluster(o, p, src)
            for o, p in _retrieve(
                si,
                vim.ClusterComputeResource,
                ["name", "configurationEx", "summary"],
            )
        ]

    def auth() -> None:
        result.roles, result.permissions = _auth(si, src)

    try:
        section("Host-Hardware und -Netzwerk", hosts)
        section("Cluster-Konfiguration (HA/DRS/EVC)", clusters)
        section(
            "Distributed Switches", lambda: setattr(result, "distributed_switches", _vds(si, src))
        )
        section("Alarme", lambda: setattr(result, "alarms", _alarms(si, src)))
        section("Rollen und Berechtigungen", auth)
        section("Lizenzen", lambda: setattr(result, "licenses", _licenses(si, src)))
    finally:
        Disconnect(si)
    return result


async def collect(client: VmwareClient, *, clock: Clock = utcnow) -> SoapResult:
    if not available():
        return SoapResult(errors=[error(_NAMESPACE, INSTALL_HINT, clock)])
    result = await asyncio.to_thread(_collect_blocking, client.credentials, 60.0, clock)
    return result
