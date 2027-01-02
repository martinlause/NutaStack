"""Facts behind the HTML document: what a click or a search shows, and the 3D room."""

from __future__ import annotations

import math
from collections import defaultdict

from app.renderers.art import facts
from app.renderers.art.scenes import _tr, _whole, tones


def index(snapshot, chapters: set[str], *, language="de", platform="nutanix") -> dict[str, dict]:
    """Every object by its reference. Details stay out if their chapter is not in the document."""
    tr = _tr(language)
    vm_details = "vms" in chapters
    host_details = bool(chapters & {"hosts", "host-hardware"})
    net_details = "netzwerk" in chapters
    hosts = {h.uuid: h for c in snapshot.clusters for h in c.hosts}
    vms = defaultdict(list)
    for vm in snapshot.vms:
        vms[vm.host_uuid].append(vm)
    in_net = facts.network_vms(snapshot)
    found: dict[str, dict] = {}

    def add(ref, kind, name, rows, links=(), section=""):
        found[ref] = {
            "k": kind, "n": name, "s": section,
            "r": [[label, str(v)] for label, v in rows if v not in (None, "", [], "—")],
            "l": [[label, refs] for label, refs in links if refs],
        }

    def first(*ids):
        return next((i for i in ids if i in chapters), "umgebung")

    manager = "vCenter" if platform == "vmware" else "Prism Central"
    for pc in snapshot.prism_centrals:
        add("pc", "pc", pc.name, [
            (tr("Art", "Type", "Tipo"), manager), (tr("Version", "Version", "Versión"), pc.version), ("IP", ", ".join(pc.ip_addresses)),
            ("DNS", ", ".join(pc.dns_servers)), ("NTP", ", ".join(pc.ntp_servers)),
        ], section=first("prism-central", "vcenter"))
    for cluster in snapshot.clusters:
        pool = facts.pools(snapshot.model_copy(update={"clusters": [cluster]}))[0]
        add(f"cluster:{cluster.uuid}", "cluster", cluster.name, [
            (tr("Version", "Version", "Versión"), f"{'ESXi' if platform == 'vmware' else 'AOS'} {cluster.aos_version}" if cluster.aos_version else None),
            (tr("Virtuelle IP", "Virtual IP", "IP virtual"), cluster.virtual_ip),
            (tr("Redundanzfaktor", "Redundancy factor", "Factor de redundancia"), cluster.redundancy_factor),
            (tr("CPU-Kerne", "CPU cores", "Núcleos de CPU"), sum(h.cpu_cores or 0 for h in cluster.hosts) or None),
            ("RAM", facts.size(sum(h.memory_bytes or 0 for h in cluster.hosts)) if any(h.memory_bytes for h in cluster.hosts) else None),
            (tr("Speicher belegt", "Storage used", "Almacenamiento usado"), f"{100 * pool.used / pool.total:.0f} % ({facts.size(pool.used)} / {facts.size(pool.total)})" if pool.total else None),
            ("DNS", ", ".join(cluster.dns_servers)), ("NTP", ", ".join(cluster.ntp_servers)),
        ], [
            ("Hosts", [f"host:{h.uuid}" for h in cluster.hosts]),
            (tr("Netzwerke", "Networks", "Redes"), [f"net:{n.uuid}" for n in snapshot.networking.subnets if n.cluster_uuid == cluster.uuid] if net_details else []),
        ], first("cluster-steckbriefe", "infrastruktur", "cluster"))
        racks = {d.name.casefold(): d for d in (snapshot.nutaflow.rack_devices if snapshot.nutaflow else []) if d.rack}
        for host in cluster.hosts:
            rows = [(tr("Modell", "Model", "Modelo"), host.model)]
            if host_details:
                place = racks.get(host.name.casefold())
                links = [f"{n.name}: {n.switch_device_id} {n.switch_port_id or ''}".strip() for n in host.physical_nics or [] if n.switch_device_id]
                rows += [
                    (tr("Seriennummer", "Serial number", "Número de serie"), host.serial),
                    (tr("Rack", "Rack", "Rack"), f"{place.rack}, HE {place.start}" if place else None),
                    ("Hypervisor", " · ".join(filter(None, [host.hypervisor, host.hypervisor_ip]))),
                    ("CVM", host.cvm_ip), ("IPMI", host.ipmi_ip),
                    ("CPU", " · ".join(filter(None, [host.cpu_model, f"{host.cpu_cores} {tr('Kerne', 'cores', 'núcleos')}" if host.cpu_cores else ""]))),
                    ("RAM", facts.size(host.memory_bytes) if host.memory_bytes else None),
                    (tr("Disks", "Disks", "Discos"), f"{len(host.disks)} · {facts.size(sum(d.capacity_bytes or 0 for d in host.disks))}" if host.disks else None),
                    (tr("Verbindung", "Connection", "Conexión"), " | ".join(links)),
                ]
            add(f"host:{host.uuid}", "host", host.name, rows, [
                (tr("Cluster", "Cluster", "Clúster"), [f"cluster:{cluster.uuid}"]),
                ("VMs", [f"vm:{v.uuid}" for v in vms[host.uuid]] if vm_details else []),
            ], first("hosts", "host-hardware", "infrastruktur"))
    if net_details:
        for net in snapshot.networking.subnets:
            add(f"net:{net.uuid}", "net", net.name, [
                ("VLAN", net.vlan_id), (tr("Typ", "Type", "Tipo"), net.subnet_type), (tr("Bereich", "Range", "Rango"), net.ip_prefix),
                ("Gateway", net.gateway_ip), ("DHCP", net.dhcp_server_ip),
                (tr("Adresspools", "Address pools", "Rangos de direcciones"), ", ".join(f"{p.start_ip} – {p.end_ip}" for p in net.ip_pools)),
                ("DNS", ", ".join(net.domain_name_servers)),
            ], [
                (tr("Cluster", "Cluster", "Clúster"), [f"cluster:{net.cluster_uuid}"] if f"cluster:{net.cluster_uuid}" in found else []),
                ("VMs", [f"vm:{v.uuid}" for v in in_net[net.uuid]] if vm_details else []),
            ], "netzwerk")
    if vm_details:
        nets = {n.uuid for n in snapshot.networking.subnets}
        for vm in snapshot.vms:
            state = (vm.power_state or "").upper()
            add(f"vm:{vm.uuid}", "vm", vm.name, [
                (tr("Zustand", "State", "Estado"), tr("läuft", "running", "activa") if state in facts.ON else tr("aus", "off", "apagada") if state == "OFF" else vm.power_state),
                ("IP", ", ".join(vm.ip_addresses)), ("vCPU", vm.vcpus), ("RAM", facts.size(vm.memory_bytes) if vm.memory_bytes else None),
                (tr("Disks", "Disks", "Discos"), " · ".join(filter(None, [str(vm.disk_count or ""), facts.size(vm.disk_capacity_bytes) if vm.disk_capacity_bytes else ""]))),
                ("MAC", ", ".join(vm.mac_addresses)),
            ], [
                ("Host", [f"host:{vm.host_uuid}"] if vm.host_uuid in hosts else []),
                (tr("Netzwerke", "Networks", "Redes"), [f"net:{u}" for u in dict.fromkeys(vm.subnet_uuids) if u in nets] if net_details else []),
            ], "vms")
    return found


_SWITCH = ("switch", "sw-", "tor", "nexus", "arista", "leaf", "spine")


def room(snapshot, *, language="de", accent="") -> dict | None:
    """Racks, devices, cables and replication for the 3D view."""
    from app.renderers.art.canvas import color

    tr = _tr(language)
    hosts = {h.uuid: h for c in snapshot.clusters for h in c.hosts}
    if not hosts:
        return None
    palette = tones(snapshot)
    owner = {h.uuid: c.uuid for c in snapshot.clusters for h in c.hosts}
    by_name, blocks = {h.name.casefold(): h for h in hosts.values()}, defaultdict(list)
    for host in hosts.values():
        if host.serial:
            blocks[host.serial.casefold()].append(host)
    memory, count = defaultdict(list), defaultdict(int)
    for vm in snapshot.vms:
        if (vm.power_state or "").upper() in facts.ON:
            count[vm.host_uuid] += 1
            memory[vm.host_uuid].append(round((vm.memory_bytes or 0) / 2**30, 1))
    cvm = defaultdict(float)
    for cluster in snapshot.clusters:
        for item in cluster.cvms:
            cvm[item.node_uuid] += (item.memory_bytes or 0) / 2**30

    def node(host, u, h, col=0, cols=1):
        tiers = []
        for disk in sorted(host.disks, key=lambda d: d.location or 99)[:24]:
            tier = f"{disk.tier or ''} {disk.model or ''}".upper()
            tiers.append("x" if disk.is_unhealthy or disk.is_online is False else "n" if "NVME" in tier or "PCIE" in tier else "h" if "HDD" in tier else "s")
        return {"n": host.name, "u": u, "h": h, "t": "host", "ref": f"host:{host.uuid}", "c": owner[host.uuid], "d": "".join(tiers), "x": col, "w": cols,
                "sub": " · ".join(filter(None, [host.model, host.hypervisor_ip])),
                "mem": round((host.memory_bytes or 0) / 2**30), "cvm": round(cvm[host.uuid], 1), "vms": sorted(memory[host.uuid], reverse=True)}

    racks: dict[tuple[str, str], dict] = {}
    placed = set()
    for device in snapshot.nutaflow.rack_devices if snapshot.nutaflow else []:
        start = _whole(device.start)
        if not device.rack or not start:
            continue
        height = max(1, _whole(device.height) or 1)
        rack = racks.setdefault((device.environment, device.rack), {"n": device.rack, "site": device.environment, "d": []})
        nodes = [n for n in (by_name.get(x.casefold()) for x in getattr(device, "nodes", []) or []) if n]
        host = by_name.get(device.name.casefold())
        nodes = nodes or ([host] if host else blocks.get(device.name.casefold(), []))
        nodes = [n for n in nodes if n.uuid not in placed]
        if nodes:
            columns = 2 if len(nodes) > 1 else 1
            lines = math.ceil(len(nodes) / columns)
            for i, item in enumerate(nodes):
                placed.add(item.uuid)
                rack["d"].append(node(item, start + height - (i // columns + 1) * height / lines, height / lines, i % columns, columns))
            continue
        lowered = device.name.casefold()
        kind = "switch" if any(w in lowered for w in _SWITCH) else "power" if any(w in lowered for w in ("usv", "ups", "pdu")) else "box"
        rack["d"].append({"n": device.name, "u": start, "h": height, "t": kind})
    known_switches = {d["n"].casefold(): d for r in racks.values() for d in r["d"] if d["t"] == "switch"}
    planned = bool(racks)
    for cluster in snapshot.clusters:
        rest = [h for h in cluster.hosts if h.uuid not in placed]
        if not rest:
            continue
        for part in range(0, len(rest), 16):
            group = rest[part:part + 16]
            rack = {"n": cluster.name + (f" {part // 16 + 1}" if len(rest) > 16 else ""), "site": "", "free": 1, "d": [node(h, 2 + i * 2, 2) for i, h in enumerate(group)]}
            neighbors = list(dict.fromkeys(n.switch_device_id for h in group for n in h.physical_nics or [] if n.switch_device_id))
            for i, name in enumerate(x for x in neighbors[:6] if x.casefold() not in known_switches):
                entry = {"n": name, "u": 2 + len(group) * 2 + 1 + i, "h": 1, "t": "switch"}
                known_switches[name.casefold()] = entry
                rack["d"].append(entry)
            racks["", cluster.uuid + str(part)] = rack
    order: list[str] = []
    cables = []
    for cluster in snapshot.clusters:
        for link in facts.cabling(snapshot, cluster):
            name = link.switch.casefold() if link.switch else ""
            if name in known_switches and link.up is not False:
                target = known_switches[name]["n"]
                if target not in order:
                    order.append(target)
                cables.append({"a": f"host:{link.host.uuid}", "b": target, "p": f"{link.name} · {link.port} {link.speed}".strip(" ·")})
    links = {}
    for item in facts.replications(snapshot):
        if item.source != item.target and item.source in palette and item.target in palette:
            key = tuple(sorted((item.source, item.target)))
            links.setdefault(key, facts.rpo_label(item.rpo, tr) if item.rpo is not None else tr("Replikation", "Replication", "Replicación"))
    pcs = snapshot.prism_centrals
    return {
        "racks": list(racks.values()), "cables": cables[:600], "switches": order,
        "clusters": {c.uuid: {"n": c.name, "c": color(palette[c.uuid], accent)[1]} for c in snapshot.clusters},
        "links": [[a, b, label] for (a, b), label in links.items()],
        "pc": {"n": pcs[0].name, "on": pcs[0].hosting_cluster_uuid if pcs[0].hosting_cluster_uuid in palette else None} if pcs else None,
        "planned": planned, "schematic": any(r.get("free") for r in racks.values()),
        "sizes": bool(snapshot.vms) and all(h.memory_bytes for h in hosts.values()),
    }
