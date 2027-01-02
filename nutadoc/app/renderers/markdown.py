"""As Built Markdown export using the same report as Word and HTML."""

import base64

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.i18n import tr, translate_status
from app.renderers.platform import build_sections, product_title
from app.renderers.report import ArtBlock, Heading, ImageBlock, Note, Paragraph, Table


def _cell(v: str) -> str:
    return (
        str(v)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "\\|")
        .replace("\r", "")
        .replace("\n", "<br>")
    )


def render_markdown(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> str:
    options = options or ReportOptions()
    language = options.language
    m = snapshot.metadata
    sections = build_sections(snapshot, baseline=baseline, options=options)
    document_status = translate_status(m.document_status, language)
    lines = [
        "# "
        + tr(language, "Kundendokumentation", "Customer documentation", "Documentación del cliente")
        + f": {m.customer_name}",
        "",
        product_title(snapshot),
        f"{document_status} · Version {m.document_version} · "
        f"{m.created_at.date().isoformat()} · {m.created_by}",
        "",
        "## " + tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice"),
        "",
    ]
    lines += [f"- {s.title}" for s in sections]
    for section in sections:
        lines += ["", f"## {section.title}", ""]
        for block in section.blocks:
            if isinstance(block, Heading):
                lines += ["#" * (block.level + 1) + " " + block.text, ""]
            elif isinstance(block, Note):
                lines += [f"_{block.text}_", ""]
            elif isinstance(block, Paragraph):
                lines += [block.text, ""]
            elif isinstance(block, ImageBlock):
                data = base64.b64encode(block.art.png(1.3)).decode("ascii") if isinstance(block, ArtBlock) else block.png_base64
                word = tr(language, "Bild", "Figure", "Figura")
                lines += [f"![{block.title}](data:image/png;base64,{data})", "", f"**{word} {block.number}: {block.title}** {getattr(block, 'explain', '')}".rstrip(), ""]
            elif isinstance(block, Table):
                if not block.rows:
                    lines += [
                        "_"
                        + tr(
                            language,
                            "Keine Daten. Im Snapshot sind hierzu keine Einträge enthalten.",
                            "No data. The snapshot contains no entries for this area.",
                            "Sin datos. El snapshot no contiene entradas para esta área.",
                        )
                        + "_",
                        "",
                    ]
                    continue
                lines += [
                    "| " + " | ".join(_cell(h) for h in block.headers) + " |",
                    "| " + " | ".join("---" for _ in block.headers) + " |",
                ]
                lines += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in block.rows]
                lines.append("")
    return "\n".join(lines)
