# ruff: noqa: E501
"""VMware As Built content model -- the vCenter counterpart of app.renderers.report.

Builds the same `Section` / `Table` / `Paragraph` blocks the Nutanix report uses, so the
HTML, Markdown and Word renderers draw both without knowing the platform. Unlike the
Nutanix report (German source text translated afterwards), every string here is picked
per language with `tr()` while the content is built -- DE / EN / ES from the start.

Only snapshot values are reported; absent data is never described as disabled.
"""

from __future__ import annotations

from app.hardware import ordered_inventory

from collections import Counter, defaultdict

from app.models.report import ReportOptions
from app.models.vmware_snapshot import VmwareSnapshot, VmwareVm
from app.renderers.common import group_chapters
from app.renderers.i18n import tr, translate_status
from app.renderers.art import charts, scenes
from app.renderers.art import vmware as plans
from app.renderers.report import ArtBlock, Heading, Paragraph, Section, Table, condense, pictures
from app.renderers.vmware_report_ext import extended_findings, extended_sections

_GIB = 1024**3
_MIB_PER_GIB = 1024

_COMPACT = {
    "zusammenfassung",
    "aenderungen",
    "umgebung",
    "vcenter",
    "infrastruktur",
    "clusterkonfig",
    "alarme",
    "massnahmen",
    "datenqualitaet",
    "hinweise",
}
_HANDOVER = _COMPACT | {
    "host-hardware",
    "storage",
    "netzwerk",
    "vswitch",
    "vms",
    "tags",
    "lizenzen",
    "zugriff",
    "betriebshandbuch",
}
_ORDER = [
    "zusammenfassung", "aenderungen", "umgebung", "vcenter", "infrastruktur", "clusterkonfig", "host-hardware",
    "storage", "netzwerk", "vswitch", "vms", "tags", "lizenzen", "zugriff", "alarme",
    "massnahmen", "betriebshandbuch", "datenqualitaet", "hinweise", "vm-disks", "vm-nics", "host-netzwerk",
]  # fmt: skip
_APPENDICES = {"vm-disks", "vm-nics", "host-netzwerk"}


def _dash(v: object) -> str:
    return "–" if v is None or v == "" else str(v)


def _power(language: str, value: str | None) -> str:
    return {
        "POWERED_ON": tr(language, "läuft", "running", "activa"), "POWERED_OFF": tr(language, "aus", "off", "apagada"),
        "SUSPENDED": tr(language, "angehalten", "suspended", "suspendida"), "STANDBY": "Standby",
        "RUNNING": tr(language, "läuft", "running", "activa"), "NOT_RUNNING": tr(language, "aus", "off", "apagada"),
        "CONNECTED": tr(language, "verbunden", "connected", "conectado"), "DISCONNECTED": tr(language, "getrennt", "disconnected", "desconectado"),
        "NOT_RESPONDING": tr(language, "antwortet nicht", "not responding", "sin respuesta"),
    }.get(value or "", _dash(value))


def _gib(value: int | None) -> str:
    return "–" if value is None else f"{value / _GIB:.0f}" if value >= 100 * _GIB else f"{value / _GIB:.1f}"


def _yn(language: str, value: bool | None) -> str:
    if value is None:
        return tr(language, "unbekannt", "unknown", "desconocido")
    return tr(language, "ja", "yes", "sí") if value else tr(language, "nein", "no", "no")


def _pct(used: int, total: int) -> str:
    return f"{used / total * 100:.0f} %" if total else "–"


def build_vmware_report(
    snapshot: VmwareSnapshot,
    *,
    baseline: VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> list[Section]:
    snapshot = ordered_inventory(snapshot)
    options = options or ReportOptions()
    lang = options.language

    def t(de: str, en: str, es: str) -> str:
        return tr(lang, de, en, es)

    m = snapshot.metadata
    vc = snapshot.vcenter
    clusters = {c.id: c for c in snapshot.clusters}
    hosts = {h.id: h for h in snapshot.hosts}
    networks = {n.id: n for n in snapshot.networks}

    vms_by_host: dict[str, list[VmwareVm]] = defaultdict(list)
    vms_by_ds: dict[str, list[VmwareVm]] = defaultdict(list)
    vms_by_net: dict[str, set[str]] = defaultdict(set)
    for vm in snapshot.vms:
        if vm.host_id:
            vms_by_host[vm.host_id].append(vm)
        for ds_id in vm.datastore_ids:
            vms_by_ds[ds_id].append(vm)
        for nic in vm.nics:
            if nic.network_id:
                vms_by_net[nic.network_id].add(vm.id)
    on = [v for v in snapshot.vms if v.power_state == "POWERED_ON"]
    total_vcpu = sum(v.cpu_count or 0 for v in snapshot.vms)
    total_mem_gib = sum(v.memory_mib or 0 for v in snapshot.vms) / _MIB_PER_GIB
    total_disk = sum(d.capacity_bytes or 0 for v in snapshot.vms for d in v.disks)
    cap = sum(d.capacity_bytes or 0 for d in snapshot.datastores)
    free = sum(d.free_bytes or 0 for d in snapshot.datastores)
    hosts_by_cluster = Counter(h.cluster_id for h in snapshot.hosts)
    vms_by_cluster: Counter[str | None] = Counter(
        hosts[v.host_id].cluster_id for v in snapshot.vms if v.host_id in hosts
    )

    def cluster_name(cid: str | None) -> str:
        return (
            clusters[cid].name
            if cid in clusters
            else t("Nicht zugeordnet", "Unassigned", "Sin asignar")
        )

    # ---- findings ---------------------------------------------------------------
    findings: list[list[str]] = []

    def finding(prio: str, area: str, what: str, action: str) -> None:
        findings.append([prio, area, what, action])

    hi, mid, lo = (
        t("Hoch", "High", "Alta"),
        t("Mittel", "Medium", "Media"),
        t("Niedrig", "Low", "Baja"),
    )
    for h in snapshot.hosts:
        if h.connection_state and h.connection_state != "CONNECTED":
            finding(
                hi,
                f"Host {h.name}",
                t(
                    f"Verbindungsstatus {h.connection_state}.",
                    f"Connection state {h.connection_state}.",
                    f"Estado de conexión {h.connection_state}.",
                ),
                t(
                    "Erreichbarkeit und HA-Status prüfen.",
                    "Check reachability and HA state.",
                    "Comprobar accesibilidad y estado de HA.",
                ),
            )
    for c in snapshot.clusters:
        if c.ha_enabled is False:
            finding(
                hi,
                f"Cluster {c.name}",
                t(
                    "vSphere HA ist deaktiviert.",
                    "vSphere HA is disabled.",
                    "vSphere HA está desactivado.",
                ),
                t(
                    "HA aktivieren, sofern kein bewusster Ausschluss besteht.",
                    "Enable HA unless intentionally excluded.",
                    "Activar HA salvo exclusión intencionada.",
                ),
            )
        if c.drs_enabled is False:
            finding(
                lo,
                f"Cluster {c.name}",
                t("DRS ist deaktiviert.", "DRS is disabled.", "DRS está desactivado."),
                t(
                    "Lastverteilung prüfen.",
                    "Review load balancing.",
                    "Revisar el balanceo de carga.",
                ),
            )
    for d in snapshot.datastores:
        if d.capacity_bytes and d.free_bytes is not None:
            used = 1 - d.free_bytes / d.capacity_bytes
            if used >= 0.9:
                finding(
                    hi,
                    f"Datastore {d.name}",
                    t(f"{used:.0%} belegt.", f"{used:.0%} used.", f"{used:.0%} ocupado."),
                    t(
                        "Kapazität erweitern oder VMs verschieben.",
                        "Add capacity or move VMs.",
                        "Ampliar capacidad o mover VMs.",
                    ),
                )
            elif used >= 0.8:
                finding(
                    mid,
                    f"Datastore {d.name}",
                    t(f"{used:.0%} belegt.", f"{used:.0%} used.", f"{used:.0%} ocupado."),
                    t("Kapazitätsplanung durchführen.", "Plan capacity.", "Planificar capacidad."),
                )
        if d.accessible is False:
            finding(
                hi,
                f"Datastore {d.name}",
                t("Nicht erreichbar.", "Not accessible.", "No accesible."),
                t("Anbindung prüfen.", "Check connectivity.", "Comprobar conectividad."),
            )
    no_tools = [v for v in on if v.tools_run_state and v.tools_run_state != "RUNNING"]
    if no_tools:
        finding(
            mid,
            "VMware Tools",
            t(
                f"{len(no_tools)} laufende VM(s) ohne laufende VMware Tools.",
                f"{len(no_tools)} powered-on VM(s) without running VMware Tools.",
                f"{len(no_tools)} VM(s) encendida(s) sin VMware Tools en ejecución.",
            ),
            t(
                "Tools installieren/starten (Gastdaten, Quiesce-Backups).",
                "Install/start Tools (guest data, quiesced backups).",
                "Instalar/iniciar Tools (datos del invitado, copias consistentes).",
            ),
        )
    old_hw = [
        v
        for v in snapshot.vms
        if v.hardware_version
        and v.hardware_version.removeprefix("VMX_").isdigit()
        and int(v.hardware_version.removeprefix("VMX_")) < 13
    ]
    if old_hw:
        finding(
            lo,
            "VM-Hardware",
            t(
                f"{len(old_hw)} VM(s) mit Hardwareversion < 13.",
                f"{len(old_hw)} VM(s) with hardware version < 13.",
                f"{len(old_hw)} VM(s) con versión de hardware < 13.",
            ),
            t(
                "Hardwareversion bei Gelegenheit anheben.",
                "Upgrade hardware version when convenient.",
                "Actualizar la versión de hardware cuando sea posible.",
            ),
        )
    off = len(snapshot.vms) - len(on)
    if snapshot.vms and off / len(snapshot.vms) >= 0.5:
        finding(
            lo,
            "VMs",
            t(
                f"{off} von {len(snapshot.vms)} VMs sind ausgeschaltet.",
                f"{off} of {len(snapshot.vms)} VMs are powered off.",
                f"{off} de {len(snapshot.vms)} VMs están apagadas.",
            ),
            t(
                "Aufräumen/Archivieren prüfen.",
                "Review for cleanup/archival.",
                "Revisar limpieza/archivo.",
            ),
        )
    findings += extended_findings(snapshot, t, hi, mid, lo)
    findings.sort(key=lambda r: [hi, mid, lo].index(r[0]))

    # ---- sections ---------------------------------------------------------------
    host_de = host_en = f" {vc.hostname}" if vc and vc.hostname else ""
    summary = Section(
        "zusammenfassung",
        t("Zusammenfassung", "Executive summary", "Resumen ejecutivo"),
        [
            Paragraph(
                t(
                    f"Erfasst wurde das vCenter{host_de} (Version {m.vcenter_version}) von {m.customer_name} am {m.created_at.strftime('%d.%m.%Y')}: {len(snapshot.datacenters)} Datacenter, {len(snapshot.clusters)} Cluster, {len(snapshot.hosts)} Hosts, {len(snapshot.datastores)} Datastores und {len(snapshot.vms)} VMs.",
                    f"The vCenter{host_en} (version {m.vcenter_version}) of {m.customer_name} was collected on {m.created_at.strftime('%Y-%m-%d')}: {len(snapshot.datacenters)} datacenters, {len(snapshot.clusters)} clusters, {len(snapshot.hosts)} hosts, {len(snapshot.datastores)} datastores and {len(snapshot.vms)} VMs.",
                    f"Se recopiló el vCenter{host_en} (versión {m.vcenter_version}) de {m.customer_name} el {m.created_at.strftime('%d/%m/%Y')}: {len(snapshot.datacenters)} datacenters, {len(snapshot.clusters)} clústeres, {len(snapshot.hosts)} hosts, {len(snapshot.datastores)} datastores y {len(snapshot.vms)} VMs.",
                )
                if vc
                else t(
                    "Das vCenter wurde erfasst.",
                    "The vCenter was collected.",
                    "Se recopiló el vCenter.",
                )
            ),
            Table(
                [t("Kennzahl", "Metric", "Indicador"), t("Wert", "Value", "Valor")],
                [
                    [
                        t(
                            "VMs gesamt / eingeschaltet",
                            "VMs total / powered on",
                            "VMs total / encendidas",
                        ),
                        f"{len(snapshot.vms)} / {len(on)}",
                    ],
                    [
                        t("vCPUs (alle VMs)", "vCPUs (all VMs)", "vCPUs (todas las VMs)"),
                        str(total_vcpu),
                    ],
                    [
                        t("RAM (alle VMs)", "RAM (all VMs)", "RAM (todas las VMs)"),
                        f"{total_mem_gib:.0f} GiB",
                    ],
                    [
                        t("Provisionierte Disks", "Provisioned disks", "Discos aprovisionados"),
                        f"{total_disk / _GIB:.0f} GiB",
                    ],
                    [
                        t(
                            "Datastore-Kapazität / frei",
                            "Datastore capacity / free",
                            "Capacidad / libre de datastores",
                        ),
                        f"{cap / _GIB:.0f} / {free / _GIB:.0f} GiB ({_pct(cap - free, cap)} {t('belegt', 'used', 'ocupado')})",
                    ],
                    [
                        t(
                            "Befunde (hoch / mittel / niedrig)",
                            "Findings (high / medium / low)",
                            "Hallazgos (alta / media / baja)",
                        ),
                        f"{sum(f[0] == hi for f in findings)} / {sum(f[0] == mid for f in findings)} / {sum(f[0] == lo for f in findings)}",
                    ],
                ],
                [2, 1],
            ),
        ],
    )

    doc_rows = [
        [t("Kunde", "Customer", "Cliente"), m.customer_name],
        [t("Projekt", "Project", "Proyecto"), _dash(m.project_name)],
        [t("Dokumentversion", "Document version", "Versión del documento"), m.document_version],
        ["Status", translate_status(m.document_status, lang)],
        [t("Erstellt von", "Created by", "Creado por"), m.created_by],
        [t("Erfassung", "Collected", "Recopilación"), m.created_at.isoformat()],
        ["vCenter", m.vcenter_version],
        ["NutaDoc", _dash(m.nutadoc_version)],
    ]
    umgebung = Section(
        "umgebung",
        t("Umgebung und Installation", "Environment and installation", "Entorno e instalación"),
        [
            Paragraph(
                t(
                    f"Diese As Built Dokumentation beschreibt die erfasste VMware-Umgebung von {m.customer_name} zum {m.created_at.strftime('%d.%m.%Y')}. Der Erfassungsstand und offene Punkte sind am Ende des Dokuments aufgeführt.",
                    f"This As Built documentation describes the collected VMware environment of {m.customer_name} as of {m.created_at.strftime('%Y-%m-%d')}. The collection status and open points are listed at the end of the document.",
                    f"Esta documentación As Built describe el entorno VMware recopilado de {m.customer_name} a fecha {m.created_at.strftime('%d/%m/%Y')}. El estado de la recopilación y los puntos abiertos figuran al final del documento.",
                )
            ),
            Heading(
                t("Dokumentinformationen", "Document information", "Información del documento")
            ),
            Table(
                [t("Merkmal", "Attribute", "Atributo"), t("Stand", "Value", "Valor")],
                doc_rows,
                [1, 3],
            ),
            Heading(
                t(
                    "Installationsort und Ansprechpartner",
                    "Location and contact",
                    "Ubicación y contacto",
                )
            ),
            Table(
                [t("Merkmal", "Attribute", "Atributo"), t("Angabe", "Details", "Detalle")],
                [
                    [t("Standort", "Site", "Ubicación"), _dash(m.site)],
                    [t("Ansprechpartner", "Contact", "Contacto"), _dash(m.contact)],
                ],
                [1, 3],
            ),
        ],
    )

    vcenter = Section("vcenter", "vCenter Server", [])
    if vc:
        vcenter.blocks += [
            Table(
                [t("Merkmal", "Attribute", "Atributo"), t("Wert", "Value", "Valor")],
                [
                    [t("Produkt", "Product", "Producto"), _dash(vc.product)],
                    ["Version / Build", f"{_dash(vc.version)} / {_dash(vc.build)}"],
                    [t("Bereitstellung", "Deployment", "Despliegue"), _dash(vc.deployment_type)],
                    [t("Beschreibung", "Summary", "Descripción"), _dash(vc.summary)],
                    [
                        t("Release-Datum", "Release date", "Fecha de versión"),
                        _dash(vc.release_date),
                    ],
                    [t("Installiert am", "Installed on", "Instalado el"), _dash(vc.install_time)],
                    [t("Hostname", "Hostname", "Nombre de host"), _dash(vc.hostname)],
                    ["DNS", ", ".join(vc.dns_servers) or "–"],
                    ["NTP", ", ".join(vc.ntp_servers) or "–"],
                    [
                        t("Zeitsynchronisation", "Time sync", "Sincronización horaria"),
                        _dash(vc.time_sync_mode),
                    ],
                    [t("Zeitzone", "Time zone", "Zona horaria"), _dash(vc.time_zone)],
                ],
                [1, 2],
            ),
            Heading(t("Systemzustand", "System health", "Estado del sistema")),
            Table(
                [t("Komponente", "Component", "Componente"), "Status"],
                [[h.component, h.status] for h in vc.health],
                [1, 1],
            ),
            Heading(t("Dienste", "Services", "Servicios")),
            Table(
                [
                    t("Dienst", "Service", "Servicio"),
                    t("Beschreibung", "Description", "Descripción"),
                    "Status",
                ],
                [[s.name, s.description, s.state] for s in vc.services],
                [1, 2, 1],
            ),
        ]
    else:
        vcenter.blocks.append(
            Paragraph(
                t(
                    "Zum vCenter selbst liegen keine Daten vor.",
                    "No data on the vCenter itself.",
                    "No hay datos del propio vCenter.",
                )
            )
        )

    infra = Section(
        "infrastruktur",
        t("Infrastruktur", "Infrastructure", "Infraestructura"),
        [
            Heading(t("Datacenter", "Datacenters", "Datacenters")),
            Table(
                [t("Datacenter", "Datacenter", "Datacenter"), t("Hosts", "Hosts", "Hosts"), "VMs"],
                [
                    [
                        d.name,
                        str(sum(1 for h in snapshot.hosts if h.datacenter_id == d.id)),
                        str(
                            sum(
                                1
                                for v in snapshot.vms
                                if v.host_id in hosts and hosts[v.host_id].datacenter_id == d.id
                            )
                        ),
                    ]
                    for d in sorted(snapshot.datacenters, key=lambda x: x.name)
                ],
                [2, 1, 1],
            ),
            Heading(t("Cluster", "Clusters", "Clústeres")),
            Table(
                [
                    t("Cluster", "Cluster", "Clúster"),
                    "HA",
                    "DRS",
                    t("Hosts", "Hosts", "Hosts"),
                    "VMs",
                    "vCPUs",
                    "RAM (GiB)",
                ],
                [
                    [
                        c.name,
                        _yn(lang, c.ha_enabled),
                        _yn(lang, c.drs_enabled),
                        str(hosts_by_cluster[c.id]),
                        str(vms_by_cluster[c.id]),
                        str(
                            sum(
                                v.cpu_count or 0
                                for h in snapshot.hosts
                                if h.cluster_id == c.id
                                for v in vms_by_host[h.id]
                            )
                        ),
                        f"{sum(v.memory_mib or 0 for h in snapshot.hosts if h.cluster_id == c.id for v in vms_by_host[h.id]) / _MIB_PER_GIB:.0f}",
                    ]
                    for c in sorted(snapshot.clusters, key=lambda x: x.name)
                ],
                [2, 0.6, 0.6, 0.7, 0.7, 0.8, 1],
            ),
            Heading(t("Hosts", "Hosts", "Hosts")),
            Table(
                [
                    t("Host", "Host", "Host"),
                    t("Cluster", "Cluster", "Clúster"),
                    t("Verbindung", "Connection", "Conexión"),
                    t("Betrieb", "Power", "Energía"),
                    "VMs",
                ],
                [
                    [
                        h.name,
                        cluster_name(h.cluster_id),
                        _power(lang, h.connection_state),
                        _power(lang, h.power_state),
                        str(len(vms_by_host[h.id])),
                    ]
                    for h in sorted(
                        snapshot.hosts, key=lambda x: (cluster_name(x.cluster_id), x.name)
                    )
                ],
                [2, 1.5, 1, 1, 0.6],
            ),
            Heading(t("Ressourcenpools", "Resource pools", "Pools de recursos")),
            Table(
                [
                    t("Pool", "Pool", "Pool"),
                    t("Cluster", "Cluster", "Clúster"),
                    t(
                        "CPU Reservierung / Limit (MHz)",
                        "CPU reservation / limit (MHz)",
                        "CPU reserva / límite (MHz)",
                    ),
                    t(
                        "RAM Reservierung / Limit (MiB)",
                        "RAM reservation / limit (MiB)",
                        "RAM reserva / límite (MiB)",
                    ),
                    t("Shares CPU", "CPU shares", "Shares CPU"),
                ],
                [
                    [
                        p.name,
                        next((c.name for c in snapshot.clusters if c.resource_pool_id == p.id), "–"),
                        f"{_dash(p.cpu.reservation) if p.cpu else '–'} / {_dash(p.cpu.limit) if p.cpu else '–'}",
                        f"{_dash(p.memory.reservation) if p.memory else '–'} / {_dash(p.memory.limit) if p.memory else '–'}",
                        f"{_dash(p.cpu.shares_level)} ({_dash(p.cpu.shares)})" if p.cpu else "–",
                    ]
                    for p in sorted(snapshot.resource_pools, key=lambda x: x.name)
                ],
                [1.2, 1.2, 1.5, 1.5, 1.1],
            ),
        ],
    )

    storage = Section(
        "storage",
        t("Storage", "Storage", "Almacenamiento"),
        [
            Table(
                [
                    t("Datastore", "Datastore", "Datastore"),
                    t("Typ", "Type", "Tipo"),
                    "GiB",
                    t("Frei (GiB)", "Free (GiB)", "Libre (GiB)"),
                    t("Belegt", "Used", "Ocupado"),
                    t("Erreichbar", "Accessible", "Accesible"),
                    "VMs",
                ],
                [
                    [
                        d.name,
                        _dash(d.type),
                        _gib(d.capacity_bytes),
                        _gib(d.free_bytes),
                        _pct((d.capacity_bytes or 0) - (d.free_bytes or 0), d.capacity_bytes or 0),
                        _yn(lang, d.accessible),
                        str(len(vms_by_ds[d.id])),
                    ]
                    for d in sorted(snapshot.datastores, key=lambda x: x.name)
                ],
                [2.5, 0.8, 0.9, 0.9, 0.8, 0.9, 0.6],
            ),
        ],
    )

    netzwerk = Section(
        "netzwerk",
        t("Netzwerk", "Networking", "Redes"),
        [
            Paragraph(
                t(
                    "Portgruppen und Netzwerke, wie sie das vCenter meldet. Switch-Konfiguration, Uplinks und VLAN-IDs stehen im Kapitel „Virtuelle Switches und VLANs“.",
                    "Port groups and networks as reported by the vCenter. Switch configuration, uplinks and VLAN IDs are in the chapter “Virtual switches and VLANs”.",
                    "Grupos de puertos y redes según el vCenter. La configuración de switches, uplinks y VLAN figura en el capítulo «Switches virtuales y VLAN».",
                )
            ),
            Table(
                [t("Netzwerk", "Network", "Red"), t("Typ", "Type", "Tipo"), "VMs"],
                [
                    [n.name, _dash(n.type), str(len(vms_by_net[n.id]))]
                    for n in sorted(snapshot.networks, key=lambda x: x.name)
                ],
                [3, 2, 0.7],
            ),
        ],
    )

    def net_name(nic_net: str, fallback: str) -> str:
        return networks[nic_net].name if nic_net in networks else (fallback or nic_net or "–")

    vms = Section(
        "vms",
        t("Virtuelle Maschinen", "Virtual machines", "Máquinas virtuales"),
        [
            Paragraph(
                t(
                    f"{len(snapshot.vms)} VMs, davon {len(on)} eingeschaltet.",
                    f"{len(snapshot.vms)} VMs, {len(on)} powered on.",
                    f"{len(snapshot.vms)} VMs, {len(on)} encendidas.",
                )
            ),
            Table(
                [
                    t("VM", "VM", "VM"),
                    t("Zustand", "State", "Estado"),
                    "vCPU",
                    "RAM (GiB)",
                    t("Gast-OS", "Guest OS", "SO invitado"),
                    "IP",
                    t("Host", "Host", "Host"),
                    "Tools",
                ],
                [
                    [
                        v.name,
                        _power(lang, v.power_state),
                        _dash(v.cpu_count),
                        f"{(v.memory_mib or 0) / _MIB_PER_GIB:.1f}",
                        v.guest_full_name or v.guest_os or "–",
                        ", ".join(v.ip_addresses) or "–",
                        hosts[v.host_id].name if v.host_id in hosts else "–",
                        _power(lang, v.tools_run_state),
                    ]
                    for v in sorted(snapshot.vms, key=lambda x: x.name.lower())
                ],
                [1.6, 1, 0.5, 0.7, 1.8, 1.1, 1.5, 0.9],
            ),
        ],
    )

    cats = {c.id: c for c in snapshot.tag_categories}
    tag_names: dict[str, list[str]] = defaultdict(list)
    for tg in snapshot.tags:
        tag_names[tg.category_id].append(tg.name)
    tags = Section(
        "tags",
        t("Tags und Kategorien", "Tags and categories", "Etiquetas y categorías"),
        [
            Table(
                [
                    t("Kategorie", "Category", "Categoría"),
                    t("Kardinalität", "Cardinality", "Cardinalidad"),
                    t("Anzahl Tags", "Tags", "Etiquetas"),
                    t("Tags", "Tags", "Etiquetas"),
                ],
                [
                    [
                        c.name,
                        _dash(c.cardinality),
                        str(len(tag_names[c.id])),
                        ", ".join(sorted(tag_names[c.id])[:12])
                        + (" …" if len(tag_names[c.id]) > 12 else ""),
                    ]
                    for c in sorted(cats.values(), key=lambda x: x.name)
                ],
                [1.5, 1, 0.8, 4],
            ),
        ],
    )

    massnahmen = Section(
        "massnahmen",
        t("Maßnahmenplan", "Action plan", "Plan de acciones"),
        [
            Table(
                [
                    t("Priorität", "Priority", "Prioridad"),
                    t("Bereich", "Area", "Área"),
                    t("Befund", "Finding", "Hallazgo"),
                    t("Empfehlung", "Recommendation", "Recomendación"),
                ],
                findings,
                [0.8, 1.4, 2.5, 2.5],
            )
            if findings
            else Paragraph(
                t(
                    "Aus den erfassten Daten ergeben sich keine automatischen Befunde.",
                    "The collected data yields no automatic findings.",
                    "Los datos recopilados no generan hallazgos automáticos.",
                )
            ),
        ],
    )

    runbook_rows = [
        (
            t("Wartungsfenster", "Maintenance window", "Ventana de mantenimiento"),
            m.maintenance_window,
        ),
        (
            t("Eskalationskontakt", "Escalation contact", "Contacto de escalado"),
            m.escalation_contact,
        ),
        (
            t("Startverfahren", "Startup procedure", "Procedimiento de arranque"),
            m.startup_procedure,
        ),
        (
            t("Shutdown-Verfahren", "Shutdown procedure", "Procedimiento de apagado"),
            m.shutdown_procedure,
        ),
        (
            t("Backup-Prüfung", "Backup validation", "Validación de copias"),
            m.backup_validation_notes,
        ),
        (
            t("Zertifikatsübersicht", "Certificate overview", "Resumen de certificados"),
            m.certificate_notes,
        ),
        (t("Betriebshinweise", "Operational notes", "Notas operativas"), m.operational_notes),
    ]
    betrieb = Section(
        "betriebshandbuch",
        t("Betriebshandbuch", "Operations runbook", "Manual de operaciones"),
        [
            Table(
                [t("Thema", "Topic", "Tema"), t("Angabe", "Details", "Detalle")],
                [[a, _dash(b)] for a, b in runbook_rows],
                [1, 3],
            )
        ],
    )

    run_status = {r.collector: r.status for r in snapshot.collection_runs}
    status_text = {
        "completed": t("Erfasst", "Collected", "Recopilado"),
        "with_errors": t("Teilweise erfasst", "Partially collected", "Recopilado parcialmente"),
        "failed": t("Fehlgeschlagen", "Failed", "Fallido"),
        "not_requested": t("Nicht angefordert", "Not requested", "No solicitado"),
    }
    quality = Section(
        "datenqualitaet",
        t(
            "Datenqualität und Nachvollziehbarkeit",
            "Data quality and traceability",
            "Calidad de datos y trazabilidad",
        ),
        [
            Table(
                [t("Bereich", "Area", "Área"), "Status"],
                [[k, status_text.get(v, v)] for k, v in run_status.items()],
                [2, 1],
            ),
            Heading(t("Sammlungsfehler", "Collection errors", "Errores de recopilación")),
            Table(
                [t("Bereich", "Area", "Área"), t("Meldung", "Message", "Mensaje")],
                [[e.namespace, e.message] for e in snapshot.collection_errors],
                [1, 4],
            ),
        ],
    )

    hinweise = Section(
        "hinweise",
        t("Hinweise", "Notes", "Notas"),
        [
            Paragraph(
                t(
                    "Die Erfassung erfolgt ausschließlich lesend über die vCenter-API. Nicht enthalten sind Angaben, die das vCenter nicht oder nur mit höheren Rechten liefert (siehe Datenqualität). Fehlende Werte sind als „–“ gekennzeichnet und bedeuten nicht, dass eine Funktion deaktiviert ist.",
                    "Collection is strictly read-only via the vCenter API. Anything the vCenter does not provide, or only with higher privileges, is not included (see Data quality). Missing values are shown as “–” and do not mean a feature is disabled.",
                    "La recopilación es estrictamente de solo lectura mediante la API de vCenter. No se incluye lo que vCenter no proporciona o solo con más privilegios (véase Calidad de datos). Los valores ausentes se muestran como «–» y no significan que una función esté desactivada.",
                )
            )
        ],
    )

    disks = Section(
        "vm-disks",
        t("Anhang VM-Disks", "Appendix VM disks", "Anexo Discos de VM"),
        [
            Table(
                [
                    t("VM", "VM", "VM"),
                    t("Disk", "Disk", "Disco"),
                    t("Typ", "Type", "Tipo"),
                    "GiB",
                    t("Datei", "File", "Archivo"),
                ],
                [
                    [v.name, d.label, _dash(d.type), _gib(d.capacity_bytes), _dash(d.vmdk_file)]
                    for v in sorted(snapshot.vms, key=lambda x: x.name.lower())
                    for d in v.disks
                ],
                [1.5, 1.2, 0.7, 0.7, 3],
            )
        ],
    )
    nics = Section(
        "vm-nics",
        t(
            "Anhang VM-Netzwerkkarten",
            "Appendix VM network adapters",
            "Anexo Adaptadores de red de VM",
        ),
        [
            Table(
                [
                    t("VM", "VM", "VM"),
                    t("Adapter", "Adapter", "Adaptador"),
                    t("Typ", "Type", "Tipo"),
                    "MAC",
                    t("Netzwerk", "Network", "Red"),
                    t("Verbunden", "Connected", "Conectado"),
                ],
                [
                    [
                        v.name,
                        n.label,
                        _dash(n.type),
                        _dash(n.mac_address),
                        net_name(n.network_id, n.network_name),
                        _yn(lang, n.connected),
                    ]
                    for v in sorted(snapshot.vms, key=lambda x: x.name.lower())
                    for n in v.nics
                ],
                [1.5, 1.2, 0.8, 1.3, 1.6, 0.8],
            )
        ],
    )

    sections = [
        summary,
        umgebung,
        vcenter,
        infra,
        storage,
        netzwerk,
        vms,
        tags,
        massnahmen,
        betrieb,
        quality,
        hinweise,
        disks,
        nics,
        *extended_sections(snapshot, t),
    ]
    for i, group in enumerate(group_chapters(snapshot)):
        section = Section(f"text-{i}", group.chapter)
        for ch in group.blocks:
            if ch.title:
                section.blocks.append(Heading(ch.title))
            section.blocks.append(Paragraph(ch.content_markdown))
        sections.append(section)

    if baseline is not None:
        from app.renderers.workspace import change_groups, selected_rows
        diff, groups = change_groups(baseline, snapshot, options.drift_ignored_fields)
        rows = list(selected_rows(groups, options.hidden_changes))
        sections.insert(1, Section("aenderungen", t("Änderungen seit Übergabe", "Changes since handover", "Cambios desde la entrega"), [
            Paragraph(t(f"Ausgangsstand: {diff.from_customer}, {diff.from_created_at}. Aktueller Stand: {diff.to_customer}, {diff.to_created_at}.", f"Baseline: {diff.from_customer}, {diff.from_created_at}. Current state: {diff.to_customer}, {diff.to_created_at}.", f"Estado de partida: {diff.from_customer}, {diff.from_created_at}. Estado actual: {diff.to_customer}, {diff.to_created_at}.")),
            Paragraph(t("Verglichen wird das Inventar beider Snapshots. Laufzeitwerte (Power-Status, Host-Zuordnung, Tools-Status, freier Speicher, Gast-IPs) werden nicht als Änderung gewertet. Ein nur einseitig erfasstes Objekt ist kein Nachweis einer Installation oder Löschung.", "The inventory of both snapshots is compared. Runtime values (power state, host placement, Tools state, free space, guest IPs) are not counted as changes. An object seen on one side only is no proof of installation or removal.", "Se compara el inventario de ambos snapshots. Los valores de ejecución (estado de energía, ubicación en host, estado de Tools, espacio libre, IP del invitado) no cuentan como cambios. Un objeto visto solo en un lado no prueba instalación ni eliminación.")),
            Table([t("Objekt", "Object", "Objeto"), t("Merkmal / Art", "Attribute / kind", "Atributo / tipo"), t("Vorher", "Before", "Antes"), t("Nachher", "After", "Después")], rows, [2, 1.5, 2, 2])
            if rows else Paragraph(t("Keine Änderungen festgestellt.", "No changes found.", "No se encontraron cambios.")),
        ]))

    # ---- graphics ---------------------------------------------------------------
    plan = plans.as_plan(snapshot)
    look = dict(language=lang, accent=options.accent_color)
    by_id = {s.id: s for s in sections}

    def draw(section: str, blocks: list, at: int = 0) -> None:
        if section in by_id:
            by_id[section].blocks[at:at] = blocks

    lights = plans.checks(snapshot, plan, t)
    draw("zusammenfassung", [ArtBlock(charts.overview(plan, checks=lights, used=plans.usage(snapshot), **look))])
    draw("umgebung", pictures(scenes.environment(plan, platform="vmware", **look), t(
        "Alle erfassten Cluster mit ihren Hosts.", "All collected clusters with their hosts.", "Todos los clústeres recopilados con sus hosts.")))
    draw("infrastruktur", pictures(charts.failure(plan, **look), t(
        "Geprüft wird nur der Arbeitsspeicher laufender VMs beim Verlust des größten Hosts. CPU, HA-Reserven und Regeln sind nicht berücksichtigt.",
        "Only the memory of running VMs after losing the largest host is checked. CPU, HA reservations and rules are not considered.",
        "Solo se comprueba la memoria de las VM activas al perder el host más grande. No se consideran CPU, reservas de HA ni reglas.")))
    draw("storage", pictures(plans.datastores(snapshot, **look)))
    draw("netzwerk", pictures(scenes.network(plan, platform="vmware", **look)), 1)
    dated = charts.timeline(plan, **look)
    if dated is not None:
        draw("lizenzen", [ArtBlock(dated)])
    if baseline is not None:
        draw("aenderungen", pictures(charts.changes(plan, plans.as_plan(baseline), **look)), 1)

    # drop empty detail tables with their direct heading (same rule as the Nutanix report)
    for section in sections:
        kept: list = []
        for block in section.blocks:
            if isinstance(block, Table) and not block.rows:
                if kept and isinstance(kept[-1], Heading):
                    kept.pop()
                continue
            kept.append(block)
        section.blocks = kept
        condense(section, lang)
        if not section.blocks:
            section.blocks = [Paragraph(t("Dazu meldet das vCenter keine Einträge.", "vCenter reports no entries for this.", "vCenter no informa entradas."))]

    if options.included_sections is not None:
        selected = set(options.included_sections)
    elif options.profile == "compact":
        selected = _COMPACT
    elif options.profile == "handover":
        selected = _HANDOVER
    else:
        selected = {s.id for s in sections}
    # Texts that somebody wrote for this document are no choice of chapters. They always belong to it.
    selected |= {"zusammenfassung", "umgebung", "hinweise"} | {s.id for s in sections if s.id.startswith("text-")}
    sections = [s for s in sections if s.id in selected]
    rank = {sid: i for i, sid in enumerate(_ORDER)}
    sections.sort(key=lambda s: 3.5 if s.id.startswith("text-") else rank.get(s.id, 17))

    chapter = appendix = 0
    appendix_label = t("Anhang", "Appendix", "Anexo")
    for s in sections:
        if s.id in _APPENDICES:
            appendix += 1
            s.title = f"{appendix_label} {chr(64 + appendix)}  {s.title.removeprefix(appendix_label + ' ')}"
        else:
            chapter += 1
            s.title = f"{chapter}  {s.title}"
    return sections
