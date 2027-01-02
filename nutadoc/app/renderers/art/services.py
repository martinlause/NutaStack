"""Services on top of the clusters, and their protection: Kubernetes, Volumes, Objects, databases, security, alerts."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import UTC

from app.renderers.art import facts
from app.renderers.art.canvas import SERIES, Canvas, iso, text_width
from app.renderers.art.charts import LIGHTS, arc, light
from app.renderers.art.scenes import _tr, chunks, count, iso_grid, node_box, tones


def _paged(title, number, pages):
    return title + (f" ({number}/{len(pages)})" if len(pages) > 1 else "")


# Kubernetes ---------------------------------------------------------------------


def hexagon(c: Canvas, x, y, r, tone, icon="kubernetes", faded=False):
    """A Kubernetes node: a thick hexagon tile with a symbol."""
    points = [(x + r * math.sin(math.radians(a)), y - r * math.cos(math.radians(a))) for a in range(0, 360, 60)]
    low = [(px, py + r * 0.28) for px, py in points]
    c.poly([points[1], points[2], points[3], points[4], points[5], low[5], low[4], low[3], low[2], low[1]], tone + "-45", op=0.5 if faded else 1)
    c.poly(points, tone if not faded else "raised", None if not faded else tone, 1.6, dash=(4, 4) if faded else None)
    c.icon(icon, x - r * 0.6, y - r * 0.6, r * 1.2, "white" if not faded else tone, 1.5)


def kubernetes(snapshot, *, language="de", accent=""):
    """Every Kubernetes cluster above the hosts that carry it."""
    tr = _tr(language)
    hosts = {h.uuid: h for c in snapshot.clusters for h in c.hosts}
    names = {c.uuid: c.name for c in snapshot.clusters}
    palette = tones(snapshot)
    for item in snapshot.kubernetes_clusters:
        by_host = defaultdict(lambda: {"control": [], "worker": []})
        for node in item.nodes:
            by_host[node.host_uuid if node.host_uuid in hosts else None]["control" if node.role == "control" else "worker"].append(node)
        cluster = next((x for x in snapshot.clusters if x.uuid == item.cluster_uuid), None)
        order = [h.uuid for h in cluster.hosts] if cluster and len(cluster.hosts) <= 8 else []
        order += [u for u in by_host if u not in order and u is not None]
        if None in by_host:
            order.append(None)
        pages = chunks(order, 8)
        check = facts.kubernetes_check(item, tr)
        mine = {n.uuid for n in item.nodes}
        volumes = [v for v in snapshot.volume_groups if v.vm_uuids and set(v.vm_uuids) <= mine]
        for number, columns in enumerate(pages, 1):
            wide = 1000 / len(columns)
            across = max(1, int((wide - 16) // 62))
            rows = {kind: max(1, max(math.ceil(len(by_host[u][kind]) / across) for u in columns)) for kind in ("control", "worker")}
            tops = {"control": 104, "worker": 104 + rows["control"] * 76 + 44}
            floor = tops["worker"] + rows["worker"] * 76 + 40
            c = Canvas(_paged(f"Kubernetes {item.name}", number, pages), 1000, floor + 156, language=language, accent=accent)
            c.rect(0, 0, 1000, c.height, "panel", r=18)
            iso_grid(c, 0, floor - 10, 1000, 166)
            c.icon("kubernetes", 24, 20, 40, "accent")
            c.text(78, 42, item.name, 26, "ink", "condensed", width=380)
            c.text(78, 64, " · ".join(filter(None, [
                names.get(item.cluster_uuid or "", ""), count(len(item.nodes), tr("Knoten", "node", "nodo"), tr("Knoten", "nodes", "nodos")),
                f"{sum(n.vcpus or 0 for n in item.nodes)} vCPU", facts.size(sum(n.memory_bytes or 0 for n in item.nodes)) + " RAM",
            ])), 15.5, "muted", width=480)
            at = 976
            tone, symbol = LIGHTS[check.status]
            at -= c.chip(at, 24, check.text, tone, 14, symbol, right=True) + 10
            if volumes:
                size = sum(v.size_bytes or 0 for v in volumes)
                c.chip(at, 24, f"{len(volumes)} Volumes, {facts.size(size)}", "violet", 14, "volume", right=True)
            labels = []
            for kind, tone, label in (("control", "accent", tr("Steuerung (Control Plane)", "Control plane", "Plano de control")), ("worker", "teal", tr("Arbeitsknoten (Worker)", "Worker nodes", "Nodos de trabajo"))):
                h = rows[kind] * 76 + 34
                c.rect(12, tops[kind] - 8, 976, h, tone + "+90", r=12)
                labels.append((tops[kind], label, tone))
            places = {}
            for i, uid in enumerate(columns):
                x = wide * (i + 0.5)
                for kind, tone in (("control", "accent"), ("worker", "teal")):
                    members = by_host[uid][kind]
                    for k, node in enumerate(members):
                        row = members[k // across * across:(k // across + 1) * across]
                        px = x + (k % across - (len(row) - 1) / 2) * 62
                        py = tops[kind] + 48 + k // across * 76
                        places[node.uuid] = (px, py)
                        c.line((px, py + 30), (px, floor + 18), stroke=tone, sw=1.6, op=0.55, dash=(3, 5))
                host = hosts.get(uid) if uid else None
                hx, hy = iso(x, floor + 46, -34, -26)
                c.iso(hx, hy + 8, 68, 52, 8, "slab")
                if host:
                    with c.group(f"host:{host.uuid}", host.name):
                        node_box(c, hx, hy, palette.get(item.cluster_uuid, "doc"), 68, 52, 18)
                c.text(x, floor + 118, host.name if host else tr("Host nicht gemeldet", "Host not reported", "Host no informado"), 15, "ink", "semibold", "middle", width=wide - 12)
                inside = len(by_host[uid]["control"]) + len(by_host[uid]["worker"])
                c.text(x, floor + 138, count(inside, tr("Knoten", "node", "nodo"), tr("Knoten", "nodes", "nodos")) if inside else tr("kein Knoten", "no node", "sin nodos"), 13.5, "muted", anchor="middle", width=wide - 12)
            for top, label, tone in labels:
                c.rect(18, top - 4, text_width(label, 14, "semibold") + 16, 22, tone + "+90", r=6)
                c.text(26, top + 12, label, 14, tone, "semibold")
            control = sorted(places[n.uuid] for n in item.nodes if n.role == "control" and n.uuid in places)
            for a, b in zip(control, control[1:], strict=False):
                c.line((a[0] + 26, a[1]), (b[0] - 26, b[1]), stroke="accent", sw=2.5)
            for node in item.nodes:
                if node.uuid in places:
                    with c.group(f"vm:{node.uuid}", " · ".join(filter(None, [node.name, f"{node.vcpus} vCPU" if node.vcpus else "", facts.size(node.memory_bytes) if node.memory_bytes else "", *node.ip_addresses[:1]]))):
                        hexagon(c, *places[node.uuid], 26, "accent" if node.role == "control" else "teal", faded=(node.power_state or "ON").upper() not in facts.ON)
            yield c


# Volumes --------------------------------------------------------------------------


def volumes(snapshot, *, language="de", accent=""):
    """Volume groups on the left, who uses them on the right."""
    tr = _tr(language)
    vms = {v.uuid: v.name for v in snapshot.vms} | {n.uuid: n.name for k in snapshot.kubernetes_clusters for n in k.nodes}
    for cluster_uuid in dict.fromkeys(v.cluster_uuid for v in snapshot.volume_groups):
        groups, bundles = facts.volume_users(snapshot, cluster_uuid)
        rows = [(group, [("vm", u, vms.get(u, u)) for u in group.vm_uuids] + [("iscsi", x, x) for x in group.clients]) for group in groups]
        rows.sort(key=lambda r: -(r[0].size_bytes or 0))
        entries = [(group, 1, users) for group, users in rows]
        entries += [(found, len(found), [("kubernetes", name, name)]) for name, found in sorted(bundles.items())]
        top_size = max((g.size_bytes or 0 for g, n, _ in entries if n == 1 and not isinstance(g, list)), default=0) or 1
        name = next((c.name for c in snapshot.clusters if c.uuid == cluster_uuid), tr("ohne Clusterzuordnung", "no cluster assigned", "sin clúster asignado"))
        pages = chunks(entries, 9)
        for number, page in enumerate(pages, 1):
            users = list(dict.fromkeys(u for _, _, found in page for u in found))[:16]
            step = 78
            body = max(len(page) * step, len(users) * 52)
            c = Canvas(_paged(f"Volumes {name}", number, pages), 1000, 46 + body + 40, language=language, accent=accent)
            c.text(0, 22, "Volume Groups", 15, "muted", "semibold")
            c.text(690, 22, tr("Genutzt von", "Used by", "Usado por"), 15, "muted", "semibold")
            gap = min(70, body / max(1, len(users)))
            spot = {u: 42 + body / 2 + (i - (len(users) - 1) / 2) * gap for i, u in enumerate(users)}
            first = 42 + body / 2 - len(page) * step / 2
            for i, (group, many, found) in enumerate(page):
                y = first + i * step
                tone = SERIES[i % len(SERIES)] if many == 1 else "teal"
                bundle = group if isinstance(group, list) else [group]
                size = sum(g.size_bytes or 0 for g in bundle)
                for user in found:
                    if user in spot:
                        c.curve(520, y + 33, 690, spot[user], tone, 2.6)
                        c.edge(f"vg:{bundle[0].uuid}", f"user:{user[1]}", "iSCSI" if user[0] == "iscsi" else "", tone)
                title = bundle[0].name if many == 1 else tr("{0} Volumes aus Kubernetes", "{0} volumes from Kubernetes", "{0} volúmenes de Kubernetes").format(many)
                with c.group("section:volumes", f"{title} · {facts.size(size)}"):
                    c.rect(0, y, 520, step - 12, "panel", "line" if found else "bad", r=11, dash=None if found else (6, 5))
                    for k in range(min(3, many) - 1, -1, -1):
                        edge = 15 + 14 * (min(1, math.log1p(size / 2**30) / math.log1p(top_size / 2**30)) if many == 1 else 0)
                        cx, cy = iso((42 if many == 1 else 28) + k * 15, y + (31 if many == 1 else 40) - k * 8.7, -edge / 2, -edge / 2)
                        c.iso(cx, cy + edge / 3, edge, edge, edge * 0.8, tone)
                    c.text(92, y + 27, title, 17, "ink", "semibold", width=300)
                    disks = sum(g.disk_count or 0 for g in bundle)
                    c.text(92, y + 49, " · ".join(filter(None, [count(disks, "Disk", "Disks") if disks else "", tr("geteilt", "shared", "compartido") if bundle[0].sharing == "SHARED" else ""])) or "—", 14, "muted", width=200)
                    c.text(504, y + 29, facts.size(size) if size else "—", 20, "ink", "condensed", "end")
                    at = 504
                    for label, shade, symbol, wanted in (
                        ("CHAP", "ok", "lock", many == 1 and "CHAP" in (bundle[0].authentication or "")), ("Flash", "violet", "disk", many == 1 and bundle[0].flash_mode),
                        (tr("ohne Nutzer", "not used", "sin uso"), "bad", "warning", not found),
                    ):
                        if wanted:
                            at -= c.chip(at, y + 36, label, shade, 13, symbol, right=True) + 6
                c.node(f"vg:{bundle[0].uuid}", 0, y, 520, step - 12, title, facts.size(size), tone, "storage")
            for user, y in spot.items():
                kind, uid, label = user
                with c.group(f"vm:{uid}" if kind == "vm" else "section:kubernetes" if kind == "kubernetes" else "", label):
                    c.rect(690, y - 20, 310, 40, "panel", "line", r=9)
                    c.icon({"vm": "vm", "iscsi": "node", "kubernetes": "kubernetes"}[kind], 702, y - 11, 22, {"vm": "doc", "iscsi": "api", "kubernetes": "teal"}[kind])
                    c.text(736, y, label, 15, "ink", "semibold", mid=True, width=254)
                c.node(f"user:{uid}", 690, y - 20, 310, 40, label, "", "doc", kind if kind != "iscsi" else "host")
            c.legend(0, c.height - 14, [("box", "doc", "VM"), ("box", "api", tr("Server außerhalb, per iSCSI", "external server, by iSCSI", "servidor externo, por iSCSI")), ("box", "teal", "Kubernetes"),
                                        *([("dash", "bad", tr("keine Verbindung gemeldet", "no attachment reported", "sin conexión informada"))] if any(not f for _, _, f in page) else [])])
            yield c


# Objects --------------------------------------------------------------------------


def objects(snapshot, *, language="de", accent=""):
    """Every object store with its fill level and its largest buckets."""
    tr = _tr(language)
    names = {c.uuid: c.name for c in snapshot.clusters}
    for store in snapshot.object_stores:
        buckets = sorted(store.buckets, key=lambda b: (-(b.used_bytes or 0), b.name))
        shown = buckets[:12]
        lines = max(1, math.ceil(len(shown) / 3))
        height = max(372, 62 + lines * 142 + (26 if len(buckets) > 12 else 0))
        c = Canvas(f"Objects {store.name}", 1000, height, language=language, accent=accent)
        c.rect(0, 0, 282, height, "panel", r=16)
        c.icon("bucket", 20, 18, 34, "accent")
        c.text(66, 34, store.name, 22, "ink", "condensed", width=204)
        c.text(66, 54, store.domain or "—", 14.5, "muted", width=204)
        cx, cy, r = 141, 158, 64
        share = facts.percent(store.used_bytes, store.capacity_bytes)
        c.path(arc(cx, cy, r, 0, 359.9), None, "raised", 20)
        if share is not None:
            c.path(arc(cx, cy, r, 0, max(1, min(359.9, 3.6 * share))), None, "bad" if share >= 90 else "warn" if share >= 80 else "accent", 20)
        c.text(cx, cy + 2, f"{share:.0f} %" if share is not None else "—", 30, "ink", "condensed", "middle", mid=True)
        y = 258
        for label, number in (
            (tr("Belegt", "Used", "Usado"), f"{facts.size(store.used_bytes)} / {facts.size(store.capacity_bytes)}" if store.used_bytes is not None else None),
            (tr("Objekte", "Objects", "Objetos"), f"{store.object_count:,}".replace(",", "." if language in {"de", "hes", "es"} else ",") if store.object_count is not None else None),
            ("Worker", store.workers), ("Version", store.version), ("Cluster", names.get(store.cluster_uuid or "")),
        ):
            if number is not None and y < height - 8:
                c.text(20, y, label, 14, "muted")
                c.text(262, y, number, 15, "ink", "semibold", "end", width=170)
                y += 23
        c.text(302, 28, "Buckets" + (f" ({len(buckets)})" if buckets else ""), 17, "ink", "semibold")
        largest = max((b.used_bytes or 0 for b in shown), default=0) or 1
        for i, bucket in enumerate(shown):
            x, y = 302 + i % 3 * 236, 46 + i // 3 * 142
            tone = SERIES[i % len(SERIES)]
            with c.group("section:objects", f"{bucket.name} · {facts.size(bucket.used_bytes)}"):
                c.rect(x, y, 226, 130, "panel", r=13)
                level = (bucket.used_bytes or 0) / largest
                bx, by, bh = x + 16, y + 16, 56
                lid, base = 26, 20
                inner = lambda t, bx=bx, by=by, bh=bh: (bx + (lid - base) * t, by + bh * t)  # noqa: E731
                fill_top = 1 - max(0.06, level * 0.86)
                (lx, ly), (ex, ey) = inner(fill_top), inner(1)
                c.poly([(lx, ly), (bx + 2 * lid - (lx - bx), ly), (bx + 2 * lid - (ex - bx), ey), (ex, ey)], tone)
                c.path([("M", bx, by), ("L", ex, ey), ("C", ex + 8, ey + 6, ex + 2 * base - 8, ey + 6, ex + 2 * base, ey), ("L", bx + 2 * lid, by)], None, "muted", 2.2)
                c.path([("M", bx, by), ("C", bx, by - 9, bx + 2 * lid, by - 9, bx + 2 * lid, by), ("C", bx + 2 * lid, by + 9, bx, by + 9, bx, by), ("Z",)], "panel", "muted", 2.2)
                c.text(x + 84, y + 32, bucket.name, 16, "ink", "semibold", width=134)
                c.text(x + 84, y + 56, facts.size(bucket.used_bytes) if bucket.used_bytes is not None else "—", 20, "ink", "condensed", width=134)
                if bucket.objects is not None:
                    c.text(x + 84, y + 76, f"{bucket.objects:,}".replace(",", "." if language in {"de", "hes", "es"} else ",") + " " + tr("Objekte", "objects", "objetos"), 13, "muted", width=134)
                at = x + 12
                for wanted, label, shade, symbol in (
                    (bucket.object_lock, tr("{0} Tage", "{0} days", "{0} días").format(bucket.lock_days) if bucket.lock_days else "Lock", "ok", "lock"),
                    (bucket.replicated, tr("Kopie", "Copy", "Copia"), "llm", "recovery"), (bucket.versioning == "ENABLED", tr("Version", "Version", "Versión"), "doc", "backup"),
                    (bucket.nfs, "NFS", "violet", "files"), (bucket.website, "Web", "api", "site"),
                ):
                    need = text_width(label, 13, "semibold") + 40
                    if wanted and at + need <= x + 222:
                        at += c.chip(at, y + 98, label, shade, 13, symbol) + 5
        if len(buckets) > 12:
            c.text(302, height - 8, tr("und {0} weitere Buckets, siehe Tabelle", "and {0} more buckets, see the table", "y {0} buckets más, ver tabla").format(len(buckets) - 12), 14, "muted")
        yield c


# Databases ------------------------------------------------------------------------


def _ago(days: float) -> float:
    """Place on the time axis: one day and ten years fit on the same line."""
    return math.log1p(days) / math.log1p(3650)


def databases(snapshot, *, language="de", accent=""):
    """How far back every database can be restored, and how finely."""
    tr = _tr(language)
    steps = (
        ("continuous_days", 1, tr("jeder Zeitpunkt", "any point in time", "cualquier momento"), "teal", 26), ("daily", 1, tr("täglich", "daily", "diario"), "doc", 20),
        ("weekly", 7, tr("wöchentlich", "weekly", "semanal"), "violet", 15), ("monthly", 30.4, tr("monatlich", "monthly", "mensual"), "llm", 11),
        ("quarterly", 91.3, tr("vierteljährlich", "quarterly", "trimestral"), "api", 8), ("yearly", 365, tr("jährlich", "yearly", "anual"), "flow", 6),
    )
    tone_of = {}
    left, width = 352, 640
    for service in snapshot.database_services:
        sources = [d for d in service.databases if not d.clone]
        clones = [d for d in service.databases if d.clone]
        pages = chunks(sorted(sources, key=lambda d: d.name.casefold()), 10)
        for number, page in enumerate(pages, 1):
            c = Canvas(_paged(tr("Wie weit zurück?", "How far back?", "¿Hasta dónde atrás?") + f" NDB {service.address}", number, pages), 1000, 52 + len(page) * 84 + (66 if clones and number == len(pages) else 30), language=language, accent=accent)
            foot = 52 + len(page) * 84
            for days, label in ((0, tr("heute", "today", "hoy")), (1, tr("1 Tag", "1 day", "1 día")), (7, tr("7 Tage", "7 days", "7 días")), (30, tr("30 Tage", "30 days", "30 días")), (90, tr("90 Tage", "90 days", "90 días")), (365, tr("1 Jahr", "1 year", "1 año")), (3650, tr("10 Jahre", "10 years", "10 años"))):
                x = left + width * _ago(days)
                c.line((x, 32), (x, foot - 8), stroke="line", sw=1.2, dash=(3, 5))
                c.text(x, 22, label, 13.5, "muted", anchor="start" if days == 0 else "end" if days == 3650 else "middle")
            for i, db in enumerate(page):
                y = 44 + i * 84
                tone = tone_of.setdefault(db.engine, SERIES[len(tone_of) % len(SERIES)])
                with c.group("section:datenbanken", f"{db.name} · {db.engine} {db.version or ''}"):
                    c.rect(0, y, 332, 72, "panel", r=12)
                    for k in range(3):
                        oy = y + 50 - k * 14
                        c.path([("M", 18, oy - 10), ("L", 18, oy), ("C", 18, oy + 9, 58, oy + 9, 58, oy), ("L", 58, oy - 10), ("Z",)], tone + "-25")
                        c.path([("M", 18, oy - 10), ("C", 18, oy - 19, 58, oy - 19, 58, oy - 10), ("C", 58, oy - 1, 18, oy - 1, 18, oy - 10), ("Z",)], tone + ("" if k == 2 else "-10"), tone + "-45", 1)
                    c.text(74, y + 24, db.name, 18, "ink", "semibold", width=170)
                    c.text(74, y + 43, " ".join(filter(None, [db.engine, db.version])), 14, "muted", width=246)
                    c.text(74, y + 61, " · ".join(filter(None, [facts.size(db.size_bytes) if db.size_bytes else "", count(len(db.servers), "Server", tr("Server", "servers", "servidores")) if db.servers else "", db.sla and f"SLA {db.sla}"])), 14, "muted", width=246)
                start, middle = left, y + 36
                known = [(label, days * unit, shade, h) for key, unit, label, shade, h in steps if (days := getattr(db, key))]
                if not known:
                    c.line((left, middle), (left + width, middle), stroke="bad", sw=3, dash=(4, 9))
                    words = tr("Keine Sicherung durch NDB gemeldet", "No protection by NDB reported", "Sin protección de NDB informada")
                    w = text_width(words, 15, "semibold") + 52
                    c.rect(left + width / 2 - w / 2, middle - 16, w, 32, "paper", "bad", 1.6, r=16)
                    c.icon("warning", left + width / 2 - w / 2 + 12, middle - 9, 18, "bad")
                    c.text(left + width / 2 - w / 2 + 38, middle, words, 15, "bad", "semibold", mid=True)
                for label, days, shade, h in known:
                    end = left + width * min(1, _ago(days))
                    if end <= start + 1:
                        continue
                    c.rect(start, middle - h / 2, end - start - 2, h, shade, r=4)
                    if h >= 20 and text_width(label, 13.5, "semibold") + 14 < end - start:
                        c.text((start + end) / 2 - 1, middle, label, 13.5, "#121516" if shade == "flow" else "paper", "semibold", "middle", mid=True)
                    start = end
                if known:
                    c.circle(start - 1, middle, 5, "paper", "ink", 2)
                    longest = max(d for _, d, _, _ in known)
                    words = tr("{0} Jahre", "{0} years", "{0} años").format(f"{longest / 365:.1f}".rstrip("0").rstrip(".").replace(".", "," if language in {"de", "hes", "es"} else ".")) if longest >= 400 else tr("1 Jahr", "1 year", "1 año") if longest >= 360 else tr("{0} Tage", "{0} days", "{0} días").format(round(longest))
                    c.text(min(start + 12, left + width - 60), middle - 20, words, 14, "ink", "semibold")
            if clones and number == len(pages):
                c.icon("database", 0, foot + 2, 20, "muted")
                c.text(28, foot + 12, tr("{0} Klone: ", "{0} clones: ", "{0} clones: ").format(len(clones)) + ", ".join(d.name for d in clones), 15, "muted", mid=True, width=960)
            c.legend(0, c.height - 14, [("box", shade, label) for key, _, label, shade, _ in steps if any(getattr(d, key) for d in page)], 13.5)
            yield c


# Security --------------------------------------------------------------------------


def security(snapshot, *, language="de", accent=""):
    """Protection of every cluster side by side."""
    tr = _tr(language)
    inventory = snapshot.security
    if not inventory or not inventory.clusters:
        return
    palette = tones(snapshot)
    pages = chunks(inventory.clusters, 4)
    for number, page in enumerate(pages, 1):
        rows = facts.security_rows(snapshot, page, tr)
        label_w = 252
        wide = min(360, (1000 - label_w) / len(page))
        stig = any(x.stig_failed is not None for x in page)
        top = 168 if stig else 52
        row_h = 54
        c = Canvas(_paged(tr("Schutz im Vergleich", "Protection compared", "Protección comparada"), number, pages), 1000, top + row_h * len(rows) + 34, language=language, accent=accent)
        if stig:
            c.icon("shield", 2, 46, 46, "accent")
            c.text(60, 66, "STIG", 20, "ink", "condensed")
            c.text(60, 88, tr("bestandene Regeln", "rules passed", "reglas cumplidas"), 14, "muted", width=170)
        for i, item in enumerate(page):
            x = label_w + wide * (i + 0.5)
            name = item.name or item.cluster_uuid
            c.rect(label_w + wide * i + 6, 0, wide - 12, top - 12, "panel", r=12)
            c.rect(label_w + wide * i + 6, 0, wide - 12, 5, palette.get(item.cluster_uuid, "doc"), r=2)
            if stig:
                judged = (item.stig_passed or 0) + (item.stig_failed or 0)
                if item.stig_failed is not None and judged:
                    share = 100 * (item.stig_passed or 0) / judged
                    tone = "ok" if share >= 95 else "warn" if share >= 80 else "bad"
                    c.path(arc(x, 62, 38, 0, 359.9), None, "raised", 12)
                    c.path(arc(x, 62, 38, 0, min(359.9, 3.6 * share)), None, tone, 12)
                    c.text(x, 62, f"{share:.0f} %", 19, "ink", "condensed", "middle", mid=True)
                    c.text(x, 122, tr("{0} offen", "{0} open", "{0} abiertas").format(item.stig_failed), 13.5, "muted", anchor="middle")
                else:
                    c.text(x, 62, "—", 24, "muted", "condensed", "middle", mid=True)
            with c.group(f"cluster:{item.cluster_uuid}", name):
                c.text(x, top - 24, name, 17, "ink", "condensed", "middle", width=wide - 22)
        for r, (symbol, label, cells) in enumerate(rows):
            y = top + r * row_h
            if r % 2 == 0:
                c.rect(0, y, label_w + wide * len(page), row_h, "panel", r=8, op=0.7)
            c.icon(symbol, 8, y + row_h / 2 - 11, 22, "muted")
            c.paragraph(42, y + row_h / 2 + (5 if text_width(label, 15, "semibold") <= 200 else -4), label, 202, 15, "ink", "semibold", 2, 1.15)
            for i, (status, text) in enumerate(cells):
                x = label_w + wide * i + 16
                light(c, x + 12, y + row_h / 2, status, 11)
                fits = text_width(text, 13.5) <= wide - 54
                c.paragraph(x + 32, y + row_h / 2 + (4.5 if fits else -4), text, wide - 54, 13.5, "ink" if status != "unknown" else "muted", lines=2, leading=1.2)
        c.text(0, c.height - 10, tr("Gelb ist ein Hinweis zum Prüfen. Ob eine Einstellung nötig ist, entscheidet die Vorgabe des Betreibers.",
                                     "Yellow asks for a review. Whether a setting is needed depends on the operator's rules.",
                                     "Amarillo pide revisión. Las reglas del operador deciden si un ajuste es necesario."), 13.5, "muted", width=1000)
        yield c


# Alerts -----------------------------------------------------------------------------


def _severity(entry) -> str:
    value = entry.severity.upper()
    return "critical" if "CRIT" in value else "warning" if "WARN" in value else "info"


def alerts(snapshot, *, language="de", accent=""):
    """Health score and open alerts of every cluster."""
    tr = _tr(language)
    scores = snapshot.health.scores if snapshot.health else {}
    waiting = facts.open_alerts(snapshot)
    if not scores and not waiting:
        return
    palette = tones(snapshot)
    now = snapshot.metadata.created_at
    known = {c.uuid for c in snapshot.clusters}
    groups = [(c.uuid, c.name) for c in snapshot.clusters]
    if any(e.cluster_uuid not in known for e in waiting):
        groups.append((None, "Prism Central"))
    pages = chunks(groups, 9)
    for number, page in enumerate(pages, 1):
        rows = math.ceil(len(page) / 3)
        c = Canvas(_paged(tr("Gesundheit und offene Alarme", "Health and open alerts", "Salud y alertas abiertas"), number, pages), 1000, rows * 252 + 12, language=language, accent=accent)
        for i, (uid, name) in enumerate(page):
            x, y = i % 3 * 338, i // 3 * 252
            mine = [e for e in waiting if (e.cluster_uuid == uid if uid else e.cluster_uuid not in known)]
            tally = Counter(_severity(e) for e in mine)
            with c.group(f"cluster:{uid}" if uid else "pc", name):
                c.rect(x, y, 324, 238, "panel", r=14)
                c.rect(x, y, 324, 6, palette.get(uid, "accent"), r=3)
                c.text(x + 18, y + 34, name, 20, "ink", "condensed", width=290)
                cx, cy, r = x + 96, y + 142, 62
                score = scores.get(uid)
                for a, b, shade in ((-90, -18, "bad"), (-18, 55, "warn"), (55, 90, "ok")):
                    c.path(arc(cx, cy, r, a + 1.5, b - 1.5), None, shade if score is not None else "raised", 15)
                if score is not None:
                    angle = math.radians(-90 + 1.8 * score - 90)
                    tip = (cx + (r - 12) * math.cos(angle), cy + (r - 12) * math.sin(angle))
                    across = (5 * math.sin(angle), -5 * math.cos(angle))
                    c.poly([tip, (cx + across[0], cy + across[1]), (cx - across[0], cy - across[1])], "ink")
                    c.circle(cx, cy, 8, "ink")
                word, shade = facts.score_word(score, tr)
                c.text(cx, cy + 34, word, 17, shade, "semibold", "middle", width=160)
                c.text(cx, cy + 54, tr("Nutanix-Prüfung: {0}", "Nutanix checks: {0}", "Comprobación Nutanix: {0}").format(score if score is not None else "—"), 13, "muted", anchor="middle", width=170)
                for k, (kind, shade, symbol, label) in enumerate((("critical", "bad", "cross", tr("kritisch", "critical", "críticas")), ("warning", "warn", "warning", tr("Warnung", "warning", "avisos")), ("info", "doc", "question", "Info"))):
                    yy = y + 62 + k * 46
                    filled = tally[kind] > 0
                    c.rect(x + 196, yy, 112, 38, shade + "+86" if filled else "raised", r=8)
                    c.text(x + 226, yy + 19, tally[kind], 22, shade + "-12" if filled else "muted", "condensed", "middle", mid=True)
                    c.text(x + 248, yy + 19, label, 13.5, shade + "-12" if filled else "muted", "semibold", mid=True, width=56)
                dated = [e.created_at if e.created_at.tzinfo else e.created_at.replace(tzinfo=UTC) for e in mine if e.created_at]
                if dated:
                    days = max(0, ((now if now.tzinfo else now.replace(tzinfo=UTC)) - min(dated)).days)
                    c.text(x + 252, y + 218, tr("ältester: {0} Tage", "oldest: {0} days", "más antigua: {0} días").format(days), 13, "muted", anchor="middle", width=128)
        yield c


# Design decisions --------------------------------------------------------------------


def decisions(found, *, language="de", accent=""):
    """The decisions behind the environment as cards."""
    tr = _tr(language)
    pages = chunks(found, 12)
    for number, page in enumerate(pages, 1):
        c = Canvas(_paged(tr("Entscheidungen auf einen Blick", "Decisions at a glance", "Decisiones de un vistazo"), number, pages), 1000, math.ceil(len(page) / 2) * 92 + 24, language=language, accent=accent)
        for i, item in enumerate(page):
            x, y = i % 2 * 508, i // 2 * 92
            c.rect(x, y, 492, 80, "panel", r=12)
            c.rect(x, y, 66, 80, "accent", r=12)
            c.rect(x + 50, y, 16, 80, "accent")
            c.icon(item.icon, x + 17, y + 24, 32, "paper")
            c.text(x + 84, y + 24, item.title, 14.5, "muted", width=300)
            c.paragraph(x + 84, y + 46, item.value, 392, 16.5, "ink", "semibold", 2, 1.2)
            if item.own:
                c.chip(x + 484, y + 6, tr("begründet", "explained", "explicado"), "ok", 13, right=True)
        c.text(0, c.height - 6, tr("Grün markierte Entscheidungen hat das Projekt selbst begründet.", "The project gave its own reasons for the decisions marked green.", "El proyecto explicó las decisiones marcadas en verde."), 13.5, "muted") if any(x.own for x in page) else None
        yield c
