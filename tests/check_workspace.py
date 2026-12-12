"""Offline cross-product checks. Run with PYTHONPATH=desktop/src:live-source:nutadoc."""
from io import BytesIO
from zipfile import ZipFile
from xml.etree import ElementTree
from app.api.export import ExportRequest, _unpack
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers import render_html, render_word, render_excel, render_pdf
from app.renderers.workspace import change_groups
from nutaflow_desktop.nutapi import build_params

stamp="2026-12-01T10:00:00Z"
metadata=dict(customer_name="Sample Company",created_by="Unit test",created_at=stamp,installation_notes="Sample Company node.example.org 192.0.2.1 2001:db8::23")
source=dict(namespace="vmm",api_version="v4.0",collected_at=stamp)
before=Snapshot(metadata=dict(metadata,pc_version="demo"),vms=[dict(uuid="vm-42",name="node.example.org",vcpus=1,ip_addresses=["192.0.2.1"],source=source)])
after=before.model_copy(deep=True)
after.vms[0].vcpus=3
_,groups=change_groups(before,after,[])
assert groups, "missing diff"
ids=[item["id"] for group in groups for item in group["items"]]
body=ExportRequest(snapshot=after,baseline=before,options={"masked":True,"hidden_changes":ids})
masked,old,options=_unpack(body)
assert masked.vms[0].name in masked.metadata.installation_notes
assert after.vms[0].name=="node.example.org"
def check(data):
    for raw in ("Sample Company","node.example.org","192.0.2.1","2001:db8::23"):
        assert raw.encode() not in data,raw
check(masked.model_dump_json().encode())
report=render_html(masked,baseline=old,options=options)
check(report.encode())
assert "ausgeblendete" in report
for archive in (render_word(masked,baseline=old,options=options,byline=""), render_excel(masked,old)):
    with ZipFile(BytesIO(archive)) as z:
        for entry in z.namelist():
            check(z.read(entry))
            if entry.endswith(".xml"):ElementTree.fromstring(z.read(entry))
pdf=render_pdf(masked,baseline=old,options=options)
assert pdf.startswith(b"%PDF")
check(pdf)
vmw=VmwareSnapshot(metadata=dict(metadata,vcenter_version="8"),collection_errors=[dict(namespace="vms",message="HTTP 403",occurred_at=stamp)])
with ZipFile(BytesIO(render_excel(vmw))) as z:
    assert b"Access denied" in z.read("xl/worksheets/sheet1.xml")
assert build_params(dict(resource="categories",order="key asc",fields=["key"],filters=[dict(field="value",op="eq",value="Test")]))["$filter"]=="value eq 'Test'"
print("Masked copies, diff selection, HTML, Word, PDF, Excel, access status and query parameters OK")
