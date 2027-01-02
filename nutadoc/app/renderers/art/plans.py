"""The graphics of a report as separate files: SVG for every picture, draw.io for editing."""

from __future__ import annotations

import base64
import io
import re
import zipfile
from html import escape

from app.renderers.art.canvas import Canvas, color
from app.renderers.art.icons import ICONS

_ICON = {"host": "node", "network": "network", "switch": "switch", "cluster": "cluster", "prism": "prism", "group": "shield"}


def collect(snapshot, *, baseline=None, options=None) -> list[tuple[str, Canvas]]:
    """Exactly the pictures of the report, so that chapters left out stay out."""
    from app.renderers.platform import build_sections
    from app.renderers.report import ArtBlock

    return [(b.title, b.art) for s in build_sections(snapshot, baseline=baseline, options=options) for b in s.blocks if isinstance(b, ArtBlock)]


def _image(name: str, tone: str) -> str:
    c = Canvas(name, 24, 24)
    c.bleed = True
    c.icon(name, 0, 0, 24, tone)
    return "data:image/svg+xml," + base64.b64encode(c.svg().encode()).decode("ascii")


def _cell(key: str, body: str, **attributes) -> str:
    return f'<mxCell id="{escape(key)}" ' + " ".join(f'{k}="{escape(str(v))}"' for k, v in attributes.items()) + f">{body}</mxCell>"


def drawio(pictures: list[tuple[str, Canvas]]) -> bytes | None:
    """One page per plan. Shapes can be moved, the lines stay connected."""
    pages = []
    for number, (title, c) in enumerate((t, a) for t, a in pictures if a.nodes):
        def tone(name, c=c):
            return color(name, c.accent)[0]

        ids = {n["key"]: f"n{i}" for i, n in enumerate(c.nodes)}
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
        spots = {n["key"]: n for n in c.nodes}
        for node in c.nodes:
            parent = ids.get(node["parent"], "1")
            x, y = node["x"], node["y"]
            if node["parent"] in spots:
                x, y = x - spots[node["parent"]]["x"], y - spots[node["parent"]]["y"]
            shade = tone(node["tone"])
            label = f"<b>{escape(node['label'])}</b>" + (f"<br>{escape(node['detail'])}" if node["detail"] else "")
            style = f"rounded=1;arcSize=8;html=1;whiteSpace=wrap;strokeWidth=2;fontFamily=Arial;fontSize=13;strokeColor={shade};fillColor=#ffffff;fontColor=#121516;"
            if node["shape"] == "rack":
                style = "swimlane;startSize=30;rounded=1;arcSize=3;html=1;fontFamily=Arial;fontSize=15;container=1;collapsible=0;strokeColor=#22282b;fillColor=#22282b;fontColor=#ffffff;swimlaneFillColor=#eef1f1;"
            elif node["shape"] in _ICON and ICONS.get(_ICON[node["shape"]]):
                style = f"shape=label;imageWidth=26;imageHeight=26;imageAlign=left;spacingLeft=34;align=left;image={_image(_ICON[node['shape']], node['tone'])};" + style
            cells.append(_cell(
                ids[node["key"]], f'<mxGeometry x="{x:.0f}" y="{y:.0f}" width="{node["w"]:.0f}" height="{node["h"]:.0f}" as="geometry"/>',
                value=label, style=style, vertex=1, parent=parent,
            ))
        for i, edge in enumerate(c.edges):
            if edge["source"] not in ids or edge["target"] not in ids:
                continue
            style = (
                f"html=1;rounded=1;curved=1;strokeWidth=2;fontFamily=Arial;fontSize=12;strokeColor={tone(edge['tone'])};"
                f"labelBackgroundColor=#ffffff;dashed={int(edge['dash'])};endArrow={'block' if edge['arrow'] else 'none'};"
            )
            cells.append(_cell(
                f"e{i}", '<mxGeometry relative="1" as="geometry"/>', value=escape(edge["label"]), style=style, edge=1, parent="1",
                source=ids[edge["source"]], target=ids[edge["target"]],
            ))
        pages.append(
            f'<diagram id="p{number}" name="{escape(title)}"><mxGraphModel grid="1" gridSize="10" guides="1" connect="1" arrows="1" page="1" '
            f'pageWidth="{c.width + 80:.0f}" pageHeight="{c.height + 80:.0f}"><root>{"".join(cells)}</root></mxGraphModel></diagram>'
        )
    if not pages:
        return None
    return ('<?xml version="1.0" encoding="UTF-8"?><mxfile host="NutaDoc">' + "".join(pages) + "</mxfile>").encode("utf-8")


def file_names(pictures: list[tuple[str, Canvas]]) -> list[str]:
    return [f"{i:02}-" + (re.sub(r"[^\w]+", "-", title).strip("-")[:70] or "Bild") for i, (title, _) in enumerate(pictures, 1)]


def archive(pictures: list[tuple[str, Canvas]]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, (_, art) in zip(file_names(pictures), pictures, strict=True):
            z.writestr(name + ".svg", art.svg())
        plans = drawio(pictures)
        if plans:
            z.writestr("Plaene.drawio", plans)
    return out.getvalue()
