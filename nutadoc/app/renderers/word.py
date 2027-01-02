"""Word renderer -- Phase 6 (see docs/phasenplan.md). No customer-supplied document
template was available while building this phase (see docs/phasenplan.md's "Offene
Punkte"); per explicit user decision this renders against a new, clean NutaDoc-own
layout instead (cover page, header/footer, TOC field, custom heading/table styles)
rather than a hand-copied template. The optional `byline` (from
`settings.document_byline`, see app/config.py) is appended to the cover page and
footer -- empty by default, so a stock build never names any company on its own.

TOC and page-number fields are inserted as real Word field codes (the standard
python-docx technique -- python-docx itself cannot compute their values), with
`w:updateFields` set in document settings so Word recalculates them automatically
on open instead of requiring a manual "Update Field" from the customer.
"""

from __future__ import annotations

import base64
import binascii
import io
import uuid
import zipfile

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph
from lxml import etree

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.i18n import tr
from app.renderers.platform import build_sections, product_title
from app.renderers.art.canvas import FONT_DIR, color
from app.renderers.art.cover import NEW_PAGE, cover, logo_png
from app.renderers.pdf import cover_lines, cover_source
from app.renderers.report import Heading, ImageBlock, Note, Table
from app.renderers.report import Paragraph as ReportParagraph

_INK = RGBColor(0x12, 0x15, 0x16)
_MUTED = RGBColor(0x53, 0x5D, 0x61)
_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
_BAND = "22282B"
_LINE = "D3DADC"
_TEXT_FONT = "Sofia Sans"
_HEAD_FONT = "Sofia Sans Condensed"


def _add_field(paragraph: Paragraph, instr_text: str, placeholder: str) -> None:
    """Inserts a real Word field code (TOC, PAGE, ...) -- the standard low-level
    python-docx technique (no high-level API for this exists). `placeholder` is the
    cached result Word shows before the field is first (re-)computed."""
    run = paragraph.add_run()
    r = run._r

    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instr_text
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder_text = OxmlElement("w:t")
    placeholder_text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")

    r.append(begin)
    r.append(instr)
    r.append(separate)
    r.append(placeholder_text)
    r.append(end)


def _set_update_fields_on_open(document: DocumentObject) -> None:
    """Without this, Word shows the fields' cached placeholder text (see
    _add_field) until the customer manually selects "Update Field" -- this makes
    Word recompute TOC/page numbers itself the moment the document is opened."""
    settings = document.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)


def _set_font(style, name: str) -> None:
    """Name the font for every script, otherwise Word keeps the theme font of a heading."""
    style.font.name = name
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in [k for k in fonts.attrib if k.endswith(("Theme", "theme"))]:
        del fonts.attrib[key]
    for key in ("w:ascii", "w:hAnsi", "w:cs"):
        fonts.set(qn(key), name)


def _embed_fonts(document: DocumentObject) -> None:
    """Ship Sofia Sans (SIL OFL) inside the file, so that it looks the same everywhere.

    Word expects embedded fonts with the first 32 bytes combined with the key of the font.
    """
    part = next((rel.target_part for rel in document.part.rels.values() if rel.reltype.endswith("/fontTable")), None)
    if part is None:
        return
    root = parse_xml(part.blob)
    faces = (
        (_TEXT_FONT, "embedRegular", "SofiaSans-Regular.ttf"), (_TEXT_FONT, "embedBold", "SofiaSans-Bold.ttf"),
        (_HEAD_FONT, "embedBold", "SofiaSansCondensed-Bold.ttf"),
    )
    entries: dict[str, object] = {}
    for index, (family, kind, file) in enumerate(faces, 1):
        guid = uuid.uuid5(uuid.NAMESPACE_URL, f"nutadoc/{file}")
        key = bytes(reversed(guid.bytes))
        data = bytearray((FONT_DIR / file).read_bytes())
        for position in range(32):
            data[position] ^= key[position % 16]
        font_part = Part(PackURI(f"/word/fonts/font{index}.odttf"), "application/vnd.openxmlformats-officedocument.obfuscatedFont", bytes(data), part.package)
        relation = part.relate_to(font_part, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font")
        if family not in entries:
            entry = OxmlElement("w:font")
            entry.set(qn("w:name"), family)
            root.append(entry)
            entries[family] = entry
        embedded = OxmlElement("w:" + kind)
        embedded.set(qn("r:id"), relation)
        embedded.set(qn("w:fontKey"), "{" + str(guid).upper() + "}")
        entries[family].append(embedded)
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    settings = document.settings.element
    flag = OxmlElement("w:embedTrueTypeFonts")
    zoom = settings.find(qn("w:zoom"))
    if zoom is not None:
        zoom.addnext(flag)
    else:
        settings.insert(0, flag)


def _setup_styles(
    document: DocumentObject, language: str = "de", layout: str = "standard", accent: str = "1F5FC4"
) -> None:
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    margin = 1.6 if layout == "compact" else 2
    section.top_margin = section.bottom_margin = Cm(margin)
    section.left_margin = section.right_margin = Cm(margin)
    section.header_distance = section.footer_distance = Cm(1)
    compact = layout == "compact"
    normal = document.styles["Normal"]
    _set_font(normal, _TEXT_FONT)
    normal.font.size = Pt(9 if compact else 10)
    normal.font.color.rgb = _INK
    normal.paragraph_format.space_after = Pt(4 if compact else 7)
    normal.paragraph_format.line_spacing = 1.08 if compact else 1.18
    for level, size in ((1, 19), (2, 15), (3, 11.5)):
        style = document.styles[f"Heading {level}"]
        _set_font(style, _HEAD_FONT if level < 3 else _TEXT_FONT)
        style.font.color.rgb = _INK
        style.font.size = Pt(size - 1 if compact else size)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(9 if compact else 14)
        style.paragraph_format.space_after = Pt(4 if compact else 6)
        style.paragraph_format.keep_with_next = True
    if layout != "custom":
        # Chapters open with a graphite band, like in the PDF.
        band = document.styles["Heading 1"]
        band.font.color.rgb = _WHITE
        band.paragraph_format.space_after = Pt(12)
        band.paragraph_format.left_indent = Pt(6)
        properties = band.element.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        for side, width, tone in (("top", "48", _BAND), ("left", "48", accent), ("bottom", "48", _BAND)):
            border = OxmlElement("w:" + side)
            for key, val in (("val", "single"), ("sz", width), ("space", "0"), ("color", tone)):
                border.set(qn("w:" + key), val)
            borders.append(border)
        shade = OxmlElement("w:shd")
        for key, val in (("val", "clear"), ("color", "auto"), ("fill", _BAND)):
            shade.set(qn("w:" + key), val)
        spacing = properties.find(qn("w:spacing"))
        for element in (borders, shade):
            spacing.addprevious(element)
    caption = document.styles["Caption"]
    _set_font(caption, _TEXT_FONT)
    caption.font.size = Pt(8.5)
    caption.font.bold = False
    caption.font.color.rgb = _INK
    caption.paragraph_format.space_before = Pt(3)
    caption.paragraph_format.space_after = Pt(10)
    title = document.styles["Title"]
    _set_font(title, _HEAD_FONT)
    title.font.color.rgb = _INK
    title.font.size = Pt(38 if compact else 44)
    title.font.bold = True
    for border in title.element.xpath(".//w:pBdr"):
        border.getparent().remove(border)
    if language == "zh":
        # Sofia Sans has no Chinese glyphs: set the East Asian font explicitly on all text styles.
        for style_name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3"):
            rpr = document.styles[style_name].element.get_or_add_rPr()
            fonts = rpr.get_or_add_rFonts()
            fonts.set(qn("w:eastAsia"), "Microsoft YaHei")


def _apply_custom_template_styles(document: DocumentObject, template_base64: str | None) -> None:
    """Copy a bounded style subset from a DOCX into a fresh, content-free report."""
    if not template_base64:
        raise ValueError("Für das eigene Word-Layout ist eine DOCX-Datei erforderlich.")
    try:
        raw = base64.b64decode(template_base64, validate=True)
    except binascii.Error as exc:
        raise ValueError("Die Word-Vorlage ist keine gültige DOCX-Datei.") from exc
    if len(raw) > 1_000_000:
        raise ValueError("Die Word-Vorlage darf höchstens 1 MB groß sein.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if (
                len(entries) > 100
                or sum(entry.file_size for entry in entries) > 8_000_000
                or "[Content_Types].xml" not in names
                or "word/document.xml" not in names
                or any(
                    "vbaProject" in name or name.startswith("word/embeddings/")
                    for name in names
                )
            ):
                raise ValueError("Die Word-Vorlage enthält nicht unterstützte Inhalte.")
        source = Document(io.BytesIO(raw))
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("Die Word-Vorlage ist keine gültige DOCX-Datei.") from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Die Word-Vorlage konnte nicht gelesen werden.") from exc

    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3"):
        if name not in source.styles:
            continue
        src, dst = source.styles[name], document.styles[name]
        if src.font.name and len(src.font.name) <= 80:
            dst.font.name = src.font.name
        if src.font.size and 8 <= src.font.size.pt <= 36:
            dst.font.size = src.font.size
        if src.font.color.rgb is not None:
            dst.font.color.rgb = src.font.color.rgb
        if src.font.bold is not None:
            dst.font.bold = src.font.bold
        if src.font.italic is not None:
            dst.font.italic = src.font.italic
    source_section, section = source.sections[0], document.sections[0]
    for side in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        value = getattr(source_section, side)
        if value is not None and 1 <= value.cm <= 3:
            setattr(section, side, value)


def _add_table(
    document: DocumentObject,
    headers: list[str],
    rows: list[list[str]],
    weights: list[float] | None = None,
    *,
    language: str = "de",
    plain: bool = False,
    accent: str = "1F5FC4",
) -> None:
    if not rows:
        document.add_paragraph(
            tr(
                language,
                "Keine Daten. Im Snapshot sind hierzu keine Einträge enthalten.",
                "No data. The snapshot contains no entries for this area.",
                "Sin datos. El snapshot no contiene entradas para esta área.",
            )
        )
        return
    table = document.add_table(rows=1, cols=len(headers))
    table.autofit = False
    weights = weights or [1.0] * len(headers)
    section = document.sections[0]
    usable_width = section.page_width.cm - section.left_margin.cm - section.right_margin.cm - 0.02
    widths = [Cm(usable_width * w / sum(weights)) for w in weights]
    for col, width in zip(table.columns, widths, strict=True):
        col.width = width
    props = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = OxmlElement("w:" + side)
        shown = side in {"bottom", "insideH"}
        for key, val in (("val", "single" if shown else "nil"), ("sz", "4"), ("color", _LINE)):
            border.set(qn("w:" + key), val)
        borders.append(border)
    props.append(borders)
    margins = OxmlElement("w:tblCellMar")
    for side, wide in (("top", "45"), ("left", "0"), ("bottom", "45"), ("right", "110")):
        item = OxmlElement("w:" + side)
        item.set(qn("w:w"), wide)
        item.set(qn("w:type"), "dxa")
        margins.append(item)
    props.append(margins)
    content = rows if plain else [headers, *rows]
    if not plain:
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for index, values in enumerate(content):
        row = table.rows[0] if index == 0 else table.add_row()
        head = index == 0 and not plain
        cant_split = OxmlElement("w:cantSplit")
        row._tr.get_or_add_trPr().insert(0, cant_split)
        for i, cell in enumerate(row.cells):
            cell.width = widths[i]
            cell.text = str(values[i])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            if head:
                line = OxmlElement("w:tcBorders")
                bottom = OxmlElement("w:bottom")
                for key, val in (("val", "single"), ("sz", "10"), ("color", accent)):
                    bottom.set(qn("w:" + key), val)
                line.append(bottom)
                cell._tc.get_or_add_tcPr().append(line)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.05
                # Only keep the header with its first data row, never chain a whole table.
                paragraph.paragraph_format.keep_with_next = head or (len(content) <= 3 and index < len(content) - 1)
                for run in paragraph.runs:
                    run.font.size = Pt(8.5)
                    run.font.bold = head or i == 0
                    run.font.color.rgb = _MUTED if head else _INK
    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(1)
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.line_spacing = Pt(3)


def _behind_text(run, png: bytes, width, height) -> None:
    """Place a picture behind the text of the page, measured from the paper edge."""
    inline = run.add_picture(io.BytesIO(png), width=width, height=height)._inline
    anchor = parse_xml(
        '<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="1" behindDoc="1" locked="0" '
        'layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
        '<wp:positionH relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionH>'
        '<wp:positionV relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionV></wp:anchor>'
    )
    for child in list(inline):
        anchor.append(child)
        if child.tag == qn("wp:extent"):
            anchor.append(OxmlElement("wp:wrapNone"))
    extent = anchor.find(qn("wp:extent"))
    effect = anchor.find(qn("wp:effectExtent"))
    if effect is not None:
        extent.addnext(effect)
    inline.getparent().replace(inline, anchor)


def _add_cover_page(
    document: DocumentObject, snapshot: Snapshot | VmwareSnapshot, *, byline: str, language: str, options: ReportOptions
) -> None:
    """Graphite title page. The picture lies behind real, editable text."""
    meta = snapshot.metadata
    page = document.sections[0]
    art = cover(
        cover_source(snapshot), title=product_title(snapshot), language=language, accent=options.accent_color,
        logo=logo_png(options.logo_base64), text=False,
        platform="vmware" if isinstance(snapshot, VmwareSnapshot) else "nutanix",
    )

    title = document.add_paragraph(style="Title")
    _behind_text(title.add_run(), art.png(1.7, "dark"), page.page_width, page.page_height)
    title.paragraph_format.space_before = Pt(max(0, 150 - page.top_margin.pt))
    title.paragraph_format.space_after = Pt(6)
    title.paragraph_format.line_spacing = 0.95
    name = title.add_run(meta.customer_name)
    name.font.color.rgb = _WHITE
    if len(meta.customer_name) > 26:
        name.font.size = Pt(32)
    subtitle = document.add_paragraph()
    run = subtitle.add_run(product_title(snapshot))
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(0xA7, 0xB1, 0xB5)
    rows = len(meta.customer_name) > 26
    gap = document.add_paragraph()
    gap.paragraph_format.space_after = Pt(0)
    gap.paragraph_format.space_before = Pt(498 - (35 if rows else 0))

    entries = cover_lines(snapshot, language)
    table = document.add_table(rows=2, cols=len(entries))
    for index, (label, value) in enumerate(entries):
        for row, text, size, tone, bold in ((0, label, 8.5, RGBColor(0xA7, 0xB1, 0xB5), False), (1, value, 10.5, _WHITE, True)):
            paragraph = table.cell(row, index).paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            entry = paragraph.add_run(text)
            entry.font.size, entry.font.color.rgb, entry.font.bold = Pt(size), tone, bold
    document.add_paragraph().paragraph_format.space_after = Pt(0)


def _setup_header_footer(
    document: DocumentObject, snapshot: Snapshot | VmwareSnapshot, *, byline: str, language: str
) -> None:
    section = document.sections[0]
    section.different_first_page_header_footer = True
    first = section.first_page_footer.paragraphs[0]
    made = tr(language, "Erstellt mit NutaDoc", "Created with NutaDoc", "Creado con NutaDoc") + (f", {byline}" if byline else "")
    signature = first.add_run(made)
    signature.font.size, signature.font.color.rgb = Pt(8), RGBColor(0x8D, 0x97, 0x9B)

    header_paragraph = section.header.paragraphs[0]
    header_paragraph.text = f"{snapshot.metadata.customer_name} · {product_title(snapshot)}"
    for run in header_paragraph.runs:
        run.font.size, run.font.color.rgb = Pt(8), _MUTED

    footer_paragraph = section.footer.paragraphs[0]
    footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    prefix = f"{byline} · " if byline else ""
    footer_paragraph.add_run(prefix + tr(language, "Seite ", "Page ", "Página "))
    _add_field(footer_paragraph, "PAGE", "1")
    footer_paragraph.add_run(tr(language, " von ", " of ", " de "))
    _add_field(footer_paragraph, "NUMPAGES", "1")
    for run in footer_paragraph.runs:
        run.font.size, run.font.color.rgb = Pt(8), _MUTED


def render_word_style_template(*, language: str = "de") -> bytes:
    """Versioned, editable style sample; its body is never imported into reports."""
    labels = {
        "de": (
            "NutaDoc Word-Vorlage v1",
            "Schrift, Farben und Seitenränder in Word anpassen. "
            "Beim Import übernimmt NutaDoc nur diese Gestaltung.",
        ),
        "en": (
            "NutaDoc Word template v1",
            "Edit fonts, colors and margins in Word. NutaDoc imports only these styles.",
        ),
        "es": (
            "Plantilla Word de NutaDoc v1",
            "Edite fuentes, colores y márgenes en Word. NutaDoc solo importa estos estilos.",
        ),
        "zh": (
            "NutaDoc Word 模板 v1",
            "在 Word 中编辑字体、颜色和页边距。NutaDoc 仅导入这些样式。",
        ),
    }
    title, instructions = labels.get(language, labels["de"])
    document = Document()
    _setup_styles(document, language)
    document.core_properties.title = title
    document.core_properties.identifier = "nutadoc-word-style-v1"
    document.add_paragraph(title, style="Title")
    document.add_paragraph(instructions)
    for level in (1, 2, 3):
        document.add_heading(f"Heading {level}", level=level)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def render_word(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    byline: str = "",
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
    template_base64: str | None = None,
) -> bytes:
    options = options or ReportOptions()
    language = options.language
    document = Document()
    accent = color("accent", options.accent_color)[0][1:].upper()
    _setup_styles(document, language, options.word_layout, accent)
    if options.word_layout == "custom":
        _apply_custom_template_styles(document, template_base64)
    _add_cover_page(document, snapshot, byline=byline, language=language, options=options)
    _setup_header_footer(document, snapshot, byline=byline, language=language)
    document.core_properties.title = f"{product_title(snapshot)} {snapshot.metadata.customer_name}"
    document.core_properties.author = snapshot.metadata.created_by
    sections = build_sections(snapshot, baseline=baseline, options=options)
    toc_title = document.add_paragraph()
    toc_title.paragraph_format.page_break_before = True
    toc_run = toc_title.add_run(tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice"))
    toc_run.font.size = Pt(22)
    toc_run.font.bold = True
    # Cache a readable linked chapter list for viewers that do not update fields.
    # Word may replace it with the complete paginated TOC on field refresh.
    start_run = document.add_paragraph().add_run()._r
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    for node in (begin, instr, separate):
        start_run.append(node)
    for section in sections:
        p = document.add_paragraph()
        p.paragraph_format.space_after = Pt(9)
        link = OxmlElement("w:hyperlink")
        link.set(qn("w:anchor"), "nd_" + section.id.replace("-", "_"))
        run = OxmlElement("w:r")
        label = OxmlElement("w:t")
        label.text = section.title
        run.append(label)
        link.append(run)
        p._p.append(link)
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    document.add_paragraph().add_run()._r.append(end)
    for index, section in enumerate(sections):
        heading = document.add_heading(section.title, level=1)
        heading.paragraph_format.page_break_before = index == 0 or section.id in NEW_PAGE
        bookmark = OxmlElement("w:bookmarkStart")
        bookmark.set(qn("w:id"), str(index))
        bookmark.set(qn("w:name"), "nd_" + section.id.replace("-", "_"))
        bookmark_end = OxmlElement("w:bookmarkEnd")
        bookmark_end.set(qn("w:id"), str(index))
        heading._p.insert(0, bookmark)
        heading._p.append(bookmark_end)
        for block in section.blocks:
            if isinstance(block, Heading):
                document.add_heading(block.text, level=block.level)
            elif isinstance(block, Note):
                note = document.add_paragraph()
                text = note.add_run(block.text)
                text.font.size, text.font.color.rgb = Pt(8), _MUTED
            elif isinstance(block, ReportParagraph):
                for para in block.text.split("\n\n"):
                    document.add_paragraph(para)
            elif isinstance(block, ImageBlock):
                page = document.sections[0]
                max_width = (page.page_width - page.left_margin - page.right_margin) / Cm(1)
                ratio = block.height / max(block.width, 1)
                width = min(max_width, 21.5 / ratio)
                paragraph = document.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.paragraph_format.keep_with_next = True
                paragraph.paragraph_format.space_after = Pt(0)
                picture = paragraph.add_run().add_picture(
                    io.BytesIO(base64.b64decode(block.png_base64)), width=Cm(width), height=Cm(width * ratio),
                )
                picture._inline.docPr.set("descr", block.title)
                caption = document.add_paragraph(style="Caption")
                word = tr(language, "Bild", "Figure", "Figura")
                caption.add_run(word + " ")
                _add_field(caption, f"SEQ {word} \\* ARABIC", str(block.number))
                for run in caption.runs:
                    run.font.bold = True
                    run.font.color.rgb = RGBColor.from_string(accent)
                name = caption.add_run("  " + block.title)
                name.font.bold = True
                if getattr(block, "explain", ""):
                    name.add_break()
                    caption.add_run(block.explain).font.color.rgb = _MUTED
            elif isinstance(block, Table):
                _add_table(
                    document,
                    block.headers,
                    block.rows,
                    block.weights,
                    language=language,
                    plain=block.plain,
                    accent=accent,
                )
    _set_update_fields_on_open(document)
    if options.word_layout != "custom":
        _embed_fonts(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
