"""Graphics and documents from the fictitious demo data. Run with PYTHONPATH=nutadoc:tests."""
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from app.demo.nutanix import base, snap
from app.demo.vmware import vmware, vmware_base
from app.models.report import ReportOptions
from app.renderers import render_html, render_pdf, render_summary, render_word
from app.renderers.art import objects, plans
from app.renderers.art.cover import logo_png
from app.renderers.handover import package
from app.renderers.pdf import cover_source
from app.renderers.platform import build_sections
from app.renderers.report import ArtBlock, ImageBlock
from PIL import Image
import base64

ICON_BYTES = BytesIO()
Image.new("RGB", (300, 90), "#aa2222").save(ICON_BYTES, format="PNG")
LOGO = "data:image/png;base64," + base64.b64encode(ICON_BYTES.getvalue()).decode()

for title, data, old, least in (("Nutanix", snap, base, 14), ("VMware", vmware, vmware_base, 8)):
    options = ReportOptions(accent_color="#aa2222", logo_base64=LOGO)
    sections = build_sections(data, baseline=old, options=options)
    figures = [b for s in sections for b in s.blocks if isinstance(b, ImageBlock)]
    assert len(figures) >= least, (title, len(figures))
    assert [b.number for b in figures] == list(range(1, len(figures) + 1))
    for block in figures:
        if not isinstance(block, ArtBlock):
            continue
        for mode in ("light", "dark", "theme"):
            root = ElementTree.fromstring(block.art.svg(mode))
        box = [float(v) for v in root.attrib["viewBox"].split()]
        for node in root.iter("{http://www.w3.org/2000/svg}text"):
            x, y = float(node.attrib["x"]), float(node.attrib["y"])
            assert box[0] - 1 <= x <= box[2] + 1 and box[1] <= y <= box[3], (block.title, node.text, x, y)
    plan = cover_source(data)
    html = render_html(data, baseline=old, options=options)
    assert html.count('<div class="art">') == len(figures)
    assert "https://" not in html.split('id="three"')[0].replace("http://www.w3.org/2000/svg", "")
    room = objects.room(plan)
    hosts = {h.uuid for c in plan.clusters for h in c.hosts}
    assert {d["ref"] for r in room["racks"] for d in r["d"] if d.get("ref")} == {f"host:{u}" for u in hosts}
    index = objects.index(plan, {"vms", "netzwerk", "hosts"})
    for entry in index.values():
        for _, refs in entry["l"]:
            assert all(ref in index for ref in refs), entry
    # What is not part of the document must not hide in its search data.
    short = render_html(data, options=ReportOptions(included_sections=[]))
    assert data.vms[0].name not in short and data.vms[0].ip_addresses[0] not in short
    drawing = ElementTree.fromstring(plans.drawio(plans.collect(data, baseline=old, options=options)))
    assert len(drawing) >= 3
    for page in drawing:
        cells = {c.attrib["id"]: c.attrib for c in page.iter("mxCell")}
        for cell in cells.values():
            assert all(cell[k] in cells for k in ("source", "target", "parent") if k in cell)
    for binary in (render_pdf(data, baseline=old, options=options), render_summary(data, options=options)):
        assert binary.startswith(b"%PDF")
    with ZipFile(BytesIO(render_word(data, baseline=old, options=options))) as z:
        pictures = [n for n in z.namelist() if n.startswith("word/media/")]
        assert len(pictures) > len(figures), pictures
    print(title, len(figures), "figures OK")

with ZipFile(BytesIO(package(snap, base, ReportOptions()))) as z:
    names = z.namelist()
    assert {"Summary.pdf", "Plans.drawio", "As-Built.html"} <= set(names) and sum(n.endswith(".svg") for n in names) >= 14
for wrong in ("data:image/svg+xml;base64,PHN2Zy8+", "%%%", base64.b64encode(b"x" * 1_000_001).decode()):
    try:
        logo_png(wrong)
    except ValueError:
        continue
    raise AssertionError("bad logo accepted")
print("Handover and logo OK")

# The example in the program: every chapter has content, and no date is left behind.
import re
from datetime import date

from fastapi.testclient import TestClient

from app.demo import load
from app.main import app

SECTIONS = {
    "nutanix": {name for name in re.findall(r'^  \["([a-z-]+)"', open("nutadoc/app/static/app.js", encoding="utf-8").read().split("NUTANIX_SECTION_OPTIONS = [")[1].split("\n];")[0], re.M)},
    "vmware": set(),
}
with TestClient(app) as client:
    for platform, wanted in SECTIONS.items():
        answer = client.get(f"/api/demo/{platform}")
        assert answer.status_code == 200, answer.text
        body = answer.json()
        sent = {"snapshot": body["snapshot"], "baseline": body["baseline"], "options": {"included_sections": ["lizenzen"]}}
        page = client.post("/api/export/html", json=sent)
        assert page.status_code == 200, page.text[:300]
        assert "sind erfunden" in page.text, "own texts belong to the document whatever chapters were chosen"
        present = {s.id for s in build_sections(load(platform)[0], baseline=load(platform)[1], options=ReportOptions())}
        assert wanted <= present, wanted - present
        for name in ("free_text_blocks", "collection_runs", "licenses", "vms", "clusters"):
            assert body["snapshot"][name], (platform, name)
    assert client.get("/api/demo/other").status_code == 422
later, before = load("nutanix", date(2029, 6, 1))
assert later.metadata.created_at.date() == date(2029, 6, 1) and before.metadata.created_at < later.metadata.created_at
assert later.metadata.action_tracking and not later.collection_errors
empty = [name for name in type(later).model_fields if not getattr(later, name)]
assert empty == ["audit", "collection_errors"], empty
print("Demo document OK")

# An anonymous copy names nobody, also in texts that people wrote in another spelling.
from app.renderers.workspace import masked_copies

for platform in SECTIONS:
    now, before = load(platform)
    now.metadata.site = "RZ Süd, Raum 7"
    now.metadata.operational_notes = "Die Musterwerke AG betreibt rz-sued. Rückfragen: +49 170 1234567, freigegeben von K. Muster."
    now.metadata.customer_name = "Musterwerke AG"
    hidden, old = masked_copies(now, before)
    page = render_html(hidden, baseline=old, options=ReportOptions(masked=True))
    for word in ("Musterwerke", "J. Beispiel", "K. Muster", "Team Plattform", "RZ Nord", "RZ-NORD", "RZ Süd", "rz-sued", "RZ-SUED", "170 1234567", "svc-backup"):
        assert word.casefold() not in page.casefold(), (platform, word)
    assert "2027" in page and "Zusammenfassung" in page
print("Anonymous copies OK")
