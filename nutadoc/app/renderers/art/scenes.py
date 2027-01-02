"""The plans: environment, racks, cabling, network and disaster recovery."""

from __future__ import annotations

import math
from collections import defaultdict

from app.renderers.art import facts
from app.renderers.art.canvas import SERIES, Canvas, iso, text_width
from app.renderers.i18n import tr as translate


def _tr(language):
    return lambda de, en, es: translate(language, de, en, es)


def chunks(items, size):
    items = list(items)
    return [items[i : i + size] for i in range(0, len(items), size)]


def tones(snapshot) -> dict[str, str]:
    return {c.uuid: SERIES[i % len(SERIES)] for i, c in enumerate(snapshot.clusters)}


def count(number, one, many) -> str:
    return f"{number} {one if number == 1 else many}"


def on(tone: str) -> str:
    """Readable text color on a filled series color."""
    return "#121516" if tone == "flow" else "paper"


def iso_grid(c: Canvas, x, y, w, h, step=46, tone="line", op=0.55):
    """A faint isometric floor, clipped to the box by calculation."""
    slope = 0.577
    for sign in (1, -1):
        start = y - w * slope if sign == 1 else y
        end = y + h if sign == 1 else y + h + w * slope
        offset = start
        while offset <= end:
            points = []
            for px in (x, x + w):
                py = offset + sign * (px - x) * slope
                points.append((px, py))
            (x1, y1), (x2, y2) = points
            clipped = []
            for px, py in ((x1, y1), (x2, y2)):
                if py < y:
                    px, py = x + (y - offset) / (sign * slope), y
                elif py > y + h:
                    px, py = x + (y + h - offset) / (sign * slope), y + h
                clipped.append((px, py))
            if all(x - 0.1 <= px <= x + w + 0.1 for px, _ in clipped) and clipped[0] != clipped[1]:
                c.line(*clipped, stroke=tone, sw=1, op=op)
            offset += step


def node_box(c: Canvas, x, y, tone, w=64, d=46, h=15, lamp="#7be0a0"):
    c.iso(x, y, w, d, h, tone)
    for k in range(5):
        a = 6 + k * (w - 22) / 5
        c.poly([iso(x, y, a, d, 4), iso(x, y, a + 6, d, 4), iso(x, y, a + 6, d, h - 4), iso(x, y, a, d, h - 4)], "#0b0e10", op=0.75)
    c.circle(*iso(x, y, w - 7, d, h / 2), 1.9, lamp)


def tower(c: Canvas, cx, cy, hosts, tone, scale=1.0, marks=None):
    """A platform with the hosts as stacked boxes. cx, cy is its center on the ground."""
    marks = marks or {}
    w, d = 168 * scale, 128 * scale
    bx, by = iso(cx, cy, -w / 2, -d / 2)
    c.iso(bx, by + 10 * scale, w, d, 10 * scale, "slab")
    c.iso(bx, by, w, d, 2, "slab+12")
    stacks = chunks(hosts[:24], 6 if len(hosts) <= 12 else 6)
    spots = {1: [(0, 0)], 2: [(-40, 0), (40, 0)], 3: [(-40, -28), (40, -28), (0, 30)],
             4: [(-40, -28), (40, -28), (-40, 28), (40, 28)]}[max(1, len(stacks))]
    small = len(stacks) > 1
    nw, nd, nh, step = ((62, 40, 13, 16) if small else (84, 62, 17, 21))
    nw, nd, nh, step = (v * scale for v in (nw, nd, nh, step))
    top = by
    for (a, b), stack in sorted(zip(spots, stacks, strict=False), key=lambda e: e[0][0] + e[0][1]):
        x, y = iso(cx, cy, a * scale - nw / 2, b * scale - nd / 2)
        for level, host in enumerate(stack):
            shade = marks.get(host.uuid, tone)
            with c.group(f"host:{host.uuid}", f"{host.name} · {host.model or ''} · {host.hypervisor_ip or ''}"):
                node_box(c, x, y - 2 - level * step, shade, nw, nd, nh)
        top = min(top, y - 2 - len(stack) * step)
    if len(hosts) > 24:
        c.chip(cx + 50 * scale, top, f"+{len(hosts) - 24}", tone, 15)
    return bx, by, top


def prism(c: Canvas, cx, cy, tone="accent", scale=1.0):
    """Prism Central as a pyramid. cx, cy is the center of its base."""
    a = 46 * scale
    left, front, right, back = iso(cx, cy, -a, a), iso(cx, cy, a, a), iso(cx, cy, a, -a), iso(cx, cy, -a, -a)
    apex = (cx, cy - 92 * scale)
    c.poly([left, front, right, back], tone + "-55")
    c.poly([left, front, apex], tone + "+12")
    c.poly([front, right, apex], tone + "-38")
    c.line(apex, front, stroke="white", sw=1.2, op=0.55)


def pill(c: Canvas, x, y, label, tone="llm", size=14):
    """A label on a line, centered at x, y."""
    w = text_width(label, size, "semibold") + 20
    c.rect(x - w / 2, y - size / 2 - 5, w, size + 10, "paper", tone, 1.6, r=(size + 10) / 2)
    c.text(x, y, label, size, tone, "semibold", "middle", mid=True)


def arrow(c: Canvas, x, y, dx, dy, tone, size=10):
    length = math.hypot(dx, dy) or 1
    dx, dy = dx / length, dy / length
    c.poly([(x, y), (x - dx * size - dy * size * 0.55, y - dy * size + dx * size * 0.55),
            (x - dx * size + dy * size * 0.55, y - dy * size - dx * size * 0.55)], tone)


# Environment --------------------------------------------------------------------


def environment(snapshot, *, language="de", accent="", links=None, marks=None, per_page=9, head=True, platform="nutanix"):
    """The whole environment in one picture. Large environments get several pages."""
    tr = _tr(language)
    clusters = snapshot.clusters
    if not clusters and not snapshot.prism_centrals:
        return
    palette = tones(snapshot)
    links = facts.replications(snapshot) if links is None else links
    pages = chunks(clusters, per_page) or [[]]
    title = tr("Umgebung auf einen Blick", "The environment at a glance", "El entorno de un vistazo")
    manager = "vCenter" if platform == "vmware" else "Prism Central"
    for number, group in enumerate(pages, 1):
        columns = {1: 1, 2: 2, 4: 2}.get(len(group), 3)
        rows = chunks(group, columns)
        far = len(rows[0]) > 2 and any(link.source != link.target for link in links)
        drop = 36 if far else 16 if links else 0
        row_height = 332 + drop
        c = Canvas(title + (f" ({number}/{len(pages)})" if len(pages) > 1 else ""), 1000, 196 + row_height * len(rows) + 84,
                   language=language, accent=accent)
        c.rect(0, 0, 1000, c.height, "panel", r=18)
        iso_grid(c, 0, 0, 1000, c.height)
        px, py = 500, 130
        places = {}
        for r, row in enumerate(rows):
            for i, cluster in enumerate(row):
                places[cluster.uuid] = (1000 / len(row) * (i + 0.5), 348 + r * row_height)
        pcs = snapshot.prism_centrals
        if pcs:
            for uid, (x, y) in places.items():
                c.curve(px, py + 20, x, y - 30, "accent", 2.5, vertical=True, bend=0.55)
                c.edge("pc", uid, tr("Verwaltung", "Management", "Gestión"), "accent")
        shown = [link for link in links if link.source in places and link.target in places]
        pairs = defaultdict(list)
        for link in shown:
            pairs[tuple(sorted((link.source, link.target), key=lambda u: (places[u][1], places[u][0])))].append(link)
        labels = []
        for (a, b), both in pairs.items():
            (x1, y1), (x2, y2) = places[a], places[b]
            if y1 == y2:
                sag = 62 + 46 * max(0, round(abs(x2 - x1) / 333) - 1)
                p1, p2 = (x1 + 40, y1 + 62), (x2 - 40, y2 + 62)
                c.path([("M", *p1), ("C", p1[0] + 60, y1 + 40 + sag, p2[0] - 60, y1 + 40 + sag, *p2)], None, "llm", 3, dash=(8, 6))
                labels.append(((x1 + x2) / 2, y1 + 42 + sag * 0.78, both))
            else:
                c.curve(x1 + 96, y1 + 30, x2 + 96, y2 - 30, "llm", 3, dash=(8, 6), vertical=True, bend=0.3)
                labels.append(((x1 + x2) / 2 + 96, (y1 + y2) / 2, both))
            for link in both:
                c.edge(link.source, link.target, facts.rpo_label(link.rpo, tr), "llm", dash=True, arrow=True)
        if pcs:
            with c.group("section:prism-central", f"{manager} {pcs[0].name}"):
                prism(c, px, py)
            label = pcs[0].name if len(pcs) == 1 else f"{len(pcs)} {manager}"
            c.text(px + 98, 74, manager, 15, "accent", "semibold")
            c.text(px + 98, 99, label, 23, "ink", "condensed", width=370)
            c.text(px + 98, 122, " · ".join(filter(None, [pcs[0].version or snapshot.metadata.pc_version, *pcs[0].ip_addresses[:2]])), 16, "muted", width=370)
            c.node("pc", px - 60, 30, 120, 90, label, manager, "accent", "prism")
        if head:
            c.text(32, 46, snapshot.metadata.customer_name, 26, "ink", "condensed", width=390)
        hosts = sum(len(x.hosts) for x in clusters)
        at = 72 if head else 48
        c.text(32, at, " · ".join([count(len(clusters), "Cluster", tr("Cluster", "clusters", "clústeres")),
                                   count(hosts, "Host", "Hosts"), *([count(len(snapshot.vms), "VM", "VMs")] if snapshot.vms else [])]), 16, "muted", width=390)
        if snapshot.metadata.site:
            c.icon("site", 31, at + 12, 18, "muted")
            c.text(56, at + 26, snapshot.metadata.site, 16, "muted", width=360)
        for cluster in group:
            x, y = places[cluster.uuid]
            tone = palette[cluster.uuid]
            tower(c, x, y, cluster.hosts, tone, 1.0, marks)
            with c.group(f"cluster:{cluster.uuid}", cluster.name):
                wide = min(310, 1000 / columns - 24)
                top = y + 126 + drop
                c.text(x, top, cluster.name, 22, "ink", "condensed", "middle", width=wide)
                cores = sum(h.cpu_cores or 0 for h in cluster.hosts)
                memory = sum(h.memory_bytes or 0 for h in cluster.hosts)
                c.text(x, top + 23, " · ".join(filter(None, [
                    count(len(cluster.hosts), "Host", "Hosts"),
                    f"{cores} {tr('Kerne', 'cores', 'núcleos')}" if cores else "",
                    f"{facts.size(memory)} RAM" if memory else "",
                ])), 15.5, "muted", anchor="middle", width=wide)
                version = cluster.aos_version
                c.text(x, top + 44, " · ".join(filter(None, [
                    f"{'ESXi' if platform == 'vmware' else 'AOS'} {version}" if version else "", cluster.virtual_ip,
                ])) or "—", 15.5, "muted", anchor="middle", width=wide)
            vms = sum(v.cluster_uuid == cluster.uuid for v in snapshot.vms)
            pool = facts.pools(snapshot.model_copy(update={"clusters": [cluster]}))[0]
            share = facts.percent(pool.used, pool.total)
            chips = []
            if snapshot.vms:
                chips.append((count(vms, "VM", "VMs"), "doc", "vm"))
            if share is not None:
                chips.append((f"{share:.0f} %", "bad" if share >= 90 else "warn" if share >= 80 else "ok", "storage"))
            total = sum(text_width(t, 14, "semibold") + 40 for t, _, _ in chips) + 8 * (len(chips) - 1)
            at = x - total / 2
            for label, shade, symbol in chips:
                at += c.chip(at, y + 182 + drop, label, shade, 14, symbol) + 8
            c.node(cluster.uuid, x - 90, y - 70, 180, 90, cluster.name,
                   f"{count(len(cluster.hosts), 'Host', 'Hosts')}, AOS {cluster.aos_version or '—'}", tone, "cluster")
        for x, y, both in labels:
            best = min((link.rpo for link in both if link.rpo is not None), default=None)
            sign = " ⇄" if len(both) > 1 else ""
            pill(c, x, y, facts.rpo_label(best, tr) + sign.replace("⇄", "↔") if best is not None else tr("Replikation", "Replication", "Replicación"))
        entries = []
        if pcs:
            entries.append(("line", "accent", tr("Verwaltung", "Management", "Gestión")))
        if shown:
            entries.append(("dash", "llm", tr("Replikation", "Replication", "Replicación")))
        entries.append(("box", "slab", tr("Ein Kasten steht für einen Host", "One box is one host", "Una caja es un host")))
        c.legend(32, c.height - 26, entries)
        yield c


# Racks --------------------------------------------------------------------------

_U = 24


def _whole(value) -> int | None:
    try:
        return int(float(str(value).replace(",", ".")))
    except ValueError:
        return None


def _bay_tone(disk):
    tier = f"{disk.tier or ''} {disk.model or ''}".upper()
    if disk.is_unhealthy or disk.is_online is False:
        return "#ff6b5e"
    return "#7fb6ff" if "NVME" in tier or "PCIE" in tier else "#ff9a69" if "HDD" in tier or "SATA-HDD" in tier else "#5fd0c4"


def _front(c: Canvas, x, y, w, h, host, tone, label, detail=""):
    """One node from the front, with its disks."""
    c.rect(x, y + 1, w, h - 2, "#3a4246", r=3)
    c.rect(x, y + 1, 5, h - 2, tone, r=2)
    disks = sorted(host.disks, key=lambda d: d.location or 99) if host else []
    bays = min(len(disks), 24)
    space = min(w * 0.42, bays * 9 + 2)
    size = (space - 2) / bays if bays else 0
    for i, disk in enumerate(disks[:24]):
        c.rect(x + w - space - 6 + i * size, y + 5, size - 2, h - 10, _bay_tone(disk), r=1, op=0.9)
    face = 15 if h >= 22 else 13
    limit = w - space - 26
    if detail and h >= 40:
        c.text(x + 14, y + h / 2 - 9, label, 15, "onslab", "semibold", mid=True, width=limit)
        c.text(x + 14, y + h / 2 + 10, detail, 13, "#a7b1b5", mid=True, width=limit)
    else:
        c.text(x + 14, y + h / 2, label, face, "onslab", "semibold", mid=True, width=limit)


def racks(snapshot, *, language="de", accent="", extra=None):
    """Front view of every rack from the positions planned in NutaFlow."""
    tr = _tr(language)
    nf = getattr(snapshot, "nutaflow", None)
    hosts, owner = {}, {}
    palette = tones(snapshot)
    blocks = defaultdict(list)
    for cluster in snapshot.clusters:
        for host in cluster.hosts:
            hosts[host.name.casefold()] = host
            owner[host.uuid] = cluster
            if host.serial:
                blocks[host.serial.casefold()].append(host)
    by_rack = defaultdict(list)
    for device in (nf.rack_devices if nf else []):
        start = _whole(device.start)
        if device.rack and start:
            by_rack[(device.environment, device.rack)].append((start, max(1, _whole(device.height) or 1), device))
    title = tr("Rack-Ansicht", "Rack view", "Vista de racks")
    groups = chunks(sorted(by_rack.items()), 3)
    for number, group in enumerate(groups, 1):
        highest = max(start + height - 1 for _, devices in group for start, height, _ in devices)
        units = min(60, max(14, highest + 2))
        rack_h = units * _U
        c = Canvas(title + (f" ({number}/{len(groups)})" if len(groups) > 1 else ""), 1000, rack_h + 128, language=language, accent=accent)
        width = min(400, (1000 - 30 * (len(group) - 1)) / len(group))
        left = (1000 - width * len(group) - 30 * (len(group) - 1)) / 2
        for i, ((_, rack), devices) in enumerate(group):
            x = left + i * (width + 30)
            used = sum(height for _, height, _ in devices)
            c.text(x + width / 2, 26, rack, 23, "ink", "condensed", "middle", width=width)
            c.text(x + width / 2, 47, tr("{0} HE belegt", "{0} U used", "{0} U ocupadas").format(used), 14.5, "muted", anchor="middle")
            top = 62
            c.rect(x, top, width, rack_h + 18, "rack", r=8)
            inner_x, inner_w = x + 34, width - 68
            c.rect(inner_x, top + 9, inner_w, rack_h, "#15191b")
            c.node(f"rack:{rack}", x, top, width, rack_h + 18, rack, "", "slab", "rack")
            for u in range(1, units + 1):
                yy = top + 9 + (units - u) * _U
                if u % 2 == 0 or u == 1:
                    for side, anchor in ((x + 28, "end"), (x + width - 28, "start")):
                        c.text(side, yy + _U / 2, u, 11.5, "#8d979b", anchor=anchor, mid=True)
                c.line((inner_x, yy), (inner_x + inner_w, yy), stroke="#23292c", sw=1)
            for start, height, device in sorted(devices, key=lambda e: (e[0], e[1], e[2].name)):
                yy = top + 9 + (units - start - height + 1) * _U
                h = height * _U
                nodes = [n for n in (hosts.get(name.casefold()) for name in getattr(device, "nodes", []) or []) if n]
                host = hosts.get(device.name.casefold())
                nodes = nodes or ([host] if host else blocks.get(device.name.casefold(), []))
                c.node(f"device:{rack}:{device.name}:{start}", inner_x, yy, inner_w, h, device.name, f"HE {start}", "slab", "box", f"rack:{rack}")
                if nodes:
                    columns = 2 if len(nodes) > 1 and h >= 2 * _U * math.ceil(len(nodes) / 2) / 2 else 1
                    lines = math.ceil(len(nodes) / columns)
                    for k, node in enumerate(nodes):
                        tone = palette[owner[node.uuid].uuid]
                        cell_w, cell_h = inner_w / columns, h / lines
                        with c.group(f"host:{node.uuid}", f"{node.name} · {node.model or ''} · HE {start}"):
                            _front(c, inner_x + 2 + (k % columns) * cell_w, yy + (k // columns) * cell_h, cell_w - 4, cell_h, node, tone,
                                   node.name, " · ".join(filter(None, [node.model, node.hypervisor_ip])))
                    continue
                lowered = device.name.casefold()
                with c.group("", f"{device.name} · HE {start}"):
                    switch = any(word in lowered for word in ("switch", "sw-", "tor", "nexus", "arista", "leaf", "spine"))
                    c.rect(inner_x + 2, yy + 1, inner_w - 4, h - 2, "#2b3236" if switch else "#30373a", "#454e52", 1, r=3)
                    ports = 12 if switch and width >= 280 else 0
                    for k in range(ports):
                        c.rect(inner_x + inner_w - 10 - (ports - k) * 8.5, yy + h / 2 - 4, 6, 8, "#59646a", r=1)
                    c.icon("switch" if switch else "power" if any(w in lowered for w in ("usv", "ups", "pdu")) else "node", inner_x + 9, yy + h / 2 - 8, 16, "#a7b1b5")
                    c.text(inner_x + 32, yy + h / 2, device.name, 14, "onslab", mid=True, width=inner_w - 46 - ports * 8.5)
        entries = [("box", palette[u], n) for u, n in {
            owner[h.uuid].uuid: owner[h.uuid].name for _, devices in group for _, _, device in devices
            for h in [hosts.get(device.name.casefold()), *(hosts.get(n.casefold()) for n in getattr(device, "nodes", []) or [])] if h
        }.items()][:4]
        entries += [("box", "#7fb6ff", "NVMe"), ("box", "#5fd0c4", "SSD"), ("box", "#ff9a69", "HDD")]
        c.legend(max(0, left), c.height - 22, entries)
        yield c


def chassis(snapshot, *, language="de", accent=""):
    """Hosts of every cluster from the front, grouped by block. Used when no rack plan exists."""
    tr = _tr(language)
    palette = tones(snapshot)
    todo = []
    for cluster in snapshot.clusters:
        blocks: dict[str, list] = {}
        for host in cluster.hosts:
            blocks.setdefault(host.serial or host.uuid, []).append(host)
        for part, group in enumerate(chunks(blocks.items(), 24)):
            todo.append((cluster, part, group))
    sheets: list[list] = []
    height = 0
    for entry in todo:
        need = 62 + sum(max(1, math.ceil(len(h) / 2)) * 46 + 12 for _, h in entry[2]) / (2 if len(entry[2]) > 1 else 1) + 30
        if not sheets or height + need > 1180:
            sheets.append([])
            height = 0
        sheets[-1].append(entry)
        height += need
    title = tr("Hosts von vorn", "Hosts from the front", "Hosts de frente")
    for number, sheet in enumerate(sheets, 1):
        c = Canvas(title + (f" ({number}/{len(sheets)})" if len(sheets) > 1 else ""), 1000, 100, language=language, accent=accent)
        y = 6
        for cluster, _, blocks in sheet:
            tone = palette[cluster.uuid]
            c.icon("cluster", 2, y + 2, 24, tone)
            used = c.text(36, y + 21, cluster.name, 21, "ink", "condensed")
            c.text(36 + used + 14, y + 21, count(len(cluster.hosts), "Host", "Hosts"), 15, "muted")
            y += 38
            columns = 2 if len(blocks) > 1 else 1
            cell = (1000 - 20 * (columns - 1)) / columns
            ends = [y] * columns
            for block, hosts in blocks:
                column = ends.index(min(ends))
                x, top = column * (cell + 20), ends[column]
                lines = math.ceil(len(hosts) / (2 if len(hosts) > 1 else 1))
                h = lines * 46 + 8
                c.rect(x, top, cell, h, "rack", r=7)
                inner = (cell - 16) / (2 if len(hosts) > 1 else 1)
                for k, host in enumerate(hosts):
                    with c.group(f"host:{host.uuid}", f"{host.name} · {host.serial or ''}"):
                        _front(c, x + 8 + (k % 2) * inner, top + 4 + (k // 2) * 46, inner - (4 if len(hosts) > 1 else 0), 46, host, tone, host.name,
                               " · ".join(filter(None, [host.model, host.hypervisor_ip, host.cpu_cores and f"{host.cpu_cores} {tr('Kerne', 'cores', 'núcleos')}", host.memory_bytes and facts.size(host.memory_bytes)])))
                ends[column] += h + 12
            y = max(ends) + 20
        c.legend(2, y + 4, [("box", "#7fb6ff", "NVMe"), ("box", "#5fd0c4", "SSD"), ("box", "#ff9a69", "HDD"),
                            ("box", "#ff6b5e", tr("auffällig", "needs attention", "requiere atención"))])
        c.height = y + 24
        yield c


# Cabling ------------------------------------------------------------------------


def cabling(snapshot, *, language="de", accent=""):
    """Hosts in the middle, switches on both sides. A missing second path is red."""
    tr = _tr(language)
    for cluster in snapshot.clusters:
        links = facts.cabling(snapshot, cluster)
        if not links:
            continue
        switches = sorted({link.switch for link in links if link.switch})
        tone_of = {s: SERIES[i % len(SERIES)] for i, s in enumerate(switches)}
        hosts = [h for h in cluster.hosts if any(link.host is h for link in links)]
        pages = chunks(hosts, 14)
        for number, group in enumerate(pages, 1):
            title = tr("Verkabelung", "Cabling", "Cableado") + f" {cluster.name}" + (f" ({number}/{len(pages)})" if len(pages) > 1 else "")
            row = 84
            top = 66
            c = Canvas(title, 1000, top + row * len(group) + 46, language=language, accent=accent)
            mid_x, mid_w = 352, 296
            sides = {s: i % 2 for i, s in enumerate(switches)}
            here = [s for s in switches if any(link.switch == s and link.host in group for link in links)]
            area = row * len(group) + 34
            spots = {}
            for side in (0, 1):
                own = [s for s in here if sides[s] == side]
                for k, switch in enumerate(own):
                    h = (area - 14 * (len(own) - 1)) / len(own)
                    spots[switch] = (0 if side == 0 else 782, top - 50 + k * (h + 14), 218, h)
            c.text(500, 36, cluster.name, 21, "ink", "condensed", "middle")
            drawn = []
            port_rows = {}
            for switch, (x, y, w, h) in spots.items():
                own = [link for host in group for link in links if link.host is host and link.switch == switch]
                step = min(row, (h - 70) / max(1, len(own)))
                rows_top = y + 58 + max(0, (h - 70 - step * len(own)) / 2)
                alone = sum(sides[s] == sides[switch] for s in here) == 1 and len({id(link.host) for link in own}) == len(own)
                for i, link in enumerate(own):
                    # Keep a port at the height of its host as long as there is room.
                    wanted = top + group.index(link.host) * row + 34
                    port_rows[id(link)] = wanted if alone else rows_top + step * (i + 0.5)
            for i, host in enumerate(group):
                y = top + i * row
                own = [link for link in links if link.host is host]
                cabled = [link for link in own if link.switch]
                reached = {link.switch for link in cabled if link.up is not False}
                for link in cabled:
                    x, sy, w, h = spots[link.switch]
                    left = sides[link.switch] == 0
                    tone = tone_of[link.switch]
                    py = port_rows[id(link)]
                    same = [o for o in cabled if sides[o.switch] == sides[link.switch]]
                    hy = y + 34 + (same.index(link) - (len(same) - 1) / 2) * 20
                    x1, x2 = (x + w, mid_x) if left else (mid_x + mid_w, x)
                    thick = 4.5 if (link.nic and (link.nic.link_speed_kbps or 0) >= 25e6) else 3
                    with c.group(f"host:{host.uuid}", f"{host.name} {link.name} · {link.switch} {link.port} {link.speed}"):
                        c.curve(x1, py if left else hy, x2, hy if left else py, tone, thick, dash=None if link.nic else (8, 6))
                        c.circle(mid_x if left else mid_x + mid_w, hy, 5, tone)
                        c.circle(x + w if left else x, py, 5, tone)
                        drawn.append((left, hy, link, tone))
                    c.edge(f"host:{host.uuid}", f"switch:{link.switch}", f"{link.name} {link.port}".strip(), tone)
                bad = len(reached) == 1 and cluster.hosts
                with c.group(f"host:{host.uuid}", host.name):
                    c.rect(mid_x, y, mid_w, 68, "panel", "bad" if bad else "line", 2 if bad else 1.5, r=10)
                    c.icon("node", mid_x + 16, y + 11, 24, "bad" if bad else "ink")
                    c.text(mid_x + 50, y + 28, host.name, 17, "ink", "semibold", width=mid_w - 66)
                    other = [link for link in own if not link.switch]
                    loose = [link.name for link in other if link.up]
                    free = [link.name for link in other if not link.up]
                    if not cabled:
                        note = tr("Nachbar nicht gemeldet", "Neighbor not reported", "Vecino no informado")
                    elif bad:
                        note = tr("Kein zweiter Weg gemeldet", "No second path reported", "Sin segunda ruta informada")
                    elif loose:
                        note = tr("Ohne Nachbar: ", "No neighbor: ", "Sin vecino: ") + ", ".join(loose)
                    elif free:
                        note = tr("Frei: ", "Unused: ", "Libres: ") + ", ".join(free)
                    else:
                        note = tr("Alle Ports belegt", "All ports in use", "Todos los puertos en uso")
                    c.text(mid_x + 50, y + 51, note, 14.5, "bad" if bad else "muted", "semibold" if bad else "regular", width=mid_w - 66)
                if bad and len(here) > 1:
                    side = 1 - sides[next(iter(reached))]
                    x1 = mid_x + mid_w if side else mid_x
                    way = 1 if side else -1
                    c.line((x1, y + 34), (x1 + way * 52, y + 34), stroke="bad", sw=3, dash=(7, 6))
                    c.icon("cross", x1 + way * 64 - 10, y + 24, 20, "bad", 2.6)
                c.node(f"host:{host.uuid}", mid_x, y, mid_w, 68, host.name, host.model or "", "doc", "host")
            for left, hy, link, tone in drawn:
                label = " ".join(filter(None, [link.name, link.speed]))
                x = mid_x - 12 if left else mid_x + mid_w + 12
                w = text_width(label, 13) + 8
                c.rect(x - w if left else x, hy - 21, w, 16, "paper", r=3, op=0.85)
                c.text(x - 4 if left else x + 4, hy - 13, label, 13, "flow-40" if tone == "flow" else tone + "-10", "semibold", "end" if left else "start", mid=True)
            for switch, (x, y, w, h) in spots.items():
                tone = tone_of[switch]
                with c.group("", switch):
                    c.rect(x, y, w, h, "rack", r=10)
                    c.rect(x, y, w, 8, tone, r=4)
                    c.icon("switch", x + 14, y + 20, 24, tone if tone != "doc" else "#7fb6ff")
                    c.text(x + 46, y + 38, switch, 16, "onslab", "semibold", width=w - 58)
                    left = sides[switch] == 0
                    for host in group:
                        for link in links:
                            if link.host is host and link.switch == switch:
                                py = port_rows[id(link)]
                                px = x + w - 16 if left else x + 16
                                c.rect(px - 6, py - 6, 12, 12, tone, r=2)
                                c.text(px - 14 if left else px + 14, py, link.port or "—", 14, "onslab", anchor="end" if left else "start", mid=True, width=w - 50)
                    c.node(f"switch:{switch}", x, y, w, h, switch, "", tone, "switch")
            entries = [("line", tone_of[s], s) for s in here[:4]]
            entries += [("dash", "muted", tr("geplant", "planned", "planificado"))] if any(link.nic is None for link in links) else []
            if any(True for host in group if len({x.switch for x in links if x.host is host and x.switch and x.up is not False}) == 1):
                entries.append(("dash", "bad", tr("Weg fehlt", "path missing", "ruta ausente")))
            c.legend(0, c.height - 18, entries)
            yield c


# Network ------------------------------------------------------------------------


def network(snapshot, *, language="de", accent="", platform="nutanix"):
    """Uplinks, bond, virtual switch, VLANs and the number of VMs in each network."""
    tr = _tr(language)
    vms = facts.network_vms(snapshot)
    known_vms = any(v.subnet_uuids for v in snapshot.vms)
    palette = tones(snapshot)
    for cluster in [*snapshot.clusters, None]:
        uid = cluster.uuid if cluster else None
        known = {c.uuid for c in snapshot.clusters}
        nets = [n for n in snapshot.networking.subnets if (n.cluster_uuid == uid if cluster else n.cluster_uuid not in known)]
        nets.sort(key=lambda n: (n.vlan_id is None, n.vlan_id or 0, n.name))
        switches = []
        if cluster:
            for switch in snapshot.networking.virtual_switches:
                uplinks = [u for u in switch.host_uplinks if u.cluster_uuid == uid or (not u.cluster_uuid and u.host_uuid in {h.uuid for h in cluster.hosts})]
                if uplinks or uid in {switch.cluster_uuid, *switch.cluster_uuids}:
                    switches.append((switch, uplinks))
        if not nets and not switches:
            continue
        pages = chunks(nets, 16) or [[]]
        most = max((len(vms[n.uuid]) for n in nets), default=0)
        for number, group in enumerate(pages, 1):
            name = cluster.name if cluster else tr("ohne Clusterzuordnung", "no cluster assigned", "sin clúster asignado")
            title = tr("Netzwerkplan", "Network plan", "Plan de red") + f" {name}" + (f" ({number}/{len(pages)})" if len(pages) > 1 else "")
            row = 62
            shown = cluster.hosts[:12] if cluster and switches else []
            body = max(row * len(group), 44 * len(shown) + (30 if cluster and len(cluster.hosts) > 12 else 0), 150)
            c = Canvas(title, 1000, 74 + body + 40, language=language, accent=accent)
            tone = palette.get(uid, "doc")
            top = 58
            middle = top + body / 2
            heads = [(108, tr("Hosts und Uplinks", "Hosts and uplinks", "Hosts y enlaces")), (372, tr("Virtueller Switch", "Virtual switch", "Switch virtual"))] if switches else []
            for x, label in heads:
                c.text(x, 30, label, 15, "muted", "semibold", "middle")
            net_x, net_w = (540, 460) if switches else (0, 1000)
            c.text(net_x, 30, tr("Netzwerke", "Networks", "Redes") + (" · VMs" if known_vms else ""), 15, "muted", "semibold")
            block = min(body, 150 * max(1, len(switches)))
            centers = {}
            for i, (switch, uplinks) in enumerate(switches[:6]):
                h = min(140, (body - 10 * (len(switches) - 1)) / max(1, len(switches[:6])))
                y = middle - block / 2 + (i + 0.5) * block / max(1, len(switches[:6])) - h / 2
                centers[switch.uuid] = y + h / 2
            step = min(56, body / max(1, len(shown))) if shown else 0
            first = middle - step * len(shown) / 2
            for i, host in enumerate(shown):
                y = first + (i + 0.5) * step
                for k, (switch, uplinks) in enumerate(switches[:6]):
                    mine = next((u for u in uplinks if u.host_uuid == host.uuid), None)
                    ports = (mine.uplinks if mine else []) or ([] if uplinks else switch.uplinks)
                    for j, port in enumerate(ports[:4]):
                        offset = (j - (min(len(ports), 4) - 1) / 2) * 8
                        nic = next((n for n in host.physical_nics or [] if n.name == port), None)
                        down = nic is not None and facts.link_up(nic) is False
                        c.curve(216, y + offset, 276, centers[switch.uuid] + offset * 1.2, "bad" if down else SERIES[j], 2.6, dash=(6, 5) if down else None)
                    if ports:
                        c.edge(f"host:{host.uuid}", f"vs:{switch.uuid}", " + ".join(ports), tone)
                with c.group(f"host:{host.uuid}", host.name):
                    c.rect(0, y - step / 2 + 4, 216, step - 8, "panel", "line", r=8)
                    c.icon("node", 11, y - 10, 20, tone)
                    c.text(40, y, host.name, 15, "ink", "semibold", mid=True, width=168)
                c.node(f"host:{host.uuid}", 0, y - step / 2 + 4, 216, step - 8, host.name, "", tone, "host")
            if cluster and switches and len(cluster.hosts) > 12:
                c.text(108, first + step * len(shown) + 18, tr("und {0} weitere Hosts", "and {0} more hosts", "y {0} hosts más").format(len(cluster.hosts) - 12), 14, "muted", anchor="middle")
            main = next(iter(centers.values()), middle)
            for i, net in enumerate(group):
                y = middle - row * len(group) / 2 + (i + 0.5) * row
                shade = SERIES[i % len(SERIES)]
                if switches:
                    c.curve(468, main + (i - (len(group) - 1) / 2) * min(7, 90 / max(1, len(group))), net_x, y, shade, 3)
                    c.edge(f"vs:{switches[0][0].uuid}", f"net:{net.uuid}", "", shade)
                with c.group(f"net:{net.uuid}", f"{net.name} · VLAN {net.vlan_id if net.vlan_id is not None else '—'} · {net.ip_prefix or ''}"):
                    c.rect(net_x, y - 26, net_w, 52, "panel", "line", r=9)
                    c.rect(net_x, y - 26, 74, 52, shade, r=9)
                    c.rect(net_x + 60, y - 26, 14, 52, shade)
                    c.text(net_x + 37, y - 9, net.subnet_type if net.vlan_id is None and net.subnet_type else "VLAN", 12.5, on(shade), "semibold", "middle", mid=True, width=68)
                    c.text(net_x + 37, y + 11, net.vlan_id if net.vlan_id is not None else "—", 20, on(shade), "condensed", "middle", mid=True)
                    space = net_w - 74 - (150 if known_vms else 20)
                    c.text(net_x + 90, y - 9, net.name, 17, "ink", "semibold", mid=True, width=space)
                    c.text(net_x + 90, y + 12, " · ".join(filter(None, [net.ip_prefix, net.gateway_ip and f"GW {net.gateway_ip}"])) or tr("kein Präfix gemeldet", "no prefix reported", "sin prefijo informado"), 14.5, "muted", mid=True, width=space)
                    if known_vms:
                        number_of = len(vms[net.uuid])
                        right = net_x + net_w - 16
                        c.text(right, y - 8, number_of, 18, "ink" if number_of else "muted", "condensed", "end", mid=True)
                        c.rect(right - 110, y + 9, 110, 6, "raised", r=3)
                        c.rect(right - 110, y + 9, 110 * number_of / most if most else 0, 6, shade, r=3)
                c.node(f"net:{net.uuid}", net_x, y - 26, net_w, 52, net.name, f"VLAN {net.vlan_id if net.vlan_id is not None else '—'} {net.ip_prefix or ''}", shade, "network")
            for switch, _ in switches[:6]:
                h = min(140, (body - 10 * (len(switches) - 1)) / max(1, len(switches[:6])))
                y = centers[switch.uuid] - h / 2
                with c.group("", switch.name):
                    c.rect(276, y, 192, h, "rack", r=12)
                    c.rect(276, y, 192, 8, tone, r=4)
                    c.icon("network", 290, y + h / 2 - 18, 30, "onslab")
                    c.text(332, y + h / 2 - 7, switch.name, 21, "onslab", "condensed", mid=True, width=126)
                    c.text(332, y + h / 2 + 16, (switch.bond_mode or "—").replace("_", "-").lower(), 13.5, "#a7b1b5", mid=True, width=128)
                c.node(f"vs:{switch.uuid}", 276, y, 192, h, switch.name, switch.bond_mode or "", tone, "switch")
            notes = []
            if switches and any(u.uplinks for _, ups in switches for u in ups):
                notes += [("line", SERIES[j], f"Uplink {j + 1}") for j in range(min(4, max((len(u.uplinks) for _, ups in switches for u in ups), default=0)))]
            if any(facts.link_up(n) is False for h in shown for n in h.physical_nics or [] if any(n.name in u.uplinks for _, ups in switches for u in ups if u.host_uuid == h.uuid)):
                notes.append(("dash", "bad", tr("Uplink ohne Verbindung", "Uplink down", "Enlace sin conexión")))
            if not known_vms:
                notes.append(("ring", "muted", tr("VM-Zuordnung nicht erfasst", "VM assignment not collected", "Asignación de VM no recopilada")))
            if len(switches) > 1:
                notes.append(("dot", "muted", tr("Netze am ersten Switch gezeichnet", "Networks drawn at the first switch", "Redes dibujadas en el primer switch")))
            c.legend(0, c.height - 16, notes)
            yield c


# Disaster recovery ---------------------------------------------------------------


def recovery(snapshot, *, language="de", accent=""):
    """Who replicates where, with which RPO, and where the way back is missing."""
    tr = _tr(language)
    links = facts.replications(snapshot)
    if not links:
        return None
    names = {c.uuid: c.name for c in snapshot.clusters}
    palette = tones(snapshot)
    sites = list(dict.fromkeys([c.uuid for c in snapshot.clusters] + [s for link in links for s in (link.source, link.target)]))
    linked = {s for link in links for s in (link.source, link.target)}
    alone = [s for s in sites if s not in linked]
    sites = [s for s in sites if s in linked]
    columns = len(sites) if len(sites) <= 3 else math.ceil(len(sites) / 2)
    rows = chunks(sites, columns)
    pairs = defaultdict(list)
    for link in links:
        pairs[frozenset((link.source, link.target))].append(link)
    far = len(rows[0]) > 2 and any(
        {link.source, link.target} == {row[0], row[2]} for link in links for row in rows if len(row) > 2
    )
    first = 212 if far else 132
    table_y = first + 190 + 290 * (len(rows) - 1) + (40 if alone else 0)
    c = Canvas(tr("Notfall-Landkarte", "Disaster recovery map", "Mapa de recuperación"), 1000, table_y + 58 * len(pairs) + 54, language=language, accent=accent)
    c.rect(0, 0, 1000, table_y - 26, "panel", r=18)
    iso_grid(c, 0, 0, 1000, table_y - 26)
    places = {}
    for r, row in enumerate(rows):
        for i, site in enumerate(row):
            places[site] = (1000 / len(row) * (i + 0.5), first + r * 290)
    order = []
    for pair, both in pairs.items():
        a, b = sorted(pair, key=lambda s: (places[s][1], places[s][0]))
        (x1, y1), (x2, y2) = places[a], places[b]
        forth = next((x for x in both if x.source == a), None)
        back = next((x for x in both if x.source == b), None)
        order.append((a, b, forth, back))
        number = len(order)
        flat = y1 == y2
        for k, (link, sign) in enumerate(((forth, 1), (back, -1))):
            tone = ("llm" if link.rpo == 0 else "doc" if link.rpo is not None else "violet") if link else "bad"
            if flat:
                far = abs(x2 - x1) > 1000 / len(rows[0]) * 1.5
                yy = y1 + (-12 if k == 0 else 22) + (-118 if far else 0)
                p, q = (x1 + 118, yy), (x2 - 118, yy)
                lift = -34 if far else 0
                if link:
                    c.path([("M", *p), ("C", p[0] + 50, yy + lift, q[0] - 50, yy + lift, *q)], None, tone, 4, dash=None if link.rpo == 0 else (10, 7))
                    end = q if sign == 1 else p
                    arrow(c, end[0] + (8 if sign == 1 else -8), end[1], sign, 0, tone, 14)
                else:
                    c.path([("M", *p), ("C", p[0] + 50, yy + lift, q[0] - 50, yy + lift, *q)], None, "bad", 2.5, op=0.7, dash=(3, 8))
            else:
                dx = -16 if k == 0 else 16
                c.curve(x1 + dx, y1 + 74, x2 + dx, y2 - 80, tone, 4 if link else 2.5, vertical=True, dash=None if link and link.rpo == 0 else (10, 7) if link else (3, 8))
            if link:
                c.edge(link.source, link.target, facts.rpo_label(link.rpo, tr), tone, dash=link.rpo != 0, arrow=True)
        lx, ly = ((x1 + x2) / 2, y1 + 5 + (-144 if flat and abs(x2 - x1) > 1000 / len(rows[0]) * 1.5 else 0)) if flat else ((x1 + x2) / 2, (y1 + y2) / 2)
        c.circle(lx, ly, 17, "paper", "ink", 2)
        c.text(lx, ly, number, 18, "ink", "condensed", "middle", mid=True)
    by_uuid = {x.uuid: x for x in snapshot.clusters}
    for site, (x, y) in places.items():
        cluster = by_uuid.get(site)
        if cluster:
            tower(c, x, y, cluster.hosts, palette[site], 0.82)
        else:
            bx, by = iso(x, y, -60, -46)
            c.iso(bx, by + 8, 120, 92, 10, "slab")
            c.icon("cloud", x - 30, y - 52, 60, "violet", 1.6)
        label = names.get(site, site)
        c.text(x, y + 112, label, 21, "ink", "condensed", "middle", width=300)
        protected = [link for link in links if link.source == site]
        note = tr("wird repliziert", "is replicated", "se replica") if protected else tr("nur Ziel", "target only", "solo destino")
        c.text(x, y + 133, note if cluster else tr("Ziel außerhalb dieser Erfassung", "target outside this snapshot", "destino fuera de esta captura"), 14.5, "muted", anchor="middle", width=300)
        c.node(site, x - 90, y - 60, 180, 90, label, "", palette.get(site, "violet"), "cluster")
    if alone:
        c.icon("warning", 30, table_y - 74, 20, "bad")
        c.text(58, table_y - 64, tr("Ohne gemeldete Replikation: ", "No replication reported: ", "Sin replicación informada: ") + ", ".join(names.get(s, s) for s in alone), 15, "bad", "semibold", mid=True, width=900)
    for i, (a, b, forth, back) in enumerate(order):
        y = table_y + i * 58
        c.circle(17, y + 20, 15, None, "ink", 2)
        c.text(17, y + 20, i + 1, 16, "ink", "condensed", "middle", mid=True)
        for k, (link, source, target) in enumerate(((forth, a, b), (back, b, a))):
            x = 46 + k * 484
            tone = ("llm" if link.rpo == 0 else "doc" if link.rpo is not None else "violet") if link else "bad"
            c.rect(x, y - 4, 470, 48, tone + "+90", r=8)
            c.rect(x, y - 4, 5, 48, tone, r=2)
            c.text(x + 18, y + 14, f"{names.get(source, source)} → {names.get(target, target)}", 15.5, "ink", "semibold", width=300)
            if link:
                c.text(x + 18, y + 34, " · ".join(filter(None, [link.policy, link.plan and f"Recovery Plan: {link.plan}" ])) or "—", 14, "muted", width=300)
                c.text(x + 456, y + 20, facts.rpo_label(link.rpo, tr), 16, tone, "semibold", "end", mid=True)
            else:
                c.text(x + 18, y + 34, tr("Kein Rückweg gemeldet. Vor einem Schwenk klären.", "No way back reported. Clarify before a failover.", "Sin ruta de retorno. Aclarar antes de conmutar."), 14, "bad", width=440)
    c.legend(0, c.height - 22, [("line", "llm", tr("synchron", "synchronous", "síncrona")), ("dash", "doc", tr("zeitversetzt", "asynchronous", "asíncrona")),
                                ("dash", "violet", tr("ohne RPO-Angabe", "RPO not reported", "sin RPO")), ("dash", "bad", tr("Rückweg fehlt", "way back missing", "falta el retorno"))])
    return c
