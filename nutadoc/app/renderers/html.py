# ruff: noqa: E501
"""The As Built as one HTML file: search, light and dark, zoomable plans and a 3D room.

Everything is embedded, the file works offline and without a server. Without
JavaScript it stays a complete, printable document.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from collections import Counter
from functools import cache
from html import escape
from pathlib import Path

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.paths import app_dir
from app.renderers.art import objects
from app.renderers.art.canvas import TOKENS, color
from app.renderers.art.cover import CHAPTER_ICONS, logo_png, map_for_cover
from app.renderers.art.icons import ICONS
from app.renderers.i18n import tr
from app.renderers.pdf import cover_lines, cover_source
from app.renderers.platform import build_sections, product_title
from app.renderers.report import ArtBlock, Heading, ImageBlock, Note, Paragraph, Table

_RANGES = {
    "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2190-2193,U+2212,U+2215",
    "latin-ext": "U+0100-0130,U+0132-0151,U+0154-02BA,U+1E00-1E9F,U+1EF2-1EFF",
    "greek": "U+0370-03FF",
    "cyrillic": "U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116",
}
_NEEDS = {"latin-ext": r"[\u0100-\u02ba\u1e00-\u1eff]", "greek": r"[\u0370-\u03ff]", "cyrillic": r"[\u0400-\u04b1]"}


@cache
def _file(name: str) -> str:
    return (app_dir() / "static" / "report" / name).read_text(encoding="utf-8")


@cache
def _font(name: str) -> str:
    return base64.b64encode((app_dir() / "static" / "fonts" / name).read_bytes()).decode("ascii")


@cache
def _three() -> str | None:
    """three.js as shipped with NutaFlow 3D. Without it the document simply has no 3D room."""
    root = Path(getattr(sys, "_MEIPASS", ""))
    places = [root / "nutaflow_desktop_assets"] if getattr(sys, "frozen", False) else [app_dir().parents[1] / "desktop/src/nutaflow_desktop/static"]
    if "nutaflow_desktop" in sys.modules and sys.modules["nutaflow_desktop"].__file__:
        places.append(Path(sys.modules["nutaflow_desktop"].__file__).parent / "static")
    for place in places:
        try:
            source = (place / "three.min.js").read_text(encoding="utf-8")
        except OSError:
            continue
        head, found, names = source.rpartition("export{")
        if not found or "</script" in source.lower():
            return None
        pairs = (part.split(" as ") for part in names.split("}")[0].split(","))
        return f"{head}\nconst T={{{','.join(f'{pair[-1].strip()}:{pair[0].strip()}' for pair in pairs)}}};\n"
    return None


def _symbol(name: str) -> str:
    parts = []
    for kind, *v in ICONS.get(name, ICONS["question"]):
        paint = 'fill="currentColor"' if kind.endswith("!") else 'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"'
        if kind[0] == "p":
            parts.append(f'<path d="{v[0]}" {paint}/>')
        elif kind[0] == "c":
            parts.append(f'<circle cx="{v[0]}" cy="{v[1]}" r="{v[2]}" {paint}/>')
        else:
            parts.append(f'<rect x="{v[0]}" y="{v[1]}" width="{v[2]}" height="{v[3]}" rx="{v[4]}" {paint}/>')
    return "".join(parts)


def _icon(name: str) -> str:
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{_symbol(name)}</svg>'


def _style(pairs: set[tuple[str, str]], accent: str, text: str) -> str:
    names = ("paper", "raised", "line", "muted", "ink")
    values = {f"--{name}": TOKENS[name] for name in names}
    values |= {"--ground": ("#ffffff", "#141618"), "--accent": color("accent", accent), "--link": color("accent", accent), "--a-dark": (color("accent", accent)[1],) * 2}
    values |= {f"--k{a[1:]}{b[1:]}": (a, b) for a, b in pairs}
    light = ";".join(f"{k}:{v[0]}" for k, v in values.items())
    dark = ";".join(f"{k}:{v[1]}" for k, v in values.items() if v[0] != v[1])
    subsets = ["latin", *(name for name, pattern in _NEEDS.items() if re.search(pattern, text))]
    faces = "".join(
        f'@font-face{{font-family:"{family}";src:url(data:font/woff2;base64,{_font(f"{file}-{subset}-wght-normal.woff2")}) format("woff2");'
        f"font-weight:400 800;font-display:swap;unicode-range:{_RANGES[subset]}}}"
        for family, file in (("Sofia Sans", "sofia-sans"), ("Sofia Sans Condensed", "sofia-sans-condensed")) for subset in subsets
    )
    return (
        faces + f":root{{color-scheme:light;{light}}}"
        + f"@media screen{{:root[data-theme=dark]{{color-scheme:dark;{dark}}}}}"
        + f"@media screen and (prefers-color-scheme:dark){{:root:not([data-theme=light]){{color-scheme:dark;{dark}}}}}"
        + _file("report.css")
    )


def _labels(language: str) -> dict:
    def t(de, en, es):
        return tr(language, de, en, es)

    return {
        "light": t("Hell", "Light", "Claro"), "dark": t("Dunkel", "Dark", "Oscuro"), "sort": t("Sortieren", "Sort", "Ordenar"), "close": t("Schließen", "Close", "Cerrar"),
        "all": t("Alle {0} Zeilen zeigen", "Show all {0} rows", "Mostrar las {0} filas"), "filter": t("Tabelle filtern", "Filter table", "Filtrar tabla"),
        "found": t("{0} von {1}", "{0} of {1}", "{0} de {1}"), "chapter": t("Zum Kapitel", "Go to chapter", "Ir al capítulo"), "in3d": t("In 3D zeigen", "Show in 3D", "Ver en 3D"),
        "objects": t("Objekte", "Objects", "Objetos"), "places": t("Im Dokument", "In the document", "En el documento"), "range": t("Passende Netzwerke", "Matching networks", "Redes correspondientes"),
        "rest": t("und {0} weitere, bitte genauer suchen", "and {0} more, please narrow the search", "y {0} más, afine la búsqueda"), "nothing": t("Nichts gefunden", "Nothing found", "Sin resultados"),
        "kinds": {"cluster": t("Cluster", "Cluster", "Clúster"), "host": "Host", "vm": t("Virtuelle Maschine", "Virtual machine", "Máquina virtual"), "net": t("Netzwerk", "Network", "Red"), "pc": t("Verwaltung", "Management", "Gestión")},
        "room": t("Rechenzentrum in 3D", "Data center in 3D", "Centro de datos en 3D"), "no3d": t("Dieser Browser kann die 3D-Ansicht nicht zeigen.", "This browser cannot show the 3D view.", "Este navegador no puede mostrar la vista 3D."),
        "overview": t("Übersicht", "Overview", "Vista general"), "front": t("Von vorn", "Front", "Frontal"), "top": t("Von oben", "Top", "Desde arriba"), "cables": t("Kabel", "Cables", "Cables"),
        "test": t("Ausfall testen", "Test a failure", "Probar un fallo"), "full": t("Vollbild", "Full screen", "Pantalla completa"), "schematic": t("Position nicht erfasst", "position not recorded", "posición no registrada"),
        "pick": t("Klicken Sie auf einen Host, der ausfallen soll.", "Click the host that should fail.", "Haga clic en el host que debe fallar."),
        "lost": t("{0} ist ausgefallen", "{0} has failed", "{0} ha fallado"), "empty": t("Auf diesem Host läuft keine VM.", "No VM runs on this host.", "No hay VM en este host."),
        "alone": t("Der Cluster hat keinen weiteren Host.", "The cluster has no other host.", "El clúster no tiene otro host."),
        "fits": t("{0} VMs ziehen um, alle finden Platz. Danach sind noch {1} RAM frei.", "{0} VMs move and all find room. {1} of memory stay free.", "{0} VM se mueven y todas caben. Quedan {1} de RAM libres."),
        "misfit": t("{0} von {1} VMs finden keinen Platz. Es fehlen {2} RAM an einem Stück.", "{0} of {1} VMs find no room. {2} of memory are missing.", "{0} de {1} VM no caben. Faltan {2} de RAM."),
    }


def _table(block: Table, language: str, names: dict[str, str]) -> str:
    if not block.rows:
        return '<p class="empty">' + tr(
            language,
            "Keine Daten. Im Snapshot sind hierzu keine Einträge enthalten.",
            "No data. The snapshot contains no entries for this area.",
            "Sin datos. El snapshot no contiene entradas para esta área.",
        ) + "</p>"

    def cell(value) -> str:
        text = str(value)
        ref = names.get(text)
        return f'<td><a href="#" data-ref="{escape(ref)}">{escape(text)}</a></td>' if ref else f"<td>{escape(text)}</td>"

    rows = "".join("<tr>" + "".join(map(cell, row)) + "</tr>" for row in block.rows)
    plain = block.plain or (len(block.headers) == 2 and not any(block.headers))
    head = "" if plain else "<thead><tr>" + "".join(f'<th scope="col">{escape(h)}</th>' for h in block.headers) + "</tr></thead>"
    return f'<div class="scroll"><table{" class=plain" if plain else ""}>{head}<tbody>{rows}</tbody></table></div>'


def _figure(block: ImageBlock) -> str:
    explain = getattr(block, "explain", "")
    caption = f"<figcaption><i>{block.number or ''}</i><b>{escape(block.title)}</b>{' ' + escape(explain) if explain else ''}</figcaption>"
    if isinstance(block, ArtBlock):
        return f'<figure><div class="art">{block.art.svg("theme", standalone=False, label=block.title)}</div>{caption}</figure>'
    return f'<figure><img src="data:image/png;base64,{block.png_base64}" alt="{escape(block.title)}">{caption}</figure>'


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def render_html(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> str:
    options = options or ReportOptions()
    language, accent = options.language, options.accent_color
    sections = build_sections(snapshot, baseline=baseline, options=options)
    platform = "vmware" if isinstance(snapshot, VmwareSnapshot) else "nutanix"
    plan = cover_source(snapshot)
    m = snapshot.metadata
    labels = _labels(language)
    index = objects.index(plan, {s.id for s in sections}, language=language, platform=platform)
    # Link a table cell only when its text names exactly one object.
    names = Counter(o["n"] for o in index.values())
    unique = {o["n"]: ref for ref, o in index.items() if names[o["n"]] == 1 and len(o["n"]) > 2}
    pairs: set[tuple[str, str]] = set()
    three = _three()
    room = objects.room(plan, language=language, accent=accent) if three else None
    if room and "vms" not in {s.id for s in sections}:
        room["sizes"] = False
        for rack in room["racks"]:
            for device in rack["d"]:
                device.pop("vms", None)

    def room_block() -> str:
        note = tr(language, "Jedes Gerät lässt sich anklicken. Die Punkte auf den Kabeln zeigen nur den Verlauf, keinen gemessenen Verkehr.",
                  "Click any device. The dots on the cables only show the path, not measured traffic.",
                  "Haga clic en cualquier equipo. Los puntos en los cables solo muestran el recorrido, no tráfico medido.")
        if room["schematic"]:
            note += " " + tr(language, "Hosts ohne erfasste Rackposition sind schematisch angeordnet.", "Hosts without a recorded rack position are arranged schematically.", "Los hosts sin posición registrada se muestran de forma esquemática.")
        return (
            f'<div class="room only-screen"><button type="button" class="start">{_icon("rack")}<b>{escape(labels["room"])}</b>'
            f'<span>{escape(tr(language, "Drehen, hineinzoomen, Geräte anklicken", "Rotate, zoom in, click devices", "Girar, acercar, hacer clic"))}</span><i>{escape(tr(language, "Rundgang starten", "Start the tour", "Iniciar recorrido"))}</i></button></div>'
            f'<p class="note only-screen">{escape(note)}</p>'
        )

    body, toc = [], []
    for section in sections:
        number, _, title = section.title.partition("  ")
        if not title:
            number, title = "", section.title
        symbol = _icon(CHAPTER_ICONS.get(section.id, "files"))
        toc.append(f'<a href="#{section.id}">{symbol}<span>{escape(title)}</span><small>{escape(number.split()[-1] if number else "")}</small></a>')
        parts = [f'<section class="section section-{section.id}" id="{section.id}"><h2>{symbol}<span>{escape(title)}</span><small>{escape(number)}</small></h2>']
        waiting, drawn = section.id == "umgebung" and room is not None, False
        for block in section.blocks:
            if waiting and drawn and not isinstance(block, ImageBlock):
                parts.append(room_block())
                waiting = False
            drawn = drawn or isinstance(block, ImageBlock)
            if isinstance(block, Heading):
                level = min(6, block.level + 1)
                parts.append(f"<h{level}>{escape(block.text)}</h{level}>")
            elif isinstance(block, Paragraph):
                parts.append(f'<p class="{"note" if isinstance(block, Note) else "prose"}">{escape(block.text)}</p>')
            elif isinstance(block, ImageBlock):
                if isinstance(block, ArtBlock):
                    pairs |= block.art.palette()
                parts.append(_figure(block))
            elif isinstance(block, Table):
                parts.append(_table(block, language, unique))
        if waiting:
            parts.append(room_block())
        parts.append("</section>")
        body.append("".join(parts))

    product = product_title(snapshot)
    logo = logo_png(options.logo_base64)
    picture = map_for_cover(plan, language=language, accent=accent, platform=platform)
    facts = "".join(f"<div><dt>{escape(a)}</dt><dd>{escape(str(b))}</dd></div>" for a, b in cover_lines(snapshot, language))
    search = tr(language, "IP, VM, Host oder Begriff", "IP, VM, host or term", "IP, VM, host o término")
    page = (
        f'<nav class="side" aria-label="{escape(tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice"))}"><header>'
        + (f'<img src="data:image/png;base64,{base64.b64encode(logo).decode("ascii")}" alt="">' if logo else "")
        + f'<b>{escape(m.customer_name)}</b><span>{escape(product)}</span></header>'
        f'<div class="find only-screen">{_icon("search")}<input type="search" placeholder="{escape(search)}" aria-label="{escape(search)}" autocomplete="off" spellcheck="false"></div>'
        f'<button type="button" class="menu">{escape(tr(language, "Kapitel", "Chapters", "Capítulos"))}</button>'
        f'<div class="chapters">{"".join(toc)}</div>'
        f'<div class="tools only-screen"><button type="button" id="theme">{escape(labels["dark"])}</button><button type="button" id="print">{escape(tr(language, "Drucken", "Print", "Imprimir"))}</button></div></nav>'
        f'<div class="hits" hidden></div><main><header class="cover"><div><h1>{escape(m.customer_name)}</h1><p>{escape(product)}</p><dl>{facts}</dl></div>'
        + (picture.svg("dark", standalone=False) if picture else "") + "</header>" + "".join(body)
        + f'<footer class="foot">{escape(tr(language, "Erstellt mit NutaDoc", "Created with NutaDoc", "Creado con NutaDoc"))}</footer></main>'
        '<aside class="drawer" aria-live="polite"></aside>'
        f'<dialog class="zoom"><p></p><div class="ctl"><button type="button" id="out" aria-label="-">−</button><button type="button" id="in" aria-label="+">+</button>'
        f'<button type="button" id="fit">{escape(tr(language, "Einpassen", "Fit", "Ajustar"))}</button><button type="button" id="save">SVG</button><button type="button" id="shut" aria-label="{escape(labels["close"])}">✕</button></div><div class="stage"></div></dialog>'
    )
    icons = {name: _symbol(name) for name in ("cluster", "node", "vm", "network", "prism", "question", "files")}
    # Kept as hidden text, so that the check of a masked copy sees these values as well.
    data = f'<div hidden id="data">{escape(_json({"objects": index, "t": labels, "icons": icons}), quote=False)}</div>'
    scripts = f"<script>{_file('report.js')}</script>"
    if room:
        data += f'<div hidden id="room-data">{escape(_json(room), quote=False)}</div>'
        scripts = f'<script type="text/plain" id="three">{three}{_file("room.js")}</script>' + scripts
    code = "zh-CN" if language == "zh" else "de" if language == "hes" else language
    return (
        f'<!doctype html><html lang="{code}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(product)} {escape(m.customer_name)}</title><style>{_style(pairs, accent, page)}</style></head><body>{page}{data}{scripts}</body></html>"
    )
