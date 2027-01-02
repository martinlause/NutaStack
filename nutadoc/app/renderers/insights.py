"""Snapshot-only evidence and deterministic report findings; no live health claims."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from pydantic import BaseModel

from app.models.snapshot import Snapshot, SoftwareComponent, SourceInfo
from app.renderers.common import bytes_to_gib


@dataclass
class Evidence:
    section: str
    label: str
    status: str
    source: str
    timestamp: str
    detail: str


def _sources(obj: object) -> list[SourceInfo]:
    if isinstance(obj, SourceInfo):
        return [obj]
    if isinstance(obj, BaseModel):
        return [s for field in type(obj).model_fields for s in _sources(getattr(obj, field))]
    if isinstance(obj, list):
        return [s for item in obj for s in _sources(item)]
    return []


def evidence(snapshot: Snapshot) -> list[Evidence]:
    hosts = [h for c in snapshot.clusters for h in c.hosts]
    storage = [x for c in snapshot.clusters for x in [*c.storage_pools, *c.storage_containers]]
    disks = [d for h in hosts for d in h.disks]
    specs: list[tuple[str, str, str, object, set[str]]] = [
        ("prism-central", "Prism Central", "prism-central", snapshot.prism_centrals, {"prism"}),
        (
            "software",
            "Softwarestände",
            "clustermgmt",
            snapshot.software_inventory,
            {"lifecycle", "clustermgmt"},
        ),
        ("categories", "Prism Kategorien", "governance", snapshot.categories, {"categories"}),
        ("hosts", "Hardware", "clustermgmt", hosts, {"clustermgmt", "host-hardware", "lifecycle"}),
        ("cluster", "Clusterkonfiguration", "clustermgmt", snapshot.clusters, {"clustermgmt"}),
        (
            "netzwerk",
            "Netzwerk",
            "networking",
            [
                *snapshot.networking.subnets,
                *snapshot.networking.virtual_switches,
                *snapshot.networking.vpcs,
            ],
            {"networking"},
        ),
        (
            "storage",
            "Storage und Disks",
            "clustermgmt",
            [*storage, *disks],
            {"storage", "clustermgmt"},
        ),
        ("disk-inventar", "Diskinventar", "clustermgmt", disks, {"clustermgmt"}),
        ("files", "Nutanix Files", "files", snapshot.file_servers, {"files"}),
        ("lizenzen", "Lizenzen", "licensing", snapshot.licenses, {"licensing"}),
        ("vms", "Virtuelle Maschinen", "vmm", snapshot.vms, {"vmm"}),
        (
            "auth",
            "Authentifizierung",
            "authentication",
            snapshot.authentication,
            {"authentication"},
        ),
        (
            "notifications",
            "SNMP und SMTP",
            "notifications",
            [x for x in [snapshot.snmp, snapshot.smtp] if x is not None],
            {"notifications", "snmp", "smtp"},
        ),
        (
            "datensicherung",
            "Datensicherung",
            "clustermgmt",
            [c.data_protection for c in snapshot.clusters if c.data_protection is not None],
            {"data-protection", "clustermgmt"},
        ),
        ("alerts", "Alarmierung", "alerts", snapshot.alerts, {"alerts"}),
        ("alerts", "Gesundheit und offene Alarme", "health", snapshot.health, {"health"}),
        ("sicherheit", "Sicherheit und Härtung", "security", snapshot.security, {"security"}),
        ("volumes", "Nutanix Volumes", "platforms", snapshot.volume_groups, {"volumes"}),
        ("objects", "Nutanix Objects", "platforms", snapshot.object_stores, {"objects"}),
        ("kubernetes", "Kubernetes", "platforms", snapshot.kubernetes_clusters, {"kubernetes"}),
        ("datenbanken", "Datenbanken (NDB)", "ndb", snapshot.database_services, {"ndb"}),
        (
            "security-policies",
            "Flow Policies",
            "governance",
            snapshot.security_policies,
            {"microseg"},
        ),
    ]
    runs = {r.collector: r for r in snapshot.collection_runs}
    result = []
    for section, label, collector, data, namespaces in specs:
        run = runs.get(collector)
        errors = [
            e
            for e in snapshot.collection_errors
            if e.namespace in namespaces or e.namespace == collector
        ]
        sources = _sources(data)
        has_data = bool(data)
        detail = "Status bezieht sich auf die Sammlung, nicht auf einzelne optionale Felder."
        if errors or (run and run.status == "failed"):
            status = "Teilweise erfasst" if has_data else "Abfrage fehlgeschlagen"
            detail = " | ".join(e.message for e in errors) or "Collector abgebrochen."
        elif run and run.status == "with_errors":
            status = "Teilweise erfasst" if has_data else "Nicht vollständig erfasst"
            detail = "Zugehöriger Collector meldet Teilfehler; Vollständigkeit nicht bestätigt."
        elif run and run.status == "not_requested":
            status = "Nicht abgefragt"
            detail = "In diesem Sammlungslauf nicht ausgewählt."
            if has_data:
                detail += " Bereits vorhandene Daten sind weiterhin enthalten."
        elif run and run.status == "completed":
            status = "Erfasst" if has_data else "Erfasst, keine Einträge"
        else:
            status = "Daten vorhanden, Vollständigkeit unbekannt" if has_data else "Unbekannt"
            detail = "Kein Abfrageprotokoll im Snapshot; leer bedeutet nicht deaktiviert."
        times = sorted({s.collected_at.isoformat() for s in sources})
        timestamp = " – ".join(dict.fromkeys([times[0], times[-1]])) if times else "Unbekannt"
        if run and run.finished_at:
            timestamp = run.finished_at.isoformat()
        source = ", ".join(sorted({f"{s.namespace} {s.api_version}" for s in sources}))
        result.append(Evidence(section, label, status, source or collector, timestamp, detail))
    if snapshot.nutaflow:
        nf = snapshot.nutaflow
        specs_nf = [
            ("nutaflow", "Infrastrukturmatrix", f"NutaFlow / {nf.project_name}"),
            (
                "flow",
                "Flow Import",
                f"Prism Central Flow-Export (über NutaFlow-Projekt {nf.project_name})",
            ),
        ]
        for section, label, nf_source in specs_nf:
            result.append(
                Evidence(
                    section,
                    label,
                    "Importiert, nicht live verifiziert",
                    nf_source,
                    nf.source.collected_at.isoformat(),
                    " ".join(nf.warnings)
                    or "Projektstand; kein Nachweis eingerichteter Firewallregeln.",
                )
            )
    return result


def resource_rows(snapshot: Snapshot) -> list[list[str]]:
    rows = []
    for c in snapshot.clusters:
        hosts = c.hosts
        cores = [h.cpu_cores for h in hosts]
        memory = [h.memory_bytes for h in hosts]
        pools = c.storage_pools
        capacity = [p.capacity_bytes for p in pools]
        used = [p.used_bytes for p in pools]
        # Do not turn incomplete or absent inventories into a plausible zero total.
        total = sum(x for x in capacity if x is not None)
        occupied = sum(x for x in used if x is not None)
        valid = bool(pools) and all(x is not None and x >= 0 for x in capacity + used)
        storage = "Unbekannt"
        if valid and total > 0 and occupied <= total:
            storage = f"{bytes_to_gib(occupied)} / {bytes_to_gib(total)} ({occupied / total:.1%})"
        rows.append(
            [
                c.name,
                str(len(hosts)),
                str(sum(x for x in cores if x is not None))
                if cores and all(x is not None for x in cores)
                else "Unbekannt",
                bytes_to_gib(sum(x for x in memory if x is not None))
                if memory and all(x is not None for x in memory)
                else "Unbekannt",
                c.aos_version or "Unbekannt",
                storage,
            ]
        )
    return rows


def findings(snapshot: Snapshot) -> list[list[str]]:
    rows = []
    today = snapshot.metadata.created_at.date()
    clusters = {c.uuid: c.name for c in snapshot.clusters}
    for lic in snapshot.licenses:
        target = f"{lic.category} / {clusters.get(lic.cluster_uuid or '', lic.cluster_uuid) or 'PC-weit'}"
        if lic.is_compliant is False:
            rows.append(["Prüfen", target, "Lizenz als nicht konform gemeldet."])
        if lic.expiry_date:
            days = (lic.expiry_date - today).days
            if days < 0:
                rows.append(["Prüfen", target, f"Lizenz seit {abs(days)} Tagen abgelaufen."])
            elif days <= 90:
                rows.append(
                    ["Planen", target, f"Lizenz läuft in {days} Tagen ab ({lic.expiry_date})."]
                )
    for c in snapshot.clusters:
        for h in c.hosts:
            for psu in h.power_supplies:
                if psu.status and psu.status.upper() not in {"OK", "NORMAL", "HEALTHY", "GOOD"}:
                    rows.append(
                        [
                            "Prüfen",
                            f"{c.name} / {h.name} / PSU {psu.position or '?'}",
                            f"Netzteilstatus {psu.status} gemeldet.",
                        ]
                    )
            for d in h.disks:
                if d.is_unhealthy is True or d.is_online is False:
                    rows.append(
                        [
                            "Prüfen",
                            f"{c.name} / {h.name} / {d.serial or d.uuid}",
                            "Disk als fehlerhaft oder offline gemeldet.",
                        ]
                    )
    for component in snapshot.software_inventory:
        if component.inventory_failed is True:
            rows.append(
                [
                    "Prüfen",
                    component.model or component.product,
                    "LCM-Inventarisierung der Komponente ist fehlgeschlagen.",
                ]
            )
        elif (
            component.version
            and component.target_version
            and component.version != component.target_version
        ):
            rows.append(
                [
                    "Planen",
                    component.model or component.product,
                    f"Gemeldeter Stand {component.version}, Zielstand {component.target_version}.",
                ]
            )
    for pc in snapshot.prism_centrals:
        for backup in pc.backup_targets:
            if backup.is_paused is True:
                rows.append(
                    [
                        "Prüfen",
                        f"{pc.name} / {backup.target_name or backup.uuid}",
                        "Prism-Central-Backup pausiert.",
                    ]
                )
    if snapshot.collection_errors:
        rows.append(
            [
                "Daten ergänzen",
                "Sammlung",
                f"{len(snapshot.collection_errors)} Sammlungsfehler; siehe Erfassungsstand.",
            ]
        )
    return rows


def software_rows(components: list[SoftwareComponent], snapshot: Snapshot) -> list[list[str]]:
    names = {h.uuid: h.name for c in snapshot.clusters for h in c.hosts}
    names.update({c.uuid: c.name for c in snapshot.clusters})
    groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for c in components:
        key = (
            c.product,
            c.model or "Unbekannt",
            c.version or "Unbekannt",
            c.target_version or "Unbekannt",
            str(c.installed_at or "Nicht erfasst"),
        )
        groups[key].append(names.get(c.location_uuid or "", c.location_uuid or "Unbekannt"))
    return [
        [*key[:4], " / ".join(filter(None, [str(len(locations)), ", ".join(sorted(set(locations) - {"Unbekannt"}))])), key[4]]
        for key, locations in sorted(groups.items())
    ]
