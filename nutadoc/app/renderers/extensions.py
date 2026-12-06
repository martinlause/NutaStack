"""Cluster profiles, inventory deviations and baseline comparison report chapters."""

from collections import defaultdict

from app.diff.compare import compare_snapshots
from app.models.snapshot import Snapshot
from app.renderers.insights import resource_rows
from app.renderers.report import Heading, Paragraph, Section, Table


def cluster_profiles(snapshot: Snapshot) -> Section:
    section = Section("cluster-steckbriefe", "Cluster Steckbriefe")
    resources = resource_rows(snapshot)
    for c, row in zip(snapshot.clusters, resources, strict=True):
        subnets = [s for s in snapshot.networking.subnets if s.cluster_uuid == c.uuid]
        hypervisors = sorted({h.hypervisor for h in c.hosts if h.hypervisor})
        section.blocks += [
            Heading(c.name),
            Table(
                ["Merkmal", "Erfasster Stand"],
                [
                    ["Hosts / CPU-Kerne / RAM", f"{row[1]} / {row[2]} / {row[3]}"],
                    ["AOS / Hypervisor", f"{row[4]} / {', '.join(hypervisors) or 'Unbekannt'}"],
                    [
                        "Redundanzfaktor",
                        str(c.redundancy_factor)
                        if c.redundancy_factor is not None
                        else "Unbekannt",
                    ],
                    ["Storage-Pools belegt / gesamt", row[5]],
                    ["Virtuelle IP", c.virtual_ip or "Unbekannt"],
                    [
                        "Gehostete Prism Central",
                        ", ".join(
                            pc.name
                            for pc in snapshot.prism_centrals
                            if pc.hosting_cluster_uuid == c.uuid
                        )
                        or "Keine Zuordnung erfasst",
                    ],
                    [
                        "DNS / NTP",
                        f"{', '.join(c.dns_servers) or 'Unbekannt'} / "
                        f"{', '.join(c.ntp_servers) or 'Unbekannt'}",
                    ],
                    [
                        "Netzwerke",
                        "\n".join(
                            f"{s.name} (VLAN {s.vlan_id if s.vlan_id is not None else 'unbekannt'})"
                            for s in subnets
                        )
                        or "Keine Zuordnung erfasst",
                    ],
                ],
                [1.3, 2.7],
            ),
            Paragraph(
                "Logische Zuordnung gemäß Snapshot. Physische Verkabelung und "
                "garantierte Ausfallreserve werden daraus nicht abgeleitet."
            ),
            Table(
                ["Host", "CVM IP", "Hypervisor IP"],
                [
                    [h.name, h.cvm_ip or "Unbekannt", h.hypervisor_ip or "Unbekannt"]
                    for h in c.hosts
                ],
                [1.4, 1, 1],
            ),
            Table(
                ["Storage-Pool", "Container"],
                [
                    [
                        p.name,
                        ", ".join(
                            x.name for x in c.storage_containers if x.storage_pool_uuid == p.uuid
                        )
                        or "Keine Zuordnung erfasst",
                    ]
                    for p in c.storage_pools
                ],
                [1, 2],
            ),
        ]
    if not snapshot.clusters:
        section.blocks.append(Paragraph("Keine Cluster erfasst; kein Steckbrief ableitbar."))
    return section


def deviations(snapshot: Snapshot) -> Section:
    rows: list[list[str]] = []
    for c in snapshot.clusters:
        # Compare like hardware models only; differing models can require different firmware.
        for field, label in [
            ("bios_version", "BIOS"),
            ("bmc_version", "BMC"),
            ("hba_version", "HBA"),
            ("hypervisor", "Hypervisor"),
        ]:
            groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
            for h in c.hosts:
                version = getattr(h, field)
                model_field = field.replace("_version", "_model")
                model = getattr(h, model_field, None) if field != "hypervisor" else "Hypervisor"
                if version:
                    groups[model or h.model or "Modell unbekannt"].append((h.name, version))
            for model, values in groups.items():
                if len({v for _, v in values}) > 1:
                    rows.append(
                        [
                            c.name,
                            f"{label} / {model}",
                            "; ".join(f"{name}: {v}" for name, v in values),
                            "Unterschiedliche Stände prüfen",
                        ]
                    )
        for h in c.hosts:
            for d in h.disks:
                if (
                    d.firmware_version
                    and d.target_firmware_version
                    and d.firmware_version != d.target_firmware_version
                ):
                    rows.append(
                        [
                            c.name,
                            f"{h.name} / {d.serial or d.uuid}",
                            f"{d.firmware_version} → {d.target_firmware_version}",
                            "Abweichung von gemeldeter Ziel-Firmware",
                        ]
                    )
    for x in snapshot.software_inventory:
        if x.inventory_failed is True:
            rows.append(
                [
                    x.cluster_uuid or "PC / nicht zugeordnet",
                    x.product,
                    x.location_uuid or x.uuid,
                    "Inventarisierung fehlgeschlagen",
                ]
            )
        elif x.version and x.target_version and x.version != x.target_version:
            rows.append(
                [
                    x.cluster_uuid or "PC / nicht zugeordnet",
                    x.product,
                    f"{x.version} → {x.target_version}",
                    "Abweichung von gemeldeter Zielversion",
                ]
            )
    section = Section(
        "versionsabweichungen",
        "Software und Firmware Abweichungen",
        [
            Paragraph(
                "Unterschiede sind Prüfhinweise. Zielversionen stammen aus dem Snapshot; "
                "sie sind keine bestätigte Upgradeempfehlung. Fehlende Stände bleiben unbewertet."
            ),
        ],
    )
    if rows:
        section.blocks.append(
            Table(["Bereich", "Komponente", "Stände", "Prüfhinweis"], rows, [1, 1.4, 2, 1.4])
        )
    else:
        section.blocks.append(Paragraph("Keine Abweichungen in den auswertbaren Versionsfeldern."))
    return section


def baseline_section(
    before: Snapshot, after: Snapshot, *, extra_ignored_fields: tuple[str, ...] = ()
) -> Section:
    diff = compare_snapshots(before, after, extra_ignored_fields=extra_ignored_fields)
    section = Section(
        "aenderungen",
        "Änderungen seit Übergabe",
        [
            Paragraph(
                f"Ausgangsstand: {diff.from_customer}, {diff.from_created_at}. "
                f"Aktueller Stand: {diff.to_customer}, {diff.to_created_at}."
            ),
            Paragraph(
                "Verglichen werden die Inhalte beider Snapshots. Ein nur einseitig erfasstes "
                "Objekt ist kein Nachweis einer Installation oder Löschung. "
                "Erfassungsumfang und Teilfehler müssen bei der Bewertung berücksichtigt werden."
            ),
        ],
    )
    if before.metadata.customer_name != after.metadata.customer_name:
        section.blocks.append(
            Paragraph("Hinweis: Die Kundennamen der beiden Snapshots unterscheiden sich.")
        )
    if before.metadata.created_at > after.metadata.created_at:
        section.blocks.append(
            Paragraph("Hinweis: Der Ausgangssnapshot ist neuer als der aktuelle Snapshot.")
        )
    if before.collection_errors or after.collection_errors:
        section.blocks.append(
            Paragraph(
                "Mindestens eine Sammlung enthält Fehler; Unterschiede können "
                "durch fehlende Daten entstanden sein."
            )
        )
    labels = {
        "added": "Nur im aktuellen Stand",
        "removed": "Nur im Ausgangsstand",
        "changed": "Geändert",
    }
    rows = []
    for e in diff.entities:
        if e.changes:
            rows.extend(
                [
                    [
                        f"{e.entity_type} / {e.label}",
                        change.field,
                        str(change.before) if change.before is not None else "Unbekannt",
                        str(change.after) if change.after is not None else "Unbekannt",
                    ]
                    for change in e.changes
                ]
            )
        else:
            rows.append(
                [
                    f"{e.entity_type} / {e.label}",
                    labels[e.status],
                    "Vorhanden" if e.status == "removed" else "Nicht erfasst",
                    "Vorhanden" if e.status == "added" else "Nicht erfasst",
                ]
            )
    if rows:
        section.blocks.append(
            Table(["Objekt", "Feld / Status", "Vorher", "Nachher"], rows, [1.6, 1, 1.5, 1.5])
        )
    else:
        section.blocks.append(
            Paragraph("Keine Änderungen in den verglichenen Feldern festgestellt.")
        )
    section.blocks.append(Paragraph("Ignorierte Felder: " + ", ".join(diff.ignored_fields)))
    return section
