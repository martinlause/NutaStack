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
import zipfile

from docx import Document
from docx.document import Document as DocumentObject
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.i18n import tr, translate_status
from app.renderers.platform import build_sections, product_title
from app.renderers.report import Heading, ImageBlock, Table
from app.renderers.report import Paragraph as ReportParagraph

_BRAND = RGBColor(0, 0, 0)
_BRAND_DARK = RGBColor(0, 0, 0)
_HEADER_FILL = "203C56"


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


def _setup_styles(
    document: DocumentObject, language: str = "de", layout: str = "standard"
) -> None:
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    margin = 1.6 if layout == "compact" else 2
    section.top_margin = section.bottom_margin = Cm(margin)
    section.left_margin = section.right_margin = Cm(margin)
    section.header_distance = section.footer_distance = Cm(1)
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(9 if layout == "compact" else 10)
    normal.paragraph_format.space_after = Pt(4 if layout == "compact" else 7)
    normal.paragraph_format.line_spacing = 1.05 if layout == "compact" else 1.12
    for level, size in ((1, 20), (2, 14), (3, 11)):
        style = document.styles[f"Heading {level}"]
        style.font.color.rgb = _BRAND_DARK
        style.font.size = Pt(size - 1 if layout == "compact" else size)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(10 if layout == "compact" else 15)
        style.paragraph_format.space_after = Pt(4 if layout == "compact" else 7)
        style.paragraph_format.keep_with_next = True
    title = document.styles["Title"]
    title.font.name = "Calibri"
    title.font.color.rgb = _BRAND_DARK
    title.font.size = Pt(28 if layout == "compact" else 32)
    title.font.bold = True
    for border in title.element.xpath(".//w:pBdr"):
        border.getparent().remove(border)
    if language == "zh":
        # Calibri has no Chinese glyphs: set the East Asian font explicitly on all text styles.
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


def _shade_cell(cell: object, color_hex: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), color_hex)
    cell._tc.get_or_add_tcPr().append(shd)  # type: ignore[attr-defined]


def _add_table(
    document: DocumentObject,
    headers: list[str],
    rows: list[list[str]],
    weights: list[float] | None = None,
    *,
    language: str = "de",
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
    table.style = "Table Grid"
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
        for key, val in (("val", "single"), ("sz", "4"), ("color", "D9D9D9")):
            border.set(qn("w:" + key), val)
        borders.append(border)
    props.append(borders)
    margins = OxmlElement("w:tblCellMar")
    for side in ("top", "left", "bottom", "right"):
        item = OxmlElement("w:" + side)
        item.set(qn("w:w"), "75")
        item.set(qn("w:type"), "dxa")
        margins.append(item)
    props.append(margins)
    repeat = OxmlElement("w:tblHeader")
    table.rows[0]._tr.get_or_add_trPr().append(repeat)
    for index, values in enumerate([headers, *rows]):
        row = table.rows[0] if index == 0 else table.add_row()
        for i, cell in enumerate(row.cells):
            cell.width = widths[i]
            cell.text = str(values[i])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            _shade_cell(
                cell, _HEADER_FILL if index == 0 else ("F1F5F8" if index % 2 == 0 else "FFFFFF")
            )
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                paragraph.paragraph_format.space_before = Pt(2)
                paragraph.paragraph_format.line_spacing = 1.05
                # Only keep the header with its first data row, never chain a whole table.
                paragraph.paragraph_format.keep_with_next = (
                    index == 0 or (len(rows) <= 3 and index < len(rows))
                )
                for run in paragraph.runs:
                    run.font.size = Pt(8.7)
                    run.font.bold = index == 0
                    run.font.color.rgb = (
                        RGBColor(255, 255, 255) if index == 0 else RGBColor(0, 0, 0)
                    )
    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(1)
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.line_spacing = Pt(3)


def _add_cover_page(
    document: DocumentObject, snapshot: Snapshot | VmwareSnapshot, *, byline: str, language: str
) -> None:
    meta = snapshot.metadata
    document_status = translate_status(meta.document_status, language)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(85)
    title.add_run(product_title(snapshot))

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle.add_run(meta.customer_name)
    subtitle_run.font.size = Pt(22)
    subtitle_run.font.color.rgb = _BRAND

    document.add_paragraph()

    _add_table(
        document,
        [
            tr(language, "Feld", "Field", "Campo"),
            tr(language, "Wert", "Value", "Valor"),
        ],
        [
            [
                tr(language, "Erstellt am", "Created on", "Creado el"),
                meta.created_at.date().isoformat(),
            ],
            [tr(language, "Erstellt von", "Created by", "Creado por"), meta.created_by],
            [
                (
                    "vCenter-Version"
                    if isinstance(snapshot, VmwareSnapshot)
                    else tr(
                        language,
                        "Prism-Central-Version",
                        "Prism Central version",
                        "Versión de Prism Central",
                    )
                ),
                snapshot.metadata.vcenter_version
                if isinstance(snapshot, VmwareSnapshot)
                else snapshot.metadata.pc_version,
            ],
            [
                tr(language, "Anzahl Cluster", "Number of clusters", "Número de clústeres"),
                str(len(snapshot.clusters)),
            ],
            [
                tr(language, "Dokumentversion", "Document version", "Versión del documento"),
                meta.document_version,
            ],
            ["Status", document_status],
            [tr(language, "Geprüft von", "Reviewed by", "Revisado por"), meta.reviewer or "–"],
            [
                tr(language, "Freigegeben von", "Approved by", "Aprobado por"),
                meta.approved_by or "–",
            ],
            [
                tr(language, "Freigabedatum", "Approval date", "Fecha de aprobación"),
                str(meta.approval_date or "–"),
            ],
            [
                tr(language, "Erstellt mit NutaDoc", "Created with NutaDoc", "Creado con NutaDoc"),
                meta.nutadoc_version or "–",
            ],
        ],
        language=language,
    )

    document.add_paragraph(
        tr(
            language,
            "Konfiguration und Betriebsübergabe der erfassten "
            + ("VMware" if isinstance(snapshot, VmwareSnapshot) else "Nutanix")
            + "-Umgebung.",
            "Configuration and operational handover of the collected "
            + ("VMware" if isinstance(snapshot, VmwareSnapshot) else "Nutanix")
            + " environment.",
            "Configuración y traspaso operativo del entorno "
            + ("VMware" if isinstance(snapshot, VmwareSnapshot) else "Nutanix")
            + " recopilado.",
        )
    )
    document.add_paragraph()
    byline_paragraph = document.add_paragraph()
    byline_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    byline_text = tr(
        language, "Erstellt mit NutaDoc", "Created with NutaDoc", "Creado con NutaDoc"
    ) + (f" -- {byline}" if byline else "")
    byline_run = byline_paragraph.add_run(byline_text)
    byline_run.font.size = Pt(9)
    byline_run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    document.add_page_break()


def _setup_header_footer(
    document: DocumentObject, snapshot: Snapshot | VmwareSnapshot, *, byline: str, language: str
) -> None:
    section = document.sections[0]
    section.different_first_page_header_footer = True  # cover page stays blank

    header_paragraph = section.header.paragraphs[0]
    header_paragraph.text = f"{product_title(snapshot)} · {snapshot.metadata.customer_name}"

    footer_paragraph = section.footer.paragraphs[0]
    footer_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    prefix = f"{byline} · " if byline else ""
    footer_paragraph.add_run(prefix + tr(language, "Seite ", "Page ", "Página "))
    _add_field(footer_paragraph, "PAGE", "1")
    footer_paragraph.add_run(tr(language, " von ", " of ", " de "))
    _add_field(footer_paragraph, "NUMPAGES", "1")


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
    _setup_styles(document, language, options.word_layout)
    if options.word_layout == "custom":
        _apply_custom_template_styles(document, template_base64)
    _add_cover_page(document, snapshot, byline=byline, language=language)
    _setup_header_footer(document, snapshot, byline=byline, language=language)
    document.core_properties.title = f"{product_title(snapshot)} {snapshot.metadata.customer_name}"
    document.core_properties.author = snapshot.metadata.created_by
    sections = build_sections(snapshot, baseline=baseline, options=options)
    toc_title = document.add_paragraph(
        tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice")
    )
    toc_title.add_run().font.size = Pt(24)
    toc_title.runs[0].font.size = Pt(24)
    toc_title.runs[0].font.bold = True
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
        heading.paragraph_format.page_break_before = section.id in {
            "zusammenfassung",
            "umgebung",
            "cluster-steckbriefe",
            "netzwerk",
            "datensicherung",
            "hinweise",
            "hosts",
            "disk-inventar",
            "flow-referenz",
            "begriffe",
            "plattform-firewall",
            "flow",
        }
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
            elif isinstance(block, ReportParagraph):
                for para in block.text.split("\n\n"):
                    document.add_paragraph(para)
            elif isinstance(block, ImageBlock):
                caption = document.add_paragraph(block.title)
                caption.runs[0].bold = True
                caption.paragraph_format.keep_with_next = True
                max_width = 16.5
                ratio = block.height / max(block.width, 1)
                paragraph = document.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.add_run().add_picture(
                    io.BytesIO(base64.b64decode(block.png_base64)),
                    width=Cm(max_width),
                    height=Cm(min(max_width * ratio, 16.5)),
                )
            elif isinstance(block, Table):
                _add_table(
                    document,
                    block.headers,
                    block.rows,
                    block.weights,
                    language=language,
                )
    _set_update_fields_on_open(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
