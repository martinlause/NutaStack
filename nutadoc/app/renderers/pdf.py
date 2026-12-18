"""Direct A4 PDF export from the shared, localized report content model."""

from __future__ import annotations

import base64
import io
from html import escape
from pathlib import Path

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.i18n import tr, translate_status
from app.renderers.platform import build_sections, product_title
from app.renderers.report import Heading, ImageBlock, Table
from app.renderers.report import Paragraph as ReportParagraph

_DARK = colors.HexColor("#203C56")
_LIGHT = colors.HexColor("#F1F5F8")


class _PdfDocument(SimpleDocTemplate):
    def afterFlowable(self, flowable) -> None:
        title = getattr(flowable, "_toc_title", None)
        if title is not None:
            key = flowable._toc_key
            self.canv.bookmarkPage(key)
            self.notify("TOCEntry", (0, title, self.page, key))


def _fonts(language: str) -> tuple[str, str]:
    if language == "zh":
        if "STSong-Light" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        return "STSong-Light", "STSong-Light"
    # Vera lacks Cyrillic and Greek. Use installed Unicode fonts without redistributing them.
    for directory, regular, bold in (
        ("/usr/share/fonts/truetype/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ("/System/Library/Fonts/Supplemental", "Arial.ttf", "Arial Bold.ttf"),
        ("C:/Windows/Fonts", "arial.ttf", "arialbd.ttf"),
    ):
        paths = (Path(directory) / regular, Path(directory) / bold)
        if all(path.is_file() for path in paths):
            names = ("NutaDocUnicode", "NutaDocUnicodeBold")
            for name, path in zip(names, paths):
                if name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(name, str(path)))
            return names
    font_dir = Path(reportlab.__file__).parent / "fonts"
    if "NutaDocVera" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NutaDocVera", str(font_dir / "Vera.ttf")))
        pdfmetrics.registerFont(TTFont("NutaDocVeraBold", str(font_dir / "VeraBd.ttf")))
    return "NutaDocVera", "NutaDocVeraBold"


def _paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def render_pdf(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> bytes:
    options = options or ReportOptions()
    language = options.language
    regular, bold = _fonts(language)
    sections = build_sections(snapshot, baseline=baseline, options=options)
    styles = {
        "title": ParagraphStyle(
            "NutaDocTitle", fontName=bold, fontSize=26, leading=34, alignment=TA_CENTER,
            textColor=_DARK, spaceAfter=20,
        ),
        "subtitle": ParagraphStyle(
            "NutaDocSubtitle", fontName=regular, fontSize=15, leading=22,
            alignment=TA_CENTER, spaceAfter=20,
        ),
        "section": ParagraphStyle(
            "NutaDocSection", fontName=bold, fontSize=17, leading=23, textColor=_DARK,
            spaceAfter=13, keepWithNext=True,
        ),
        "heading": ParagraphStyle(
            "NutaDocHeading", fontName=bold, fontSize=12, leading=17, textColor=_DARK,
            spaceBefore=12, spaceAfter=7, keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "NutaDocBody", fontName=regular, fontSize=9, leading=13, spaceAfter=8,
            alignment=TA_LEFT, splitLongWords=True,
        ),
        "cell": ParagraphStyle(
            "NutaDocCell", fontName=regular, fontSize=7.5, leading=10,
            splitLongWords=True,
        ),
        "cell_header": ParagraphStyle(
            "NutaDocCellHeader", fontName=bold, fontSize=7.5, leading=10,
            textColor=colors.white, splitLongWords=True,
        ),
    }
    m = snapshot.metadata
    toc = tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice")
    separator = " / " if language == "zh" else " · "
    contents = TableOfContents()
    contents.levelStyles = [ParagraphStyle(
        "NutaDocTocEntry", fontName=regular, fontSize=9, leading=14,
        leftIndent=0, firstLineIndent=0, rightIndent=18 * mm,
    )]
    contents.dotsMinLevel = 0
    story: list = [
        Spacer(1, 45 * mm),
        _paragraph(product_title(snapshot), styles["title"]),
        _paragraph(m.customer_name, styles["subtitle"]),
        _paragraph(
            separator.join(
                (
                    translate_status(m.document_status, language),
                    m.document_version,
                    m.created_at.date().isoformat(),
                    m.created_by,
                )
            ),
            styles["subtitle"],
        ),
        PageBreak(),
        _paragraph(toc, styles["section"]),
        contents,
    ]
    available_width = A4[0] - 36 * mm
    for index, section in enumerate(sections):
        story.append(PageBreak())
        heading = _paragraph(section.title, styles["section"])
        heading._toc_title = section.title
        heading._toc_key = f"section-{index}"
        story.append(heading)
        for block in section.blocks:
            if isinstance(block, Heading):
                story.append(_paragraph(block.text, styles["heading"]))
            elif isinstance(block, ReportParagraph):
                for part in block.text.split("\n\n"):
                    story.append(_paragraph(part, styles["body"]))
            elif isinstance(block, ImageBlock):
                story.append(_paragraph(block.title, styles["heading"]))
                width = min(available_width, block.width * 0.75)
                height = width * block.height / max(block.width, 1)
                if height > 220 * mm:
                    height = 220 * mm
                    width = height * block.width / max(block.height, 1)
                image = Image(io.BytesIO(base64.b64decode(block.png_base64)), width, height)
                image.hAlign = "CENTER"
                story.extend((image, Spacer(1, 5 * mm)))
            elif isinstance(block, Table):
                if not block.rows:
                    story.append(
                        _paragraph(
                            tr(
                                language,
                                "Keine Daten. Im Snapshot sind hierzu keine Einträge enthalten.",
                                "No data. The snapshot contains no entries for this area.",
                                "Sin datos. El snapshot no contiene entradas para esta área.",
                            ),
                            styles["body"],
                        )
                    )
                    continue
                weights = block.weights if len(block.weights) == len(block.headers) else []
                weights = weights or [1.0] * len(block.headers)
                widths = [available_width * weight / sum(weights) for weight in weights]
                cells = [
                    [_paragraph(value, styles["cell_header"]) for value in block.headers],
                    *[
                        [_paragraph(value, styles["cell"]) for value in row]
                        for row in block.rows
                    ],
                ]
                table = LongTable(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
                table.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), _DARK),
                            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _LIGHT]),
                            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D9D9D9")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                            ("TOPPADDING", (0, 0), (-1, -1), 5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ]
                    )
                )
                story.extend((table, Spacer(1, 5 * mm)))

    buffer = io.BytesIO()
    document = _PdfDocument(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"{product_title(snapshot)} {m.customer_name}", author=m.created_by,
        invariant=1,
    )

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, str(doc.page))
        canvas.restoreState()

    document.multiBuild(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
