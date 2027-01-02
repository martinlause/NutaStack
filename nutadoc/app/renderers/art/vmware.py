"""The same graphics for VMware. vCenter data is mapped onto the plan the scenes know."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from app.models import snapshot as nx
from app.renderers.art import facts
from app.renderers.art.canvas import Canvas
from app.renderers.art.charts import light
from app.renderers.art.scenes import _tr, chunks

LOOSE = "ohne-cluster"


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def _vlan(value) -> int | None:
    return int(value) if str(value or "").isdigit() else None


def as_plan(snapshot) -> nx.Snapshot:
    """Only what vCenter reports. Nothing is guessed to fill a gap."""
    source = nx.SourceInfo(namespace="vcenter", api_version="", collected_at=snapshot.metadata.created_at)
    details = {d.host_id: d for d in snapshot.host_details}
    known = {c.id for c in snapshot.clusters}
    groups = [(c.id, c.name) for c in snapshot.clusters]
    if any(h.cluster_id not in known for h in snapshot.hosts):
        groups.append((LOOSE, "ESXi"))
    home = {h.id: h.cluster_id if h.cluster_id in known else LOOSE for h in snapshot.hosts}
    m = snapshot.metadata
    plan = nx.Snapshot(metadata=nx.SnapshotMetadata(
        customer_name=m.customer_name, created_at=m.created_at, created_by=m.created_by, pc_version=m.vcenter_version or "",
        site=m.site, project_name=m.project_name, document_version=m.document_version, document_status=m.document_status,
    ))
    vc = snapshot.vcenter
    if vc:
        plan.prism_centrals.append(nx.PrismCentral(
            source=source, uuid="vcenter", name=vc.hostname or "vCenter", version=vc.version or None,
            dns_servers=vc.dns_servers, ntp_servers=vc.ntp_servers,
        ))

    # A datastore counts for a cluster only if no other cluster uses it as well.
    users = defaultdict(set)
    for vm in snapshot.vms:
        for uid in vm.datastore_ids:
            if vm.host_id in home:
                users[uid].add(home[vm.host_id])
    only = groups[0][0] if len(groups) == 1 else None
    by_cluster = defaultdict(list)
    for store in snapshot.datastores:
        owner = only or (next(iter(users[store.id])) if len(users[store.id]) == 1 else None)
        if owner and store.capacity_bytes and store.free_bytes is not None:
            by_cluster[owner].append(nx.StoragePool(
                source=source, uuid=store.id, name=store.name, capacity_bytes=store.capacity_bytes,
                used_bytes=store.capacity_bytes - store.free_bytes,
            ))

    vlans = {p.name: _vlan(p.vlan) for s in snapshot.distributed_switches for p in s.portgroups}
    seen = defaultdict(set)  # network name -> clusters that have it
    switches = {}
    for uid, name in groups:
        cluster = nx.Cluster(source=source, uuid=uid, name=name, storage_pools=by_cluster[uid])
        plan.clusters.append(cluster)
        versions = Counter()
        for host in (h for h in snapshot.hosts if home[h.id] == uid):
            d = details.get(host.id)
            if d and d.esxi_version:
                versions[d.esxi_version] += 1
            cluster.hosts.append(nx.Host(
                source=source, uuid=host.id, name=host.name,
                model=" ".join(filter(None, [d.vendor, d.model])) or None if d else None,
                serial=(d.serial_number or None) if d else None,
                hypervisor=f"ESXi {d.esxi_version}" if d and d.esxi_version else None,
                hypervisor_ip=next((v.ip_address for v in d.vmkernel if v.ip_address), None) if d else None,
                cpu_model=(d.cpu_model or None) if d else None, cpu_sockets=d.cpu_sockets if d else None,
                cpu_cores=d.cpu_cores if d else None, memory_bytes=d.memory_bytes if d else None,
                bios_version=(d.bios_version or None) if d else None,
                physical_nics=[nx.HostNic(source=source, uuid=f"{host.id}-{n.device}", name=n.device, mac_address=n.mac or None,
                                          link_speed_kbps=n.link_speed_mbps * 1000 if n.link_speed_mbps else None) for n in d.pnics] if d else None,
            ))
            for group in d.portgroups if d else []:
                seen[group.name].add(uid)
                vlans.setdefault(group.name, group.vlan_id)
            for item in d.vswitches if d else []:
                switch = switches.get((uid, item.name))
                if switch is None:
                    switch = switches[uid, item.name] = nx.VirtualSwitch(source=source, uuid=f"{uid}/{item.name}", name=item.name, cluster_uuid=uid)
                switch.host_uplinks.append(nx.VirtualSwitchHostUplinks(cluster_uuid=uid, host_uuid=host.id, uplinks=item.uplinks))
        if versions:
            cluster.aos_version = versions.most_common(1)[0][0]
    plan.networking.virtual_switches.extend(switches.values())
    spread = {c.id: {home[v.host_id] for v in snapshot.vms if v.host_id in home and any(n.network_id == c.id for n in v.nics)} for c in snapshot.networks}
    for net in snapshot.networks:
        for uid in sorted(spread[net.id] | seen[net.name]) or [only]:
            plan.networking.subnets.append(nx.Subnet(
                source=source, uuid=f"{uid}/{net.id}", name=net.name, cluster_uuid=uid, vlan_id=vlans.get(net.name) or None,
                subnet_type={"DISTRIBUTED_PORTGROUP": "DVPG", "STANDARD_PORTGROUP": "PG"}.get(net.type, "NET"),
            ))
    for vm in snapshot.vms:
        uid = home.get(vm.host_id)
        plan.vms.append(nx.VirtualMachine(
            source=source, uuid=vm.id, name=vm.name, host_uuid=vm.host_id, cluster_uuid=uid,
            power_state={"POWERED_ON": "ON", "POWERED_OFF": "OFF"}.get(vm.power_state, vm.power_state or None),
            vcpus=vm.cpu_count, memory_bytes=vm.memory_mib * 1024**2 if vm.memory_mib else None, ip_addresses=vm.ip_addresses,
            mac_addresses=[n.mac_address for n in vm.nics if n.mac_address],
            subnet_uuids=[f"{uid or only}/{n.network_id}" for n in vm.nics if n.network_id],
            disk_count=len(vm.disks) or None, disk_capacity_bytes=sum(d.capacity_bytes or 0 for d in vm.disks) or None,
        ))
    for item in snapshot.licenses:
        plan.licenses.append(nx.License(source=source, category=item.name, license_type=item.edition, expiry_date=_day(item.expiration)))
    return plan


def usage(snapshot) -> tuple[float, float]:
    known = [d for d in snapshot.datastores if d.capacity_bytes and d.free_bytes is not None]
    return sum(d.capacity_bytes - d.free_bytes for d in known), sum(d.capacity_bytes for d in known)


def checks(snapshot, plan, tr) -> list[facts.Check]:
    found = []

    def add(area, status, text, section, icon):
        found.append(facts.Check(area, status, text, section, icon))

    results = facts.failures(plan)
    failing = [f.cluster.name for f in results if f.verdict == "fail"]
    area = tr("Ausfall eines Hosts", "Loss of one host", "Caída de un host")
    if failing:
        add(area, "bad", tr("In {0} reicht der Arbeitsspeicher nicht für alle VMs.", "{0} does not have enough memory for all VMs.", "{0} no tiene memoria para todas las VM.").format(", ".join(failing)), "infrastruktur", "node")
    elif results and all(f.verdict == "pass" for f in results):
        add(area, "good", tr("Jeder Cluster kann alle VMs auf den übrigen Hosts starten.", "Every cluster can restart all VMs on the remaining hosts.", "Cada clúster puede reiniciar todas las VM."), "infrastruktur", "node")
    else:
        add(area, "unknown", tr("Nicht berechnet: Es fehlen VM- oder RAM-Werte.", "Not calculated: VM or memory values are missing.", "Sin calcular: faltan valores de VM o memoria."), "infrastruktur", "node")

    area = tr("Speicherplatz", "Storage space", "Espacio")
    stores = [d for d in snapshot.datastores if d.capacity_bytes and d.free_bytes is not None]
    if stores:
        top = max(stores, key=lambda d: 1 - d.free_bytes / d.capacity_bytes)
        share = 100 * (1 - top.free_bytes / top.capacity_bytes)
        add(area, "bad" if share >= 90 else "warn" if share >= 80 else "good", tr("{0} ist zu {1:.0f} Prozent belegt.", "{0} is {1:.0f} percent full.", "{0} está al {1:.0f} por ciento.").format(top.name, share), "storage", "storage")
    else:
        add(area, "unknown", tr("Keine Belegung gemeldet.", "No usage reported.", "Sin uso informado."), "storage", "storage")

    off = [c.name for c in snapshot.clusters if c.ha_enabled is False]
    if off:
        add("vSphere HA", "bad", tr("Ausgeschaltet: {0}.", "Switched off: {0}.", "Desactivado: {0}.").format(", ".join(off)), "clusterkonfig", "recovery")
    elif snapshot.clusters and all(c.ha_enabled for c in snapshot.clusters):
        add("vSphere HA", "good", tr("In allen Clustern eingeschaltet.", "Switched on in all clusters.", "Activado en todos los clústeres."), "clusterkonfig", "recovery")
    else:
        add("vSphere HA", "unknown", tr("Nicht gemeldet.", "Not reported.", "No informado."), "clusterkonfig", "recovery")

    area = tr("Hosts erreichbar", "Hosts reachable", "Hosts accesibles")
    lost = [h.name for h in snapshot.hosts if h.connection_state and h.connection_state != "CONNECTED"]
    if lost:
        add(area, "bad", tr("Nicht verbunden: {0}.", "Not connected: {0}.", "Sin conexión: {0}.").format(", ".join(lost[:3]) + (" …" if len(lost) > 3 else "")), "infrastruktur", "network")
    elif snapshot.hosts and all(h.connection_state for h in snapshot.hosts):
        add(area, "good", tr("Alle {0} Hosts sind verbunden.", "All {0} hosts are connected.", "Los {0} hosts están conectados.").format(len(snapshot.hosts)), "infrastruktur", "network")
    else:
        add(area, "unknown", tr("Nicht gemeldet.", "Not reported.", "No informado."), "infrastruktur", "network")

    area = tr("Zustand vCenter", "vCenter health", "Estado de vCenter")
    health = {h.component: h.status for h in snapshot.vcenter.health} if snapshot.vcenter else {}
    wrong = [name for name, status in health.items() if status in {"red", "orange", "yellow"}]
    if wrong:
        add(area, "bad" if "red" in health.values() else "warn", tr("Auffällig: {0}.", "Needs attention: {0}.", "Requiere atención: {0}.").format(", ".join(wrong[:4])), "vcenter", "prism")
    elif health and "green" in health.values():
        add(area, "good", tr("Keine Auffälligkeit gemeldet.", "No issue reported.", "Sin incidencias."), "vcenter", "prism")
    else:
        add(area, "unknown", tr("Nicht gemeldet.", "Not reported.", "No informado."), "vcenter", "prism")

    area = tr("Lizenzen", "Licenses", "Licencias")
    dated = facts.deadlines(plan)
    today = snapshot.metadata.created_at.date()
    if dated:
        first = min(dated, key=lambda x: x.day)
        left = (first.day - today).days
        text = tr("{0} ist seit {1} Tagen abgelaufen.", "{0} expired {1} days ago.", "{0} venció hace {1} días.") if left < 0 else tr("Nächster Ablauf: {0} in {1} Tagen.", "Next expiry: {0} in {1} days.", "Próximo vencimiento: {0} en {1} días.")
        add(area, "bad" if left <= 30 else "warn" if left <= 90 else "good", text.format(first.label, abs(left)), "lizenzen", "license")
    else:
        add(area, "unknown", tr("Kein Ablaufdatum gemeldet.", "No expiry date reported.", "Sin fecha de vencimiento."), "lizenzen", "license")

    running = [v for v in snapshot.vms if v.power_state == "POWERED_ON" and v.tools_run_state]
    missing = [v for v in running if v.tools_run_state != "RUNNING"]
    add("VMware Tools", "unknown" if not running else "warn" if missing else "good",
        tr("Nicht gemeldet.", "Not reported.", "No informado.") if not running
        else tr("{0} laufende VMs ohne laufende Tools.", "{0} running VMs without running tools.", "{0} VM activas sin Tools en ejecución.").format(len(missing)) if missing
        else tr("Laufen in allen gestarteten VMs.", "Running in all powered-on VMs.", "Activas en todas las VM encendidas."), "vms", "vm")

    asked = snapshot.host_details or any(r.collector == "soap" and r.status in {"completed", "with_errors"} for r in snapshot.collection_runs)
    if snapshot.alarms or asked:
        red = sum(a.status == "red" for a in snapshot.alarms)
        add(tr("Alarme", "Alerts", "Alertas"), "bad" if red else "warn" if snapshot.alarms else "good",
            tr("{0} offen, davon {1} kritisch.", "{0} open, {1} of them critical.", "{0} abiertas, {1} críticas.").format(len(snapshot.alarms), red) if snapshot.alarms
            else tr("Keine offenen Alarme.", "No open alerts.", "Sin alertas abiertas."), "alarme", "alarm")
    return found


def datastores(snapshot, *, language="de", accent=""):
    """Every datastore as a bar, the fullest first."""
    tr = _tr(language)
    known = sorted((d for d in snapshot.datastores if d.capacity_bytes and d.free_bytes is not None), key=lambda d: d.free_bytes / d.capacity_bytes)
    used_by = Counter(uid for vm in snapshot.vms for uid in vm.datastore_ids)
    for number, group in enumerate(pages := chunks(known, 16), 1):
        c = Canvas(tr("Belegung der Datastores", "Datastore usage", "Uso de los datastores") + (f" ({number}/{len(pages)})" if len(pages) > 1 else ""),
                   1000, len(group) * 50 + 54, language=language, accent=accent)
        for at, name in ((80, "80 %"), (90, "90 %")):
            x = 330 + 4.1 * at
            c.line((x, 24), (x, 30 + len(group) * 50), stroke="line", sw=1.5)
            c.text(x, 16, name, 13, "muted", anchor="middle")
        for i, store in enumerate(group):
            y = 32 + i * 50
            share = 100 * (1 - store.free_bytes / store.capacity_bytes)
            tone = "bad" if share >= 90 else "warn" if share >= 80 else "accent"
            with c.group(f"store:{store.id}", f"{store.name} · {store.type}"):
                c.icon("storage", 0, y + 11, 20, "muted")
                c.text(30, y + 16, store.name, 16, "ink", "semibold", width=284)
                c.text(30, y + 35, " · ".join(filter(None, [store.type, f"{used_by[store.id]} VMs"])), 13.5, "muted", width=284)
                c.rect(330, y + 10, 410, 22, "raised", r=5)
                c.rect(330, y + 10, max(4, 4.1 * share), 22, tone, r=5)
                c.text(758, y + 21, f"{share:.0f} %", 18, "ink", "condensed", mid=True)
                if store.accessible is False:
                    light(c, 826, y + 21, "bad", 10)
                c.text(1000, y + 21, tr("{0} von {1} frei", "{0} of {1} free", "{0} de {1} libres").format(facts.size(store.free_bytes), facts.size(store.capacity_bytes)), 14, "muted", anchor="end", mid=True)
        yield c


