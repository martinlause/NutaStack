"""Generate reproducible local NutaDoc visual fixtures and exercise report exports."""

from app.models import snapshot as m
from app.renderers.schematics import architecture_pages, network_pages
from app.renderers.storage_diagram import render_storage_overviews
from app.renderers.pdf import render_pdf
from app.renderers.html import render_html
from app.renderers.word import render_word
from pathlib import Path
from base64 import b64decode
from PIL import Image
from io import BytesIO
from zipfile import ZipFile

src = m.SourceInfo(namespace="networking", api_version="v4.0", collected_at="2026-12-17T08:30:00Z")
snap = m.Snapshot(
    metadata=m.SnapshotMetadata(
        customer_name="NutaDoc Demo", created_at=src.collected_at, created_by="Demo", pc_version="2026.1"
    ),
    prism_centrals=[m.PrismCentral(source=src, name="PC-NORTH-01", uuid="pc", ip_addresses=["192.0.2.10"])],
)
v = m.VirtualSwitch(source=src, uuid="vs", name="vs0  /  Production", bond_mode="balance-tcp · LACP")
snap.networking.virtual_switches.append(v)
for i, site in enumerate(["Bremen", "Hamburg"]):
    c = m.Cluster(
        source=src,
        uuid=site,
        name=site + "  /  AHV-0" + str(i + 1),
        virtual_ip=f"192.0.2.{20 + i}",
        redundancy_factor=2,
        aos_version="7.6",
        data_protection=m.DataProtection.model_construct(),
    )
    snap.clusters.append(c)
    for j, net in enumerate(["Management", "Production", "Backup"]):
        name = f"{site[:3].upper()}-AHV-0{j + 1}"
        h = m.Host(
            source=src,
            uuid=name,
            name=name,
            disks=[m.Disk(source=src, uuid=f"{name}-{d}", storage_pool_uuid=site) for d in range(8)],
        )
        c.hosts.append(h)
        v.host_uplinks.append(m.VirtualSwitchHostUplinks(cluster_uuid=site, host_uuid=name, uplinks=["eth2", "eth3"]))
        vlan = 100 + 10 * i + j
        snap.networking.subnets.append(
            m.Subnet(
                source=src, name=net, uuid=str(vlan), vlan_id=vlan, cluster_uuid=site, ip_prefix=f"10.{vlan}.0.0/24"
            )
        )
    c.storage_pools.append(
        m.StoragePool(
            source=src,
            name=site + "  /  NVMe Pool",
            uuid=site,
            capacity_bytes=120 << 40,
            used_bytes=78 << 40,
            disk_count=24,
        )
    )
    for j, cn in enumerate(["Infrastructure", "Business Apps", "VDI", "Database", "Archive"]):
        c.storage_containers.append(
            m.StorageContainer(
                source=src,
                name=cn,
                uuid=site + cn,
                storage_pool_uuid=site,
                replication_factor=2,
                capacity_bytes=(8 + j * 4) << 40,
            )
        )
out = Path("../schematic-preview")
out.mkdir(exist_ok=True)
pages = [*architecture_pages(snap), *network_pages(snap), *render_storage_overviews(snap)]
for p, name in zip(pages, ["Umgebung", "Subnetze", "Netzwerk", "Storage", "Storage-2"], strict=True):
    img = Image.open(BytesIO(b64decode(p.png_base64)))
    img.resize((1200, img.height // 2), Image.Resampling.LANCZOS).save(out / (name + ".png"))
html = render_html(snap)
doc = ZipFile(BytesIO(render_word(snap)))
media = [doc.read(f) for f in doc.namelist() if f.startswith("word/media/")]
for p in pages:
    assert p.png_base64 in html and b64decode(p.png_base64) in media
pdf = render_pdf(snap)
assert pdf.count(b"/Subtype /Image") >= len(pages)
print("OK", len(pages), len(pdf))
snap.clusters *= 3
assert len(list(architecture_pages(snap))) == 2
snap.clusters = snap.clusters[:1]
snap.clusters[0].storage_containers += [c.model_copy() for c in snap.clusters[0].storage_containers]
snap.clusters[0].storage_containers[-1].storage_pool_uuid = None
assert len(render_storage_overviews(snap)) == 3
v.host_uplinks *= 3
assert len(list(network_pages(snap))) == 3
