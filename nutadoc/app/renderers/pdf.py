"""Direct A4 PDF export from the shared, localized report content model."""

from __future__ import annotations

import base64
import io
import re
from functools import lru_cache
from html import escape
from pathlib import Path

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    Image,
    KeepTogether,
    LongTable,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

from app.hardware import ordered_inventory
from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.art.canvas import Canvas as Art
from app.renderers.art.canvas import color
from app.renderers.art.cover import CHAPTER_ICONS, NEW_PAGE, add_logo, cover, logo_png
from app.renderers.art.pdf_fonts import font_for
from app.renderers.i18n import tr, translate_status
from app.renderers.platform import build_sections, product_title
from app.renderers.report import ArtBlock, Heading, ImageBlock, Note, Table
from app.renderers.report import Paragraph as ReportParagraph

MARGIN = 19 * mm
WIDTH = A4[0] - 2 * MARGIN


class _ArtFlowable(Flowable):
    def __init__(self, art: Art, width: float, limit: float):
        super().__init__()
        self.art = art
        k = min(width / art.width, limit / art.height)
        self.width, self.height = art.width * k, art.height * k
        self.hAlign = "CENTER"

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        self.art.draw_pdf(self.canv, 0, 0, self.width)


class _Contents(TableOfContents):
    def __init__(self, kind: str, style: ParagraphStyle):
        super().__init__()
        self.kind = kind
        self.levelStyles = [style]
        self.dotsMinLevel = -1

    def notify(self, kind, stuff):
        if kind == self.kind:
            self.addEntry(*stuff)


class _PdfDocument(BaseDocTemplate):
    chapter = ""

    def beforeDocument(self) -> None:
        self.chapter = ""  # the contents are built in several passes, and the last one left its chapter here

    def afterFlowable(self, flowable) -> None:
        title = getattr(flowable, "_toc_title", None)
        if title is not None:
            key = flowable._toc_key
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(title, key, 0, closed=True)
            self.chapter = title
            self.notify("TOCEntry", (0, _safe(title), self.page, key))
        figure = getattr(flowable, "_figure", None)
        if figure is not None:
            key = f"figure-{figure[0]}"
            self.canv.bookmarkPage(key)
            self.notify("FigureEntry", (0, _safe(f"{figure[0]}  {figure[1]}"), self.page, key))


@lru_cache(maxsize=1)
def fallback_fonts() -> tuple[str, str]:
    """Installed fonts for the rare letters that Sofia Sans does not have."""
    for directory, regular, bold in (
        ("/usr/share/fonts/truetype/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ("/System/Library/Fonts/Supplemental", "Arial.ttf", "Arial Bold.ttf"),
        ("C:/Windows/Fonts", "arial.ttf", "arialbd.ttf"),
        (str(Path(reportlab.__file__).parent / "fonts"), "Vera.ttf", "VeraBd.ttf"),
    ):
        paths = (Path(directory) / regular, Path(directory) / bold)
        if all(path.is_file() for path in paths):
            names = ("NutaDocUnicode", "NutaDocUnicodeBold")
            for name, path in zip(names, paths, strict=True):
                pdfmetrics.registerFont(TTFont(name, str(path)))
            return names
    raise RuntimeError("No usable font found.")


def _safe(text: str, face: str = "regular") -> str:
    """Escape a text and give words with foreign letters a font that has them."""
    parts = []
    for word in re.split(r"(\s+)", str(text)):
        name = font_for(word, face)
        value = escape(word).replace("\n", "<br/>")
        parts.append(value if name.startswith("NutaDoc-") else f'<font name="{name}">{value}</font>')
    return "".join(parts)


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_safe(value, style.fontName.removeprefix("NutaDoc-")), style)


def _chapter_band(title: str, section_id: str, accent: str) -> _ArtFlowable:
    match = re.match(r"(?:(\d+)|(\D+ [A-Z]))  (.*)", title)
    number, name = (match.group(1) or match.group(2), match.group(3)) if match else ("", title)
    c = Art(title, 1000, 96, accent=accent)
    c.rect(0, 8, 1000, 74, "rack", r=10)
    for i, tone in enumerate(("accent", "flow", "api", "llm")):
        c.rect(0, 8 + i * 18.5, 8, 18.5, tone)
    c.icon(CHAPTER_ICONS.get(section_id, "files"), 34, 29, 32, "onslab", 1.6)
    c.text(88, 47, name, 31, "onslab", "condensed", mid=True, width=760, smallest=20)
    c.text(972, 47, number, 31, "#8d979b", "condensed", "end", mid=True, width=150)
    return _ArtFlowable(c, WIDTH, 40 * mm)


def render_pdf(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> bytes:
    options = options or ReportOptions()
    language = options.language
    accent_hex = color("accent", options.accent_color)[0]
    accent, ink, muted, line = (colors.HexColor(v) for v in (accent_hex, "#121516", "#535d61", "#d3dadc"))
    font_for("", "regular")  # registers the faces
    regular, semibold, condensed = "NutaDoc-regular", "NutaDoc-semibold", "NutaDoc-condensed"
    sections = build_sections(snapshot, baseline=baseline, options=options)
    style = lambda name, **kw: ParagraphStyle(name, **{"fontName": regular, "fontSize": 9.5, "leading": 14, "textColor": ink, "splitLongWords": True, **kw})  # noqa: E731
    styles = {
        "contents": style("contents", fontName=condensed, fontSize=24, leading=30, spaceAfter=10),
        2: style("h2", fontName=condensed, fontSize=15, leading=19, spaceBefore=13, spaceAfter=5, keepWithNext=True),
        3: style("h3", fontName=semibold, fontSize=11, leading=15, spaceBefore=9, spaceAfter=4, keepWithNext=True),
        4: style("h4", fontName=semibold, fontSize=9.5, leading=14, spaceBefore=7, spaceAfter=3, keepWithNext=True, textColor=accent),
        "body": style("body", spaceAfter=7),
        "note": style("note", fontSize=8, leading=11, spaceAfter=7, textColor=muted),
        "caption": style("caption", fontSize=8.5, leading=12, spaceBefore=3),
        "cell": style("cell", fontSize=8, leading=10.8),
        "first": style("first", fontName=semibold, fontSize=8, leading=10.8),
        "head": style("head", fontName=semibold, fontSize=7.8, leading=10.5, textColor=muted),
        "toc": style("toc", fontSize=10.5, leading=17.5, rightIndent=14 * mm),
        "figures": style("figures", fontSize=9, leading=14, rightIndent=14 * mm, textColor=muted),
    }
    m = snapshot.metadata
    platform = "vmware" if isinstance(snapshot, VmwareSnapshot) else "nutanix"
    title_page = cover(
        cover_source(snapshot), title=product_title(snapshot), language=language, accent=options.accent_color,
        logo=logo_png(options.logo_base64), platform=platform, lines=cover_lines(snapshot, language),
    )
    figure_word = tr(language, "Bild", "Figure", "Figura")
    has_figures = any(isinstance(b, ImageBlock) for s in sections for b in s.blocks)
    story: list = [
        NextPageTemplate("page"), PageBreak(),
        _paragraph(tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice"), styles["contents"]),
        _Contents("TOCEntry", styles["toc"]),
    ]
    if has_figures:
        story += [
            _paragraph(tr(language, "Bilder", "Figures", "Figuras"), styles[2]),
            _Contents("FigureEntry", styles["figures"]),
        ]
    room = A4[1] - 50 * mm
    for index, section in enumerate(sections):
        story.append(PageBreak() if index == 0 or section.id in NEW_PAGE or section.id.startswith("text-") else CondPageBreak(95 * mm))
        band = _chapter_band(section.title, section.id, options.accent_color)
        band._toc_title = section.title
        band._toc_key = f"section-{index}"
        story += [band, Spacer(1, 3 * mm)]
        for block in section.blocks:
            if isinstance(block, Heading):
                story.append(_paragraph(block.text, styles[min(4, max(2, block.level))]))
            elif isinstance(block, Note):
                story.append(_paragraph(block.text, styles["note"]))
            elif isinstance(block, ReportParagraph):
                for part in block.text.split("\n\n"):
                    story.append(_paragraph(part, styles["body"]))
            elif isinstance(block, ImageBlock):
                explain = getattr(block, "explain", "")
                caption = Paragraph(
                    f'<font name="{semibold}" color="{accent_hex}">{_safe(figure_word, "semibold")} {block.number}</font>&nbsp;&nbsp;'
                    f'<font name="{semibold}">{_safe(block.title, "semibold")}</font>'
                    + (f"<br/>{_safe(explain)}" if explain else ""), styles["caption"],
                )
                if isinstance(block, ArtBlock):
                    picture = _ArtFlowable(block.art, WIDTH, room - 20 * mm)
                else:
                    width = min(WIDTH, block.width * 0.75)
                    height = width * block.height / max(block.width, 1)
                    if height > room - 20 * mm:
                        width, height = width * (room - 20 * mm) / height, room - 20 * mm
                    picture = Image(io.BytesIO(base64.b64decode(block.png_base64)), width, height)
                caption._figure = (block.number, block.title)
                story += [KeepTogether([Spacer(1, 2 * mm), picture, caption]), Spacer(1, 5 * mm)]
            elif isinstance(block, Table):
                if not block.rows:
                    story.append(_paragraph(tr(
                        language,
                        "Keine Daten. Im Snapshot sind hierzu keine Einträge enthalten.",
                        "No data. The snapshot contains no entries for this area.",
                        "Sin datos. El snapshot no contiene entradas para esta área.",
                    ), styles["note"]))
                    continue
                weights = block.weights if len(block.weights) == len(block.headers) else []
                weights = weights or [1.0] * len(block.headers)
                head = [] if block.plain else [[_paragraph(value, styles["head"]) for value in block.headers]]
                cells = head + [
                    [_paragraph(value, styles["first" if i == 0 else "cell"]) for i, value in enumerate(row)]
                    for row in block.rows
                ]
                table = LongTable(
                    cells, colWidths=[WIDTH * weight / sum(weights) for weight in weights],
                    repeatRows=len(head), hAlign="LEFT",
                )
                table.setStyle(TableStyle([
                    *([("LINEBELOW", (0, 0), (-1, 0), 1.1, accent)] if head else []),
                    ("LINEBELOW", (0, len(head)), (-1, -1), 0.4, line),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story += [table, Spacer(1, 4 * mm)]

    def first_page(canvas, doc):
        title_page.draw_pdf(canvas, 0, 0, A4[0], mode="dark")

    def frame(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(muted)
        for x, y, value, draw in (
            (MARGIN, A4[1] - 12 * mm, m.customer_name, canvas.drawString),
            (A4[0] - MARGIN, A4[1] - 12 * mm, product_title(snapshot), canvas.drawRightString),
            (MARGIN, 10.5 * mm, doc.chapter, canvas.drawString),
        ):
            value = value if len(value) < 80 else value[:79] + "…"
            canvas.setFont(font_for(value, "regular"), 8)
            draw(x, y, value)
        canvas.setFont(semibold, 9)
        canvas.setFillColor(ink)
        canvas.drawRightString(A4[0] - MARGIN, 10.5 * mm, str(doc.page))
        for i, tone in enumerate(("accent", "flow", "api", "llm")):
            canvas.setFillColor(colors.HexColor(color(tone, options.accent_color)[0]))
            canvas.rect(A4[0] - 3, A4[1] - (40 + i * 9) * mm, 3, 9 * mm, stroke=0, fill=1)
        canvas.restoreState()

    buffer = io.BytesIO()
    document = _PdfDocument(
        buffer, pagesize=A4, title=f"{product_title(snapshot)} {m.customer_name}", author=m.created_by, invariant=1,
    )
    document.addPageTemplates([
        PageTemplate("cover", [Frame(0, 0, *A4, 0, 0, 0, 0)], onPage=first_page),
        PageTemplate("page", [Frame(MARGIN, 17 * mm, WIDTH, A4[1] - 35 * mm, 0, 0, 0, 0)], onPageEnd=frame),
    ])
    document.multiBuild([Spacer(1, 1), *story])
    return buffer.getvalue()


def cover_source(snapshot):
    """The inventory in the order of the report, in the form the graphics expect."""
    snapshot = ordered_inventory(snapshot)
    if isinstance(snapshot, VmwareSnapshot):
        from app.renderers.art.vmware import as_plan

        return as_plan(snapshot)
    return snapshot


def cover_lines(snapshot, language: str) -> list[tuple[str, str]]:
    m = snapshot.metadata
    return [
        (tr(language, "Stand", "As of", "Fecha"), m.created_at.date().isoformat()),
        (tr(language, "Dokumentversion", "Document version", "Versión del documento"), f"{m.document_version} · {translate_status(m.document_status, language)}"),
        (tr(language, "Erstellt von", "Created by", "Creado por"), m.created_by),
        *([(tr(language, "Projekt", "Project", "Proyecto"), m.project_name)] if getattr(m, "project_name", "") else []),
    ]


def render_summary(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> bytes:
    """One page for readers who want the state and nothing else."""
    options = options or ReportOptions()
    language = options.language
    look = dict(language=language, accent=options.accent_color)
    pictures = {
        s.id: [b.art for b in s.blocks if isinstance(b, ArtBlock)]
        for s in build_sections(snapshot, baseline=baseline, options=options.model_copy(update={"included_sections": []}))
    }
    m = snapshot.metadata
    buffer = io.BytesIO()
    font_for("", "regular")
    pdf = Canvas(buffer, pagesize=A4, pageCompression=1)
    pdf.setTitle(f"{product_title(snapshot)} {m.customer_name}")
    width, height = A4
    head = Art(m.customer_name, 1000, 156, **look)
    head.bleed = True
    head.rect(0, 0, 1000, 156, "#141618")
    for i, tone in enumerate(("accent", "flow", "api", "llm")):
        head.rect(0, i * 39, 16, 39, color(tone, options.accent_color)[1])
    logo = logo_png(options.logo_base64)
    if logo:
        add_logo(head, 950, 34, logo, 200, 64, right=True)
    head.text(66, 78, m.customer_name, 48, "#eef1f1", "condensed", width=620)
    head.text(66, 114, f"{tr(language, 'Lagebericht', 'Status report', 'Informe de estado')} · {product_title(snapshot)} · {m.created_at.date().isoformat()}", 20, "#a7b1b5", width=840)
    y = height - head.draw_pdf(pdf, 0, height - width * 0.156, width) - 7 * mm
    for art in [*pictures.get("zusammenfassung", [])[:1], *pictures.get("umgebung", [])[:1]]:
        wide = min(WIDTH, (y - 16 * mm) / art.height * art.width)
        tall = wide * art.height / art.width
        art.draw_pdf(pdf, (width - wide) / 2, y - tall, wide)
        y -= tall + 6 * mm
    pdf.setFont("NutaDoc-regular", 8)
    pdf.setFillColor(colors.HexColor("#535d61"))
    pdf.drawString((width - WIDTH) / 2, 9 * mm, tr(language, "Details und Datenlücken stehen in der vollständigen Dokumentation.", "See the full document for details and missing data.", "Los detalles y los datos ausentes figuran en el documento completo."))
    pdf.save()
    return buffer.getvalue()
