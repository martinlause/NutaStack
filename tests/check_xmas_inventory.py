"""Regression test for the Christmas hardware inventory, using synthetic Prism data."""
from io import BytesIO
from zipfile import ZipFile
from subprocess import check_output
from app.collectors.clustermgmt import _host_from_v4, _apply_host_hardware
from app.models.snapshot import Snapshot, SourceInfo
from app.renderers.workspace import masked_copies
from app.renderers.markdown import render_markdown
from app.renderers.html import render_html
from app.renderers.excel import render_excel
from app.renderers.word import render_word
from app.renderers.pdf import render_pdf
from app.renderers.report import build_report, Table
from app.hardware import model_vendor

src=SourceInfo(namespace="clustermgmt",api_version="v4",collected_at="2026-12-18T07:00:00Z")
hosts=[]
for n in ("10","09","2","07","08"):
    name="ntnx"+n
    data=dict(extId=name,hostName=name,blockSerial="BlockXYZ"+n)
    if n=="10":
        data.update(manufacturer="VendorABC",blockModel="NX-8170-G9",nodeSerial="NodeXYZ10")
    if n=="07":
        data.update(blockModel="NX-8170-G9")
    h=_host_from_v4(data,source=src)
    # Tables without a single value are left out of the report, so every host reports some.
    h.cpu_model,h.bios_version="DemoCPU","DemoBIOS"
    hosts.append(_apply_host_hardware(h,{"ntnx2":{"system_manufacturer":"VendorPE","node_serial":"NodeXYZ2"}}))
assert hosts[0].hardware_vendor=="VendorABC" and not model_vendor(hosts[0])
assert model_vendor(hosts[3])=="Nutanix" and not model_vendor(hosts[1])
s=Snapshot(metadata=dict(customer_name="Demo",created_by="Test",created_at=src.collected_at,pc_version="demo"),clusters=[dict(uuid="c1",name="DemoCluster",source=src,hosts=hosts)])
expected=["ntnx2","ntnx07","ntnx08","ntnx09","ntnx10"]
seen=0
for section in build_report(s):
    for table in section.blocks:
        if isinstance(table,Table) and table.headers[0]=="Host" and len(table.rows)==5:
            assert [r[0] for r in table.rows]==expected,table.headers
            seen+=1
assert seen>=3
def read_zip(binary,name):
    with ZipFile(BytesIO(binary)) as z:
        return z.read(name).decode()
excel=ZipFile(BytesIO(render_excel(s)))
sheet=next(excel.read(n).decode() for n in excel.namelist() if n.startswith('xl/worksheets/sheet') and b'VendorABC' in excel.read(n))
for typ,content in [('XLSX',sheet),('HTML',render_html(s)),('MD',render_markdown(s)),('DOCX',read_zip(render_word(s),'word/document.xml')),('PDF',check_output(['pdftotext','-layout','-','-'],input=render_pdf(s)).decode())]:
    assert all(v in content for v in ['VendorPE','VendorABC','NodeXYZ2','BlockXYZ10']),typ
    assert [content.index(h) for h in expected]==sorted(content.index(h) for h in expected),typ
    print(typ,'OK')
assert s.clusters[0].hosts[0].name=="ntnx10"
masked=masked_copies(s)[0].model_dump_json()
assert not any(x in masked for x in ('NodeXYZ','BlockXYZ','ntnx10'))
print("Masked OK",seen)

for vendor, models in {
    "HPE": ["HPE ProLiant DX360 Gen11", "ProLiant DL380 Gen10", "DX380 Gen10", "DX-360", "HP ProLiant DL360"],
    "Dell": ["PowerEdge R760", "Dell EMC XC Core", "XC740xd-12C", "XC-740xd", "XC Core 660", "XC660"],
    "Lenovo": ["ThinkAgile HX650 V3", "ThinkSystem SR650 V3", "HX7520", "HX-650", "Lenovo HX"],
    "Nutanix": ["NX-3155G-G7"],
    None: ["UseLayout", "Unknown", "R760", "XC-test", "HX", "DX", "SR650", "DL380"],
}.items():
    for model in models:
        host = _host_from_v4({"extId":"h", "blockModel":model.lower()}, source=src)
        assert model_vendor(host) == vendor, model
        assert model_vendor(host.model_copy(update={"hardware_vendor":"Other"})) is None
        fallback = _host_from_v4({"extId":"h", "blockModel":"UseLayout"}, source=src)
        fallback = _apply_host_hardware(fallback, {"h":{"block_model_name":model}}, source=src)
        assert model_vendor(fallback) == vendor, model
print("OEM matrix OK")
