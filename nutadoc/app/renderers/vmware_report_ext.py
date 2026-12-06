# ruff: noqa: E501
"""Report chapters and findings built from the extended (SOAP) VMware data -- Phase V5.

Kept apart from app.renderers.vmware_report so the REST-based report stays readable. A chapter
is produced only when its data exists; why data is missing (pyVmomi not installed, a missing
privilege) is reported once in the data-quality chapter, not repeated per chapter.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.report import Heading, Paragraph, Section, Table

T = Callable[[str, str, str], str]
_GIB = 1024**3


def _dash(v: object) -> str:
    return "–" if v is None or v == "" else str(v)


def _yn(t: T, value: bool | None) -> str:
    if value is None:
        return t("unbekannt", "unknown", "desconocido")
    return t("ja", "yes", "sí") if value else t("nein", "no", "no")


def extended_findings(
    snapshot: VmwareSnapshot, t: T, hi: str, mid: str, lo: str
) -> list[list[str]]:
    rows: list[list[str]] = []

    def add(prio: str, area: str, what: str, action: str) -> None:
        rows.append([prio, area, what, action])

    for c in snapshot.cluster_details:
        if c.ha_enabled and c.ha_admission_control is False:
            add(
                mid,
                f"Cluster {c.name}",
                t(
                    "HA Admission Control ist deaktiviert.",
                    "HA admission control is disabled.",
                    "El control de admisión de HA está desactivado.",
                ),
                t(
                    "Failover-Kapazität prüfen und Admission Control aktivieren.",
                    "Review failover capacity and enable admission control.",
                    "Revisar la capacidad de conmutación y activar el control de admisión.",
                ),
            )
        if c.drs_enabled and c.drs_behavior == "manual":
            add(
                lo,
                f"Cluster {c.name}",
                t(
                    "DRS arbeitet nur im manuellen Modus.",
                    "DRS runs in manual mode only.",
                    "DRS funciona solo en modo manual.",
                ),
                t(
                    "Automatisierungsgrad prüfen.",
                    "Review the automation level.",
                    "Revisar el nivel de automatización.",
                ),
            )
    versions_by_cluster: dict[str, set[str]] = {}
    host_cluster = {h.id: h.cluster_id for h in snapshot.hosts}
    for d in snapshot.host_details:
        cluster = host_cluster.get(d.host_id) or ""
        versions_by_cluster.setdefault(cluster, set()).add(f"{d.esxi_version} ({d.esxi_build})")
    names = {c.id: c.name for c in snapshot.clusters}
    for cluster, versions in versions_by_cluster.items():
        if len(versions) > 1:
            add(
                mid,
                f"Cluster {names.get(cluster, cluster)}",
                t(
                    f"Gemischte ESXi-Versionen: {', '.join(sorted(versions))}.",
                    f"Mixed ESXi versions: {', '.join(sorted(versions))}.",
                    f"Versiones de ESXi mezcladas: {', '.join(sorted(versions))}.",
                ),
                t(
                    "Hosts auf einen einheitlichen Stand bringen.",
                    "Bring hosts to a uniform level.",
                    "Unificar la versión de los hosts.",
                ),
            )
    ssh = [
        d.name
        for d in snapshot.host_details
        if any(s.key == "TSM-SSH" and s.running for s in d.services)
    ]
    if ssh:
        add(
            mid,
            "ESXi",
            t(
                f"SSH ist auf {len(ssh)} Host(s) aktiv.",
                f"SSH is running on {len(ssh)} host(s).",
                f"SSH está activo en {len(ssh)} host(s).",
            ),
            t(
                "SSH nur für Wartung aktivieren.",
                "Enable SSH for maintenance only.",
                "Activar SSH solo para mantenimiento.",
            ),
        )
    no_ntp = [d.name for d in snapshot.host_details if not d.ntp_servers]
    if no_ntp:
        add(
            mid,
            "ESXi",
            t(
                f"{len(no_ntp)} Host(s) ohne NTP-Server.",
                f"{len(no_ntp)} host(s) without NTP server.",
                f"{len(no_ntp)} host(s) sin servidor NTP.",
            ),
            t(
                "Zeitsynchronisation konfigurieren.",
                "Configure time synchronisation.",
                "Configurar la sincronización horaria.",
            ),
        )
    red = [a for a in snapshot.alarms if a.status == "red"]
    if red:
        add(
            hi,
            "Alarme",
            t(
                f"{len(red)} kritische (rote) Alarme aktiv.",
                f"{len(red)} critical (red) alarms active.",
                f"{len(red)} alarmas críticas (rojas) activas.",
            ),
            t("Ursachen prüfen und beheben.", "Investigate and resolve.", "Investigar y resolver."),
        )
    root_admins = [
        p
        for p in snapshot.permissions
        if p.entity_type == "Folder"
        and p.role == "Admin"
        and p.entity == "Datacenters"
        and not p.is_group
    ]
    if root_admins:
        add(
            mid,
            "Berechtigungen"
            if t("a", "b", "c") == "a"
            else t("Berechtigungen", "Permissions", "Permisos"),
            t(
                f"{len(root_admins)} Einzelbenutzer mit Administrator-Rolle auf Root-Ebene.",
                f"{len(root_admins)} individual users with the Administrator role at root level.",
                f"{len(root_admins)} usuarios individuales con rol de administrador en la raíz.",
            ),
            t(
                "Administratorrechte über Gruppen vergeben.",
                "Grant administrator rights through groups.",
                "Asignar derechos de administrador mediante grupos.",
            ),
        )
    return rows


def extended_sections(snapshot: VmwareSnapshot, t: T) -> list[Section]:
    sections: list[Section] = []
    clusters = {c.id: c.name for c in snapshot.clusters}
    host_cluster = {h.id: h.cluster_id for h in snapshot.hosts}
    vm_count = Counter(v.host_id for v in snapshot.vms)

    if snapshot.cluster_details:
        sections.append(
            Section(
                "clusterkonfig",
                t("Clusterkonfiguration", "Cluster configuration", "Configuración de clústeres"),
                [
                    Table(
                        [
                            t("Cluster", "Cluster", "Clúster"),
                            "DRS",
                            t("DRS-Modus / Rate", "DRS mode / rate", "DRS modo / tasa"),
                            "HA",
                            t("Host-Überwachung", "Host monitoring", "Monitorización de hosts"),
                            t("Admission Control", "Admission control", "Control de admisión"),
                            t("Toleriert Ausfälle", "Failures tolerated", "Fallos tolerados"),
                            "EVC",
                            "vSAN",
                        ],
                        [
                            [
                                c.name,
                                _yn(t, c.drs_enabled),
                                f"{_dash(c.drs_behavior)} / {_dash(c.drs_vmotion_rate)}",
                                _yn(t, c.ha_enabled),
                                _dash(c.ha_host_monitoring),
                                _yn(t, c.ha_admission_control),
                                _dash(c.ha_failover_level),
                                _dash(c.evc_mode),
                                _yn(t, c.vsan_enabled),
                            ]
                            for c in sorted(snapshot.cluster_details, key=lambda x: x.name)
                        ],
                        [1.6, 0.6, 1.5, 0.6, 1, 1, 0.9, 1.2, 0.6],
                    ),
                ],
            )
        )

    if snapshot.host_details:
        details = sorted(
            snapshot.host_details,
            key=lambda x: (clusters.get(host_cluster.get(x.host_id) or "", ""), x.name),
        )
        sections.append(
            Section(
                "host-hardware",
                t("Host-Hardware", "Host hardware", "Hardware de hosts"),
                [
                    Table(
                        [
                            t("Host", "Host", "Host"),
                            t("Cluster", "Cluster", "Clúster"),
                            t("Hersteller / Modell", "Vendor / model", "Fabricante / modelo"),
                            "CPU",
                            t("Kerne", "Cores", "Núcleos"),
                            "RAM (GiB)",
                            "ESXi",
                            "BIOS",
                            "VMs",
                        ],
                        [
                            [
                                d.name,
                                clusters.get(host_cluster.get(d.host_id) or "", "–"),
                                f"{_dash(d.vendor)} {d.model}".strip(),
                                f"{_dash(d.cpu_model)} ({_dash(d.cpu_sockets)}×)",
                                _dash(d.cpu_cores),
                                f"{(d.memory_bytes or 0) / _GIB:.0f}",
                                f"{_dash(d.esxi_version)} ({_dash(d.esxi_build)})",
                                _dash(d.bios_version),
                                str(vm_count[d.host_id]),
                            ]
                            for d in details
                        ],
                        [1.7, 1.2, 1.5, 2, 0.6, 0.8, 1.2, 0.9, 0.5],
                    ),
                    Heading(
                        t(
                            "Zeit, DNS und Betrieb",
                            "Time, DNS and operation",
                            "Hora, DNS y operación",
                        )
                    ),
                    Table(
                        [
                            t("Host", "Host", "Host"),
                            "NTP",
                            "DNS",
                            t("Wartungsmodus", "Maintenance mode", "Modo de mantenimiento"),
                            "Lockdown",
                            t("SSH aktiv", "SSH running", "SSH activo"),
                            t("Letzter Start", "Last boot", "Último arranque"),
                        ],
                        [
                            [
                                d.name,
                                ", ".join(d.ntp_servers) or "–",
                                ", ".join(d.dns_servers) or "–",
                                _yn(t, d.maintenance_mode),
                                _dash(d.lockdown_mode),
                                _yn(
                                    t,
                                    any(s.key == "TSM-SSH" and s.running for s in d.services)
                                    if d.services
                                    else None,
                                ),
                                _dash(d.boot_time)[:19],
                            ]
                            for d in details
                        ],
                        [1.7, 1.3, 1.3, 1, 1.1, 0.8, 1.4],
                    ),
                ],
            )
        )

    standard = [(d, v) for d in snapshot.host_details for v in d.vswitches]
    if snapshot.distributed_switches or standard:
        blocks: list = []
        if snapshot.distributed_switches:
            blocks += [
                Heading(t("Distributed Switches", "Distributed switches", "Distributed switches")),
                Table(
                    [
                        t("Switch", "Switch", "Switch"),
                        "Version",
                        "MTU",
                        "Hosts",
                        "Uplinks",
                        t("Portgruppen", "Port groups", "Grupos de puertos"),
                    ],
                    [
                        [
                            v.name,
                            _dash(v.version),
                            _dash(v.mtu),
                            _dash(v.host_count),
                            ", ".join(v.uplink_names) or "–",
                            str(len([g for g in v.portgroups if not g.uplink])),
                        ]
                        for v in sorted(snapshot.distributed_switches, key=lambda x: x.name)
                    ],
                    [2, 0.7, 0.6, 0.6, 2.5, 0.9],
                ),
                Heading(
                    t(
                        "Portgruppen und VLANs (vDS)",
                        "Port groups and VLANs (vDS)",
                        "Grupos de puertos y VLAN (vDS)",
                    )
                ),
                Table(
                    [
                        t("Switch", "Switch", "Switch"),
                        t("Portgruppe", "Port group", "Grupo de puertos"),
                        "VLAN",
                    ],
                    [
                        [v.name, g.name, _dash(g.vlan)]
                        for v in sorted(snapshot.distributed_switches, key=lambda x: x.name)
                        for g in v.portgroups
                        if not g.uplink
                    ],
                    [2, 2.5, 1.5],
                ),
            ]
        if standard:
            blocks += [
                Heading(t("Standard-Switches", "Standard switches", "Switches estándar")),
                Table(
                    [
                        t("Host", "Host", "Host"),
                        "vSwitch",
                        "MTU",
                        "Uplinks",
                        t("Portgruppen", "Port groups", "Grupos de puertos"),
                    ],
                    [
                        [
                            d.name,
                            v.name,
                            _dash(v.mtu),
                            ", ".join(v.uplinks) or "–",
                            ", ".join(v.portgroups) or "–",
                        ]
                        for d, v in standard
                    ],
                    [1.7, 1, 0.5, 1.2, 3],
                ),
            ]
        sections.append(
            Section(
                "vswitch",
                t(
                    "Virtuelle Switches und VLANs",
                    "Virtual switches and VLANs",
                    "Switches virtuales y VLAN",
                ),
                blocks,
            )
        )

    if snapshot.licenses:
        sections.append(
            Section(
                "lizenzen",
                t("Lizenzen", "Licenses", "Licencias"),
                [
                    Table(
                        [
                            t("Lizenz", "License", "Licencia"),
                            t("Schlüssel", "Key", "Clave"),
                            "Edition",
                            t("Gesamt", "Total", "Total"),
                            t("Belegt", "Used", "Usado"),
                            t("Ablauf", "Expires", "Caduca"),
                        ],
                        [
                            [
                                x.name,
                                x.key_masked,
                                _dash(x.edition),
                                _dash(x.total),
                                _dash(x.used),
                                _dash(x.expiration),
                            ]
                            for x in sorted(snapshot.licenses, key=lambda y: y.name)
                        ],
                        [2, 1.5, 1.2, 0.8, 0.8, 1.2],
                    )
                ],
            )
        )

    if snapshot.roles or snapshot.permissions:
        custom = [r for r in snapshot.roles if r.system is False]
        sections.append(
            Section(
                "zugriff",
                t("Rollen und Berechtigungen", "Roles and permissions", "Roles y permisos"),
                [
                    Paragraph(
                        t(
                            f"{len(snapshot.roles)} Rollen (davon {len(custom)} benutzerdefiniert) und {len(snapshot.permissions)} Berechtigungszuweisungen.",
                            f"{len(snapshot.roles)} roles ({len(custom)} custom) and {len(snapshot.permissions)} permission assignments.",
                            f"{len(snapshot.roles)} roles ({len(custom)} personalizados) y {len(snapshot.permissions)} asignaciones de permisos.",
                        )
                    ),
                    Heading(t("Benutzerdefinierte Rollen", "Custom roles", "Roles personalizados")),
                    Table(
                        [t("Rolle", "Role", "Rol"), t("Privilegien", "Privileges", "Privilegios")],
                        [
                            [r.name, str(r.privilege_count)]
                            for r in sorted(custom, key=lambda x: x.name)
                        ],
                        [3, 1],
                    ),
                    Heading(
                        t(
                            "Berechtigungszuweisungen",
                            "Permission assignments",
                            "Asignaciones de permisos",
                        )
                    ),
                    Table(
                        [
                            t("Benutzer / Gruppe", "User / group", "Usuario / grupo"),
                            t("Art", "Kind", "Tipo"),
                            t("Rolle", "Role", "Rol"),
                            t("Objekt", "Object", "Objeto"),
                            t("Weitergabe", "Propagate", "Propagar"),
                        ],
                        [
                            [
                                p.principal,
                                t("Gruppe", "Group", "Grupo")
                                if p.is_group
                                else t("Benutzer", "User", "Usuario"),
                                p.role,
                                f"{p.entity} ({p.entity_type})",
                                _yn(t, p.propagate),
                            ]
                            for p in sorted(
                                snapshot.permissions, key=lambda x: (x.principal.lower(), x.entity)
                            )
                        ],
                        [2.5, 0.8, 1.8, 2.2, 0.8],
                    ),
                ],
            )
        )

    if snapshot.alarms:
        sections.append(
            Section(
                "alarme",
                t("Aktive Alarme", "Active alarms", "Alarmas activas"),
                [
                    Table(
                        [
                            t("Status", "Status", "Estado"),
                            t("Alarm", "Alarm", "Alarma"),
                            t("Objekt", "Object", "Objeto"),
                            t("Seit", "Since", "Desde"),
                            t("Bestätigt", "Acknowledged", "Reconocida"),
                        ],
                        [
                            [
                                a.status,
                                a.alarm,
                                f"{a.entity} ({a.entity_type})",
                                _dash(a.time)[:19],
                                _yn(t, a.acknowledged),
                            ]
                            for a in sorted(
                                snapshot.alarms, key=lambda x: (x.status != "red", x.time)
                            )
                        ],
                        [0.7, 3, 2, 1.2, 0.8],
                    )
                ],
            )
        )

    nic_rows = [
        [d.name, n.device, n.mac, n.driver, _dash(n.link_speed_mbps)]
        for d in snapshot.host_details
        for n in d.pnics
    ]
    vmk_rows = [
        [d.name, k.device, k.ip_address, k.netmask, _dash(k.mtu), k.portgroup]
        for d in snapshot.host_details
        for k in d.vmkernel
    ]
    hba_rows = [
        [d.name, h.device, h.model, h.type, h.driver] for d in snapshot.host_details for h in d.hbas
    ]
    if nic_rows or vmk_rows or hba_rows:
        sections.append(
            Section(
                "host-netzwerk",
                t(
                    "Anhang Host-Netzwerk und Storage-Adapter",
                    "Appendix Host networking and storage adapters",
                    "Anexo Red de hosts y adaptadores de almacenamiento",
                ),
                [
                    Heading(
                        t(
                            "Physische Netzwerkkarten",
                            "Physical network adapters",
                            "Adaptadores de red físicos",
                        )
                    ),
                    Table(
                        [
                            t("Host", "Host", "Host"),
                            "NIC",
                            "MAC",
                            t("Treiber", "Driver", "Controlador"),
                            "Mbit/s",
                        ],
                        nic_rows,
                        [1.7, 0.8, 1.5, 1, 0.7],
                    ),
                    Heading("VMkernel"),
                    Table(
                        [
                            t("Host", "Host", "Host"),
                            "Device",
                            "IP",
                            t("Netzmaske", "Netmask", "Máscara"),
                            "MTU",
                            t("Portgruppe", "Port group", "Grupo de puertos"),
                        ],
                        vmk_rows,
                        [1.7, 0.7, 1.2, 1.2, 0.5, 2.5],
                    ),
                    Heading(
                        t(
                            "Storage-Adapter (HBA)",
                            "Storage adapters (HBA)",
                            "Adaptadores de almacenamiento (HBA)",
                        )
                    ),
                    Table(
                        [
                            t("Host", "Host", "Host"),
                            "HBA",
                            t("Modell", "Model", "Modelo"),
                            t("Typ", "Type", "Tipo"),
                            t("Treiber", "Driver", "Controlador"),
                        ],
                        hba_rows,
                        [1.7, 0.8, 2.5, 0.9, 1],
                    ),
                ],
            )
        )
    return sections
