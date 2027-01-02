"""Runs all enabled collectors in parallel and assembles the final Snapshot (see
docs/phasenplan.md Phase 3: "Paralleles Sammeln über alle Cluster, mit
Fortschrittsmeldung ans Frontend").

Each collector already isolates its own namespace's failures into
CollectionError entries (see app/collectors/base.py) -- run_collection() only adds
one more layer: if a collector coroutine itself raises unexpectedly (a bug, or a
connection that died outright), that single collector's contribution becomes
`clusters=[]`/`networking=NetworkSnapshot()`/etc. plus a CollectionError, instead of
losing the other collectors' already-finished results too.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from pydantic import BaseModel

from app.collectors import (
    alerts,
    auth,
    clustermgmt,
    files,
    governance,
    health,
    images,
    infrastructure,
    licensing,
    monitoring,
    ndb,
    networking,
    notifications,
    platforms,
    prismcentral,
    security,
    vmm,
)
from app.collectors.base import Clock, utcnow
from app.models.snapshot import (
    AuditCoverage,
    AuditProfile,
    CollectionError,
    CollectionRun,
    NetworkSnapshot,
    Snapshot,
    SnapshotMetadata,
    SourceInfo,
)
from app.prism.client import PrismClient

if TYPE_CHECKING:
    from app.collectors.base import CollectorOutcome

ProgressCallback = Callable[[str], None]

# Which entries a resource of the v4 API fills. Used to name the true source of entries
# that came from the old API.
_FILLED_BY = {
    "clustermgmt/config/clusters": "Cluster",
    "prism/config/domain-managers": "PrismCentral",
    "prism/config/categories": "PrismCategory",
    "lifecycle/resources/entities": "SoftwareComponent",
    "networking/config/subnets": "Subnet",
    "networking/config/virtual-switches": "VirtualSwitch",
    "networking/config/vpcs": "Vpc",
    "vmm/ahv/config/vms": "VirtualMachine KubernetesCluster",
    "vmm/content/images": "Image",
    "microseg/config/policies": "SecurityPolicy",
    "datapolicies/config/protection-policies": "ProtectionPolicy",
    "datapolicies/config/recovery-plans": "RecoveryPlan",
    "volumes/config/volume-groups": "VolumeGroup",
    "licensing/config/licenses": "License",
    "monitoring/serviceability/alerts": "OperationalLogEntry",
}


def name_old_sources(snapshot: Snapshot, fallbacks: dict[str, str]) -> None:
    """Entries read through the old API say so in their source."""
    version = {kind: v for key, v in fallbacks.items() for kind in _FILLED_BY.get(key, "").split()}
    if any("/hosts" in key for key in fallbacks):
        version["Host"] = "v3"
    if any("/host-nics" in key for key in fallbacks):
        version["HostNic"] = "v2.0"

    def walk(value: object) -> None:
        if isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, BaseModel):
            found = version.get(type(value).__name__)
            source = getattr(value, "source", None)
            if found and isinstance(source, SourceInfo) and source.api_version.startswith("v4"):
                value.source = source.model_copy(update={"api_version": found})
            for name in type(value).model_fields:
                walk(getattr(value, name))

    if version:
        walk(snapshot)
    # The old API knows categories by key and value only. Where v4 gave their ids, use them.
    ids = {f"{c.key}:{c.value}": c.uuid for c in snapshot.categories}
    policies = snapshot.infrastructure_policies
    for vm in snapshot.vms:
        vm.categories = [ids.get(c, c) for c in vm.categories]
    for policy in (policies.protection_policies if policies else None) or []:
        policy.category_uuids = [ids.get(c, c) for c in policy.category_uuids or []]

# Fixed, so the frontend polling for progress always knows the total up front (see
# Phase 3's "Fortschrittsmeldung ans Frontend") -- vmm is added conditionally in
# run_collection() when collect_vms=True.
_ALWAYS_ON_COLLECTORS: dict[str, Callable[[PrismClient], Awaitable[CollectorOutcome]]] = {
    "clustermgmt": clustermgmt.collect,
    "networking": networking.collect,
    "infrastructure-policies": infrastructure.collect,
    "prism-central": prismcentral.collect,
    "governance": governance.collect,
    "files": files.collect,
    "licensing": licensing.collect,
    # Phase 3c (Prism-Element-v2-Fallback, see docs/pe-fallbacks.md)
    "authentication": auth.collect,
    "alerts": alerts.collect,
    "notifications": notifications.collect,
    "security": security.collect,
    "health": health.collect,
    "platforms": platforms.collect,
    "ndb": ndb.collect,
}


def collector_names(*, collect_vms: bool, audit_mode: bool = False) -> list[str]:
    """What run_collection() will run for a given collect_vms flag -- used by the
    API layer to report the total step count before collection actually starts."""
    names = list(_ALWAYS_ON_COLLECTORS)
    if collect_vms or audit_mode:
        names.append("vmm")
    if audit_mode:
        names.append("images")
        names.append("monitoring-logs")
    return names


async def run_collection(
    client: PrismClient,
    metadata: SnapshotMetadata,
    *,
    collect_vms: bool = False,
    audit_mode: bool = False,
    clock: Clock = utcnow,
    on_progress: ProgressCallback | None = None,
) -> Snapshot:
    collectors = dict(_ALWAYS_ON_COLLECTORS)
    if collect_vms or audit_mode:
        collectors["vmm"] = vmm.collect
    if audit_mode:
        collectors["images"] = images.collect
        collectors["monitoring-logs"] = monitoring.collect

    results: dict[str, CollectorOutcome] = {}
    errors: list[CollectionError] = []
    runs: dict[str, CollectionRun] = {}

    async def run_one(name: str, fn: Callable[[PrismClient], Awaitable[CollectorOutcome]]) -> None:
        try:
            results[name] = await fn(client)
        except Exception as exc:  # noqa: BLE001 -- a collector must never take the whole run down
            errors.append(
                CollectionError(
                    namespace=name,
                    cluster_uuid=None,
                    message=f"Collector unerwartet fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            )
        finally:
            result = results.get(name)
            runs[name] = CollectionRun(
                collector=name,
                status=(
                    "failed" if result is None else "with_errors" if result.errors else "completed"
                ),
                finished_at=clock(),
                error_namespaces=sorted({e.namespace for e in result.errors}) if result else [name],
            )
            if on_progress is not None:
                on_progress(name)

    await asyncio.gather(*(run_one(name, fn) for name, fn in collectors.items()))

    for result in results.values():
        errors.extend(result.errors)

    clustermgmt_result = results.get("clustermgmt")
    networking_result = results.get("networking")
    licensing_result = results.get("licensing")
    vmm_result = results.get("vmm")
    auth_result = results.get("authentication")
    alerts_result = results.get("alerts")
    notifications_result = results.get("notifications")
    prismcentral_result = results.get("prism-central")
    governance_result = results.get("governance")
    files_result = results.get("files")
    images_result = results.get("images")
    monitoring_result = results.get("monitoring-logs")
    infrastructure_result = results.get("infrastructure-policies")

    security_result = results.get("security")
    health_result = results.get("health")
    platforms_result = results.get("platforms")
    ndb_result = results.get("ndb")

    logs = list(monitoring_result.logs) if isinstance(monitoring_result, monitoring.MonitoringResult) else []
    if isinstance(health_result, health.HealthResult):
        known = {entry.uuid for entry in logs if entry.kind == "alert"}
        logs += [entry for entry in health_result.alerts if entry.uuid not in known]

    def coverage(area: str, collector: str, records: int, note: str = "") -> AuditCoverage:
        run = runs.get(collector)
        status = (
            "failed"
            if run is None or run.status == "failed"
            else "partial"
            if run.status == "with_errors"
            else "complete"
        )
        return AuditCoverage(
            area=area, collector=collector, status=status, records=records, note=note
        )

    audit = None
    if audit_mode:
        cluster_count = (
            len(clustermgmt_result.clusters)
            if isinstance(clustermgmt_result, clustermgmt.ClustermgmtResult)
            else 0
        )
        vm_count = len(vmm_result.vms) if isinstance(vmm_result, vmm.VmmResult) else 0
        image_count = (
            len(images_result.images) if isinstance(images_result, images.ImagesResult) else 0
        )
        account_count = (
            len(auth_result.authentication.local_accounts)
            if isinstance(auth_result, auth.AuthResult) and auth_result.authentication
            else 0
        )
        audit = AuditProfile(
            generated_at=clock(),
            scope=[
                "inventory",
                "capacity",
                "networking",
                "security",
                "rbac",
                "data_protection",
                "notifications",
                "images",
                "virtual_machines",
            ],
            coverage=[
                coverage("Cluster, Hosts und Storage", "clustermgmt", cluster_count),
                coverage(
                    "Netzwerk",
                    "networking",
                    len(networking_result.networking.subnets)
                    if isinstance(networking_result, networking.NetworkingResult)
                    else 0,
                ),
                coverage(
                    "Security Policies und Kategorien",
                    "governance",
                    len(governance_result.security_policies)
                    if isinstance(governance_result, governance.GovernanceResult)
                    else 0,
                ),
                coverage(
                    "Lokale Konten und Verzeichnisse",
                    "authentication",
                    account_count,
                    "Lokale PE-Konten benötigen optionale CVM-CLI-Zugangsdaten.",
                ),
                coverage("Virtuelle Maschinen", "vmm", vm_count),
                coverage("Images", "images", image_count),
                coverage(
                    "Alerts, Events und Audits",
                    "monitoring-logs",
                    len(monitoring_result.logs)
                    if isinstance(monitoring_result, monitoring.MonitoringResult)
                    else 0,
                    "Je Log-Typ werden höchstens die 500 neuesten Einträge exportiert.",
                ),
                coverage(
                    "Lizenzen",
                    "licensing",
                    len(licensing_result.licenses)
                    if isinstance(licensing_result, licensing.LicensingResult)
                    else 0,
                ),
                coverage("Alarmierung, SNMP und SMTP", "notifications", 1),
            ],
            limitations=[
                "Historische Benutzeraktivitäten und SIEM-Events sind nicht Bestandteil "
                "dieses Konfigurationsaudits.",
                "Ein leerer Bereich ist nur dann als geprüft zu werten, wenn sein "
                "Coverage-Status complete ist.",
            ],
        )

    snapshot = Snapshot(
        metadata=metadata,
        infrastructure_policies=(
            infrastructure_result.policies
            if isinstance(infrastructure_result, infrastructure.InfrastructureResult)
            else None
        ),
        clusters=(
            clustermgmt_result.clusters
            if isinstance(clustermgmt_result, clustermgmt.ClustermgmtResult)
            else []
        ),
        networking=(
            networking_result.networking
            if isinstance(networking_result, networking.NetworkingResult)
            else NetworkSnapshot()
        ),
        prism_centrals=(
            prismcentral_result.prism_centrals
            if isinstance(prismcentral_result, prismcentral.PrismCentralResult)
            else []
        ),
        software_inventory=(
            clustermgmt_result.software_inventory
            if isinstance(clustermgmt_result, clustermgmt.ClustermgmtResult)
            else []
        ),
        categories=(
            governance_result.categories
            if isinstance(governance_result, governance.GovernanceResult)
            else []
        ),
        security_policies=(
            governance_result.security_policies
            if isinstance(governance_result, governance.GovernanceResult)
            else []
        ),
        file_servers=(
            files_result.file_servers if isinstance(files_result, files.FilesResult) else []
        ),
        licenses=(
            licensing_result.licenses
            if isinstance(licensing_result, licensing.LicensingResult)
            else []
        ),
        vms=vmm_result.vms if isinstance(vmm_result, vmm.VmmResult) else [],
        images=images_result.images if isinstance(images_result, images.ImagesResult) else [],
        audit=audit,
        operational_logs=logs,
        security=security_result.security if isinstance(security_result, security.SecurityResult) else None,
        certificates=(
            security_result.certificates if isinstance(security_result, security.SecurityResult) else []
        ),
        health=health_result.health if isinstance(health_result, health.HealthResult) else None,
        **(
            {
                "kubernetes_clusters": platforms_result.kubernetes_clusters,
                "volume_groups": platforms_result.volume_groups,
                "object_stores": platforms_result.object_stores,
            }
            if isinstance(platforms_result, platforms.PlatformsResult)
            else {}
        ),
        database_services=ndb_result.services if isinstance(ndb_result, ndb.NdbResult) else [],
        authentication=(
            auth_result.authentication if isinstance(auth_result, auth.AuthResult) else None
        ),
        alerts=alerts_result.alerts if isinstance(alerts_result, alerts.AlertsResult) else None,
        snmp=(
            notifications_result.snmp
            if isinstance(notifications_result, notifications.NotificationsResult)
            else None
        ),
        smtp=(
            notifications_result.smtp
            if isinstance(notifications_result, notifications.NotificationsResult)
            else None
        ),
        collection_errors=errors,
        collection_runs=[runs[name] for name in collectors]
        + (
            []
            if (collect_vms or audit_mode)
            else [CollectionRun(collector="vmm", status="not_requested")]
        )
        + ([] if audit_mode else [CollectionRun(collector="images", status="not_requested")])
        + (
            []
            if audit_mode
            else [CollectionRun(collector="monitoring-logs", status="not_requested")]
        ),
    )
    name_old_sources(snapshot, client.fallbacks)
    return snapshot
