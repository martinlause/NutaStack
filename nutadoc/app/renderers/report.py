"""One As Built content model for Word, HTML preview and Markdown.

The chapter order follows the supplied Nutanix Cluster As Built reference.
Only snapshot values are reported; absent data is never described as disabled.
"""

from __future__ import annotations

from app.hardware import ordered_inventory, model_vendor

from collections import defaultdict
from dataclasses import dataclass, field

from app.hardware import expected_power_supply_slots
from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.nutaflow.diagram import (
    FlowEdge,
    render_flow_diagrams,
    render_hardware_diagram,
)
from app.renderers.common import bool_de, bytes_to_gib, group_chapters, join_or_dash
from app.renderers.i18n import localize_sections, tr
from app.renderers.infrastructure import inventory_tables
from app.renderers.insights import evidence, findings, resource_rows, software_rows
from app.renderers.operational import operational_findings
from app.renderers.physical_topology import (
    render_cabling_overviews,
    render_dr_topology,
    render_node_port_layout,
    render_physical_topology,
    render_site_rack_overview,
)
from app.renderers.schematics import architecture_pages, network_pages
from app.renderers.storage_diagram import render_storage_overviews


@dataclass
class Heading:
    text: str
    level: int = 2


@dataclass
class Paragraph:
    text: str


@dataclass
class ImageBlock:
    title: str
    png_base64: str
    width: int
    height: int


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]
    weights: list[float] = field(default_factory=list)


@dataclass
class Section:
    id: str
    title: str
    blocks: list[Heading | Paragraph | ImageBlock | Table] = field(default_factory=list)


def _rule_images(name: str, edges: list[FlowEdge], language: str) -> list[ImageBlock]:
    return [
        ImageBlock(image.title, image.png_base64, image.width, image.height)
        for image in render_flow_diagrams(name, edges, language=language)
    ]


def value(v: object) -> str:
    return "Nicht erfasst" if v is None or v == "" else str(v)


def prism_value(v: object) -> str:
    """Optional inventory value queried successfully but omitted by Prism."""
    return "Von Prism nicht gemeldet" if v is None or v == "" else str(v)


def _remove_empty_subsections(section: Section) -> None:
    """Drop empty detail tables and their direct heading instead of repeating empty notices."""
    compacted: list[Heading | Paragraph | ImageBlock | Table] = []
    for block in section.blocks:
        if isinstance(block, Table) and not block.rows:
            if compacted and isinstance(compacted[-1], Heading):
                compacted.pop()
            continue
        compacted.append(block)
    section.blocks = compacted


def coverage(snapshot: Snapshot) -> list[dict[str, str | int]]:
    nf = snapshot.nutaflow
    return [
        {"label": "Cluster", "count": len(snapshot.clusters)},
        {"label": "Hosts", "count": sum(len(c.hosts) for c in snapshot.clusters)},
        {"label": "Disks", "count": sum(len(h.disks) for c in snapshot.clusters for h in c.hosts)},
        {"label": "Netzwerke", "count": len(snapshot.networking.subnets)},
        {"label": "Firewallregeln", "count": len(nf.firewall_matrix) if nf else 0},
        {
            "label": "Flow-Regeln",
            "count": sum(len(p.rules) for p in snapshot.security_policies)
            + (len(nf.flow_rules) if nf else 0),
        },
        {"label": "Files-Shares", "count": sum(len(f.shares) for f in snapshot.file_servers)},
    ]


def build_report(
    snapshot: Snapshot,
    *,
    baseline: Snapshot | None = None,
    options: ReportOptions | None = None,
) -> list[Section]:
    snapshot = ordered_inventory(snapshot)
    options = options or ReportOptions()
    m = snapshot.metadata
    evidence_rows = evidence(snapshot)
    checks = findings(snapshot)
    clusters = {c.uuid: c.name for c in snapshot.clusters}
    subnets = {s.uuid: s.name for s in snapshot.networking.subnets}

    def cluster_name(uid: str | None) -> str:
        return clusters.get(uid or "", uid or "Nicht zugeordnet")

    overview = Section(
        "umgebung",
        "Umgebung und Installation",
        [
            Paragraph(
                f"Diese As Built Dokumentation beschreibt die erfasste Nutanix-Umgebung von "
                f"{m.customer_name} zum {m.created_at.strftime('%d.%m.%Y')}. "
                "Sie dient als Grundlage für Betrieb, Übergabe und spätere "
                "Konfigurationsvergleiche. "
                "Der Erfassungsstand und offene Punkte sind am Ende des Dokuments aufgeführt."
            ),
            Heading("Dokumentinformationen"),
            Table(
                ["Merkmal", "Stand"],
                [
                    ["Kunde", m.customer_name],
                    ["Projekt", value(m.project_name)],
                    ["Dokumentversion", m.document_version],
                    ["Status", m.document_status],
                    ["Erstellt von", m.created_by],
                    ["Erfassung", m.created_at.isoformat()],
                    ["Prism Central", m.pc_version],
                    ["NutaDoc", value(m.nutadoc_version)],
                ],
                [1, 3],
            ),
            Heading("Installationsort und Ansprechpartner"),
            Table(
                ["Merkmal", "Angabe"],
                [["Standort", value(m.site)], ["Ansprechpartner", value(m.contact)]],
                [1, 3],
            ),
            Heading("Übersicht der Umgebung"),
            Table(
                [str(c["label"]) for c in coverage(snapshot)],
                [[str(c["count"]) for c in coverage(snapshot)]],
            ),
            Heading("Rack und Verkabelung"),
            Paragraph(m.rack_details or "Rack-Zuordnung wurde nicht dokumentiert."),
            Paragraph(m.cabling_notes or "Physische Verkabelung wurde nicht dokumentiert."),
        ],
    )
    if m.installation_notes:
        overview.blocks += [Heading("Installationshinweise"), Paragraph(m.installation_notes)]
    for index, architecture in enumerate(architecture_pages(snapshot, language=options.language)):
        if index == 0:
            overview.blocks.append(Heading("Plattformarchitektur"))
        overview.blocks += [
            ImageBlock(
                title=architecture.title,
                png_base64=architecture.png_base64,
                width=architecture.width,
                height=architecture.height,
            ),
        ]
    site_rack_overview = (
        render_site_rack_overview(snapshot, language=options.language)
        if options.include_topology
        else None
    )
    if site_rack_overview:
        overview.blocks.append(
            ImageBlock(
                title=site_rack_overview.title,
                png_base64=site_rack_overview.png_base64,
                width=site_rack_overview.width,
                height=site_rack_overview.height,
            )
        )
    resources = resource_rows(snapshot)
    summary = Section(
        "zusammenfassung",
        "Zusammenfassung",
        [
            Paragraph(
                f"Erfasster Stand für {m.customer_name} am {m.created_at.strftime('%d.%m.%Y')}. "
                f"{len(snapshot.clusters)} Cluster, "
                f"{sum(len(c.hosts) for c in snapshot.clusters)} Hosts und "
                f"{len(snapshot.networking.subnets)} Netzwerke im Snapshot. "
                "Die folgenden Werte gelten für das erfasste Inventar; bei Teilfehlern "
                "können Systeme fehlen."
            ),
            Paragraph(
                f"Prism Central: {m.pc_version or 'Unbekannt'}. "
                "Lizenzfristen beziehen sich auf das Erfassungsdatum, nicht auf das Exportdatum."
            ),
            Heading("Ressourcen und Software"),
            Table(
                ["Cluster", "Hosts", "Kerne", "RAM", "AOS", "Pool belegt / gesamt"],
                resources[:5],
                [1.3, 0.5, 0.6, 1, 0.8, 2],
            ),
            Paragraph(
                "Poolkapazitäten sind gemeldete Werte, keine garantierte nutzbare Kapazität. "
                "Fehlende Kapazitätswerte werden nicht als null gerechnet."
            ),
            Heading("Prüfbedarf"),
        ],
    )
    if len(resources) > 5:
        summary.blocks.append(
            Paragraph(
                f"Die Übersicht zeigt 5 von {len(resources)} Clustern; Details in den Fachkapiteln."
            )
        )
    if checks:
        summary.blocks.append(Table(["Priorität", "Bereich", "Befund"], checks[:5], [0.8, 1.5, 3]))
        if len(checks) > 5:
            summary.blocks.append(
                Paragraph(
                    f"{len(checks)} Hinweise insgesamt; vollständige Liste unter Erfassungsstand."
                )
            )
    else:
        summary.blocks.append(
            Paragraph(
                "Keine Auffälligkeiten in den auswertbaren Lizenz-, Disk- und PC-Backupfeldern. "
                "Fehlende Werte sind nicht bewertet; dies ist kein Nachweis "
                "eines fehlerfreien Betriebs."
            )
        )
    uncertain = sum(
        e.status != "Erfasst" and e.status != "Erfasst, keine Einträge" for e in evidence_rows
    )
    confirmed = len(evidence_rows) - uncertain
    partial = sum(
        e.status in {"Teilweise erfasst", "Nicht vollständig erfasst", "Abfrage fehlgeschlagen"}
        for e in evidence_rows
    )
    summary.blocks[2:2] = [
        Heading("Dokumentationsstatus"),
        Table(
            ["Bestätigt erfasst", "Offen oder unbekannt", "Teilfehler", "Prüfhinweise"],
            [[str(confirmed), str(uncertain), str(partial), str(len(checks))]],
        ),
        Paragraph(
            "Die Kennzahlen bewerten die Dokumentationsabdeckung des Snapshots. "
            "Sie sind keine Aussage über den technischen Zustand der Plattform."
        ),
    ]
    summary.blocks.append(
        Paragraph(
            f"Erfassungsstand: {uncertain} von {len(evidence_rows)} Bereichen ohne bestätigte "
            "fehlerfreie Sammlung (einschließlich nicht abgefragter Bereiche und Importe). "
            "Details und Quellen stehen im jeweiligen Kapitel und am Dokumentende."
        )
    )
    if not snapshot.clusters:
        summary.blocks.append(
            Paragraph("Keine Daten. Im Snapshot sind keine Cluster oder Hosts enthalten.")
        )
    from app.renderers.enhancements import (
        action_plan,
        capacity_and_resilience,
        document_control,
        evidence_summary,
        operations_runbook,
    )
    from app.renderers.extensions import baseline_section, cluster_profiles, deviations

    sections = [
        summary,
        document_control(snapshot),
        overview,
        cluster_profiles(snapshot),
        capacity_and_resilience(snapshot),
        deviations(snapshot),
        action_plan(snapshot, checks),
        operations_runbook(snapshot),
    ]
    if options.operational.enabled_rules:
        operational_rows = [
            finding.row(options.language)
            for finding in operational_findings(snapshot, options.operational)
        ]
        operational_section = Section(
                "betriebspruefungen",
                tr(
                    options.language, "Betriebsprüfungen", "Operational checks",
                    "Comprobaciones operativas",
                ),
                [
                    Paragraph(
                        tr(
                            options.language,
                            "Die Prüfungen bewerten nur ausdrücklich erfasste Konfigurationswerte. "
                            "Bestanden bestätigt die jeweilige Teilregel, "
                            "nicht den fehlerfreien Betrieb.",
                            "Checks evaluate only explicitly collected configuration values. "
                            "Passed confirms the specific rule, not error-free operation.",
                            "Las comprobaciones evalúan solo valores de configuración recopilados. "
                            "Aprobado confirma la regla concreta, no una operación sin errores.",
                        )
                    ),
                    Table(
                        [
                            tr(options.language, "Prüfung", "Check", "Comprobación"),
                            tr(options.language, "Ziel", "Target", "Objetivo"),
                            tr(options.language, "Bewertung", "Result", "Resultado"),
                            tr(options.language, "Schweregrad", "Severity", "Gravedad"),
                        ],
                        [row[:4] for row in operational_rows],
                        [1.5, 1.5, 1, 0.9],
                    ),
                ],
        )
        detail_labels = [
            tr(options.language, "Evidenz", "Evidence", "Evidencia"),
            tr(options.language, "API-Quelle", "API source", "Fuente API"),
            tr(options.language, "Prüfzeitpunkt", "Checked at", "Fecha de comprobación"),
            tr(options.language, "Empfehlung", "Recommendation", "Recomendación"),
        ]
        for row in operational_rows:
            operational_section.blocks.extend(
                [
                    Heading(f"{row[0]}: {row[1]}", 3),
                    Table(
                        [
                            tr(options.language, "Feld", "Field", "Campo"),
                            tr(options.language, "Wert", "Value", "Valor"),
                        ],
                        [
                            [field, value]
                            for field, value in zip(detail_labels, row[4:], strict=True)
                        ],
                        [1, 3],
                    ),
                ]
            )
        sections.append(operational_section)
    if baseline is not None:
        sections.insert(
            1,
            baseline_section(
                baseline, snapshot, extra_ignored_fields=tuple(options.drift_ignored_fields), hidden_changes=options.hidden_changes
            ),
        )

    prism_central = Section("prism-central", "Prism Central")
    for pc in snapshot.prism_centrals:
        prism_central.blocks += [
            Heading(pc.name),
            Table(
                ["Merkmal", "Wert"],
                [
                    ["UUID", pc.uuid],
                    ["Version", value(pc.version)],
                    ["Größe", value(pc.size)],
                    ["Erstellt", value(pc.created_at)],
                    [
                        "Umgebung",
                        " / ".join(
                            filter(
                                None, [pc.environment_type, pc.provider_type, pc.provisioning_type]
                            )
                        )
                        or "Nicht erfasst",
                    ],
                    ["Hosting-Cluster", cluster_name(pc.hosting_cluster_uuid)],
                    [
                        "Bei Hosting-Cluster registriert",
                        bool_de(pc.is_registered_with_hosting_cluster),
                    ],
                    ["Prism-Central-HA", bool_de(pc.high_availability_enabled)],
                    ["Prism-Central-Nodes", str(len(pc.node_uuids))],
                ],
                [1.5, 3],
            ),
            Heading("Ressourcen", 3),
            Table(
                ["vCPU", "RAM", "Datendisk", "Container UUIDs"],
                [
                    [
                        value(pc.vcpus),
                        bytes_to_gib(pc.memory_bytes),
                        bytes_to_gib(pc.data_disk_size_bytes),
                        join_or_dash(pc.container_uuids),
                    ]
                ],
                [0.6, 1, 1, 2.5],
            ),
            Heading("Netzwerk", 3),
            Table(
                ["IP-Adressen", "Gateway", "Subnetzmaske", "DNS", "NTP"],
                [
                    [
                        join_or_dash(pc.ip_addresses),
                        value(pc.default_gateway),
                        value(pc.subnet_mask),
                        join_or_dash(pc.dns_servers),
                        join_or_dash(pc.ntp_servers),
                    ]
                ],
                [1.2, 1, 1, 1.2, 1.6],
            ),
            Heading("Backup", 3),
            Table(
                ["Zieltyp", "Ziel", "Letzte Synchronisierung", "Pausiert"],
                [
                    [
                        target.target_type,
                        target.target_name or target.target_uuid or target.uuid,
                        value(target.last_sync_time),
                        bool_de(target.is_paused),
                    ]
                    for target in pc.backup_targets
                ],
                [1, 1.8, 1.8, 0.8],
            ),
        ]
    if not snapshot.prism_centrals:
        prism_central.blocks.append(Paragraph("Keine Prism-Central-Konfiguration erfasst."))
    sections.append(prism_central)

    software = Section("software", "Softwarestände")
    software.blocks.append(
        Paragraph(
            "Als Zeitpunkt wird der von LCM gemeldete Wert 'lastUpdatedTime' verwendet. "
            "Er bezeichnet die letzte Installation oder Aktualisierung der Komponente "
            "und nicht zwingend deren ursprüngliche Erstinstallation."
        )
    )
    cluster_ids = set(clusters)
    software_groups = [
        (
            "Prism Central",
            [
                c
                for c in snapshot.software_inventory
                if not c.cluster_uuid or c.cluster_uuid not in cluster_ids
            ],
        )
    ]
    software_groups.extend(
        (name, [c for c in snapshot.software_inventory if c.cluster_uuid == uid])
        for uid, name in clusters.items()
    )
    for group_name, components in software_groups:
        software.blocks.append(Heading(group_name, 3))
        software.blocks.append(
            Table(
                [
                    "Produkt",
                    "Modell",
                    "Installierte Version",
                    "Zielversion",
                    "Anzahl / Standorte",
                    "Zuletzt installiert / aktualisiert",
                ],
                software_rows(components, snapshot),
                [1.25, 1.35, 1, 1, 1.45, 1.2],
            )
        )
        if not components:
            software.blocks.append(
                Paragraph("Für diesen Bereich wurden keine LCM-Software-Entities gemeldet.")
            )
    if not snapshot.software_inventory:
        software.blocks.append(Paragraph("Keine LCM-Softwarestände erfasst."))
    sections.append(software)

    categories = Section("categories", "Prism Kategorien")
    categories.blocks += [
        Paragraph(
            f"Erfasst wurden {len(snapshot.categories)} Kategorie-Werte einschließlich "
            "System- und benutzerdefinierter Kategorien."
        ),
        Table(
            ["Schlüssel", "Wert", "Typ", "Beschreibung", "Projektfreigabe"],
            [
                [
                    c.key,
                    c.value,
                    value(c.category_type),
                    value(c.description),
                    bool_de(c.shared_with_all_projects),
                ]
                for c in sorted(snapshot.categories, key=lambda x: (x.key, x.value))
            ],
            [1.2, 1.6, 0.8, 2, 0.8],
        ),
    ]
    sections.append(categories)
    for i, group in enumerate(group_chapters(snapshot)):
        section = Section(f"text-{i}", group.chapter)
        for block in group.blocks:
            if block.title:
                section.blocks.append(Heading(block.title))
            section.blocks.append(Paragraph(block.content_markdown))
        sections.append(section)

    hardware = Section("hosts", "Anhang Hardwareinventar")
    hardware_diagram = render_hardware_diagram(snapshot.clusters, language=options.language)
    if hardware_diagram:
        hardware.blocks += [
            Paragraph(
                "Architekturübersicht aus den erfassten Cluster- und Node-Daten. "
                "Netzwerkpfade und Rack-Positionen werden nur dargestellt, wenn sie im "
                "Snapshot vorliegen."
            ),
            ImageBlock(
                title=hardware_diagram.title,
                png_base64=hardware_diagram.png_base64,
                width=hardware_diagram.width,
                height=hardware_diagram.height,
            ),
        ]
    for c in snapshot.clusters:
        b = hardware.blocks
        host_groups: dict[tuple[str, str, str, str, str], int] = defaultdict(int)
        for host in c.hosts:
            host_groups[
                (
                    value(host.model),
                    value(host.hypervisor),
                    value(host.cpu_model),
                    value(host.cpu_cores),
                    bytes_to_gib(host.memory_bytes),
                )
            ] += 1
        b += [
            Heading(c.name),
            Heading("Hardware", 3),
            Table(
                ["Host", "Hersteller", "Modell", "Node S/N", "Block S/N", "Position"],
                [[h.name, h.hardware_vendor or (f"{model_vendor(h)} *" if model_vendor(h) else "—"),
                  value(h.model), value(h.node_serial), value(h.serial), value(h.node_position)]
                 for h in c.hosts],
                [1.35, 1.15, 1.45, 1.25, 1.25, 0.75],
            ),
            *([Paragraph("* " + tr(options.language, "Hersteller aus Modellreihe abgeleitet",
                                    "Manufacturer inferred from model family",
                                    "Fabricante deducido de la familia del modelo"))]
              if any(model_vendor(h) for h in c.hosts) else []),
            Heading("Hostadressen und Hypervisor", 3),
            Table(
                ["Host", "Hypervisor IP", "CVM IP", "IPMI IP"],
                [
                    [h.name, value(h.hypervisor_ip), value(h.cvm_ip), value(h.ipmi_ip)]
                    for h in c.hosts
                ],
            ),
            Table(
                ["Host", "Secure Boot", "Datenquelle", "Erfasst am"],
                [
                    [
                        h.name,
                        bool_de(h.secure_boot_enabled),
                        (
                            f"{h.secure_boot_source.namespace} {h.secure_boot_source.api_version}"
                            if h.secure_boot_source else "Nicht verfügbar"
                        ),
                        (
                            h.secure_boot_source.collected_at.isoformat()
                            if h.secure_boot_source else "Nicht verfügbar"
                        ),
                    ]
                    for h in c.hosts
                ],
                [1.4, 0.9, 1.4, 1.5],
            ),
            Table(
                ["Modell", "Hypervisor", "CPU Modell", "Kerne", "RAM", "Anzahl"],
                [[*group, str(count)] for group, count in sorted(host_groups.items())],
                [1.5, 1, 2, 0.6, 0.8, 0.6],
            ),
            Heading("Host GPUs", 3),
            Table(
                ["Host", "GPU", "Modus", "Status", "Datenquelle"],
                [
                    [h.name, value(gpu.name), value(gpu.mode), value(gpu.status),
                     f"{gpu.source.namespace} {gpu.source.api_version}"]
                    for h in c.hosts for gpu in h.gpus or []
                ] + [
                    [h.name, "Nicht gemeldet" if h.gpus is None else "Keine GPU gemeldet",
                     "–", "–", "–"]
                    for h in c.hosts if not h.gpus
                ],
                [1.2, 1.8, 1.3, 1.1, 1.3],
            ),
            Heading("Netzteile", 3),
            Table(
                ["Host", "Position", "Modell", "Seriennummer", "Firmware", "Status"],
                [
                    [
                        h.name,
                        value(psu.position),
                        value(psu.model),
                        value(psu.serial),
                        value(psu.firmware_version),
                        value(psu.status),
                    ]
                    for h in c.hosts
                    for psu in h.power_supplies
                ]
                + [
                    [
                        h.name,
                        f"Slot {slot}" if expected_power_supply_slots(h) else "nicht gemeldet",
                        "Chassis-Slot" if expected_power_supply_slots(h) else "–",
                        "–",
                        "–",
                        "nicht von Prism gemeldet",
                    ]
                    for h in c.hosts
                    if not h.power_supplies
                    for slot in range(1, max(1, expected_power_supply_slots(h)) + 1)
                ],
                [1.2, 0.6, 1.4, 1.4, 1, 0.9],
            ),
            Heading("CPU und Arbeitsspeicher", 3),
            Table(
                ["Host", "CPU Modell", "Sockel", "Kerne gesamt", "RAM"],
                [
                    [
                        h.name,
                        value(h.cpu_model),
                        value(h.cpu_sockets),
                        value(h.cpu_cores),
                        bytes_to_gib(h.memory_bytes),
                    ]
                    for h in c.hosts
                ],
                [1.4, 2.7, 0.7, 1, 1.1],
            ),
            Heading("BIOS BMC und HBA", 3),
        ]
        for h in c.hosts:
            b += [
                Paragraph(h.name),
                Table(
                    ["Komponente", "Modell", "Version"],
                    [
                        ["BIOS", prism_value(h.bios_model), prism_value(h.bios_version)],
                        ["BMC", prism_value(h.bmc_model), prism_value(h.bmc_version)],
                        ["HBA", prism_value(h.hba_model), prism_value(h.hba_version)],
                    ],
                    [1, 2, 1.2],
                ),
            ]
    if not snapshot.clusters:
        hardware.blocks.append(
            Paragraph("Keine Daten. Es wurden keine Cluster oder Hosts erfasst.")
        )
    sections.append(hardware)

    config = Section("cluster", "Nutanix Clusterkonfiguration")
    for c in snapshot.clusters:
        config.blocks += [
            Heading(c.name),
            Table(
                ["Einstellung", "Wert"],
                [
                    ["Cluster UUID", c.uuid],
                    ["Virtuelle IP", value(c.virtual_ip)],
                    ["AOS Version", value(c.aos_version)],
                    ["Redundanzfaktor", value(c.redundancy_factor)],
                    ["DNS Server", join_or_dash(c.dns_servers)],
                    ["NTP Server", join_or_dash(c.ntp_servers)],
                ],
                [1, 3],
            ),
            Heading("Controller VMs", 3),
            Table(
                ["CVM", "IP Adressen", "Hypervisor", "vCPU", "RAM"],
                [
                    [
                        cvm.name,
                        join_or_dash(cvm.ip_addresses),
                        value(cvm.hypervisor_type),
                        value(cvm.vcpus),
                        bytes_to_gib(cvm.memory_bytes),
                    ]
                    for cvm in c.cvms
                ],
                [2.2, 1.2, 0.8, 0.55, 0.8],
            ),
        ]
    sections.append(config)
    network = Section(
        "netzwerk",
        "Netzwerk",
        [
            Heading("Virtuelle Switches"),
            Table(
                ["Switch", "Cluster", "Bond Modus", "Uplinks"],
                [
                    [
                        v.name,
                        cluster_name(v.cluster_uuid),
                        value(v.bond_mode),
                        join_or_dash(v.uplinks),
                    ]
                    for v in snapshot.networking.virtual_switches
                ],
            ),
            Heading("Netzwerke und VLANs"),
            Table(
                ["Netzwerk", "Cluster", "Typ und VLAN", "Subnetz", "Gateway"],
                [
                    [
                        s.name,
                        cluster_name(s.cluster_uuid),
                        f"{value(s.subnet_type)} / {value(s.vlan_id)}",
                        value(s.ip_prefix),
                        value(s.gateway_ip),
                    ]
                    for s in snapshot.networking.subnets
                ],
            ),
        ],
    )
    ipam_subnets = [
        s
        for s in snapshot.networking.subnets
        if s.ip_pools
        or s.dhcp_server_ip
        or s.domain_name_servers
        or s.domain_name
        or s.search_domains
        or s.ntp_servers
        or s.tftp_server_name
        or s.boot_file_name
    ]
    if ipam_subnets:
        network.blocks += [
            Heading("Nutanix IPAM und DHCP", 3),
            Table(
                ["Netzwerk", "IP Pools", "DHCP Server", "DNS und Domain"],
                [
                    [
                        f"{s.name}\nVLAN {value(s.vlan_id)}",
                        join_or_dash([f"{pool.start_ip} – {pool.end_ip}" for pool in s.ip_pools]),
                        value(s.dhcp_server_ip),
                        "\n".join(
                            part
                            for part in (
                                join_or_dash(s.domain_name_servers),
                                s.domain_name or "",
                                ", ".join(s.search_domains),
                            )
                            if part and part != "–"
                        )
                        or "–",
                    ]
                    for s in ipam_subnets
                ],
                [1.2, 1.6, 1, 1.8],
            ),
            Table(
                ["Netzwerk", "NTP", "TFTP Server", "Bootdatei"],
                [
                    [
                        s.name,
                        join_or_dash(s.ntp_servers),
                        value(s.tftp_server_name),
                        value(s.boot_file_name),
                    ]
                    for s in ipam_subnets
                ],
                [1.2, 1.8, 1.4, 1.4],
            ),
        ]
    network.blocks += [
        Heading("VPCs"),
        Table(
            ["VPC", "Externe Netzwerke"],
            [
                [
                    v.name,
                    join_or_dash([subnets.get(uid, uid) for uid in v.external_subnet_uuids]),
                ]
                for v in snapshot.networking.vpcs
            ],
            [1, 3],
        ),
    ]
    sections.append(network)
    storage = Section("storage", "Storage Konfiguration")
    disk_inventory = Section("disk-inventar", "Anhang Diskinventar")
    for c in snapshot.clusters:
        storage.blocks += [
            Heading(c.name),
            Heading("Storage Pools", 3),
            Table(
                ["Pool", "Kapazität", "Belegt", "Disks", "UUID"],
                [
                    [
                        p.name,
                        bytes_to_gib(p.capacity_bytes),
                        bytes_to_gib(p.used_bytes),
                        value(p.disk_count),
                        p.uuid,
                    ]
                    for p in c.storage_pools
                ],
                [1.4, 1, 1, 0.6, 2.2],
            ),
            Heading("Storage Container", 3),
            Table(
                ["Container", "Maximale Kapazität", "RF"],
                [
                    [s.name, bytes_to_gib(s.capacity_bytes), value(s.replication_factor)]
                    for s in c.storage_containers
                ],
                [2, 1.3, 0.6],
            ),
            Heading("Containeroptionen", 3),
            Table(
                [
                    "Container",
                    "Storage Pool",
                    "Reserviert",
                    "Kompression",
                    "Deduplizierung",
                    "EC / Verschlüsselung",
                ],
                [
                    [
                        x.name,
                        value(x.storage_pool_uuid),
                        bytes_to_gib(x.reserved_capacity_bytes),
                        f"{bool_de(x.compression_enabled)} / "
                        f"{value(x.compression_delay_seconds)} s",
                        f"{bool_de(x.deduplication_enabled)} / Fingerprint "
                        f"{bool_de(x.fingerprint_on_write)}",
                        f"EC {bool_de(x.erasure_coding_enabled)} / SW "
                        f"{bool_de(x.software_encryption_enabled)}",
                    ]
                    for x in c.storage_containers
                ],
                [1.2, 1.3, 0.9, 1.1, 1.4, 1.4],
            ),
            Paragraph(
                "Containerkapazitäten sind die gemeldeten Maximalwerte. Sie werden nicht "
                "zu einer physischen Gesamtkapazität addiert."
            ),
        ]
        disk_inventory.blocks.append(Heading(c.name))
        for h in c.hosts:
            disk_inventory.blocks += [
                Paragraph(h.name),
                Table(
                    [
                        "Slot",
                        "Hersteller und Modell",
                        "Seriennummer",
                        "Tier",
                        "Nutzbar / physisch",
                        "Firmware",
                        "Status",
                    ],
                    [
                        [
                            value(d.location),
                            " ".join(filter(None, [d.vendor, d.model])) or "Nicht erfasst",
                            d.serial or d.uuid,
                            value(d.tier),
                            (
                                f"{bytes_to_gib(d.capacity_bytes)} / "
                                f"{bytes_to_gib(d.physical_capacity_bytes)}"
                            ),
                            value(d.firmware_version),
                            " · ".join(
                                [
                                    value(d.status),
                                    *(
                                        flag
                                        for enabled, flag in (
                                            (d.is_boot_disk, "Boot"),
                                            (d.is_self_encrypting, "SED"),
                                            (d.is_marked_for_removal, "Entfernung geplant"),
                                            (d.is_unhealthy, "Fehlerhaft"),
                                        )
                                        if enabled
                                    ),
                                ]
                            ),
                        ]
                        for d in h.disks
                    ],
                    [0.45, 1.65, 1.25, 0.75, 1.2, 0.7, 1.15],
                ),
            ]
    sections.append(storage)
    files_section = Section("files", "Nutanix Files")
    for server in snapshot.file_servers:
        files_section.blocks += [
            Heading(server.name),
            Table(
                ["UUID", "Version", "Service IP", "Shares"],
                [
                    [
                        server.uuid,
                        prism_value(server.version),
                        join_or_dash(server.ip_addresses),
                        str(len(server.shares)),
                    ]
                ],
                [2.2, 1, 1.2, 0.5],
            ),
            Heading("Shares und Exports", 3),
            Table(
                ["Share / Pfad", "Protokoll", "Größe", "Status", "Optionen"],
                [
                    [
                        f"{sh.name}\n{value(sh.path)}",
                        value(sh.protocol),
                        f"{value(sh.max_size_gb)} GiB",
                        f"{value(sh.state)} / {value(sh.status)}",
                        " · ".join(
                            [
                                flag
                                for enabled, flag in (
                                    (sh.compression_enabled, "Kompression"),
                                    (sh.previous_version_enabled, "Previous Versions"),
                                    (sh.read_only, "Read-only"),
                                    (sh.long_name_enabled, "Long Names"),
                                    (sh.smb3_encryption, "SMB3 Encryption"),
                                    (sh.access_based_enumeration, "ABE"),
                                    (sh.continuous_availability, "CA"),
                                )
                                if enabled
                            ]
                        )
                        or "–",
                    ]
                    for sh in server.shares
                ],
                [1.8, 0.65, 0.7, 1, 2],
            ),
        ]
        for sh in server.shares:
            files_section.blocks.append(Heading(sh.name, 3))
            if sh.share_acl:
                files_section.blocks.append(
                    Table(
                        ["SMB Principal", "SID", "Berechtigung", "Zugriff"],
                        [
                            [
                                a.principal,
                                value(a.sid),
                                value(a.permission_type),
                                value(a.access_type),
                            ]
                            for a in sh.share_acl
                        ],
                        [1.7, 1.8, 1, 1],
                    )
                )
            if sh.protocol == "NFS" or sh.client_exceptions:
                files_section.blocks += [
                    Table(
                        [
                            "NFS Zugriff",
                            "Authentifizierung",
                            "Squash",
                            "TLS",
                            "NFSv4 ACL",
                            "Anon UID/GID",
                        ],
                        [
                            [
                                value(sh.nfs_access_type),
                                value(sh.nfs_authentication_type),
                                value(sh.nfs_squash_type),
                                value(sh.nfs_tls_type),
                                bool_de(sh.nfs_v4_acl_enabled),
                                f"{value(sh.nfs_anonymous_uid)} / {value(sh.nfs_anonymous_gid)}",
                            ]
                        ],
                    ),
                    Table(
                        ["Client Ausnahme", "Zugriff"],
                        [[x.clients, value(x.access_type)] for x in sh.client_exceptions],
                        [2.5, 1],
                    ),
                ]
    if not snapshot.file_servers:
        files_section.blocks.append(Paragraph("Keine Nutanix-Files-Konfiguration erfasst."))
    sections.append(files_section)
    sections.append(
        Section(
            "lizenzen",
            "Lizenzen",
            [
                Table(
                    ["Cluster", "Kategorie", "Lizenz", "Konform", "Gültig bis"],
                    [
                        [
                            cluster_name(lic.cluster_uuid),
                            lic.category,
                            lic.license_type,
                            bool_de(lic.is_compliant),
                            value(lic.expiry_date),
                        ]
                        for lic in snapshot.licenses
                    ],
                )
            ],
        )
    )
    if snapshot.vms:
        sections.append(
            Section(
                "vms",
                "Virtuelle Maschinen",
                [
                    Table(
                        ["VM und Cluster", "Status", "vCPU", "RAM", "IP Adressen"],
                        [
                            [
                                f"{v.name}\n{cluster_name(v.cluster_uuid)}",
                                value(v.power_state),
                                value(v.vcpus),
                                bytes_to_gib(v.memory_bytes),
                                join_or_dash(v.ip_addresses),
                            ]
                            for v in snapshot.vms
                        ],
                        [2, 0.8, 0.6, 1, 1.4],
                    ),
                    Heading("VM GPU-Zuweisung", 3),
                    Table(
                        ["VM", "GPU", "Modus", "Status", "Datenquelle"],
                        [
                            [v.name, value(gpu.name), value(gpu.mode), value(gpu.status),
                             f"{gpu.source.namespace} {gpu.source.api_version}"]
                            for v in snapshot.vms for gpu in v.gpus or []
                        ] + [
                            [v.name, "Nicht gemeldet" if v.gpus is None else "Keine GPU gemeldet",
                             "–", "–", "–"]
                            for v in snapshot.vms if not v.gpus
                        ],
                        [1.2, 1.8, 1.3, 1.1, 1.3],
                    ),
                ],
            )
        )
    if snapshot.authentication:
        auth = snapshot.authentication
        sections.append(
            Section(
                "auth",
                "Authentifizierung",
                [
                    Paragraph(
                        "Authentifizierungstypen: " + join_or_dash(auth.authentication_types)
                    ),
                    Paragraph(
                        "Lokale Prism-Element-Konten: "
                        + (auth.local_accounts_status or "nicht abgefragt")
                    ),
                    Table(
                        ["Verzeichnis", "Typ und Verbindung", "URL", "Domain"],
                        [
                            [
                                d.name,
                                f"{d.directory_type}\n{d.connection_type}",
                                d.directory_url,
                                d.domain,
                            ]
                            for d in auth.directories
                        ],
                    ),
                    Table(
                        ["Cluster", "Benutzer", "Anzeigename", "Rollen", "Status"],
                        [
                            [
                                a.cluster_name,
                                a.username,
                                value(a.display_name),
                                join_or_dash(a.roles),
                                value(a.enabled),
                            ]
                            for a in auth.local_accounts
                        ],
                    ),
                ],
            )
        )
    notifications = Section("notifications", "SNMP und SMTP")
    if snapshot.snmp:
        notifications.blocks += [
            Heading("SNMP"),
            Table(
                ["Aktiv", "Transport", "Community gesetzt", "Trap Receiver"],
                [
                    [
                        bool_de(snapshot.snmp.enabled),
                        value(snapshot.snmp.transport),
                        bool_de(snapshot.snmp.community_configured),
                        join_or_dash(
                            [
                                f"{r.address}:{value(r.port)} · {value(r.version)} · "
                                f"{value(r.protocol)}"
                                for r in snapshot.snmp.trap_receivers
                            ]
                        ),
                    ]
                ],
            ),
        ]
    else:
        notifications.blocks.append(Paragraph("Keine SNMP-Konfiguration erfasst."))
    if snapshot.smtp:
        notifications.blocks += [
            Heading("SMTP"),
            Table(
                ["Server", "Port", "Sicherheit", "Absender", "Benutzer"],
                [
                    [
                        value(snapshot.smtp.server),
                        value(snapshot.smtp.port),
                        value(snapshot.smtp.secure_mode),
                        value(snapshot.smtp.from_address),
                        value(snapshot.smtp.username),
                    ]
                ],
            ),
        ]
    else:
        notifications.blocks.append(Paragraph("Keine SMTP-Konfiguration erfasst."))
    sections.append(notifications)

    protection = Section("datensicherung", "Datensicherung und Replikation")
    for c in snapshot.clusters:
        dp = c.data_protection
        protection.blocks.append(Heading(c.name))
        if dp is None:
            protection.blocks.append(Paragraph("Data Protection wurde nicht erfasst."))
            continue
        protection.blocks += [
            Heading("Protection Domains", 3),
            Table(["Name", "Aktiv"], [[p.name, bool_de(p.active)] for p in dp.protection_domains]),
            Heading("Remote Sites", 3),
            Table(
                ["Name", "Adressen", "Fähigkeiten"],
                [
                    [r.name, join_or_dash(r.addresses), join_or_dash(r.capabilities)]
                    for r in dp.remote_sites
                ],
            ),
            Table(
                ["Remote Site", "Kompression", "SSH Tunnel", "Proxy"],
                [
                    [
                        r.name,
                        bool_de(r.compress_on_write),
                        bool_de(r.use_ssh_tunnel),
                        bool_de(r.proxy_enabled),
                    ]
                    for r in dp.remote_sites
                ],
            ),
            Heading("Zeitpläne und Aufbewahrung", 3),
            Table(
                ["Protection Domain", "Typ", "Lokale Snapshots", "Remote Retention"],
                [
                    [
                        s.protection_domain,
                        value(s.schedule_type),
                        value(s.local_max_snapshots),
                        value(s.remote_retention_policy),
                    ]
                    for s in dp.schedules
                ],
            ),
        ]
    sections.append(protection)
    if snapshot.alerts:
        a = snapshot.alerts
        sections.append(
            Section(
                "alerts",
                "Alarmierung",
                [
                    Table(
                        ["Einstellung", "Wert"],
                        [
                            ["Alerts aktiv", bool_de(a.alerts_enabled)],
                            ["E-Mail-Digest", bool_de(a.email_digest_enabled)],
                            ["Pulse", bool_de(a.pulse_enabled)],
                            ["Kontakte", join_or_dash(a.email_contacts)],
                        ],
                        [1, 3],
                    )
                ],
            )
        )

    security = Section("security-policies", "Direkt aus Prism Central")
    security.blocks.append(
        Paragraph(
            f"Direkt aus Prism Central erfasst: {len(snapshot.security_policies)} Policies "
            f"mit {sum(len(p.rules) for p in snapshot.security_policies)} Regeln."
        )
    )
    security.blocks.append(
        Table(
            ["Policy", "Typ", "Mode", "Gesicherte Gruppe", "Regeln", "Hitlog"],
            [
                [
                    p.name,
                    p.policy_type,
                    p.state,
                    join_or_dash(
                        list(
                            dict.fromkeys(
                                group for rule in p.rules for group in rule.secured_groups
                            )
                        )
                    ),
                    str(len(p.rules)),
                    bool_de(p.hitlog_enabled),
                ]
                for p in snapshot.security_policies
            ],
            [1.4, 0.9, 0.8, 1.5, 0.6, 0.7],
        )
    )

    def policy_group(policy_type: str) -> str:
        normalized = policy_type.upper().replace("-", "_").replace(" ", "_")
        if "SHARED_SERVICE" in normalized:
            return "Shared Service Policies"
        if "ISOLATION" in normalized:
            return "Isolation Policies"
        if "APPLICATION" in normalized:
            return "Application Policies"
        return "Weitere Security Policies"

    policy_groups = [
        "Shared Service Policies",
        "Isolation Policies",
        "Application Policies",
        "Weitere Security Policies",
    ]
    for group_name in policy_groups:
        policies = [
            p for p in snapshot.security_policies if policy_group(p.policy_type) == group_name
        ]
        if not policies:
            continue
        security.blocks.append(Heading(group_name, 3))
        for policy in policies:
            edges = []
            for rule in policy.rules:
                group = join_or_dash(rule.secured_groups)
                source = join_or_dash(rule.sources) if rule.sources else group
                target = join_or_dash(rule.destinations) if rule.destinations else group
                direction = "UNKNOWN"
                if rule.sources and rule.destinations:
                    direction = "SOURCE → TARGET"
                elif rule.secured_groups:
                    if rule.sources:
                        direction = "INBOUND"
                    elif rule.destinations:
                        direction = "OUTBOUND"
                    elif "INTRA" in rule.rule_type.upper():
                        direction = "INTRA"
                service = join_or_dash(rule.services)
                if rule.all_protocols:
                    service = "ALL"
                edges.append(
                    FlowEdge(source, target, direction, service, rule.action or "", policy.state)
                )
            security.blocks += [
                Heading(policy.name, 4),
                Paragraph(policy.description or "Keine Beschreibung."),
                *_rule_images(policy.name, edges, options.language),
                Table(
                    ["Nr.", "Typ", "Gesicherte Gruppe", "Quelle", "Ziel", "Services / Aktion"],
                    [
                        [
                            str(index),
                            r.rule_type,
                            join_or_dash(r.secured_groups),
                            join_or_dash(r.sources),
                            join_or_dash(r.destinations),
                            join_or_dash(r.services)
                            + (
                                (" · " + r.action)
                                if r.action
                                else (" · Alle Protokolle" if r.all_protocols else "")
                            ),
                        ]
                        for index, r in enumerate(policy.rules, 1)
                    ],
                    [0.4, 0.8, 1.3, 1.3, 1.3, 2],
                ),
            ]
    nf = snapshot.nutaflow
    firewall: Section | None = None
    flow: Section | None = None
    if nf:
        firewall = Section(
            "nutaflow",
            "Infrastruktur und Firewallregeln",
            [
                Paragraph(
                    f"NutaFlow-Projekt: {nf.project_name}. Umgebung: "
                    f"{nf.environment_name or 'Nicht angegeben'}. "
                    f"Übernommen am {nf.source.collected_at.isoformat()}."
                ),
                Paragraph(
                    "Diese Matrix dokumentiert die in NutaFlow geplanten Verbindungen für "
                    "Installation, Betrieb und aktivierte Produkte. Sie bestätigt nicht, "
                    "dass diese Regeln auf einer externen Firewall eingerichtet sind."
                ),
                *[Paragraph(w) for w in nf.warnings],
                Heading("Kommunikationsdiagramme"),
                *[
                    ImageBlock(
                        title=d.title, png_base64=d.png_base64, width=d.width, height=d.height
                    )
                    for d in nf.diagrams
                ],
                Heading("VLAN Zusammenfassung"),
                Table(
                    ["Quelle und VLAN", "Ziel und VLAN", "Protokoll / Port", "Dienst und Produkt"],
                    [
                        [
                            f"{r.src_service}\n{r.src_vlan}",
                            f"{r.dst_service}\n{r.dst_vlan}",
                            f"{r.protocol} / {r.port}",
                            f"{r.service}\n{r.product}\n{r.notes}".strip(),
                        ]
                        for r in nf.firewall_matrix_vlan
                    ],
                    [1.4, 1.4, 1, 2],
                ),
                Heading("Vollständige IP Matrix"),
                Table(
                    ["Quelle", "Ziel", "Protokoll / Port", "Dienst und Produkt"],
                    [
                        [
                            f"{r.source}\n{r.source_type}\n{r.src_vlan}".strip(),
                            f"{r.destination}\n{r.destination_type}\n{r.dst_vlan}".strip(),
                            f"{r.protocol} / {r.port}",
                            f"{r.service}\n{r.product}\n{r.notes}".strip(),
                        ]
                        for r in nf.firewall_matrix
                    ],
                    [1.4, 1.4, 1, 2],
                ),
            ],
        )
        if nf.rack_devices:
            firewall.blocks += [
                Heading("Rackbelegung"),
                Table(
                    ["Umgebung", "Gerät", "Rack", "Start-HE", "Höhe (HE)"],
                    [[r.environment, r.name, r.rack, r.start, r.height] for r in nf.rack_devices],
                    [1, 1.8, 1, 0.6, 0.6],
                ),
            ]
        if nf.rack_cables:
            firewall.blocks += [
                Heading("Verkabelung"),
                Table(
                    ["Umgebung", "Node", "Anschluss", "Ziel / Port", "Speed", "Status"],
                    [[r.environment, r.node, r.source, " / ".join(filter(None, (r.target, r.port))),
                      r.speed, r.status] for r in nf.rack_cables],
                    [1, 1.2, 0.8, 1.5, 0.8, 0.9],
                ),
            ]
        flow = Section(
            "flow",
            "Aus dem verknüpften NutaFlow-Projekt",
            [
                Paragraph(
                    f"Erfasst: {nf.flow_policy_count} Policies und {len(nf.flow_rules)} Regeln. "
                    f"Davon nicht vollständig interpretiert: {nf.flow_unrecognized_count}. "
                    "Die Angaben beschreiben den importierten Stand. Policy-Zustände wie MONITOR "
                    "und ENFORCE bleiben erhalten; ein Import ist keine Prüfung der Wirksamkeit."
                ),
            ],
        )
        policies = nf.flow_policies
        if policies:
            flow.blocks += [
                Heading("Policy Übersicht"),
                Table(
                    ["Policy", "Typ", "Zustand", "Beschreibung"],
                    [[p.name, p.policy_type, p.state, p.description] for p in policies],
                    [1.5, 1, 0.8, 2],
                ),
            ]
        rule_groups = defaultdict(list)
        for rule in nf.flow_rules:
            rule_groups[rule.policy_id, rule.policy_name].append(rule)
        for (_, name), rules in rule_groups.items():
            edges = []
            for rule in rules:
                direction = rule.direction.upper()
                source, target = rule.peer.label, rule.secured_group
                if direction == "OUTBOUND":
                    source, target = target, source
                elif direction == "INTRA":
                    source = target
                if not rule.interpreted or direction not in {"INBOUND", "OUTBOUND", "INTRA"}:
                    direction = "UNKNOWN"
                edges.append(
                    FlowEdge(
                        source,
                        target,
                        direction,
                        " / ".join(filter(None, (rule.protocol, rule.ports))),
                        rule.action if rule.interpreted else "",
                        rule.policy_state,
                        rule.is_bidirectional,
                    )
                )
            flow.blocks += [
                Heading(name or "Unbenannte Policy", 3),
                Paragraph(
                    f"Typ: {rules[0].policy_type or 'Unbekannt'} · Zustand: "
                    f"{rules[0].policy_state or 'Unbekannt'}"
                ),
                *_rule_images(name or "Unbenannte Policy", edges, options.language),
                Table(
                    [
                        "Nr.",
                        "Geschützte Gruppe",
                        "Richtung und Gegenstelle",
                        "Dienste und Ports",
                        "Aktion und Prüfung",
                    ],
                    [
                        [
                            str(index),
                            r.secured_group,
                            f"{r.direction}\n{r.peer.kind}: {r.peer.label}"
                            + ("\nBidirektional" if r.is_bidirectional else ""),
                            r.protocol + (f" / {r.ports}" if r.ports else ""),
                            r.action
                            + ("\nInterpretiert" if r.interpreted else "\nNICHT INTERPRETIERT"),
                        ]
                        for index, r in enumerate(rules, 1)
                    ],
                    [0.4, 1.3, 2, 1.3, 1],
                ),
            ]
        if not nf.flow_rules:
            flow.blocks.append(
                Paragraph(
                    "Keine Flow-Regeln im Snapshot. Daraus lässt sich nicht "
                    "ableiten, ob Mikrosegmentierung eingesetzt wird."
                )
            )
    quality = Section(
        "hinweise",
        "Erfassungsstand und offene Punkte",
        [
            Paragraph(
                "Nicht erfasst bezeichnet fehlende Angaben im Snapshot. Leere Listen sind "
                "kein Nachweis, dass eine Funktion deaktiviert ist. Teilfehler können einzelne "
                "Bereiche unvollständig machen."
            ),
            Heading("Hinweise zur Sammlung"),
        ],
    )
    if snapshot.collection_errors:
        quality.blocks.append(
            Table(
                ["Bereich", "Cluster", "Hinweis"],
                [
                    [e.namespace, cluster_name(e.cluster_uuid), e.message]
                    for e in snapshot.collection_errors
                ],
                [1, 1, 3],
            )
        )
    else:
        quality.blocks.append(Paragraph("Im Snapshot sind keine Sammlungsfehler hinterlegt."))
    quality.blocks += [
        Heading("Abdeckung gegenüber dem Nutanix As Built"),
        Paragraph(
            "Storage-Pools, Containeroptionen, SNMP und SMTP werden automatisch abgefragt. "
            "Die vollständige Abdeckung, Datenquellen und Erfassungszeiten stehen gebündelt "
            "im Kapitel Datenqualität und Nachvollziehbarkeit. Physische Rack- und "
            "Verkabelungsangaben werden manuell ergänzt."
        ),
    ]
    sections.remove(hardware)
    sections.extend([hardware, disk_inventory])
    if firewall:
        # The infrastructure matrix and Flow Network Security describe different
        # traffic domains. Keep both as first-class chapters instead of hiding
        # Flow rules in a combined final appendix.
        firewall.id = "plattform-firewall"
        sections.append(firewall)

    if snapshot.security_policies or flow:
        category_rows = [
            [category.key, category.value, value(category.category_type), "Prism Central"]
            for category in snapshot.categories
        ]
        if not category_rows and nf:
            category_rows = [
                [
                    category.key,
                    category.value,
                    "System" if category.is_default else "Benutzerdefiniert",
                    "NutaFlow-Projekt",
                ]
                for category in nf.flow_categories
            ]
        direct_services = list(
            dict.fromkeys(
                service
                for policy in snapshot.security_policies
                for rule in policy.rules
                for service in rule.services
            )
        )
        service_rows = [
            [service, "In Security Policy referenziert", "Prism Central"]
            for service in direct_services
        ]
        if not service_rows and nf:
            service_rows = [
                [group.name, group.details, "NutaFlow-Projekt"] for group in nf.flow_service_groups
            ]
        address_rows = (
            [[group.name, group.details, "NutaFlow-Projekt"] for group in nf.flow_address_groups]
            if nf
            else []
        )
        flow_chapter = Section(
            "flow",
            "Flow Network Security und Mikrosegmentierung",
            [
                Paragraph(
                    "Dieses Kapitel dokumentiert den konfigurierten Ist-Zustand der Flow "
                    "Network Security Policies. Flow regelt ausschließlich den Traffic "
                    "zwischen User-VMs auf AHV; CVM- und AHV-Management-Traffic wird durch "
                    "die Infrastruktur-Firewallregeln abgedeckt."
                ),
                Paragraph(
                    "Die Regeln zeigen, was in Prism Central konfiguriert ist, nicht den "
                    "tatsächlich beobachteten Netzwerkverkehr. MONITOR beobachtet ohne zu "
                    "blockieren, ENFORCE setzt die Policy aktiv durch."
                ),
            ],
        )
        from app.renderers.flow_insights import flow_insights

        flow_snapshot = snapshot
        if snapshot.security_policies and nf:
            flow_snapshot = snapshot.model_copy(update={"nutaflow": None})
        flow_chapter.blocks += flow_insights(flow_snapshot, baseline)
        flow_chapter.blocks += [
            Heading("Security Policies"),
            Paragraph(
                tr(
                    options.language,
                    "Die Nummern verbinden Diagramm und Regeltabelle. Grün steht für "
                    "ALLOW, Rot für DENY und Bernstein für eine unklare Aktion. "
                    "MONITOR erscheint gestrichelt. Bei unklarer Richtung fehlt die Pfeilspitze.",
                    "Rule numbers link the diagram and table. Green means ALLOW, red means "
                    "DENY and amber marks an unclear action. MONITOR uses a dashed line. "
                    "Unclear directions have no arrowhead.",
                    "Los números enlazan el diagrama con la tabla. Verde indica ALLOW, "
                    "rojo indica DENY y ámbar señala una acción sin confirmar. MONITOR "
                    "usa una línea discontinua. Una dirección incierta aparece sin flecha.",
                )
            ),
        ]
        if snapshot.security_policies:
            flow_chapter.blocks += [Heading(security.title, 3)] + security.blocks
        if flow and not snapshot.security_policies:
            flow_chapter.blocks += [Heading(flow.title, 3)] + flow.blocks
        flow_chapter.blocks += [
            Heading("Categories"),
            Table(
                ["Schlüssel", "Wert", "Typ", "Quelle"],
                category_rows,
                [1.2, 1.8, 1, 1],
            ),
            Heading("Service Groups"),
            Table(["Name", "Inhalt", "Quelle"], service_rows, [1.2, 2.2, 1]),
            Heading("Address Groups"),
            Table(["Name", "Inhalt", "Quelle"], address_rows, [1.2, 2.2, 1]),
        ]
        sections.append(flow_chapter)
    sections.append(quality)
    sections.append(
        Section(
            "begriffe",
            "Anhang Begriffe und Leseschlüssel",
            [
                Paragraph(
                    "Dieser Leseschlüssel erklärt wiederkehrende Bezeichnungen und die "
                    "Bedeutung fehlender Angaben im Bericht."
                ),
                Table(
                    ["Begriff", "Bedeutung im Bericht"],
                    [
                        ["Erfasst", "Collector erfolgreich; optionale Einzelfelder können fehlen."],
                        [
                            "Teilweise erfasst",
                            "Daten vorhanden, aber mindestens ein Teilabruf meldete einen Fehler.",
                        ],
                        [
                            "Nicht erfasst",
                            "Kein Wert im Snapshot; daraus folgt nicht, dass die Funktion "
                            "deaktiviert ist.",
                        ],
                        [
                            "Prüfhinweis",
                            "Aus Snapshotdaten abgeleiteter Kontrollpunkt, keine bestätigte "
                            "Störung.",
                        ],
                        ["PC", "Prism Central"],
                        ["PE", "Prism Element"],
                        ["CVM", "Controller Virtual Machine"],
                        ["RF", "Replication Factor"],
                    ],
                    [1, 3],
                ),
            ],
        )
    )
    sections.append(evidence_summary(evidence_rows))
    by_id = {section.id: section for section in sections}
    discovery_sections = set()
    nic_rows = []
    for cluster in snapshot.clusters:
        for host in cluster.hosts:
            for nic in host.physical_nics or []:
                speed = nic.link_speed_kbps or 0
                if speed >= 1_000_000:
                    link_speed = f"{speed / 1_000_000:g} Gbit/s"
                elif speed >= 1_000:
                    link_speed = f"{speed / 1_000:g} Mbit/s"
                else:
                    link_speed = f"{speed:g} kbit/s" if speed > 0 else "–"
                ports = [nic.switch_port_id] if nic.switch_port_id else [
                    port for interface in nic.attached_switch_interfaces or []
                    if isinstance(port := interface.get("switchInterfaceName"), str) and port.strip()
                ]
                switch_port = " / ".join(
                    part for part in (nic.switch_device_id, ", ".join(dict.fromkeys(ports))) if part
                )
                status = (nic.interface_status or "").strip().upper()
                link_status = {
                    "UP": "Up", "CONNECTED": "Up", "DOWN": "Down", "DISCONNECTED": "Down",
                }.get(status, "–")
                nic_rows.append([
                    f"{cluster.name} / {host.name}", nic.name or "–", link_status, link_speed,
                    switch_port or "–", str(nic.switch_vlan_id) if nic.switch_vlan_id is not None else "–",
                ])
    if nic_rows:
        language = options.language
        discovery_sections.add("netzwerk")
        by_id["netzwerk"].blocks.extend([
            Heading(tr(language, "Physische Host-NICs", "Physical Host NICs", "NIC físicas del host")),
            Table(
                [
                    "Cluster / Host", "NIC", "Link",
                    tr(language, "Geschwindigkeit", "Speed", "Velocidad"),
                    tr(language, "Switch / Port", "Switch / Port", "Switch / Puerto"),
                    "VLAN",
                ],
                nic_rows,
                [1.65, 0.55, 0.55, 0.95, 1.65, 0.55],
            ),
        ])
    for section_id, german, english, rows in inventory_tables(snapshot, include_host_nics=False):
        if not rows:
            continue
        discovery_sections.add(section_id)
        labels = ("name", "cluster", "host", "virtual_switch")
        by_id[section_id].blocks.extend(
            [
                Heading(
                    tr(
                        options.language,
                        german,
                        english,
                        {
                            "Virtual-Switch-Uplinks je Host": "Enlaces del switch virtual por host",
                            "Uplink-Bonds und LACP": "Agrupaciones de enlaces y LACP",
                            "AHV-Hochverfügbarkeit": "Alta disponibilidad de AHV",
                            "VM-Host-Affinity": "Afinidad entre VM y host",
                            "VM-VM-Anti-Affinity": "Anti-afinidad entre VM",
                            "Protection Policies": "Políticas de protección",
                            "Recovery Plans": "Planes de recuperación",
                        }.get(german, english),
                    )
                ),
                Table(
                    [
                        tr(options.language, "Eintrag", "Entry", "Registro"),
                        tr(options.language, "Prism-Daten", "Prism data", "Datos de Prism"),
                    ],
                    [
                        [
                            " / ".join(str(row[key]) for key in labels if row.get(key))
                            or value(row.get("uuid")),
                            " · ".join(
                                f"{key.replace('_', ' ').capitalize()} = {item}"
                                for key, item in row.items()
                                if key not in labels and item != ""
                            ),
                        ]
                        for row in rows
                    ],
                    [1, 4],
                ),
            ]
        )
    node_ports = (
        render_node_port_layout(snapshot, language=options.language)
        if options.include_topology
        else None
    )
    if node_ports:
        by_id["netzwerk"].blocks.append(
            ImageBlock(
                title=node_ports.title,
                png_base64=node_ports.png_base64,
                width=node_ports.width,
                height=node_ports.height,
            )
        )
        discovery_sections.add("netzwerk")
    if options.include_topology:
        for cabling in render_cabling_overviews(snapshot, language=options.language):
            by_id["netzwerk"].blocks.append(
                ImageBlock(
                    title=cabling.title,
                    png_base64=cabling.png_base64,
                    width=cabling.width,
                    height=cabling.height,
                )
            )
            discovery_sections.add("netzwerk")
    physical_topology = (
        render_physical_topology(snapshot, language=options.language)
        if options.include_topology and options.include_detailed_physical_topology
        else None
    )
    if physical_topology:
        by_id["netzwerk"].blocks.append(
            ImageBlock(
                title=physical_topology.title,
                png_base64=physical_topology.png_base64,
                width=physical_topology.width,
                height=physical_topology.height,
            )
        )
        discovery_sections.add("netzwerk")
    for virtual_topology in (network_pages(snapshot, language=options.language) if options.include_topology else ()):
        by_id["netzwerk"].blocks.append(
            ImageBlock(
                title=virtual_topology.title,
                png_base64=virtual_topology.png_base64,
                width=virtual_topology.width,
                height=virtual_topology.height,
            )
        )
        discovery_sections.add("netzwerk")
    if options.include_topology and options.include_storage_diagram:
        for storage_overview in render_storage_overviews(snapshot, language=options.language):
            by_id["storage"].blocks.append(
                ImageBlock(
                    title=storage_overview.title,
                    png_base64=storage_overview.png_base64,
                    width=storage_overview.width,
                    height=storage_overview.height,
                )
            )
            discovery_sections.add("storage")
    dr_topology = (
        render_dr_topology(snapshot, language=options.language)
        if options.include_topology
        else None
    )
    if dr_topology:
        by_id["datensicherung"].blocks.append(
            ImageBlock(
                title=dr_topology.title,
                png_base64=dr_topology.png_base64,
                width=dr_topology.width,
                height=dr_topology.height,
            )
        )
        discovery_sections.add("datensicherung")
    for entry in evidence_rows:
        target_section = by_id.get(entry.section)
        if target_section is None or entry.status in {"Erfasst", "Erfasst, keine Einträge"}:
            continue
        target_section.blocks.insert(
            0,
            Paragraph(
                f"Erfassungsstatus: {entry.status}. Quelle: {entry.source}. "
                f"Stand: {entry.timestamp}. {entry.detail}"
            ),
        )
    populated = {
        "prism-central": bool(snapshot.prism_centrals),
        "software": bool(snapshot.software_inventory),
        "categories": bool(snapshot.categories),
        "hosts": bool(snapshot.clusters),
        "cluster": bool(snapshot.clusters),
        "cluster-steckbriefe": bool(snapshot.clusters),
        "netzwerk": bool(
            snapshot.networking.virtual_switches
            or snapshot.networking.subnets
            or snapshot.networking.vpcs
        ),
        "storage": any(c.storage_pools or c.storage_containers for c in snapshot.clusters),
        "disk-inventar": any(h.disks for c in snapshot.clusters for h in c.hosts),
        "files": bool(snapshot.file_servers),
        "lizenzen": bool(snapshot.licenses),
        "vms": bool(snapshot.vms),
        "auth": snapshot.authentication is not None,
        "notifications": snapshot.snmp is not None or snapshot.smtp is not None,
        "datensicherung": any(c.data_protection is not None for c in snapshot.clusters),
        "alerts": snapshot.alerts is not None,
        "flow": bool(snapshot.security_policies or snapshot.nutaflow),
        "versionsabweichungen": bool(checks or snapshot.software_inventory),
        "kapazitaet-resilienz": bool(snapshot.clusters),
        "betriebshandbuch": bool(snapshot.clusters or snapshot.prism_centrals),
    }
    sections = [
        section
        for section in sections
        if section.id in discovery_sections or populated.get(section.id, True)
    ]
    for section in sections:
        _remove_empty_subsections(section)

    profile_sections: dict[str, set[str]] = {
        "compact": {
            "zusammenfassung",
            "aenderungen",
            "umgebung",
            "cluster-steckbriefe",
            "kapazitaet-resilienz",
            "massnahmen",
            "betriebspruefungen",
            "versionsabweichungen",
            "betriebshandbuch",
            "datenqualitaet",
            "hinweise",
            "plattform-firewall",
            "flow",
        },
        "handover": {
            "zusammenfassung",
            "aenderungen",
            "umgebung",
            "cluster-steckbriefe",
            "kapazitaet-resilienz",
            "cluster",
            "prism-central",
            "software",
            "netzwerk",
            "storage",
            "files",
            "datensicherung",
            "auth",
            "notifications",
            "alerts",
            "lizenzen",
            "versionsabweichungen",
            "massnahmen",
            "betriebspruefungen",
            "betriebshandbuch",
            "datenqualitaet",
            "hinweise",
            "plattform-firewall",
            "flow",
        },
    }
    selected = set(options.included_sections or profile_sections.get(options.profile, set()))
    if options.profile == "complete" and options.included_sections is None:
        selected = {section.id for section in sections}
    selected.update({"zusammenfassung", "umgebung", "hinweise"})
    sections = [section for section in sections if section.id in selected]

    if options.profile != "complete":
        selected_quality = next(
            (section for section in sections if section.id == "datenqualitaet"), None
        )
        if selected_quality:
            for quality_block in selected_quality.blocks:
                if isinstance(quality_block, Table) and quality_block.headers[:2] == [
                    "Bereich",
                    "Status",
                ]:
                    quality_block.rows = [
                        row
                        for row in quality_block.rows
                        if row[1] not in {"Erfasst", "Erfasst, keine Einträge"}
                    ]
                    if options.profile == "compact":
                        quality_block.rows = quality_block.rows[:8]

    order = [
        "zusammenfassung",
        "aenderungen",
        "dokumentsteuerung",
        "umgebung",
        "cluster-steckbriefe",
        "kapazitaet-resilienz",
        "cluster",
        "prism-central",
        "software",
        "netzwerk",
        "storage",
        "files",
        "datensicherung",
        "auth",
        "notifications",
        "alerts",
        "lizenzen",
        "vms",
        "categories",
        "plattform-firewall",
        "flow",
        "versionsabweichungen",
        "massnahmen",
        "betriebspruefungen",
        "betriebshandbuch",
        "datenqualitaet",
        "hinweise",
        "hosts",
        "disk-inventar",
        "flow-referenz",
        "begriffe",
    ]
    rank = {section_id: index for index, section_id in enumerate(order)}

    def section_rank(section: Section) -> float:
        if section.id.startswith("text-"):
            return 3.5
        return float(rank.get(section.id, 17))

    sections = sorted(sections, key=section_rank)
    sections = localize_sections(sections, options.language)
    appendices = {"hosts", "disk-inventar", "flow-referenz", "begriffe"}
    chapter = 0
    appendix = 0
    for section in sections:
        if section.id in appendices:
            appendix += 1
            appendix_label = tr(options.language, "Anhang", "Appendix", "Anexo")
            section.title = (
                f"{appendix_label} {chr(64 + appendix)}  "
                f"{section.title.removeprefix(appendix_label + ' ')}"
            )
        else:
            chapter += 1
            section.title = f"{chapter}  {section.title}"
    return sections
