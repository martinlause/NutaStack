"""Dependency-free, styled XLSX inventory export for Nutanix and VMware snapshots."""
# ruff: noqa: E501

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterable
from typing import Any
from xml.sax.saxutils import escape

from app.models.any_snapshot import AnySnapshot
from app.models.snapshot import Snapshot
from app.renderers.infrastructure import inventory_tables


def _value(value: Any) -> Any:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict):
        return "; ".join(f"{k}={v}" for k, v in value.items())
    return value


def _row(data: Any, **extra: Any) -> dict[str, Any]:
    raw = data.model_dump(mode="json") if hasattr(data, "model_dump") else dict(data)
    raw.pop("source", None)
    return {**extra, **{k: _value(v) for k, v in raw.items() if not isinstance(v, (dict, list))}}


def _sheet(name: str, rows: Iterable[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    return name[:31], list(rows)


def _nutanix(s: Snapshot) -> list[tuple[str, list[dict[str, Any]]]]:
    clusters = {c.uuid: c.name for c in s.clusters}

    def vm_row(vm: Any) -> dict[str, Any]:
        total = vm.disk_capacity_bytes
        return _row(
            vm,
            cluster=clusters.get(vm.cluster_uuid or "", ""),
            allocated_disk_bytes=total,
            allocated_disk_gib=round(total / 1024**3, 2) if total is not None else None,
        )

    sheets = [
        _sheet(
            "Summary",
            [
                {"Metric": "Customer", "Value": s.metadata.customer_name},
                {"Metric": "Collected", "Value": str(s.metadata.created_at)},
                {"Metric": "Prism Central", "Value": s.metadata.pc_version},
                {"Metric": "Clusters", "Value": len(s.clusters)},
                {"Metric": "Hosts", "Value": sum(len(c.hosts) for c in s.clusters)},
                {"Metric": "VMs", "Value": len(s.vms)},
                {"Metric": "Subnets", "Value": len(s.networking.subnets)},
                {"Metric": "Audit log entries", "Value": len(s.operational_logs)},
                {"Metric": "Collection errors", "Value": len(s.collection_errors)},
            ],
        ),
        _sheet("Clusters", (_row(c) for c in s.clusters)),
        _sheet(
            "Hosts",
            (_row(h, cluster=c.name, cluster_uuid=c.uuid) for c in s.clusters for h in c.hosts),
        ),
        _sheet(
            "Disks",
            (
                _row(d, cluster=c.name, host=h.name, host_uuid=h.uuid)
                for c in s.clusters
                for h in c.hosts
                for d in h.disks
            ),
        ),
        _sheet(
            "CVMs",
            (_row(v, cluster=c.name, cluster_uuid=c.uuid) for c in s.clusters for v in c.cvms),
        ),
        _sheet(
            "Storage Pools",
            (
                _row(p, cluster=c.name, cluster_uuid=c.uuid)
                for c in s.clusters
                for p in c.storage_pools
            ),
        ),
        _sheet(
            "Containers",
            (
                _row(x, cluster=c.name, cluster_uuid=c.uuid)
                for c in s.clusters
                for x in c.storage_containers
            ),
        ),
        _sheet("VMs", (vm_row(v) for v in s.vms)),
        _sheet(
            "VM Disks",
            (
                _row(
                    disk,
                    cluster=clusters.get(vm.cluster_uuid or "", ""),
                    vm=vm.name,
                    vm_uuid=vm.uuid,
                    disk_number=position + 1,
                    allocated_gib=(
                        round(disk.allocated_bytes / 1024**3, 2)
                        if disk.allocated_bytes is not None
                        else None
                    ),
                )
                for vm in s.vms
                for position, disk in enumerate(vm.disks)
            ),
        ),
        _sheet(
            "VM Networks",
            (
                {
                    "vm": v.name,
                    "vm_uuid": v.uuid,
                    "mac": mac,
                    "subnet_uuid": v.subnet_uuids[i] if i < len(v.subnet_uuids) else "",
                    "ip_addresses": ", ".join(v.ip_addresses),
                }
                for v in s.vms
                for i, mac in enumerate(v.mac_addresses)
            ),
        ),
        _sheet("Subnets", (_row(x) for x in s.networking.subnets)),
        _sheet("Virtual Switches", (_row(x) for x in s.networking.virtual_switches)),
        _sheet("VPCs", (_row(x) for x in s.networking.vpcs)),
        _sheet("Prism Central", (_row(x) for x in s.prism_centrals)),
        _sheet("Images", (_row(x) for x in s.images)),
        _sheet("Software", (_row(x) for x in s.software_inventory)),
        _sheet("Licenses", (_row(x) for x in s.licenses)),
        _sheet("Security Policies", (_row(x) for x in s.security_policies)),
        _sheet(
            "Security Rules",
            (
                _row(r, policy=p.name, policy_uuid=p.uuid)
                for p in s.security_policies
                for r in p.rules
            ),
        ),
        _sheet(
            "Protection",
            (
                {"cluster": c.name, "type": "domain", **_row(x)}
                for c in s.clusters
                for x in (c.data_protection.protection_domains if c.data_protection else [])
            ),
        ),
        _sheet("File Servers", (_row(x) for x in s.file_servers)),
        _sheet(
            "File Shares",
            (_row(sh, file_server=fs.name) for fs in s.file_servers for sh in fs.shares),
        ),
        _sheet(
            "Local Accounts",
            (_row(x) for x in (s.authentication.local_accounts if s.authentication else [])),
        ),
        _sheet("Operational Logs", (_row(x) for x in s.operational_logs)),
        _sheet("Audit Coverage", (_row(x) for x in (s.audit.coverage if s.audit else []))),
        _sheet("Collection Errors", (_row(x) for x in s.collection_errors)),
    ]
    sheets.extend(_sheet(title, rows) for _, _, title, rows in inventory_tables(s) if rows)
    return sheets


def _vmware(s: AnySnapshot) -> list[tuple[str, list[dict[str, Any]]]]:
    hosts = {h.id: h.name for h in s.hosts}
    networks = {n.id: n.name for n in s.networks}
    return [
        _sheet(
            "Summary",
            [
                {"Metric": "Customer", "Value": s.metadata.customer_name},
                {"Metric": "Collected", "Value": str(s.metadata.created_at)},
                {"Metric": "vCenter", "Value": s.metadata.vcenter_version},
                {"Metric": "Clusters", "Value": len(s.clusters)},
                {"Metric": "Hosts", "Value": len(s.hosts)},
                {"Metric": "VMs", "Value": len(s.vms)},
                {"Metric": "Datastores", "Value": len(s.datastores)},
            ],
        ),
        _sheet("vInfo", (_row(v, host=hosts.get(v.host_id or "", "")) for v in s.vms)),
        _sheet("vDisk", (_row(d, vm=v.name, vm_id=v.id) for v in s.vms for d in v.disks)),
        _sheet(
            "vNetwork",
            (
                _row(n, vm=v.name, vm_id=v.id, network=networks.get(n.network_id, n.network_name))
                for v in s.vms
                for n in v.nics
            ),
        ),
        _sheet("vHost", (_row(x) for x in s.host_details or s.hosts)),
        _sheet("vDatastore", (_row(x) for x in s.datastores)),
        _sheet("vCluster", (_row(x) for x in s.cluster_details or s.clusters)),
        _sheet("vSwitch", (_row(x) for x in s.distributed_switches)),
        _sheet("vAlarms", (_row(x) for x in s.alarms)),
        _sheet("vRoles", (_row(x) for x in s.roles)),
        _sheet("vPermissions", (_row(x) for x in s.permissions)),
        _sheet("vLicense", (_row(x) for x in s.licenses)),
        _sheet("Collection Errors", (_row(x) for x in s.collection_errors)),
    ]


def _col(n: int) -> str:
    out = ""
    while n:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def _cell(ref: str, value: Any, style: int = 0) -> str:
    if value is None:
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(value, bool):
        return f'<c r="{ref}" s="{style}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    text = escape(str(value))
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def _index(rows):
    # Only join stable, unambiguous identifiers, never display names.
    result = {}
    for number, row in enumerate(rows, 2):
        key = row.get("uuid") or row.get("id") or row.get("ext_id")
        if key:
            result[key] = None if key in result else (number, row)
    return {key: pair for key, pair in result.items() if pair}


def _changes(before, after):
    for name, rows in after:
        old, new = _index(before.get(name, [])), _index(rows)
        for key in sorted(old.keys() | new.keys(), key=str):
            left = old.get(key, (0, {}))[1]
            right = new.get(key, (0, {}))[1]
            status = "Added" if not left else "Removed" if not right else "Changed"
            for field in sorted(left.keys() | right.keys()):
                if left.get(field) != right.get(field):
                    yield {"Sheet": name, "Object": (right or left).get("name", key),
                           "ID": key, "Status": status, "Field": field,
                           "Before": left.get(field), "After": right.get(field)}


def _links(name, rows, targets):
    columns = list(dict.fromkeys(k for row in rows for k in row))
    links = []
    for number, row in enumerate(rows, 2):
        for i, field in enumerate(columns, 1):
            target = targets.get((field, row.get(field))) if field in LINK_FIELDS else None
            if name == "Dashboard" and field == "Sheet":
                target = (row[field], 1)
            if target:
                sheet, line = target
                location = escape(sheet.replace("'", "''"), {'"': '&quot;'})
                links.append(f'<hyperlink ref="{_col(i)}{number}" location="&apos;{location}&apos;!A{line}"/>')
    return "<hyperlinks>" + "".join(links) + "</hyperlinks>" if links else ""


LINK_FIELDS = {"host_uuid": "Hosts", "cluster_uuid": "Clusters", "host_id": "vHost",
               "cluster_id": "vCluster", "vm_id": "vInfo", "subnet_uuid": "Subnets",
               "vm_uuid": "VMs"}


def _worksheet(rows: list[dict[str, Any]], links: str = "") -> str:
    headers = list(dict.fromkeys(k for row in rows for k in row)) or ["Information"]
    body = []
    body.append(
        '<row r="1" ht="24">'
        + "".join(
            _cell(f"{_col(i)}1", h.replace("_", " ").title(), 1) for i, h in enumerate(headers, 1)
        )
        + "</row>"
    )
    for r, row in enumerate(rows, 2):
        body.append(
            f'<row r="{r}">'
            + "".join(_cell(f"{_col(i)}{r}", row.get(h), 0) for i, h in enumerate(headers, 1))
            + "</row>"
        )
    last_row = max(1, len(rows) + 1)
    last_col = _col(len(headers))
    widths = "".join(
        f'<col min="{i}" max="{i}" width="{min(42, max(12, len(h) + 3))}" customWidth="1"/>'
        for i, h in enumerate(headers, 1)
    )
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/><cols>{widths}</cols><sheetData>{"".join(body)}</sheetData><autoFilter ref="A1:{last_col}{last_row}"/>{links}</worksheet>"""


def render_excel(snapshot: AnySnapshot, baseline: AnySnapshot | None = None) -> bytes:
    sheets = (
        _vmware(snapshot) if getattr(snapshot, "platform", None) == "vmware" else _nutanix(snapshot)
    )
    if baseline is not None and type(snapshot) is type(baseline):
        previous = _vmware(baseline) if getattr(baseline, "platform", None) == "vmware" else _nutanix(baseline)
        sheets.append(_sheet("Changes", _changes(dict(previous), sheets)))
    lookup = dict(sheets)
    targets = {(field, key): (name, pair[0]) for field, name in LINK_FIELDS.items()
               for key, pair in _index(lookup.get(name, [])).items()}
    dashboard = [{"Sheet": name, "Rows": len(rows), "Collected": str(snapshot.metadata.created_at),
                  "Status": "Check collection errors" if name == "Collection Errors" and rows
                  else "Data" if rows else "No rows returned"} for name, rows in sheets]
    sheets.insert(0, ("Dashboard", dashboard))
    def sheet_title(name):
        return escape(re.sub(r"[\\/*?:\[\]]", "-", name), {'"': '&quot;'})

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(sheets) + 1)
            )
            + "</Types>",
        )
        book.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
        book.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + "".join(
                f'<sheet name="{sheet_title(name)}" sheetId="{i}" r:id="rId{i}"/>'
                for i, (name, _) in enumerate(sheets, 1)
            )
            + "</sheets></workbook>",
        )
        book.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(
                f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                for i in range(1, len(sheets) + 1)
            )
            + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        )
        book.writestr(
            "xl/styles.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="10"/><name val="Aptos"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Aptos"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF173B57"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        )
        for i, (name, rows) in enumerate(sheets, 1):
            book.writestr(f"xl/worksheets/sheet{i}.xml", _worksheet(rows, _links(name, rows, targets)))
    return out.getvalue()
