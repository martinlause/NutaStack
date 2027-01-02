"""Numbers and relations for the graphics, derived from one snapshot.

Nothing is guessed: a value that the snapshot does not hold stays None and the
graphic says so.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

GIB = 2**30
TIB = 2**40
ON = {"ON", "POWERED_ON", "POWEREDON"}


def size(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    for unit, factor in (("PiB", 2**50), ("TiB", TIB), ("GiB", GIB), ("MiB", 2**20)):
        if abs(value) >= factor:
            amount = value / factor
            return f"{amount:.{0 if amount >= 100 else digits}f} {unit}".replace(".0 ", " ")
    return "0 GiB" if not value else f"{value:.0f} B"


def percent(part: float | None, whole: float | None) -> float | None:
    return None if part is None or not whole else 100 * part / whole


def link_up(nic) -> bool | None:
    status = (nic.interface_status or "").strip().upper()
    if status in {"UP", "CONNECTED"}:
        return True
    return False if status in {"DOWN", "DISCONNECTED"} else None


def nic_ports(nic) -> str:
    if nic.switch_port_id:
        return nic.switch_port_id
    names = [
        value for entry in nic.attached_switch_interfaces or []
        if isinstance(value := entry.get("switchInterfaceName"), str) and value.strip()
    ]
    return ", ".join(dict.fromkeys(names))


def speed(nic) -> str:
    value = nic.link_speed_kbps or 0
    return f"{value / 1e6:g}G" if value >= 1e6 else f"{value / 1e3:g}M" if value else ""


# Capacity ---------------------------------------------------------------------


@dataclass
class Pool:
    cluster: object
    used: float | None
    total: float | None
    rate: float | None = None  # bytes per day
    days_to_full: int | None = None
    days_to_limit: int | None = None
    limit: float | None = None  # what still fits after losing the largest node
    history: float | None = None  # share used at the baseline


def pools(snapshot, baseline=None) -> list[Pool]:
    old = {c.uuid: c for c in baseline.clusters} if baseline else {}
    days = (
        (snapshot.metadata.created_at - baseline.metadata.created_at).total_seconds() / 86400 if baseline else 0
    )
    result = []
    for cluster in snapshot.clusters:
        known = [p for p in cluster.storage_pools if p.capacity_bytes and p.used_bytes is not None]
        if not known:
            result.append(Pool(cluster, None, None))
            continue
        pool = Pool(cluster, sum(p.used_bytes for p in known), sum(p.capacity_bytes for p in known))
        by_host = [sum(d.capacity_bytes or 0 for d in h.disks) for h in cluster.hosts]
        if len(by_host) >= 3 and all(by_host):
            pool.limit = pool.total * (1 - max(by_host) / sum(by_host))
        before = old.get(cluster.uuid)
        earlier = [p for p in before.storage_pools if p.capacity_bytes and p.used_bytes is not None] if before else []
        if earlier and days >= 1:
            was = sum(p.used_bytes for p in earlier)
            pool.history = 100 * was / sum(p.capacity_bytes for p in earlier)
            pool.rate = (pool.used - was) / days
            if pool.rate > 0:
                pool.days_to_full = max(0, round((pool.total - pool.used) / pool.rate))
                if pool.limit:
                    pool.days_to_limit = max(0, round((pool.limit - pool.used) / pool.rate))
        result.append(pool)
    return result


@dataclass
class HostLoad:
    host: object
    memory: float
    vms: float
    cvm: float
    count: int

    @property
    def used(self) -> float:
        return self.vms + self.cvm


@dataclass
class Failure:
    """Can the cluster restart every running VM after losing its largest host?"""

    cluster: object
    hosts: list[HostLoad] = field(default_factory=list)
    lost: int | None = None
    unplaced: float = 0.0
    reason: str = ""  # "vms", "memory", "single"

    @property
    def verdict(self) -> str:
        if self.reason:
            return "unknown"
        return "pass" if self.free_after >= 0 else "fail"

    @property
    def free_after(self) -> float:
        rest = [h for i, h in enumerate(self.hosts) if i != self.lost]
        demand = sum(h.vms for h in self.hosts) + self.unplaced
        return sum(h.memory - h.cvm for h in rest) - demand

    @property
    def share_after(self) -> float:
        rest = [h for i, h in enumerate(self.hosts) if i != self.lost]
        total = sum(h.memory for h in rest)
        return 100 * (total - self.free_after) / total if total else 0.0


def failures(snapshot) -> list[Failure]:
    result = []
    running = [v for v in snapshot.vms if (v.power_state or "").upper() in ON and v.memory_bytes]
    for cluster in snapshot.clusters:
        entry = Failure(cluster)
        result.append(entry)
        if len(cluster.hosts) < 2:
            entry.reason = "single"
            continue
        if any(not h.memory_bytes for h in cluster.hosts):
            entry.reason = "memory"
            continue
        if not any(v.cluster_uuid == cluster.uuid for v in snapshot.vms):
            entry.reason = "vms"
            continue
        cvms = defaultdict(float)
        for cvm in cluster.cvms:
            cvms[cvm.node_uuid] += cvm.memory_bytes or 0
        mine = [v for v in running if v.cluster_uuid == cluster.uuid]
        for host in cluster.hosts:
            own = [v for v in mine if v.host_uuid == host.uuid]
            entry.hosts.append(HostLoad(host, host.memory_bytes, sum(v.memory_bytes for v in own), cvms[host.uuid], len(own)))
        placed = {h.uuid for h in cluster.hosts}
        entry.unplaced = sum(v.memory_bytes for v in mine if v.host_uuid not in placed)
        # The worst case is the host whose loss removes the most memory for VMs.
        entry.lost = max(range(len(entry.hosts)), key=lambda i: (entry.hosts[i].memory - entry.hosts[i].cvm, entry.hosts[i].vms))
    return result


# Disaster recovery ------------------------------------------------------------


@dataclass(frozen=True)
class Replication:
    source: str  # cluster uuid or a readable name
    target: str
    rpo: int | None  # seconds, 0 is synchronous
    policy: str
    plan: str = ""


def _clusters_in(value) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"clusterExtIds", "clusterExtId", "clusterReferences"}:
                for entry in item if isinstance(item, list) else [item]:
                    if isinstance(entry, str):
                        found.append(entry)
                    elif isinstance(entry, dict):
                        found += [v for k, v in entry.items() if k == "extId" and isinstance(v, str)] or _clusters_in(entry)
                if isinstance(item, dict):
                    found += _clusters_in(item)
            else:
                found += _clusters_in(item)
    elif isinstance(value, list):
        for item in value:
            found += _clusters_in(item)
    return list(dict.fromkeys(found))


def site_of(location: dict | None) -> list[str]:
    if not location:
        return []
    clusters = _clusters_in(location)
    if clusters:
        return clusters
    domain = location.get("domainManagerExtId")
    return [domain if isinstance(domain, str) and domain else str(location.get("label") or "")]


def replications(snapshot) -> list[Replication]:
    names = {c.uuid: c.name for c in snapshot.clusters}
    policies = snapshot.infrastructure_policies
    links: dict[tuple[str, str], Replication] = {}
    plans = defaultdict(list)
    for plan in (policies.recovery_plans if policies else None) or []:
        for a in site_of(plan.primary_location):
            for b in site_of(plan.recovery_location):
                plans[(a, b)].append(plan.name)
    for policy in (policies.protection_policies if policies else None) or []:
        sites = {str(loc.get("label") or i): site_of(loc) for i, loc in enumerate(policy.replication_locations or [])}
        for config in policy.replication_configurations or []:
            schedule = config.get("schedule") or {}
            rpo = schedule.get("recoveryPointObjectiveTimeSeconds") if isinstance(schedule, dict) else None
            for a in sites.get(str(config.get("sourceLocationLabel")), []):
                for b in sites.get(str(config.get("remoteLocationLabel")), []):
                    if a == b or not a or not b:
                        continue
                    entry = Replication(a, b, rpo if isinstance(rpo, int) else None, policy.name)
                    known = links.get((a, b))
                    if known is None or (entry.rpo is not None and (known.rpo is None or entry.rpo < known.rpo)):
                        links[(a, b)] = entry
    for pair, entry in list(links.items()):
        if plans.get(pair):
            links[pair] = Replication(entry.source, entry.target, entry.rpo, entry.policy, ", ".join(plans[pair]))
    for pair, found in plans.items():
        if pair not in links and all(pair):
            links[pair] = Replication(*pair, None, "", ", ".join(found))

    def resolve(site) -> str:
        for cluster in snapshot.clusters:
            if site.name.casefold() == cluster.name.casefold() or (cluster.virtual_ip and cluster.virtual_ip in site.addresses):
                return cluster.uuid
        return site.name

    for cluster in snapshot.clusters:
        if cluster.data_protection:
            for site in cluster.data_protection.remote_sites:
                target = resolve(site)
                if target != cluster.uuid:
                    links.setdefault((cluster.uuid, target), Replication(cluster.uuid, target, None, "Protection Domain"))
    return sorted(links.values(), key=lambda r: (names.get(r.source, r.source), names.get(r.target, r.target)))


def rpo_label(seconds: int | None, tr) -> str:
    if seconds is None:
        return tr("RPO nicht erfasst", "RPO not collected", "RPO no recopilado")
    if seconds == 0:
        return tr("synchron", "synchronous", "síncrona")
    for unit, factor in (("h", 3600), ("min", 60)):
        if seconds >= factor:
            return f"RPO {seconds / factor:g} {unit}"
    return f"RPO {seconds} s"


# Deadlines --------------------------------------------------------------------


@dataclass(frozen=True)
class Deadline:
    day: date
    label: str
    detail: str
    kind: str  # license, certificate, update


def deadlines(snapshot) -> list[Deadline]:
    names = {c.uuid: c.name for c in snapshot.clusters}
    found = Counter()
    for entry in snapshot.licenses:
        if entry.expiry_date:
            found[(entry.expiry_date, f"{entry.category} {entry.license_type}".strip(), names.get(entry.cluster_uuid or "", ""), "license")] += 1
    for certificate in getattr(snapshot, "certificates", None) or []:
        if certificate.valid_until:
            found[(certificate.valid_until, certificate.subject, names.get(certificate.cluster_uuid or "", ""), "certificate")] += 1
    return [Deadline(day, label, detail, kind) for (day, label, detail, kind), _ in sorted(found.items())]


def _version(value: str | None) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", value or "")[:6])


def updates(snapshot) -> list[tuple[str, str, str, int]]:
    """Product, installed version, available version, number of places."""
    found: Counter = Counter()
    for item in snapshot.software_inventory:
        if item.version and item.target_version and _version(item.target_version) > _version(item.version):
            found[(item.product, item.version, item.target_version)] += 1
    return [(*key, count) for key, count in sorted(found.items())]


# Cabling ----------------------------------------------------------------------


@dataclass
class Uplink:
    host: object
    nic: object | None
    name: str
    switch: str
    port: str
    speed: str
    up: bool | None


def cabling(snapshot, cluster) -> list[Uplink]:
    """Confirmed LLDP or CDP neighbors, completed by cables planned in NutaFlow."""
    links = []
    planned = defaultdict(list)
    for cable in (snapshot.nutaflow.rack_cables if getattr(snapshot, "nutaflow", None) else []):
        planned[cable.node.casefold()].append(cable)
    for host in cluster.hosts:
        known = False
        for nic in sorted(host.physical_nics or [], key=lambda n: (n.name, n.uuid)):
            port = nic_ports(nic)
            known = known or bool(nic.switch_device_id)
            links.append(Uplink(host, nic, nic.name or nic.uuid, nic.switch_device_id or "", port, speed(nic), link_up(nic)))
        if not known:
            for cable in planned.get(host.name.casefold(), []):
                links.append(Uplink(host, None, cable.source, cable.target, cable.port, cable.speed, None))
    return links


def network_vms(snapshot) -> dict[str, list]:
    found = defaultdict(list)
    for vm in snapshot.vms:
        for uid in dict.fromkeys(getattr(vm, "subnet_uuids", []) or []):
            found[uid].append(vm)
    return found


# Services and protection ---------------------------------------------------------


def open_alerts(snapshot) -> list:
    return [e for e in snapshot.operational_logs if e.kind == "alert" and not e.resolved]


def score_word(score: int | None, tr) -> tuple[str, str]:
    """Nutanix reports one of a few values: 100 good, 98 info, 74 warning, 24 critical, 13 error."""
    if score is None:
        return tr("nicht gemeldet", "not reported", "no informado"), "muted"
    if score >= 98:
        return tr("in Ordnung", "fine", "correcto"), "ok"
    if score >= 50:
        return tr("Warnung", "warning", "aviso"), "warn"
    return tr("kritisch", "critical", "crítico"), "bad"


def volume_users(snapshot, cluster_uuid):
    """Volume groups of one cluster: single ones, and those of a Kubernetes cluster as one bundle."""
    nodes = {n.uuid: k.name for k in snapshot.kubernetes_clusters for n in k.nodes}
    single, bundles = [], defaultdict(list)
    for group in (v for v in snapshot.volume_groups if v.cluster_uuid == cluster_uuid):
        owners = {nodes.get(u) for u in group.vm_uuids}
        if len(owners) == 1 and None not in owners and not group.clients:
            bundles[owners.pop()].append(group)
        else:
            single.append(group)
    return single, bundles


def kubernetes_check(item, tr) -> Check:
    """Does the control plane survive the loss of one host?"""
    control = [n for n in item.nodes if n.role == "control"]
    area = f"Kubernetes {item.name}"

    def answer(status, text):
        return Check(area, status, text, "kubernetes", "kubernetes")

    if not control:
        return answer("unknown", tr("Rollen nicht erkennbar", "Roles not recognizable", "Roles no reconocibles"))
    if len(control) < 3:
        return answer("warn", tr("Steuerung ohne Reserve", "Control plane has no reserve", "Control sin reserva"))
    hosts = Counter(n.host_uuid for n in control)
    if None in hosts:
        return answer("unknown", tr("Verteilung nicht gemeldet", "Placement not reported", "Distribución no informada"))
    # etcd needs more than half of its members.
    if len(control) - max(hosts.values()) <= len(control) // 2:
        return answer("bad", tr("Steuerung auf zu wenigen Hosts", "Control plane on too few hosts", "Control en muy pocos hosts"))
    return answer("good", tr("Steuerung übersteht Hostausfall", "Control plane survives host loss", "Control sobrevive a la caída"))


def security_rows(snapshot, clusters, tr) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """Symbol, topic and one judged answer per cluster. Topics nobody reported are left out."""
    day = snapshot.metadata.created_at.date()
    yes, no = tr("an", "on", "activado"), tr("aus", "off", "desactivado")
    missing = ("unknown", tr("nicht gemeldet", "not reported", "no informado"))

    def switch(value, good=True, on=yes, off=no, otherwise="warn"):
        return missing if value is None else ("good" if value is good else otherwise, on if value else off)

    def rest(item):
        if not item.encryption_options and not item.encryption_scope:
            return missing if item.encryption_in_transit is None else ("warn", tr("nicht eingerichtet", "not configured", "no configurado"))
        kind = {"SOFTWARE": "Software", "HARDWARE": tr("selbstverschlüsselnde Disks", "self-encrypting disks", "discos autocifrados"),
                "SOFTWARE_AND_HARDWARE": "Software + SED"}
        scope = {"CLUSTER": tr("ganzer Cluster", "whole cluster", "todo el clúster"), "CONTAINER": tr("einzelne Container", "single containers", "contenedores sueltos")}
        return "good", ", ".join([*(kind.get(x, x) for x in item.encryption_options), *(scope.get(x, x) for x in item.encryption_scope)])

    def keys(item):
        words = {"LOCAL": tr("auf dem Cluster selbst", "on the cluster itself", "en el propio clúster"), "PRISM_CENTRAL": "Prism Central",
                 "EXTERNAL": tr("eigener Schlüsselserver", "external key server", "servidor de claves externo")}
        return missing if not item.key_server else ("warn" if item.key_server == "LOCAL" else "good", words.get(item.key_server, item.key_server))

    def passwords(item):
        if not item.passwords:
            return missing
        factory = sorted({f"{p.username} ({p.system})" if p.system else p.username for p in item.passwords if p.status in {"DEFAULT", "NOPASSWD"}})
        if factory:
            return "bad", tr("ab Werk: {0}", "factory default: {0}", "de fábrica: {0}").format(", ".join(factory))
        soon = [p for p in item.passwords if p.expires_at and (p.expires_at.date() - day).days <= 30]
        if soon:
            first = min(soon, key=lambda p: p.expires_at)
            return "warn", tr("{0} läuft am {1} ab", "{0} expires on {1}", "{0} vence el {1}").format(first.username, first.expires_at.strftime("%d.%m.%Y"))
        return "good", tr("geändert", "changed", "cambiadas")

    def certificate(item):
        dated = [x for x in snapshot.certificates if x.cluster_uuid == item.cluster_uuid and x.valid_until]
        if not dated:
            return missing
        first = min(dated, key=lambda x: x.valid_until)
        left = (first.valid_until - day).days
        text = tr("bis {0}", "until {0}", "hasta {0}").format(first.valid_until.strftime("%d.%m.%Y"))
        own = first.issuer and first.issuer == first.subject
        if own:
            text += ", " + tr("selbst signiert", "self-signed", "autofirmado")
        return ("bad" if left <= 30 else "warn" if left <= 90 or own else "good"), text

    def syslog(item):
        if item.log_forwarding is None:
            return missing
        return ("good", ", ".join(s.address for s in item.syslog_servers) or yes) if item.log_forwarding else ("warn", no)

    def profile(item):
        words = {"DEFAULT": tr("Standard", "Default", "Estándar"), "ELEVATED": tr("Erhöht", "Elevated", "Elevado"), "STRICT": tr("Streng", "Strict", "Estricto")}
        return missing if not item.profile else ("warn" if item.profile == "DEFAULT" else "good", words.get(item.profile, item.profile.replace("_", " ").capitalize()))

    topics = [
        ("lock", tr("Daten verschlüsselt", "Data encrypted", "Datos cifrados"), rest),
        ("key", tr("Schlüssel liegen", "Keys are kept", "Claves guardadas"), keys),
        ("network", tr("Verkehr im Cluster verschlüsselt", "Cluster traffic encrypted", "Tráfico del clúster cifrado"), lambda x: switch(x.encryption_in_transit)),
        ("user", tr("Kennwörter der Systemkonten", "System account passwords", "Contraseñas del sistema"), passwords),
        ("key", tr("SSH-Anmeldung mit Kennwort", "SSH login with password", "SSH con contraseña"), lambda x: switch(x.password_login, good=False)),
        ("lock", "Cluster Lockdown", lambda x: switch(x.lockdown)),
        ("node", "Secure Boot", lambda x: switch(x.secure_boot)),
        ("license", tr("Zertifikat", "Certificate", "Certificado"), certificate),
        ("files", tr("Protokolle an Syslog", "Logs to syslog", "Registros a syslog"), syslog),
        ("shield", tr("Sicherheitsprofil", "Security profile", "Perfil de seguridad"), profile),
        ("question", tr("Fernwartung durch Nutanix", "Remote support by Nutanix", "Soporte remoto de Nutanix"), lambda x: switch(x.remote_support, good=False)),
        ("warning", tr("Bekannte Schwachstellen", "Known vulnerabilities", "Vulnerabilidades conocidas"),
         lambda x: missing if x.vulnerabilities is None else ("warn" if x.vulnerabilities else "good", str(x.vulnerabilities))),
    ]
    rows = [(symbol, label, [judge(item) for item in clusters]) for symbol, label, judge in topics]
    return [row for row in rows if any(status != "unknown" for status, _ in row[2])]


# Health ------------------------------------------------------------------------


@dataclass(frozen=True)
class Check:
    area: str
    status: str  # good, warn, bad, unknown
    text: str
    section: str
    icon: str


def second_path_missing(snapshot) -> tuple[list[str], int]:
    """Hosts with confirmed neighbors on one switch only, and the number of judged hosts."""
    single, judged = [], 0
    for cluster in snapshot.clusters:
        by_host = defaultdict(set)
        for link in cabling(snapshot, cluster):
            if link.nic is not None and link.switch and link.up is not False:
                by_host[link.host.name].add(link.switch)
        judged += len(by_host)
        single += [name for name, switches in by_host.items() if len(switches) == 1]
    return single, judged


def health(snapshot, baseline, tr) -> list[Check]:
    """Traffic lights for page one. Every light names the value behind it."""
    checks = []

    def add(area, status, text, section, icon):
        checks.append(Check(area, status, text, section, icon))

    day = snapshot.metadata.created_at.date()
    results = failures(snapshot)
    judged = [f for f in results if f.verdict != "unknown"]
    failing = [f for f in judged if f.verdict == "fail"]
    area = tr("Ausfall eines Hosts", "Loss of one host", "Caída de un host")
    if failing:
        add(area, "bad", tr("In {0} reicht der Arbeitsspeicher nicht für alle VMs.", "{0} does not have enough memory for all VMs.", "{0} no tiene memoria para todas las VM.").format(", ".join(f.cluster.name for f in failing)), "kapazitaet-resilienz", "node")
    elif judged and len(judged) == len(results):
        add(area, "good", tr("Jeder Cluster kann alle VMs auf den übrigen Hosts starten.", "Every cluster can restart all VMs on the remaining hosts.", "Cada clúster puede reiniciar todas las VM."), "kapazitaet-resilienz", "node")
    else:
        add(area, "unknown", tr("Nicht berechnet: Es fehlen VM- oder RAM-Werte.", "Not calculated: VM or memory values are missing.", "Sin calcular: faltan valores de VM o memoria."), "kapazitaet-resilienz", "node")

    area = tr("Speicherplatz", "Storage space", "Espacio")
    known = [p for p in pools(snapshot, baseline) if p.total]
    if known:
        top = max(known, key=lambda p: p.used / p.total)
        share = 100 * top.used / top.total
        over = top.limit is not None and top.used > top.limit
        status = "bad" if share >= 90 or over else "warn" if share >= 75 else "good"
        text = tr("{0} ist zu {1:.0f} Prozent belegt.", "{0} is {1:.0f} percent full.", "{0} está al {1:.0f} por ciento.").format(top.cluster.name, share)
        soon = min((p for p in known if p.days_to_full is not None), key=lambda p: p.days_to_full, default=None)
        if soon and soon.days_to_full <= 365:
            text += " " + tr("{0} ist bei gleichem Wachstum in {1} Tagen voll.", "{0} is full in {1} days at this growth.", "{0} se llena en {1} días a este ritmo.").format(soon.cluster.name, soon.days_to_full)
            status = "bad" if soon.days_to_full <= 90 else "warn" if status == "good" else status
        add(area, status, text, "storage", "storage")
    else:
        add(area, "unknown", tr("Keine Belegung gemeldet.", "No usage reported.", "Sin uso informado."), "storage", "storage")

    area = tr("Notfall", "Disaster recovery", "Recuperación")
    links = replications(snapshot)
    policies = snapshot.infrastructure_policies
    asked = (policies and (policies.protection_policies is not None or policies.recovery_plans is not None)) or any(c.data_protection for c in snapshot.clusters)
    if links:
        pairs = {(x.source, x.target) for x in links}
        one_way = [x for x in links if (x.target, x.source) not in pairs]
        sources = {x.source for x in links}
        alone = [c.name for c in snapshot.clusters if c.uuid not in sources]
        names = {c.uuid: c.name for c in snapshot.clusters}
        if alone:
            add(area, "warn", tr("Ohne Replikation: {0}.", "Without replication: {0}.", "Sin replicación: {0}.").format(", ".join(alone)), "datensicherung", "recovery")
        elif one_way:
            add(area, "warn", tr("Kein Rückweg gemeldet: {0}.", "No way back reported: {0}.", "Sin retorno informado: {0}.").format(", ".join(f"{names.get(x.source, x.source)} → {names.get(x.target, x.target)}" for x in one_way[:2])), "datensicherung", "recovery")
        else:
            add(area, "good", tr("Alle Cluster replizieren in beide Richtungen.", "All clusters replicate both ways.", "Todos los clústeres replican en ambos sentidos."), "datensicherung", "recovery")
    elif asked:
        add(area, "warn", tr("Keine Replikation zwischen Standorten gemeldet.", "No replication between sites reported.", "Sin replicación entre sitios."), "datensicherung", "recovery")
    else:
        add(area, "unknown", tr("Replikation wurde nicht erfasst.", "Replication was not collected.", "Replicación no recopilada."), "datensicherung", "recovery")

    single, hosts = second_path_missing(snapshot)
    area = tr("Verkabelung", "Cabling", "Cableado")
    if not hosts:
        add(area, "unknown", tr("Keine Switch-Nachbarn gemeldet.", "No switch neighbors reported.", "Sin vecinos de switch."), "netzwerk", "network")
    elif single:
        add(area, "bad", tr("Nur ein gemeldeter Weg: {0}.", "Only one reported path: {0}.", "Solo una ruta informada: {0}.").format(", ".join(single[:3]) + (" …" if len(single) > 3 else "")), "netzwerk", "network")
    else:
        add(area, "good", tr("{0} Hosts hängen an zwei Switches.", "{0} hosts connect to two switches.", "{0} hosts conectados a dos switches.").format(hosts), "netzwerk", "network")

    area = tr("Lizenzen", "Licenses", "Licencias")
    dated = [x for x in deadlines(snapshot) if x.kind == "license"]
    wrong = [x for x in snapshot.licenses if x.is_compliant is False]
    if wrong:
        add(area, "bad", tr("{0} Lizenzen sind nicht konform.", "{0} licenses are not compliant.", "{0} licencias no conformes.").format(len(wrong)), "lizenzen", "license")
    elif dated:
        first = min(dated, key=lambda x: x.day)
        left = (first.day - day).days
        text = tr("{0} ist seit {1} Tagen abgelaufen.", "{0} expired {1} days ago.", "{0} venció hace {1} días.") if left < 0 else tr("Nächster Ablauf: {0} in {1} Tagen.", "Next expiry: {0} in {1} days.", "Próximo vencimiento: {0} en {1} días.")
        add(area, "bad" if left <= 30 else "warn" if left <= 90 else "good", text.format(" ".join(filter(None, [first.label, first.detail])), abs(left)), "lizenzen", "license")
    else:
        add(area, "unknown", tr("Kein Ablaufdatum gemeldet.", "No expiry date reported.", "Sin fecha de vencimiento."), "lizenzen", "license")

    area = tr("Updates", "Updates", "Actualizaciones")
    if snapshot.software_inventory:
        open_updates = updates(snapshot)
        products = list(dict.fromkeys(p for p, *_ in open_updates))
        add(area, "warn" if products else "good",
            tr("Neuere Versionen verfügbar: {0}.", "Newer versions available: {0}.", "Versiones nuevas: {0}.").format(", ".join(products[:4]) + (" …" if len(products) > 4 else "")) if products
            else tr("Keine neuere Version gemeldet.", "No newer version reported.", "Sin versiones nuevas."), "software", "update")
    else:
        add(area, "unknown", tr("Kein LCM-Inventar vorhanden.", "No LCM inventory available.", "Sin inventario LCM."), "software", "update")

    area = tr("Sicherung Prism Central", "Prism Central backup", "Copia de Prism Central")
    targets = [t for pc in snapshot.prism_centrals for t in pc.backup_targets]
    if any(t.is_paused for t in targets):
        add(area, "bad", tr("Die Sicherung ist angehalten.", "The backup is paused.", "La copia está en pausa."), "prism-central", "backup")
    elif targets:
        add(area, "good", tr("Ziel: {0}.", "Target: {0}.", "Destino: {0}.").format(", ".join(t.target_name or t.target_type for t in targets[:2])), "prism-central", "backup")
    else:
        add(area, "warn" if snapshot.prism_centrals else "unknown", tr("Kein Sicherungsziel gemeldet.", "No backup target reported.", "Sin destino de copia."), "prism-central", "backup")

    inventory = snapshot.security
    if inventory and inventory.clusters:
        rows = security_rows(snapshot, inventory.clusters, tr)
        red = [f"{c.name}: {label}" for _, label, cells in rows for c, (status, _) in zip(inventory.clusters, cells, strict=True) if status == "bad"]
        yellow = sum(status == "warn" for _, _, cells in rows for status, _ in cells)
        add(tr("Sicherheit", "Security", "Seguridad"), "bad" if red else "warn" if yellow else "good" if rows else "unknown",
            tr("Handlungsbedarf: {0}.", "Action needed: {0}.", "Requiere acción: {0}.").format(", ".join(red[:2]) + (" …" if len(red) > 2 else "")) if red
            else tr("{0} Einstellungen zum Prüfen.", "{0} settings to review.", "{0} ajustes por revisar.").format(yellow) if yellow
            else tr("Keine Auffälligkeit in den gemeldeten Werten.", "Nothing unusual in the reported values.", "Sin anomalías en los valores informados."), "sicherheit", "lock")

    alerts = open_alerts(snapshot)
    failed = {e.namespace for e in snapshot.collection_errors}
    requested = any(
        run.status == "completed" or (run.status == "with_errors" and wanted not in failed)
        for run in snapshot.collection_runs
        for wanted in [{"monitoring-logs": "monitoring-alert", "health": "alerts-open"}.get(run.collector)] if wanted
    )
    if alerts or requested or any(e.kind == "alert" for e in snapshot.operational_logs):
        critical = [e for e in alerts if "CRIT" in e.severity.upper()]
        add(tr("Alarme", "Alerts", "Alertas"), "bad" if critical else "warn" if alerts else "good",
            tr("{0} offen, davon {1} kritisch.", "{0} open, {1} of them critical.", "{0} abiertas, {1} críticas.").format(len(alerts), len(critical)) if alerts
            else tr("Keine offenen Alarme.", "No open alerts.", "Sin alertas abiertas."), "alerts", "alarm")
    return checks
