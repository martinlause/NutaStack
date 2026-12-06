"""Operational and decision-oriented report chapters built only from snapshot data."""

from __future__ import annotations

from hashlib import sha256

from app.models.snapshot import Snapshot
from app.renderers.common import bytes_to_gib
from app.renderers.insights import Evidence
from app.renderers.report import Heading, ImageBlock, Paragraph, Section, Table


def document_control(snapshot: Snapshot) -> Section:
    m = snapshot.metadata
    return Section(
        "dokumentsteuerung",
        "Dokumentsteuerung und Freigabe",
        [
            Paragraph(
                "Diese Angaben dokumentieren Erstellung, Prüfung und Freigabe des vorliegenden "
                "Stands. Nicht ausgefüllte Freigabefelder kennzeichnen einen noch offenen Prozess."
            ),
            Table(
                ["Version", "Stand", "Status", "Erstellt von", "Geprüft von", "Freigegeben von"],
                [
                    [
                        m.document_version,
                        m.created_at.date().isoformat(),
                        m.document_status,
                        m.created_by,
                        m.reviewer or "Offen",
                        m.approved_by or "Offen",
                    ]
                ],
                [0.7, 1, 1, 1.2, 1.2, 1.2],
            ),
            Table(
                ["Freigabedatum", "Projekt", "Standort", "Ansprechpartner"],
                [
                    [
                        str(m.approval_date or "Offen"),
                        m.project_name or "Nicht erfasst",
                        m.site or "Nicht erfasst",
                        m.contact or "Nicht erfasst",
                    ]
                ],
            ),
        ],
    )


def capacity_and_resilience(snapshot: Snapshot) -> Section:
    rows: list[list[str]] = []
    for cluster in snapshot.clusters:
        disks = [disk for host in cluster.hosts for disk in host.disks]
        unhealthy = [disk for disk in disks if disk.is_unhealthy is True or disk.is_online is False]
        capacity = [pool.capacity_bytes for pool in cluster.storage_pools]
        used = [pool.used_bytes for pool in cluster.storage_pools]
        capacity_known = bool(capacity) and all(value is not None for value in capacity + used)
        total = sum(value or 0 for value in capacity)
        occupied = sum(value or 0 for value in used)
        utilization = (
            f"{bytes_to_gib(occupied)} / {bytes_to_gib(total)} ({occupied / total:.1%})"
            if capacity_known and total > 0 and occupied <= total
            else "Nicht vollständig gemeldet"
        )
        observations: list[str] = []
        if cluster.redundancy_factor is None:
            observations.append("RF nicht gemeldet")
        if unhealthy:
            observations.append(f"{len(unhealthy)} Disk(s) auffällig")
        if not capacity_known:
            observations.append("Kapazitätsbewertung offen")
        if not observations:
            observations.append("Keine Auffälligkeit in den auswertbaren Feldern")
        rows.append(
            [
                cluster.name,
                str(len(cluster.hosts)),
                str(cluster.redundancy_factor or "Unbekannt"),
                f"{len(disks)} / {len(unhealthy)} auffällig",
                utilization,
                "; ".join(observations),
            ]
        )
    return Section(
        "kapazitaet-resilienz",
        "Kapazität und Resilienz",
        [
            Paragraph(
                "Die Übersicht verdichtet gemeldete Inventar- und Kapazitätswerte. Sie ersetzt "
                "keine Sizing- oder Failure-Domain-Analyse; fehlende Werte bleiben offen."
            ),
            Table(
                [
                    "Cluster",
                    "Hosts",
                    "RF",
                    "Disks / auffällig",
                    "Pool belegt / gesamt",
                    "Bewertung",
                ],
                rows,
                [1.2, 0.5, 0.5, 1, 1.6, 2],
            ),
        ],
    )


def operations_runbook(snapshot: Snapshot) -> Section:
    m = snapshot.metadata
    endpoints: list[list[str]] = []
    for pc in snapshot.prism_centrals:
        endpoints.append(["Prism Central", pc.name, ", ".join(pc.ip_addresses) or "Nicht erfasst"])
    for cluster in snapshot.clusters:
        endpoints.append(["Prism Element", cluster.name, cluster.virtual_ip or "Nicht erfasst"])
        endpoints.extend(
            ["CVM", f"{cluster.name} / {host.name}", host.cvm_ip or "Nicht erfasst"]
            for host in cluster.hosts
        )
        endpoints.extend(
            ["BMC/IPMI", f"{cluster.name} / {host.name}", host.ipmi_ip or "Nicht erfasst"]
            for host in cluster.hosts
        )
    procedures = [
        ["Wartungsfenster", m.maintenance_window or "Manuell ergänzen", "Organisation"],
        ["Eskalation", m.escalation_contact or m.contact or "Manuell ergänzen", "Organisation"],
        ["Startverfahren", m.startup_procedure or "Manuell ergänzen", "Betrieb"],
        ["Shutdown-Verfahren", m.shutdown_procedure or "Manuell ergänzen", "Betrieb"],
        ["Backup-Prüfung", m.backup_validation_notes or "Manuell ergänzen", "Datensicherung"],
        ["Zertifikate", m.certificate_notes or "Manuell ergänzen", "Security"],
    ]
    blocks: list[Heading | Paragraph | ImageBlock | Table] = [
        Paragraph(
            "Das Betriebshandbuch bündelt automatisch erfasste Zugangspunkte und manuell "
            "bestätigte Betriebsverfahren. Zugangsdaten werden nicht im Snapshot gespeichert."
        ),
        Heading("Zugangspunkte"),
        Table(["Funktion", "System", "Adresse"], endpoints, [1, 1.8, 1.4]),
        Heading("Betriebsverfahren"),
        Table(
            ["Vorgang", "Verfahren oder Angabe", "Verantwortungsbereich"], procedures, [1, 3, 1.2]
        ),
    ]
    if m.operational_notes:
        blocks += [Heading("Weitere Betriebshinweise"), Paragraph(m.operational_notes)]
    return Section("betriebshandbuch", "Betriebshandbuch", blocks)


def action_items(snapshot: Snapshot, checks: list[list[str]]) -> list[dict[str, str]]:
    priority = {"Prüfen": "P1", "Daten ergänzen": "P2", "Planen": "P2"}
    items = [
        {"priority": priority.get(row[0], "P3"), "area": row[1],
         "finding": row[2], "recommendation": _recommended_action(row[2])}
        for row in checks
    ]
    manual = [
        ("Wartungsfenster", snapshot.metadata.maintenance_window),
        ("Eskalationskontakt", snapshot.metadata.escalation_contact),
        ("Startverfahren", snapshot.metadata.startup_procedure),
        ("Shutdown-Verfahren", snapshot.metadata.shutdown_procedure),
        ("Backup-Prüfung", snapshot.metadata.backup_validation_notes),
        ("Zertifikatsübersicht", snapshot.metadata.certificate_notes),
    ]
    for label, value in manual:
        if not value:
            items.append({
                "priority": "P3", "area": "Betriebshandbuch",
                "finding": f"{label} ist nicht dokumentiert.",
                "recommendation": f"{label} mit dem Betrieb abstimmen und im Snapshot ergänzen.",
            })
    for item in items:
        identity = f"{item['area']}\0{item['finding']}"
        item["id"] = "M-" + sha256(identity.encode()).hexdigest()[:10].upper()
        tracking = snapshot.metadata.action_tracking.get(item["id"])
        item["owner"] = tracking.owner if tracking else ""
        item["status"] = tracking.status if tracking else "Offen"
    return items


def action_plan(snapshot: Snapshot, checks: list[list[str]]) -> Section:
    items = action_items(snapshot, checks)
    blocks: list[Heading | Paragraph | ImageBlock | Table] = [
        Paragraph(
            "Die Maßnahmen werden deterministisch aus dem Snapshot abgeleitet. Prioritäten sind "
            "Dokumentationsprioritäten und müssen im Betriebsprozess bestätigt werden."
        )
    ]
    if items:
        blocks.append(
            Table(
                ["ID", "Priorität", "Bereich", "Befund", "Empfohlene Maßnahme"],
                [[item["id"], item["priority"], item["area"], item["finding"],
                  item["recommendation"]]
                 for item in items],
                [0.8, 0.6, 1.1, 2.1, 2.2],
            )
        )
        blocks.append(
            Table(
                ["ID", "Verantwortlich", "Status"],
                [[item["id"], item["owner"] or "Nicht zugewiesen", item["status"]]
                 for item in items],
                [0.8, 2.2, 1],
            )
        )
    else:
        blocks.append(Paragraph("Keine offenen Maßnahmen aus den auswertbaren Feldern abgeleitet."))
    return Section("massnahmen", "Maßnahmenplan", blocks)


def evidence_summary(entries: list[Evidence]) -> Section:
    return Section(
        "datenqualitaet",
        "Datenqualität und Nachvollziehbarkeit",
        [
            Paragraph(
                "Die Tabelle weist pro Themenbereich Status, Quelle und Datenstand aus. Damit "
                "bleibt nachvollziehbar, welche Aussagen automatisch belegt oder noch offen sind."
            ),
            Table(
                ["Bereich", "Status", "Quelle", "Stand", "Einordnung"],
                [[e.label, e.status, e.source, e.timestamp, e.detail] for e in entries],
                [1.2, 1, 1.3, 1.5, 2.4],
            ),
        ],
    )


def _recommended_action(finding: str) -> str:
    text = finding.lower()
    if "lizenz" in text:
        return "Lizenzstatus und Laufzeit in Prism beziehungsweise im Supportportal prüfen."
    if "disk" in text:
        return "Diskzustand in Prism und Hardwarediagnose prüfen; Austausch bewerten."
    if "backup" in text:
        return "Backupziel aktivieren und einen erfolgreichen Sicherungslauf nachweisen."
    if "sammlungsfehler" in text:
        return "Collectorfehler beheben und anschließend einen neuen Snapshot erstellen."
    if "netzteil" in text or "psu" in text:
        return "Netzteilstatus über Prism, BMC oder NCC verifizieren."
    return "Befund fachlich prüfen, Entscheidung dokumentieren und Status aktualisieren."
