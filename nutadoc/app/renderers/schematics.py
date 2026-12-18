"""Print-resolution schematics. Coordinates are in half-resolution pixels."""

from functools import lru_cache
from PIL import Image, ImageDraw
from app.models.snapshot import NutaFlowDiagram
from app.nutaflow.diagram import _font, _png, diagram_language
from app.renderers.i18n import tr

INK = "#112943"
MUTED = "#456078"
BLUE = "#1263B1"
TEAL = "#00796E"
PURPLE = "#6744AF"
LINE = "#BDCDDA"
WHITE = "#FFFFFF"


def count_label(number, noun, language):
    if language == "de" and noun == "Subnet":
        return f"{number} Subnetz" + ("" if number == 1 else "e")
    suffix = "" if number == 1 or (noun == "Container" and language == "de") else "s"
    return f"{number} {noun}{suffix}"


def chunks(items, size):
    for i in range(0, len(items), size):
        yield items[i : i + size]


@lru_cache(maxsize=48)
def font(size, bold, cjk):
    return _font(size * 2, bold=bold, cjk=cjk)


class Sheet:
    def __init__(self, title, height, language, kind, color, caption):
        self.title = title
        self.cjk = language == "zh"
        self.image = Image.new("RGB", (2400, height * 2), "#F3F7FA")
        self.d = ImageDraw.Draw(self.image)
        self.box(0, 0, 1200, 88, INK, radius=0)
        self.box(24, 16, 56, 56, color)
        self.icon(kind, 34, 26, WHITE)
        self.text(100, 44, title, 735, 26, WHITE, True)
        self.text(1174, 44, caption, 320, 17, "#D1E6FA", right=True)

    def box(self, x, y, w, h, fill=WHITE, edge=None, radius=12):
        self.d.rounded_rectangle((2 * x, 2 * y, 2 * (x + w), 2 * (y + h)), radius * 2, fill, edge, 2)

    def text(self, x, y, value, width, size=17, color=INK, bold=False, right=False):
        face = font(size, bold, self.cjk)
        s = " ".join(str(value).split()) or "—"
        if self.d.textlength(s, font=face) > width * 2:
            lo, hi = 0, len(s)
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if self.d.textlength(s[:mid] + "…", font=face) <= width * 2:
                    lo = mid
                else:
                    hi = mid
            s = s[:lo] + "…"
        self.d.text((2 * x, 2 * y), s, color, face, anchor="rm" if right else "lm")

    def wire(self, points, color):
        self.d.line([(2 * x, 2 * y) for x, y in points], color, 5, joint="curve")
        x, y = points[-1]
        self.d.ellipse((2 * x - 8, 2 * y - 8, 2 * x + 8, 2 * y + 8), color)

    def icon(self, kind, x, y, color):
        if kind == "storage":
            for dy in (21, 12, 3):
                self.d.arc((2 * x + 4, 2 * (y + dy), 2 * x + 68, 2 * (y + dy + 12)), 0, 180, color, 4)
            self.d.ellipse((2 * x + 4, 2 * y + 6, 2 * x + 68, 2 * y + 30), outline=color, width=4)
            for dx in (2, 34):
                self.d.line((2 * (x + dx), 2 * y + 18, 2 * (x + dx), 2 * y + 54), color, 4)
        elif kind == "network":
            for dx in (5, 18, 31):
                self.wire([(x + 18, y + 8), (x + 18, y + 18), (x + dx, y + 18), (x + dx, y + 30)], color)
            self.box(x + 11, y, 14, 10, color, radius=2)
        elif kind == "shield":
            self.d.line(
                [
                    (2 * (x + a), 2 * (y + b))
                    for a, b in [(18, 1), (33, 7), (30, 24), (18, 35), (6, 24), (3, 7), (18, 1)]
                ],
                color,
                4,
            )
        else:
            for dy in (3, 21):
                self.box(x + 1, y + dy, 34, 12, None, color, 3)
                self.box(x + 6, y + dy + 4, 4, 4, color, radius=1)

    def finish(self):
        return NutaFlowDiagram(
            title=self.title, png_base64=_png(self.image), width=self.image.width, height=self.image.height
        )


def architecture_pages(snapshot, *, language="de"):
    language = diagram_language(language)
    title = tr(language, "Plattformarchitektur", "Platform architecture", "Arquitectura de la plataforma")
    pcs = snapshot.prism_centrals
    clusters = sorted(snapshot.clusters, key=lambda c: (c.name, c.uuid))
    if not clusters and not pcs:
        return
    for page, group in enumerate(chunks(clusters or [None], 4)):
        suffix = f" · {page + 1}/{(len(clusters) + 3) // 4}" if len(clusters) > 4 else ""
        s = Sheet(
            title + suffix,
            224 + len(group) * 200 if clusters else 216,
            language,
            "server",
            BLUE,
            f"{len(clusters)} Cluster  /  {count_label(sum(len(c.hosts) for c in clusters), 'Node', language)}",
        )
        s.box(24, 110, 1152, 84, "#E4EFFC")
        s.icon("server", 46, 134, BLUE)
        s.text(104, 152, "Prism Central", 190, 22, BLUE, True)
        s.text(300, 152, "  ·  ".join(p.name for p in pcs), 440, 20, INK, True)
        s.text(1152, 152, "  ·  ".join(ip for p in pcs for ip in p.ip_addresses), 390, 18, MUTED, right=True)
        for i, c in enumerate(group):
            if c is None:
                break
            y = 218 + i * 200
            if len(pcs) == 1:
                s.wire([(48, 194), (48, y + 31), (82, y + 31)], BLUE)
            s.box(84, y, 1092, 180, WHITE, LINE)
            s.text(105, y + 31, c.name, 428, 23, INK, True)
            s.text(
                1152,
                y + 31,
                f"{count_label(len(c.hosts), 'Node', language)}    /    AOS {c.aos_version or '—'}    /    RF {c.redundancy_factor or '—'}    /    VIP {c.virtual_ip or '—'}",
                600,
                17,
                MUTED,
                right=True,
            )
            nets = [n for n in snapshot.networking.subnets if c.uuid and n.cluster_uuid == c.uuid]
            dp = c.data_protection
            tiles = [
                (
                    "network",
                    BLUE,
                    "#EAF3FF",
                    tr(language, "Netzwerk", "Network", "Red"),
                    f"{count_label(len(nets), 'Subnet', language)}",
                    " · ".join(n.name for n in nets),
                ),
                (
                    "storage",
                    TEAL,
                    "#E3F5F1",
                    "Storage",
                    f"{count_label(len(c.storage_pools), 'Pool', language)}  /  {count_label(sum(len(h.disks) for h in c.hosts), 'Disk', language)}",
                    f"{count_label(len(c.storage_containers), 'Container', language)}",
                ),
                (
                    "shield",
                    PURPLE,
                    "#F1EDFC",
                    tr(language, "Sicherung", "Protection", "Protección"),
                    f"{count_label(len(dp.protection_domains), 'Protection Domain', language)}" if dp else "—",
                    f"{count_label(len(dp.remote_sites), 'Remote Site', language)}" if dp else "—",
                ),
            ]
            for k, (kind, color, bg, label, primary, detail) in enumerate(tiles):
                x = 104 + k * 355
                s.box(x, y + 60, 342, 102, bg)
                s.icon(kind, x + 14, y + 76, color)
                s.text(x + 64, y + 83, label, 260, 17, color, True)
                s.text(x + 64, y + 111, primary, 264, 19, INK, True)
                s.text(x + 16, y + 140, detail, 310, 16, MUTED)
        yield s.finish()


def network_pages(snapshot, *, language="de"):
    language = diagram_language(language)
    title = tr(language, "Virtuelle Netzwerktopologie", "Virtual network topology", "Topología virtual de red")
    hosts = {h.uuid: h.name for c in snapshot.clusters for h in c.hosts}
    clusters = {c.uuid: c.name for c in snapshot.clusters}
    nets = sorted(snapshot.networking.subnets, key=lambda n: (n.cluster_uuid or "", n.name, n.uuid))
    switches = sorted(snapshot.networking.virtual_switches, key=lambda v: (v.name, v.uuid))
    for group in chunks(nets, 15):
        s = Sheet(
            tr(language, "Subnetze", "Subnets", "Subredes"),
            125 + 118 * ((len(group) + 2) // 3),
            language,
            "network",
            BLUE,
            f"{count_label(len(nets), 'Subnet', language)}",
        )
        for i, n in enumerate(group):
            x, y = 24 + 388 * (i % 3), 110 + 118 * (i // 3)
            s.box(x, y, 376, 104, WHITE, LINE)
            s.box(x + 12, y + 14, 95, 76, "#EAF3FF")
            s.text(x + 24, y + 34, n.subnet_type or ("VLAN" if n.vlan_id is not None else "—"), 78, 14, BLUE, True)
            s.text(x + 24, y + 65, n.vlan_id if n.vlan_id is not None else "—", 78, 24, BLUE, True)
            s.text(x + 122, y + 25, n.name, 240, 19, INK, True)
            s.text(x + 122, y + 53, n.ip_prefix or "—", 240, 17, BLUE)
            s.text(x + 122, y + 80, clusters.get(n.cluster_uuid, "—"), 240, 16, MUTED)
        yield s.finish()
    for v in switches:
        links = sorted(v.host_uplinks, key=lambda u: (u.cluster_uuid or "", u.host_uuid or ""))
        for group in chunks(links or [None], 12):
            rows = (len(group) + 2) // 3
            s = Sheet(
                title,
                235 + rows * 140,
                language,
                "network",
                BLUE,
                f"{count_label(len(links), 'Host Uplink', language)}",
            )
            s.box(25, 112, 1150, 72, "#DBEBFF")
            for j in range(8):
                s.box(45 + 20 * (j % 4), 132 + 18 * (j // 4), 15, 12, BLUE, radius=2)
            s.text(146, 148, v.name, 500, 24, INK, True)
            s.text(1152, 148, v.bond_mode or "—", 490, 19, BLUE, True, right=True)
            for i, u in enumerate(group):
                x, y = 76 + 370 * (i % 3), 224 + 140 * (i // 3)
                if u:
                    s.wire([(47, 184), (47, y - 22), (x + 179, y - 22), (x + 179, y)], BLUE)
                s.box(x, y, 358, 106, WHITE, LINE)
                s.icon("server", x + 15, y + 17, BLUE)
                s.text(x + 65, y + 24, hosts.get(u.host_uuid, u.host_uuid or "—") if u else "—", 280, 19, INK, True)
                s.text(x + 65, y + 50, clusters.get(u.cluster_uuid, "—") if u else "—", 280, 16, MUTED)
                s.box(x + 12, y + 67, 334, 30, "#E7F5F2", radius=6)
                s.text(x + 24, y + 82, "  +  ".join(u.uplinks if u else v.uplinks), 310, 16, TEAL, True)
            s.text(
                24,
                s.image.height // 2 - 24,
                f"{v.source.namespace}  /  {v.source.api_version}  ·  {v.source.collected_at.isoformat()}",
                1150,
                15,
                MUTED,
            )
            yield s.finish()
