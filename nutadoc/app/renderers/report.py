"""One As Built content model for Word, HTML preview and Markdown.

The chapter order follows the supplied Nutanix Cluster As Built reference.
Only snapshot values are reported; absent data is never described as disabled.
"""

from __future__ import annotations

from app.hardware import ordered_inventory, model_vendor

from collections import defaultdict
from dataclasses import dataclass, field

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.renderers.common import bool_de, bytes_to_gib, group_chapters, join_or_dash
from app.renderers.i18n import localize_sections, tr
from app.renderers.infrastructure import inventory_tables
from app.renderers.insights import evidence, findings, resource_rows, software_rows
from app.renderers.operational import operational_findings
from app.renderers.art import charts, facts, scenes
from app.renderers.art.canvas import Canvas


@dataclass
class Heading:
    text: str
    level: int = 2


@dataclass
class Paragraph:
    text: str


@dataclass
class Note(Paragraph):
    """A remark below a table or graphic, set smaller than the text."""


@dataclass
class ImageBlock:
    title: str
    png_base64: str
    width: int
    height: int
    number: int = 0


class ArtBlock(ImageBlock):
    """A vector graphic. Renderers that cannot draw vectors read `png_base64`."""

    def __init__(self, art: Canvas, title: str = "", explain: str = ""):
        self.art = art
        self.title = title or art.title
        self.explain = explain
        self.width = round(art.width)
        self.height = round(art.height)
        self.number = 0

    @property
    def png_base64(self) -> str:
        return self.art.png_base64()


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]
    weights: list[float] = field(default_factory=list)
    plain: bool = False  # label and value, needs no header row


@dataclass
class Section:
    id: str
    title: str
    blocks: list[Heading | Paragraph | ImageBlock | Table] = field(default_factory=list)


def pictures(found, explain: str = "") -> list[ImageBlock]:
    """One canvas, several or none as blocks of a chapter. Only the first is explained."""
    found = [] if found is None else [found] if isinstance(found, Canvas) else list(found)
    return [ArtBlock(art, explain="" if i else explain) for i, art in enumerate(found)]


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


def readable_inventory(kind: str, snapshot: Snapshot, say) -> Table:
    """Tables for the records that Prism delivers as nested data."""
    clusters = {c.uuid: c.name for c in snapshot.clusters}
    hosts = {h.uuid: h.name for c in snapshot.clusters for h in c.hosts}
    cluster, yes = "Cluster", bool_de
    if kind == "Virtual-Switch-Uplinks je Host":
        return Table(
            [say("Virtueller Switch", "Virtual switch", "Switch virtual"), cluster, "Host", "Uplinks", say("Aktiv", "Active", "Activo")],
            [
                [switch.name, clusters.get(u.cluster_uuid or "", "–"), hosts.get(u.host_uuid or "", u.host_uuid or "–"),
                 join_or_dash(u.uplinks), u.active_uplink or "–"]
                for switch in snapshot.networking.virtual_switches for u in switch.host_uplinks
            ],
            [1.1, 1.4, 1.5, 1.2, 0.8],
        )
    if kind == "AHV-Hochverfügbarkeit":
        return Table(
            [cluster, say("Neustart bei Ausfall", "Restart on failure", "Reinicio tras fallo"), say("Reservierung", "Reservation", "Reserva"),
             say("Ausfälle verkraftbar", "Failures tolerated", "Fallos tolerados"), say("Zustand", "State", "Estado")],
            [
                [c.name, yes(c.ahv_ha.failover_enabled), c.ahv_ha.reservation_type or "–",
                 "–" if c.ahv_ha.num_host_failures_to_tolerate is None else str(c.ahv_ha.num_host_failures_to_tolerate), c.ahv_ha.ha_state or "–"]
                for c in snapshot.clusters if c.ahv_ha is not None
            ],
            [1.4, 1.2, 1.3, 1.1, 1],
        )
    if kind == "Protection Policies":
        rows = []
        for policy in (snapshot.infrastructure_policies.protection_policies or []):
            sites = {
                str(loc.get("label") or i): ", ".join(clusters.get(x, x) for x in facts.site_of(loc))
                for i, loc in enumerate(policy.replication_locations or [])
            }
            configs = policy.replication_configurations or [{}]
            for config in configs:
                schedule = config.get("schedule") if isinstance(config.get("schedule"), dict) else {}
                rpo = schedule.get("recoveryPointObjectiveTimeSeconds")
                rows.append([
                    policy.name, sites.get(str(config.get("sourceLocationLabel")), "–"), sites.get(str(config.get("remoteLocationLabel")), "–"),
                    facts.rpo_label(rpo, say).removeprefix("RPO ") if isinstance(rpo, int) else "–",
                    str(schedule.get("recoveryPointType") or "–").replace("_", " ").lower(),
                ])
        return Table(
            ["Policy", say("Quelle", "Source", "Origen"), say("Ziel", "Destination", "Destino"), "RPO",
             say("Art der Sicherung", "Recovery point type", "Tipo de punto")],
            rows, [1.2, 1.4, 1.4, 0.7, 1.2],
        )
    if kind == "Recovery Plans":
        def place(location) -> str:
            return ", ".join(clusters.get(x, x) for x in facts.site_of(location)) or "–"

        return Table(
            ["Recovery Plan", say("Primärer Standort", "Primary site", "Sitio primario"), say("Ausweichstandort", "Recovery site", "Sitio de recuperación"), "Witness"],
            [[p.name, place(p.primary_location), place(p.recovery_location), say("ja", "yes", "sí") if p.witness else "–"]
             for p in snapshot.infrastructure_policies.recovery_plans or []],
            [1.5, 1.4, 1.4, 0.6],
        )
    names = {
        **clusters, **hosts, **{c.uuid: f"{c.key}: {c.value}" for c in snapshot.categories},
        **{n.uuid: n.name for c in snapshot.clusters for h in c.hosts for n in h.physical_nics or [] if n.uuid},
    }

    def named(*lists) -> str:
        """Prism names other records by their id, as plain text or as {"extId": …}."""
        found = [str(x.get("extId") or x.get("uuid") or "") if isinstance(x, dict) else str(x) for refs in lists for x in refs or []]
        return join_or_dash([names.get(x, x) for x in found if x])

    if kind == "Uplink-Bonds und LACP":
        def lacp(state) -> str:
            if isinstance(state, dict):
                state = ", ".join(f"{k}: {v}" for k, v in state.items() if isinstance(v, (str, int)))
            return str(state) if state not in (None, "", []) else "–"

        return Table(
            [cluster, "Host", "Bond", "NICs", say("Art", "Type", "Tipo"), "LACP"],
            [[named([b.cluster_uuid]), named([b.host_uuid]), b.name or b.uuid, named(b.host_nic_uuids), b.bond_type or "–", lacp(b.lacp_status)]
             for b in snapshot.networking.uplink_bonds or []],
            [1.4, 1.5, 0.9, 1, 1.3, 0.9],
        )
    policies = snapshot.infrastructure_policies
    description = say("Beschreibung", "Description", "Descripción")
    if kind == "VM-Host-Affinity":
        return Table(
            ["Policy", say("VMs mit", "VMs with", "VM con"), say("Laufen auf", "Run on", "Se ejecutan en"), description],
            [[p.name, named(p.vm_categories), named(p.host_categories, p.host_references, p.cluster_references), p.description or "–"]
             for p in policies.vm_host_affinity or []],
            [1.4, 1.2, 1.3, 2],
        )
    return Table(
        ["Policy", say("Getrennte VMs", "VMs kept apart", "VM separadas"), description],
        [[p.name, named(p.vm_categories), p.description or "–"] for p in policies.vm_anti_affinity or []],
        [1.4, 1.4, 2.4],
    )


SERVICE_SECTIONS = ("entscheidungen", "sicherheit", "kubernetes", "datenbanken", "volumes", "objects")
_UNSET = {
    "", "–", "—", "Nicht erfasst", "Nicht gemeldet", "nicht gemeldet", "Unbekannt", "unbekannt",
    "Von Prism nicht gemeldet", "Nicht verfügbar", "None",
}


def condense(section: Section, language: str) -> None:
    """Name missing values once below a table instead of repeating them in every row."""
    from app.renderers.i18n import translate_generated

    if section.id in {"datenqualitaet", "hinweise", "begriffe", "dokumentsteuerung", "massnahmen"}:
        return
    label = tr(language, "Nicht gemeldet: ", "Not reported: ", "No informado: ")
    blocks: list[Heading | Paragraph | ImageBlock | Table] = []
    for block in section.blocks:
        if not isinstance(block, Table) or not block.rows:
            blocks.append(block)
            continue
        missing: list[str] = []
        if len(block.headers) == 2 and block.headers[0] in {"Merkmal", "Einstellung", "Feld", "Attribute", "Atributo", "Metric", "Kennzahl", "Indicador", "Topic", "Thema", "Tema"}:
            block.plain = True
            missing = [row[0] for row in block.rows if str(row[1]).strip() in _UNSET]
            block.rows = [row for row in block.rows if str(row[1]).strip() not in _UNSET]
        elif len(block.headers) > 2:
            keep = [
                i for i in range(len(block.headers))
                if i == 0 or any(str(row[i]).strip() not in _UNSET for row in block.rows)
            ]
            if len(keep) < len(block.headers):
                missing = [h for i, h in enumerate(block.headers) if i not in keep]
                weights = block.weights if len(block.weights) == len(block.headers) else []
                block.headers = [block.headers[i] for i in keep]
                block.rows = [[row[i] for i in keep] for row in block.rows] if len(keep) > 1 else []
                block.weights = [weights[i] for i in keep] if weights else []
        if block.rows:
            blocks.append(block)
        elif missing and blocks and isinstance(blocks[-1], Heading) and blocks[-1].level > 2:
            heading = blocks.pop()
            blocks.append(Note(label + translate_generated(heading.text, language)))
            continue
        if missing:
            blocks.append(Note(label + ", ".join(translate_generated(m, language) for m in missing)))
    section.blocks = blocks


def number_figures(sections: list[Section]) -> list[Section]:
    number = 0
    for section in sections:
        for block in section.blocks:
            if isinstance(block, ImageBlock):
                number += 1
                block.number = number
    return sections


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
    say = lambda de, en, es: tr(options.language, de, en, es)  # noqa: E731
    look = dict(language=options.language, accent=options.accent_color)
    overview.blocks[1:1] = pictures(
        scenes.environment(snapshot, **look),
        say("Alle erfassten Cluster mit ihren Hosts und den gemeldeten Verbindungen.",
            "All collected clusters with their hosts and the reported connections.",
            "Todos los clústeres recopilados con sus hosts y conexiones."),
    )
    if options.include_topology:
        overview.blocks += pictures(
            scenes.racks(snapshot, **look),
            say("Positionen aus der Rackplanung in NutaFlow.", "Positions from the rack plan in NutaFlow.", "Posiciones del plan de racks en NutaFlow."),
        )
    resources = resource_rows(snapshot)
    summary = Section(
        "zusammenfassung",
        "Zusammenfassung",
        [
            *[Paragraph(part.strip()) for part in m.management_summary.split("\n\n") if part.strip()],
            *pictures(charts.overview(snapshot, baseline=baseline, **look)),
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
    summary.blocks[3:3] = [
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
                            tr(options.language, "Evidenz", "Evidence", "Evidencia"),
                        ],
                        [row[:5] for row in operational_rows],
                        [1.3, 1.5, 0.9, 0.8, 1.6],
                    ),
                ],
        )
        todo = list(dict.fromkeys(
            (row[0], row[7])
            for row, finding in zip(
                operational_rows, operational_findings(snapshot, options.operational), strict=True
            )
            if finding.status != "passed"
        ))
        if todo:
            operational_section.blocks += [
                Heading(say("Empfehlungen", "Recommendations", "Recomendaciones"), 3),
                Table(
                    [say("Prüfung", "Check", "Comprobación"), say("Empfehlung", "Recommendation", "Recomendación")],
                    [list(row) for row in todo],
                    [1, 3],
                ),
            ]
        sources = sorted({(row[5], row[6]) for row in operational_rows})
        operational_section.blocks.append(
            Note(say("Quellen: ", "Sources: ", "Fuentes: ") + "; ".join(f"{a}, {b}" for a, b in sources))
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
    hardware.blocks += pictures(
        scenes.chassis(snapshot, **look),
        say("Jede Zeile ist ein Host. Die Streifen rechts sind seine Disks.",
            "Every row is a host. The stripes on the right are its disks.",
            "Cada fila es un host. Las franjas de la derecha son sus discos."),
    )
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
            Table(
                ["Host", "BIOS", "BMC", "HBA"],
                [
                    [h.name, *(
                        " ".join(filter(None, [model, version])) or prism_value(None)
                        for model, version in (
                            (h.bios_model, h.bios_version), (h.bmc_model, h.bmc_version), (h.hba_model, h.hba_version)
                        )
                    )]
                    for h in c.hosts
                ],
                [1.3, 1.4, 1.4, 1.4],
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
                ["Container", "Maximale Kapazität", "RF", "Reserviert", "Kompression", "Deduplizierung", "Erasure Coding", "Verschlüsselung"],
                [
                    [
                        x.name,
                        bytes_to_gib(x.capacity_bytes),
                        value(x.replication_factor),
                        bytes_to_gib(x.reserved_capacity_bytes),
                        bool_de(x.compression_enabled)
                        + (f" ({x.compression_delay_seconds // 60} min)" if x.compression_enabled and x.compression_delay_seconds else ""),
                        bool_de(x.deduplication_enabled),
                        bool_de(x.erasure_coding_enabled),
                        bool_de(x.software_encryption_enabled),
                    ]
                    for x in c.storage_containers
                ],
                [1.6, 1.1, 0.4, 0.9, 1.1, 1.1, 1, 1.15],
            ),
            Paragraph(
                "Containerkapazitäten sind die gemeldeten Maximalwerte. Sie werden nicht "
                "zu einer physischen Gesamtkapazität addiert."
            ),
        ]
        disk_inventory.blocks.append(Heading(c.name))
        disk_inventory.blocks.append(
            Table(
                ["Host", "Slot", "Hersteller und Modell", "Seriennummer", "Tier", "Nutzbar / physisch", "Firmware", "Status"],
                [
                    [
                        h.name,
                        value(d.location),
                        " ".join(filter(None, [d.vendor, d.model])) or "Nicht erfasst",
                        d.serial or d.uuid,
                        value(d.tier),
                        f"{bytes_to_gib(d.capacity_bytes)} / {bytes_to_gib(d.physical_capacity_bytes)}"
                        if d.physical_capacity_bytes is not None else bytes_to_gib(d.capacity_bytes),
                        value(d.firmware_version),
                        " · ".join(
                            [
                                *([d.status] if d.status else ["Online"] if d.is_online else ["Offline"] if d.is_online is False else []),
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
                        ) or "Nicht erfasst",
                    ]
                    for h in c.hosts
                    for d in h.disks
                ],
                [1.15, 0.4, 1.5, 1.15, 0.75, 1.1, 0.8, 0.95],
            )
        )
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
                        ["VM", "Cluster", "Status", "vCPU", "RAM", "IP Adressen"],
                        [
                            [
                                v.name,
                                cluster_name(v.cluster_uuid),
                                value(v.power_state),
                                value(v.vcpus),
                                bytes_to_gib(v.memory_bytes),
                                join_or_dash(v.ip_addresses),
                            ]
                            for v in snapshot.vms
                        ],
                        [1.7, 1.4, 0.6, 0.5, 0.8, 1.4],
                    ),
                    Heading("VM GPU-Zuweisung", 3),
                    Table(
                        ["VM", "GPU", "Modus", "Status", "Datenquelle"],
                        [
                            [v.name, value(gpu.name), value(gpu.mode), value(gpu.status),
                             f"{gpu.source.namespace} {gpu.source.api_version}"]
                            for v in snapshot.vms for gpu in v.gpus or []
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
    from app.renderers import services as service_chapters

    sections += service_chapters.build(snapshot, options)
    health = service_chapters.health_blocks(snapshot, options)
    if health and not snapshot.alerts:
        sections.append(Section("alerts", "Alarme und Gesundheit", health))
    if snapshot.alerts:
        a = snapshot.alerts
        sections.append(
            Section(
                "alerts",
                "Alarme und Gesundheit",
                [
                    *health,
                    Heading(say("Benachrichtigung", "Notification", "Notificación")),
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
            security.blocks += [
                Heading(policy.name, 4),
                Paragraph(policy.description or "Keine Beschreibung."),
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
                *pictures(charts.rules(
                    say("Geplante Firewall-Verbindungen", "Planned firewall connections", "Conexiones de firewall previstas"),
                    [
                        (x.src_service or x.src_vlan, x.dst_service or x.dst_vlan, f"{x.protocol} {x.port}".strip(), "ALLOW", False)
                        for x in nf.firewall_matrix_vlan
                    ],
                    **look,
                )),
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
            flow.blocks += [
                Heading(name or "Unbenannte Policy", 3),
                Paragraph(
                    f"Typ: {rules[0].policy_type or 'Unbekannt'} · Zustand: "
                    f"{rules[0].policy_state or 'Unbekannt'}"
                ),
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
        flow_chapter.blocks += flow_insights(flow_snapshot, baseline, **look)
        flow_chapter.blocks += [
            Heading("Security Policies"),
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
    idle = []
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
                if link_status == "Down" and not switch_port:
                    idle.append((host.name, nic.name or nic.uuid))
                    continue
                nic_rows.append([
                    f"{cluster.name} / {host.name}", nic.name or "–", link_status, link_speed,
                    switch_port or "–", str(nic.switch_vlan_id) if nic.switch_vlan_id is not None else "–",
                ])
    if nic_rows or idle:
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
        if idle:
            by_host = defaultdict(list)
            for host_name, nic_name in idle:
                by_host[host_name].append(nic_name)
            by_id["netzwerk"].blocks.append(Note(
                say("Ohne Verbindung: ", "Not connected: ", "Sin conexión: ")
                + "; ".join(f"{host_name} {', '.join(names)}" for host_name, names in by_host.items())
            ))
    for section_id, german, english, rows in inventory_tables(snapshot, include_host_nics=False):
        if not rows:
            continue
        discovery_sections.add(section_id)
        by_id[section_id].blocks += [
            Heading(say(german, english, {
                "Virtual-Switch-Uplinks je Host": "Enlaces del switch virtual por host",
                "Uplink-Bonds und LACP": "Agrupaciones de enlaces y LACP",
                "AHV-Hochverfügbarkeit": "Alta disponibilidad de AHV",
                "VM-Host-Affinity": "Afinidad entre VM y host",
                "VM-VM-Anti-Affinity": "Anti-afinidad entre VM",
                "Protection Policies": "Políticas de protección",
                "Recovery Plans": "Planes de recuperación",
            }[german])),
            readable_inventory(german, snapshot, say),
        ]

    def illustrate(section_id: str, found, explain: str = "") -> None:
        blocks = pictures(found, explain)
        if blocks and section_id in by_id:
            by_id[section_id].blocks[:0] = blocks
            discovery_sections.add(section_id)

    if options.include_topology:
        illustrate("netzwerk", [*scenes.cabling(snapshot, **look), *scenes.network(snapshot, **look)],
                   say("Gezeigt werden nur gemeldete Nachbarn und geplante Kabel. Rot heißt: Es fehlt ein zweiter Weg.",
                       "Only reported neighbors and planned cables are shown. Red means a second path is missing.",
                       "Solo vecinos informados y cables previstos. Rojo: falta la segunda ruta."))
        illustrate("datensicherung", scenes.recovery(snapshot, **look),
                   say("Wer wohin repliziert. Die Nummern führen zur Liste darunter.",
                       "Who replicates where. The numbers lead to the list below.",
                       "Quién replica y adónde. Los números llevan a la lista."))
    if options.include_storage_diagram:
        illustrate("storage", charts.storage(snapshot, baseline=baseline, **look),
                   say("Die Prognose verlängert das Wachstum zwischen zwei Ständen als gerade Linie. Sie ist keine Zusage.",
                       "The forecast extends the growth between two snapshots as a straight line. It is not a promise.",
                       "El pronóstico prolonga en línea recta el crecimiento entre dos estados."))
    illustrate("kapazitaet-resilienz", charts.failure(snapshot, **look),
               say("Geprüft wird nur der Arbeitsspeicher laufender VMs beim Verlust des größten Hosts. CPU und Regeln für die Platzierung zählen nicht mit.",
                   "Only the memory of running VMs is checked for the loss of the largest host. CPU and placement rules are not included.",
                   "Solo se comprueba la memoria de las VM activas al perder el host mayor."))
    illustrate("lizenzen" if any(x.expiry_date for x in snapshot.licenses) else "versionsabweichungen",
               charts.timeline(snapshot, **look))
    if baseline is not None:
        by_id["aenderungen"].blocks[1:1] = pictures(charts.changes(snapshot, baseline, **look)) + pictures(
            charts.history(snapshot, **look),
            say("Jeder Balken ist eine automatische Erfassung. Verglichen wird mit dem Stand davor.",
                "Every bar is one automatic collection, compared with the one before.",
                "Cada barra es una captura automática, comparada con la anterior."))
    for entry in evidence_rows:
        target_section = by_id.get(entry.section)
        if target_section is None or entry.status in {"Erfasst", "Erfasst, keine Einträge"}:
            continue
        target_section.blocks.insert(
            0,
            Note(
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
        "alerts": snapshot.alerts is not None or bool(health),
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
            "sicherheit",
            "entscheidungen",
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
            *SERVICE_SECTIONS,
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
    # Texts that somebody wrote for this document are no choice of chapters. They always belong to it.
    selected.update({"zusammenfassung", "umgebung", "hinweise"}, (s.id for s in sections if s.id.startswith("text-")))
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
        "entscheidungen",
        "cluster-steckbriefe",
        "kapazitaet-resilienz",
        "cluster",
        "prism-central",
        "software",
        "netzwerk",
        "storage",
        "files",
        "volumes",
        "objects",
        "kubernetes",
        "datenbanken",
        "datensicherung",
        "sicherheit",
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
    for section in sections:
        condense(section, options.language)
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
