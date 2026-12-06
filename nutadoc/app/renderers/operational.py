"""Read-only operational checks over explicit snapshot evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.models.report import OperationalOptions
from app.models.snapshot import Snapshot, SourceInfo

CheckStatus = Literal["not_checked", "unavailable", "warning", "passed"]

_TEXT: dict[str, tuple[str, str, str, str]] = {
    "ha": ("AHV-HA-Einstellung", "AHV HA setting", "Configuración HA de AHV", "AHV HA 设置"),
    "uplink": ("Bond-Mitglieder", "Bond members", "Miembros del bond", "绑定成员"),
    "capacity": ("Pool-Auslastung", "Pool utilization", "Uso del pool", "存储池使用率"),
    "pc_backup": (
        "PC-Backup-Ziele", "PC backup targets", "Destinos de backup de PC", "PC 备份目标"
    ),
    "recovery": (
        "Recovery Plans vorhanden", "Recovery plans present",
        "Planes de recuperación presentes", "恢复计划存在",
    ),
    "protection_policy": (
        "Protection Policies vorhanden", "Protection policies present",
        "Políticas de protección presentes", "保护策略存在",
    ),
    "container_software_encryption": (
        "Storage-Container-Softwareverschlüsselung",
        "Storage container software encryption",
        "Cifrado por software del contenedor de almacenamiento",
        "存储容器软件加密",
    ),
    "secure_boot": (
        "Host Secure Boot", "Host Secure Boot", "Arranque seguro del host", "主机安全启动",
    ),
    "not_checked": ("Nicht geprüft", "Not checked", "No comprobado", "未检查"),
    "unavailable": ("Nicht verfügbar", "Unavailable", "No disponible", "不可用"),
    "warning": ("Warnung", "Warning", "Advertencia", "警告"),
    "passed": ("Bestanden", "Passed", "Aprobado", "通过"),
    "severity_high": ("Hoch", "High", "Alta", "高"),
    "severity_medium": ("Mittel", "Medium", "Media", "中"),
    "severity_info": ("Info", "Info", "Info", "信息"),
    "ha_action": (
        "HA-Einstellung und Clusteranforderung prüfen.",
        "Review the HA setting and cluster requirement.",
        "Revise la configuración HA y el requisito del clúster.",
        "检查 HA 设置和集群要求。",
    ),
    "uplink_action": (
        "Bond-Mitglieder und gewünschte Uplink-Redundanz prüfen.",
        "Review bond members and required uplink redundancy.",
        "Revise los miembros del bond y la redundancia requerida.",
        "检查绑定成员和所需的上行链路冗余。",
    ),
    "capacity_action": (
        "Pool-Auslastung und Kapazitätsplanung prüfen.",
        "Review pool utilization and capacity planning.",
        "Revise el uso del pool y la planificación de capacidad.",
        "检查存储池使用率和容量规划。",
    ),
    "pc_backup_action": (
        "PC-Backup-Ziel und Synchronisationsstatus prüfen.",
        "Review the PC backup target and synchronization status.",
        "Revise el destino de backup de PC y la sincronización.",
        "检查 PC 备份目标和同步状态。",
    ),
    "recovery_action": (
        "Recovery-Plan-Anforderung und erfasste Pläne prüfen.",
        "Review the recovery-plan requirement and collected plans.",
        "Revise el requisito y los planes de recuperación recopilados.",
        "检查恢复计划要求和已采集的计划。",
    ),
    "protection_policy_action": (
        "Protection-Policy-Anforderung und erfasste Policies prüfen.",
        "Review the protection-policy requirement and collected policies.",
        "Revise el requisito y las políticas de protección recopiladas.",
        "检查保护策略要求和已采集的策略。",
    ),
    "container_software_encryption_action": (
        "Anforderung und Softwareverschlüsselung des Containers prüfen.",
        "Review the requirement and container software encryption setting.",
        "Revise el requisito y el cifrado por software del contenedor.",
        "检查要求及容器软件加密设置。",
    ),
    "secure_boot_action": (
        "Secure-Boot-Anforderung und Host-Konfiguration prüfen.",
        "Review the Secure Boot requirement and host configuration.",
        "Revise el requisito de arranque seguro y la configuración del host.",
        "检查安全启动要求和主机配置。",
    ),
}
_LANG_INDEX = {"de": 0, "en": 1, "es": 2, "zh": 3}


def label(key: str, language: str) -> str:
    return _TEXT[key][_LANG_INDEX.get(language, 0)]


@dataclass(frozen=True)
class OperationalFinding:
    rule: str
    target: str
    status: CheckStatus
    severity: Literal["high", "medium", "info"]
    evidence: str
    source: str
    checked_at: str

    def row(self, language: str) -> list[str]:
        return [
            label(self.rule, language),
            self.target,
            label(self.status, language),
            label("severity_" + self.severity, language),
            self.evidence,
            self.source,
            self.checked_at,
            label(self.rule + "_action", language),
        ]


def _origin(source: SourceInfo | None, snapshot: Snapshot) -> tuple[str, str]:
    if source:
        return f"{source.namespace} {source.api_version}", source.collected_at.isoformat()
    return "Snapshot", snapshot.metadata.created_at.isoformat()


def _missing_status(snapshot: Snapshot, collector: str) -> CheckStatus:
    return (
        "not_checked"
        if any(
            run.collector == collector and run.status == "not_requested"
            for run in snapshot.collection_runs
        )
        else "unavailable"
    )


def operational_findings(
    snapshot: Snapshot, options: OperationalOptions
) -> list[OperationalFinding]:
    """Evaluate configuration presence and bounded thresholds, never runtime health."""
    enabled = set(options.enabled_rules)
    result: list[OperationalFinding] = []

    def add(
        rule: str,
        target: str,
        status: CheckStatus,
        evidence: str,
        source: SourceInfo | None = None,
        *,
        high: bool = False,
    ) -> None:
        origin, timestamp = _origin(source, snapshot)
        severity = "high" if high else "medium" if status == "warning" else "info"
        result.append(
            OperationalFinding(rule, target, status, severity, evidence, origin, timestamp)
        )

    if "ha" in enabled:
        if not snapshot.clusters:
            add("ha", "—", "not_checked", "clusters=0")
        for cluster in snapshot.clusters:
            ha = cluster.ahv_ha
            if ha is None or ha.failover_enabled is None:
                add(
                    "ha", cluster.name, _missing_status(snapshot, "clustermgmt"),
                    "failover_enabled=null",
                    ha.source if ha else None,
                )
            else:
                add(
                    "ha", cluster.name,
                    "passed" if ha.failover_enabled else "warning",
                    f"failover_enabled={ha.failover_enabled}", ha.source,
                    high=not ha.failover_enabled,
                )

    if "uplink" in enabled:
        bonds = snapshot.networking.uplink_bonds
        if bonds is None:
            add("uplink", "—", _missing_status(snapshot, "networking"), "uplink_bonds=null")
        elif not bonds:
            add("uplink", "—", "not_checked", "uplink_bonds=0")
        for bond in bonds or []:
            members = bond.host_nic_uuids
            if members is None:
                status: CheckStatus = "unavailable"
                evidence = "hostNicReferences=null"
            else:
                status = "passed" if len(members) >= options.min_uplink_members else "warning"
                evidence = f"members={len(members)}; minimum={options.min_uplink_members}"
            add("uplink", bond.name or bond.uuid, status, evidence, bond.source)

    if "capacity" in enabled:
        if not snapshot.clusters:
            add("capacity", "—", "not_checked", "clusters=0")
        for cluster in snapshot.clusters:
            pools = cluster.storage_pools
            if not pools:
                add(
                    "capacity", cluster.name, _missing_status(snapshot, "clustermgmt"),
                    "storage_pools=0",
                )
            for pool in pools:
                if (
                    pool.capacity_bytes is None or pool.used_bytes is None
                    or pool.capacity_bytes <= 0 or pool.used_bytes < 0
                    or pool.used_bytes > pool.capacity_bytes
                ):
                    add(
                        "capacity", f"{cluster.name} / {pool.name}", "unavailable",
                        "capacity_bytes/used_bytes=incomplete", pool.source,
                    )
                    continue
                percent = 100 * pool.used_bytes / pool.capacity_bytes
                add(
                    "capacity", f"{cluster.name} / {pool.name}",
                    "warning" if percent >= options.capacity_warning_percent else "passed",
                    f"used={percent:.1f}%; threshold={options.capacity_warning_percent}%",
                    pool.source,
                )

    if "pc_backup" in enabled:
        if not snapshot.prism_centrals:
            add("pc_backup", "—", "not_checked", "prism_centrals=0")
        for pc in snapshot.prism_centrals:
            if not pc.backup_targets:
                add(
                    "pc_backup", pc.name, _missing_status(snapshot, "prism-central"),
                    "backup_targets=0", pc.source,
                )
            for target in pc.backup_targets:
                status = (
                    "warning" if target.is_paused is True else
                    "passed" if target.is_paused is False else "unavailable"
                )
                add(
                    "pc_backup", f"{pc.name} / {target.target_name or target.uuid}",
                    status, f"is_paused={target.is_paused}", target.source,
                    high=target.is_paused is True,
                )

    if "recovery" in enabled:
        plans = (
            snapshot.infrastructure_policies.recovery_plans
            if snapshot.infrastructure_policies else None
        )
        if plans is None:
            add(
                "recovery", "Prism Central",
                _missing_status(snapshot, "infrastructure-policies"), "recovery_plans=null",
            )
        elif not plans:
            add(
                "recovery", "Prism Central",
                "warning" if options.require_recovery_plan else "not_checked",
                "recovery_plans=0; required=" + str(options.require_recovery_plan),
            )
        else:
            add(
                "recovery", "Prism Central", "passed", f"recovery_plans={len(plans)}",
                plans[0].source,
            )
    if "protection_policy" in enabled:
        policies = (
            snapshot.infrastructure_policies.protection_policies
            if snapshot.infrastructure_policies else None
        )
        if policies is None:
            add(
                "protection_policy", "Prism Central",
                _missing_status(snapshot, "infrastructure-policies"),
                "protection_policies=null",
            )
        elif not policies:
            add(
                "protection_policy", "Prism Central",
                "warning" if options.require_protection_policy else "not_checked",
                f"protection_policies=0; required={options.require_protection_policy}",
            )
        else:
            add(
                "protection_policy", "Prism Central", "passed",
                f"protection_policies={len(policies)}", policies[0].source,
            )
    if "secure_boot" in enabled:
        hosts = [host for cluster in snapshot.clusters for host in cluster.hosts]
        if not hosts:
            add("secure_boot", "—", "not_checked", "hosts=0")
        for host in hosts:
            value = host.secure_boot_enabled
            add(
                "secure_boot", host.name,
                "passed" if value is True else "warning" if value is False else "unavailable",
                f"is_secure_booted={value}", host.secure_boot_source,
            )
    if "container_software_encryption" in enabled:
        if not snapshot.clusters:
            add("container_software_encryption", "—", "not_checked", "clusters=0")
        for cluster in snapshot.clusters:
            if not cluster.storage_containers:
                add(
                    "container_software_encryption", cluster.name,
                    _missing_status(snapshot, "clustermgmt"), "storage_containers=0",
                )
            for container in cluster.storage_containers:
                value = container.software_encryption_enabled
                add(
                    "container_software_encryption", f"{cluster.name} / {container.name}",
                    "passed" if value is True else "warning" if value is False else "unavailable",
                    f"software_encryption_enabled={value}", container.source,
                )
    return result
