"""Office-ready diagram exports using NutaFlow's light export palette.

The firewall communication diagram itself is NOT rendered here -- it is rasterized in
app/nutaflow/client.py from the SVG NutaFlow's own projectJson() already persists
(diagramSvgs), so NutaDoc shows exactly what NutaFlow itself draws instead of a
reinterpretation. Hardware, platform and Flow policy diagrams use snapshot inventory.
"""

from __future__ import annotations

import base64
import io
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFont

from app.hardware import expected_power_supply_slots
from app.models.snapshot import NutaFlowDiagram, Snapshot

if TYPE_CHECKING:
    from app.models.snapshot import Cluster


_BG = "#f5f6f8"
_PANEL = "#ffffff"
_PANEL2 = "#eef1f5"
_TEXT = "#111827"
_MUTED = "#64748b"
_BORDER = "#cbd5e1"
_TEAL = "#0f766e"
_BLUE = "#0369a1"
_AMBER = "#92400e"


_REGULAR_FONTS = (
    "DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "Arial.ttf",
)
_BOLD_FONTS = (
    "DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "Arial Bold.ttf",
    "Arial.ttf",
)


_CJK_FONTS = (
    "NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "msyh.ttc",
    "C:\\Windows\\Fonts\\msyh.ttc",
    "simhei.ttf",
)


def _cjk_font_name() -> str | None:
    for name in _CJK_FONTS:
        try:
            ImageFont.truetype(name, 12)
            return name
        except OSError:
            continue
    return None


def diagram_language(language: str) -> str:
    """The diagram is a PNG drawn with PIL fonts. Chinese needs a CJK font on the machine;
    without one the labels would render as empty boxes, so fall back to English there."""
    return "en" if language == "zh" and _cjk_font_name() is None else language


def _font(
    size: int, *, bold: bool = False, cjk: bool = False
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = _BOLD_FONTS if bold else _REGULAR_FONTS
    if cjk and (cjk_name := _cjk_font_name()):
        names = (cjk_name, *names)
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _label(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: max(1, limit - 1)] + "…"


def _png(im: Image.Image) -> str:
    output = io.BytesIO()
    im.save(output, format="PNG", optimize=True)
    return base64.b64encode(output.getvalue()).decode("ascii")


def _scaled(value: int, scale: int) -> int:
    return value * scale


def _round_box(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    *,
    fill: str = _PANEL,
    outline: str = _BORDER,
    radius: int = 14,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=2)


@dataclass(frozen=True)
class FlowEdge:
    source: str
    target: str
    direction: str
    service: str
    action: str
    mode: str
    bidirectional: bool = False


def render_flow_diagrams(
    name: str, edges: list[FlowEdge], *, language: str = "de"
) -> list[NutaFlowDiagram]:
    """Draw all relationships, with rule numbers matching the policy table."""
    from app.renderers.i18n import tr

    language = diagram_language(language)
    cjk = language == "zh"
    title_font = _font(32, bold=True, cjk=cjk)
    label_font = _font(25, bold=True, cjk=cjk)
    detail_font = _font(22, cjk=cjk)
    diagrams = []
    width, batch, row_height = 1120, 5, 132

    def write(
        draw: ImageDraw.ImageDraw,
        x: int,
        y: int,
        label: str,
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        limit: int,
        color: str = _TEXT,
    ) -> None:
        label = " ".join(label.split()) or "—"
        if draw.textlength(label, font=font) > limit:
            label = _label(label, min(len(label), limit // 6))
            while draw.textlength(label, font=font) > limit:
                label = _label(label, len(label) - 1)
        draw.text((x, y), label, font=font, fill=color)

    prefix = tr(language, "Regeldiagramm", "Rule diagram", "Diagrama de reglas")
    for start in range(0, len(edges), batch):
        rows = edges[start : start + batch]
        height = 96 + len(rows) * row_height
        im = Image.new("RGB", (width, height), _BG)
        draw = ImageDraw.Draw(im)
        caption = f"{prefix} · {name} · {start + 1}–{start + len(rows)}"
        write(draw, 24, 21, caption, title_font, width - 48)
        for index, edge in enumerate(rows, start + 1):
            top = 76 + (index - start - 1) * row_height
            color = {"ALLOW": _TEAL, "DENY": "#b91c1c"}.get(edge.action.upper(), _AMBER)
            _round_box(draw, (24, top, width - 24, top + 120))
            write(draw, 42, top + 11, f"#{index:02}  {edge.direction}", detail_font, 590, _MUTED)
            write(
                draw,
                656,
                top + 11,
                f"{edge.action or '?'} · {edge.mode or '—'}",
                detail_font,
                410,
                color,
            )
            _round_box(draw, (42, top + 44, 470, top + 85), fill=_PANEL2, radius=8)
            _round_box(draw, (650, top + 44, 1078, top + 85), fill=_PANEL2, radius=8)
            write(draw, 54, top + 49, edge.source, label_font, 406)
            write(draw, 662, top + 49, edge.target, label_font, 406)
            y = top + 60
            if edge.direction == "UNKNOWN" or edge.mode.upper() == "MONITOR":
                for x in range(484, 631, 16):
                    draw.line((x, y, x + 9, y), fill=color, width=3)
            else:
                draw.line((484, y, 636, y), fill=color, width=3)
            if edge.direction != "UNKNOWN":
                draw.polygon([(636, y), (623, y - 7), (623, y + 7)], fill=color)
                if edge.bidirectional:
                    draw.polygon([(484, y), (497, y - 7), (497, y + 7)], fill=color)
            write(draw, 42, top + 90, edge.service, detail_font, width - 84, _MUTED)
        diagrams.append(
            NutaFlowDiagram(title=caption, png_base64=_png(im), width=width, height=height)
        )
    return diagrams


def render_hardware_diagram(
    clusters: list[Cluster], *, language: str = "de"
) -> NutaFlowDiagram | None:
    """Render NutaFlow's chassis-oriented architecture overview from live inventory."""
    from app.renderers.i18n import tr

    language = diagram_language(language)
    cjk = language == "zh"
    clusters = [cluster for cluster in clusters if cluster.hosts]
    if not clusters:
        return None
    scale, width = 2, 1176
    cluster_heights = [250 + 304 * math.ceil(len(cluster.hosts) / 2) for cluster in clusters]
    height = 44 + sum(cluster_heights) + 24 * (len(clusters) - 1)
    im = Image.new("RGB", (width * scale, height * scale), _BG)
    draw = ImageDraw.Draw(im)

    def xy(value: int) -> int:
        return _scaled(value, scale)

    title_font, head_font = _font(xy(25), bold=True, cjk=cjk), _font(xy(19), bold=True, cjk=cjk)
    label_font, mono_font, small_font = (
        _font(xy(16), bold=True, cjk=cjk),
        _font(xy(14), cjk=cjk),
        _font(xy(12), cjk=cjk),
    )
    diagram_title = tr(language, "Hardwareübersicht", "Hardware overview", "Resumen de hardware")
    draw.text((xy(40), xy(18)), diagram_title, fill=_TEXT, font=title_font)
    y = 64
    for cluster, cluster_height in zip(clusters, cluster_heights, strict=True):
        _round_box(draw, (xy(20), xy(y), xy(width - 20), xy(y + cluster_height)), fill=_PANEL)
        draw.rounded_rectangle((xy(20), xy(y), xy(26), xy(y + 52)), radius=xy(3), fill="#2dd4bf")
        draw.text((xy(42), xy(y + 13)), cluster.name, fill=_TEXT, font=head_font)
        detail = f"{len(cluster.hosts)} Node(s)" + (
            f" · RF{cluster.redundancy_factor}" if cluster.redundancy_factor else ""
        )
        draw.text((xy(42), xy(y + 35)), detail, fill=_MUTED, font=small_font)
        if cluster.virtual_ip:
            draw.text(
                (xy(width - 46), xy(y + 13)),
                "CLUSTER VIP",
                fill=_MUTED,
                font=small_font,
                anchor="ra",
            )
            draw.text(
                (xy(width - 46), xy(y + 32)),
                cluster.virtual_ip,
                fill=_TEAL,
                font=mono_font,
                anchor="ra",
            )
        for index, (heading, text) in enumerate(
            (
                (
                    tr(language, "AHV-NETZ", "AHV NETWORK", "RED AHV"),
                    tr(language, "Hypervisor-IP", "Hypervisor IP", "IP del hipervisor"),
                ),
                (
                    tr(language, "CVM-NETZ", "CVM NETWORK", "RED CVM"),
                    tr(language, "CVM-IP", "CVM IP", "IP de la CVM"),
                ),
                (tr(language, "IPMI-NETZ", "IPMI NETWORK", "RED IPMI"), "BMC/IPMI"),
            )
        ):
            x = 42 + index * 365
            _round_box(draw, (xy(x), xy(y + 70), xy(x + 340), xy(y + 126)), fill=_PANEL2, radius=10)
            draw.text((xy(x + 12), xy(y + 82)), heading, fill=_MUTED, font=small_font)
            draw.text(
                (xy(x + 12), xy(y + 104)), text, fill=_BLUE if index < 2 else _AMBER, font=mono_font
            )
        for index, host in enumerate(cluster.hosts):
            column, row = index % 2, index // 2
            x, card_y = 42 + column * 550, y + 146 + row * 304
            card_width = 1070 if index == len(cluster.hosts) - 1 and index % 2 == 0 else 520
            _round_box(draw, (xy(x), xy(card_y), xy(x + card_width), xy(card_y + 280)))
            position = (
                f" · {tr(language, 'Pos', 'Position', 'Pos.')} {host.node_position}"
                if host.node_position
                else ""
            )
            draw.text(
                (xy(x + 14), xy(card_y + 13)),
                _label(host.name + position, 58),
                fill=_TEXT,
                font=label_font,
            )
            draw.text(
                (xy(x + 14), xy(card_y + 42)),
                _label(
                    host.model
                    or tr(
                        language,
                        "Modell nicht gemeldet",
                        "Model not reported",
                        "Modelo no indicado",
                    ),
                    66,
                ),
                fill=_MUTED,
                font=small_font,
            )
            for line, (role, address, color) in enumerate(
                (
                    ("AHV", host.hypervisor_ip, _BLUE),
                    ("CVM", host.cvm_ip, _TEAL),
                    ("IPMI", host.ipmi_ip, _AMBER),
                )
            ):
                draw.text(
                    (xy(x + 14), xy(card_y + 70 + line * 23)),
                    f"{role}  "
                    + (address or tr(language, "nicht erfasst", "not collected", "no recopilado")),
                    fill=color,
                    font=mono_font,
                )
            unknown = tr(language, "unbekannt", "unknown", "desconocido")
            psu_details = ", ".join(
                f"{psu.position or index + 1}: {psu.status or unknown}"
                for index, psu in enumerate(host.power_supplies)
            )
            draw.line(
                (xy(x + 14), xy(card_y + 142), xy(x + card_width - 14), xy(card_y + 142)),
                fill=_BORDER,
                width=xy(1),
            )
            draw.text(
                (xy(x + 14), xy(card_y + 153)),
                tr(language, "DATENTRÄGER", "DISKS", "DISCOS") + f" · {len(host.disks)}",
                fill=_MUTED,
                font=small_font,
            )
            if host.disks:
                for disk_index, disk in enumerate(host.disks[:8]):
                    bay_x = x + 14 + disk_index * 61
                    bay_box = (xy(bay_x), xy(card_y + 177), xy(bay_x + 52), xy(card_y + 221))
                    failed = disk.is_unhealthy is True or disk.is_online is False
                    _round_box(
                        draw,
                        bay_box,
                        fill="#fff1f0" if failed else _PANEL2,
                        outline="#b42318" if failed else "#94a3b8",
                        radius=5,
                    )
                    draw.rounded_rectangle(
                        (xy(bay_x + 10), xy(card_y + 185), xy(bay_x + 42), xy(card_y + 191)),
                        radius=xy(2),
                        outline="#64748b",
                        width=xy(2),
                    )
                    draw.ellipse(
                        (xy(bay_x + 39), xy(card_y + 207), xy(bay_x + 44), xy(card_y + 212)),
                        fill="#b42318" if failed else "#16a34a",
                    )
                if len(host.disks) > 8:
                    draw.text(
                        (xy(x + 14), xy(card_y + 225)),
                        f"+{len(host.disks) - 8} "
                        + tr(language, "weitere Disks", "additional disks", "discos adicionales"),
                        fill=_MUTED,
                        font=small_font,
                    )
            else:
                draw.text(
                    (xy(x + 14), xy(card_y + 177)),
                    tr(language, "nicht gemeldet", "not reported", "no indicado"),
                    fill=_MUTED,
                    font=small_font,
                )
            psu_slots = expected_power_supply_slots(host)
            draw.text((xy(x + 14), xy(card_y + 246)), "PSU", fill=_MUTED, font=small_font)
            for psu_index in range(min(psu_slots, 2)):
                psu_x = x + 74 + psu_index * 58
                _round_box(
                    draw,
                    (xy(psu_x), xy(card_y + 239), xy(psu_x + 48), xy(card_y + 268)),
                    fill=_PANEL2,
                    outline="#94a3b8",
                    radius=4,
                )
                draw.text(
                    (xy(psu_x + 24), xy(card_y + 246)),
                    str(psu_index + 1),
                    fill=_MUTED,
                    font=small_font,
                    anchor="ma",
                )
            inferred_psus = not host.power_supplies and psu_slots > 0
            draw.text(
                (xy(x + 202), xy(card_y + 246)),
                _label(
                    psu_details
                    or (
                        tr(
                            language,
                            f"{psu_slots} Chassis-Slots · Status nicht gemeldet",
                            f"{psu_slots} chassis slots · status not reported",
                            f"{psu_slots} ranuras de chasis · estado no indicado",
                        )
                        if inferred_psus
                        else tr(language, "nicht gemeldet", "not reported", "no indicado")
                    ),
                    45,
                ),
                fill=_TEXT,
                font=small_font,
            )
        y += cluster_height + 24
    return NutaFlowDiagram(
        title=diagram_title, png_base64=_png(im), width=width * scale, height=height * scale
    )


def render_platform_architecture(
    snapshot: Snapshot, *, language: str = "de"
) -> NutaFlowDiagram | None:
    """Render a compact PC-to-cluster map with network, storage and protection context."""
    from app.renderers.i18n import tr

    language = diagram_language(language)
    cjk = language == "zh"
    if not snapshot.clusters and not snapshot.prism_centrals:
        return None
    scale, width = 2, 1176
    cluster_height = 164
    height = 190 + max(1, len(snapshot.clusters)) * (cluster_height + 24)
    im = Image.new("RGB", (width * scale, height * scale), _BG)
    draw = ImageDraw.Draw(im)

    def xy(value: int) -> int:
        return _scaled(value, scale)

    title_font = _font(xy(22), bold=True, cjk=cjk)
    head_font = _font(xy(14), bold=True, cjk=cjk)
    text_font = _font(xy(11), cjk=cjk)
    small_font = _font(xy(10), cjk=cjk)
    title = tr(
        language, "Plattformarchitektur", "Platform architecture", "Arquitectura de la plataforma"
    )
    draw.text((xy(40), xy(20)), title, fill=_TEXT, font=title_font)
    pc_names = ", ".join(pc.name for pc in snapshot.prism_centrals) or (
        tr(
            language,
            "Prism Central nicht erfasst",
            "Prism Central not collected",
            "Prism Central no recopilado",
        )
    )
    pc_addresses = ", ".join(
        address for pc in snapshot.prism_centrals for address in pc.ip_addresses
    )
    _round_box(draw, (xy(312), xy(62), xy(864), xy(126)), fill=_PANEL)
    draw.text((xy(332), xy(76)), _label(pc_names, 62), fill=_TEXT, font=head_font)
    draw.text(
        (xy(332), xy(101)),
        _label(
            pc_addresses
            or tr(
                language, "Adresse nicht gemeldet", "Address not reported", "Dirección no indicada"
            ),
            70,
        ),
        fill=_BLUE,
        font=text_font,
    )
    for index, cluster in enumerate(snapshot.clusters):
        y = 166 + index * (cluster_height + 24)
        draw.line((xy(588), xy(126), xy(588), xy(y)), fill="#7dd3fc", width=xy(3))
        _round_box(draw, (xy(34), xy(y), xy(width - 34), xy(y + cluster_height)), fill=_PANEL)
        draw.rounded_rectangle(
            (xy(34), xy(y), xy(41), xy(y + cluster_height)), radius=xy(3), fill="#2dd4bf"
        )
        draw.text((xy(58), xy(y + 14)), _label(cluster.name, 46), fill=_TEXT, font=head_font)
        cluster_meta = (
            f"{len(cluster.hosts)} Nodes · RF {cluster.redundancy_factor or '?'} · "
            f"AOS {cluster.aos_version or '?'} · VIP {cluster.virtual_ip or '?'}"
        )
        draw.text((xy(58), xy(y + 39)), cluster_meta, fill=_MUTED, font=text_font)
        subnets = [s for s in snapshot.networking.subnets if s.cluster_uuid == cluster.uuid]
        disks = [disk for host in cluster.hosts for disk in host.disks]
        protection = cluster.data_protection
        cards = (
            (
                tr(language, "NETZWERK", "NETWORK", "RED"),
                f"{len(subnets)} VLAN/Subnet(s)",
                ", ".join(_label(s.name, 16) for s in subnets[:3]) or "–",
            ),
            (
                "STORAGE",
                f"{len(cluster.storage_pools)} Pool(s) · {len(disks)} Disk(s)",
                f"{len(cluster.storage_containers)} Container(s)",
            ),
            (
                tr(language, "SICHERUNG", "PROTECTION", "PROTECCIÓN"),
                f"{len(protection.protection_domains) if protection else 0} Protection Domain(s)",
                f"{len(protection.remote_sites) if protection else 0} Remote Site(s)",
            ),
        )
        for card_index, (heading, primary, secondary) in enumerate(cards):
            x = 58 + card_index * 360
            _round_box(draw, (xy(x), xy(y + 70), xy(x + 330), xy(y + 143)), fill=_PANEL2, radius=9)
            draw.text((xy(x + 12), xy(y + 81)), heading, fill=_MUTED, font=small_font)
            draw.text((xy(x + 12), xy(y + 103)), primary, fill=_TEXT, font=text_font)
            draw.text(
                (xy(x + 12), xy(y + 124)), _label(secondary, 38), fill=_MUTED, font=small_font
            )
    return NutaFlowDiagram(
        title=title, png_base64=_png(im), width=width * scale, height=height * scale
    )
