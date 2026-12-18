# ruff: noqa: E501
"""Self-contained, printable As Built document and browser preview."""

from html import escape

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.i18n import tr, translate_status
from app.renderers.platform import build_sections, product_title
from app.renderers.report import Heading, ImageBlock, Paragraph, Table

_STYLE = """
*{box-sizing:border-box} body{font:15px/1.6 Calibri,Arial,"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;color:#182432;
background:#e9eef3;margin:0;padding:36px}main{max-width:1180px;margin:auto;background:white;
padding:0 64px 64px;box-shadow:0 5px 40px #18243220}.cover{margin:0 -64px 42px;padding:78px 64px 58px;background:linear-gradient(135deg,#162f44,#294e67);color:white;border-bottom:8px solid #2dd4bf}.cover h1,.cover .subtitle{color:white}.cover .meta{color:#d8e4ec}.cover .eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.16em;color:#7ee9dc}h1{font-size:40px;margin-bottom:8px}
h1,h2,h3,h4{color:#10283b;line-height:1.25}h2{font-size:26px;margin:42px 0 20px;padding-bottom:8px;border-bottom:2px solid #d8e4ec}
h3{font-size:20px;margin-top:28px}h4{font-size:16px;margin-top:24px}
.subtitle{font-size:23px}.meta,.empty{color:#526375}nav{margin:35px 0}nav ol{columns:2;
padding-left:22px}
a{color:#203c56}table{border-collapse:collapse;width:100%;margin:16px 0 24px;table-layout:fixed}
th,td{border:1px solid #d9d9d9;padding:9px 11px;vertical-align:middle;text-align:left;
font-size:13px;overflow-wrap:anywhere;white-space:pre-line}th{background:#203c56;color:white}
tr:nth-child(even) td{background:#f1f5f8}thead{display:table-header-group}
.prose{white-space:pre-wrap}.section{scroll-margin-top:20px}.section-zusammenfassung{background:#f6f9fb;border:1px solid #d8e4ec;border-radius:10px;padding:2px 24px 18px}.section-zusammenfassung h2{margin-top:24px}.section-massnahmen td:nth-child(2){font-weight:700}.section-datenqualitaet td:nth-child(2){font-weight:600}figure{margin:24px 0;padding:14px;border:1px solid #d8e4ec;border-radius:8px;background:#f8fafc}figcaption{font-weight:700;margin-bottom:10px;color:#203c56}
@media(max-width:700px){body{padding:0}main{padding:25px 16px}nav ol{columns:1}th,td{padding:6px;
font-size:11px}.cover{margin:-25px -16px 30px;padding:46px 18px}}
@media print{@page{size:A4;
margin:18mm}body{background:white;
padding:0}main{padding:0;
box-shadow:none;

max-width:none}section{break-before:page}h2,h3,h4{break-after:avoid}tr{break-inside:avoid}a{color:black}}
"""


def render_html(
    snapshot: Snapshot | VmwareSnapshot,
    *,
    baseline: Snapshot | VmwareSnapshot | None = None,
    options: ReportOptions | None = None,
) -> str:
    options = options or ReportOptions()
    language = options.language
    sections = build_sections(snapshot, baseline=baseline, options=options)
    body = []
    for section in sections:
        parts = [
            f'<section class="section section-{section.id}" id="{section.id}"><h2>{escape(section.title)}</h2>'
        ]
        for block in section.blocks:
            if isinstance(block, Heading):
                level = block.level + 1
                parts.append(f"<h{level}>{escape(block.text)}</h{level}>")
            elif isinstance(block, Paragraph):
                parts.append(f'<p class="prose">{escape(block.text)}</p>')
            elif isinstance(block, ImageBlock):
                parts.append(
                    f"<figure><figcaption>{escape(block.title)}</figcaption>"
                    f'<img style="max-width:100%;height:auto" '
                    f'src="data:image/png;base64,{block.png_base64}" '
                    f'alt="{escape(block.title)}"></figure>'
                )
            elif isinstance(block, Table):
                if not block.rows:
                    parts.append(
                        '<p class="empty">'
                        + tr(
                            language,
                            "Keine Daten. Im Snapshot sind hierzu keine Einträge enthalten.",
                            "No data. The snapshot contains no entries for this area.",
                            "Sin datos. El snapshot no contiene entradas para esta área.",
                        )
                        + "</p>"
                    )
                    continue
                weights = block.weights or [1] * len(block.headers)
                cols = "".join(
                    f'<col style="width:{w / sum(weights) * 100:.2f}%">' for w in weights
                )
                head = "".join(f'<th scope="col">{escape(h)}</th>' for h in block.headers)
                rows = "".join(
                    "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
                    for row in block.rows
                )
                parts.append(
                    f"<table><colgroup>{cols}</colgroup><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"
                )
        parts.append("</section>")
        body.append("".join(parts))
    toc = "".join(f'<li><a href="#{s.id}">{escape(s.title)}</a></li>' for s in sections)
    m = snapshot.metadata
    document_status = translate_status(m.document_status, language)
    toc_label = tr(language, "Inhaltsverzeichnis", "Table of contents", "Índice")
    return (
        f'<!doctype html><html lang="{"zh-CN" if language == "zh" else "de" if language == "hes" else language}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{product_title(snapshot)} {escape(m.customer_name)}</title><style>{_STYLE}</style></head>"
        f'<body><main><header class="cover"><p class="eyebrow">NutaDoc · As Built</p>'
        f'<h1>{product_title(snapshot)}</h1><p class="subtitle">{escape(m.customer_name)}</p>'
        f'<p class="meta">{escape(document_status)} · Version {escape(m.document_version)} · '
        f"{m.created_at.date().isoformat()} · {escape(m.created_by)}</p></header>"
        f'<nav aria-label="{toc_label}"><h2>{toc_label}</h2><ol>{toc}</ol></nav>'
        + "".join(body)
        + "</main></body></html>"
    )
