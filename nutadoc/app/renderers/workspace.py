"""Stateless export review. No snapshot or alias map is persisted."""
from __future__ import annotations

import ipaddress
import re
from collections import defaultdict

from pydantic import BaseModel

from app.diff.compare import compare_snapshots
from app.diff.vmware_compare import compare_vmware_snapshots


def change_groups(before, after, ignored):
    vmware = getattr(after, "platform", None) == "vmware"
    compare = compare_vmware_snapshots if vmware else compare_snapshots
    diff = compare(before, after, extra_ignored_fields=ignored)
    groups = defaultdict(list)
    clusters = {}
    for snap in (before, after):
        for cluster in snap.clusters:
            key = cluster.id if vmware else cluster.uuid
            clusters[key] = cluster.name
            for field in ("hosts", "cvms", "storage_pools", "storage_containers"):
                for child in getattr(cluster, field, []):
                    if getattr(child, "uuid", None):
                        clusters[child.uuid] = cluster.name
                    for disk in getattr(child, "disks", []):
                        if getattr(disk, "uuid", None):
                            clusters[disk.uuid] = cluster.name
        if vmware:
            for host in snap.hosts:
                if host.cluster_id in clusters:
                    clusters[host.id] = clusters[host.cluster_id]
        for vm in snap.vms:
            parent = vm.host_id if vmware else vm.cluster_uuid
            if parent in clusters:
                clusters[vm.id if vmware else vm.uuid] = clusters[parent]
    for entity in diff.entities:
        group = clusters.get(entity.key) or "Global"
        for field in entity.changes or [None]:
            name = field.field if field else entity.status
            groups[group].append({
                "id": [entity.entity_type, entity.key, name],
                "label": f"{entity.entity_type} / {entity.label}",
                "field": name,
                "before": field.before if field else entity.status == "removed",
                "after": field.after if field else entity.status == "added",
            })
    return diff, [{"name": name, "items": items} for name, items in sorted(groups.items())]


def readable(field, value):
    """Bytes as TiB, presence as a tick and lists without their Python form."""
    if value is None:
        return "—"
    if field in {"added", "removed"}:
        return "✓" if value else "—"
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if field.endswith("_bytes") and isinstance(value, int | float):
        from app.renderers.common import bytes_to_gib

        return bytes_to_gib(value)
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return ", ".join(value) or "—"
    return str(value)


def selected_rows(groups, excluded):
    skip = {tuple(key) for key in excluded}
    for group in groups:
        for item in group["items"]:
            if tuple(item["id"]) not in skip:
                yield [group["name"] + " · " + item["label"], item["field"],
                       *[readable(item["field"], item[k]) for k in ("before", "after")]]


ADDRESS = re.compile(r"(?<![\w:])(?:[a-fA-F0-9]{0,4}:){2,7}[a-fA-F0-9]{0,4}(?![\w:])|(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)")
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+|\b(?:[\w-]+\.)+[A-Za-z]{2,}\b")
SENSITIVE = {"name","hostname","host_name","fqdn","customer_name","project_name","site",
             "created_by","contact","serial_number","serial","node_serial","username","display_name","domain","host",
             "cluster_name","switch_name","system_name","node_name","server","address","ip",
             "subject","issuer","entity","ssh_keys","key_servers","approval_policies","clients","servers","time_machine","target"}


def masked_copies(*objects, extra=()):
    return mask(*objects, extra=extra)[0]


def mask(*objects, extra=()):
    """Masked copies, and the real name behind every alias."""
    aliases, originals = {}, {}
    names = set(extra)

    def visit(value, field="", transform=None):
        if isinstance(value, BaseModel):
            fields = {k: visit(getattr(value, k), k, transform) for k in type(value).model_fields}
            return value.model_copy(update=fields) if transform else None
        if isinstance(value, list):
            return [visit(v,field,transform) for v in value]
        if isinstance(value, dict):
            return {(transform(k) if transform and isinstance(k,str) else k): visit(v,k,transform)
                    for k,v in value.items()}
        if isinstance(value,str):
            if transform:
                return transform(value)
            if field in SENSITIVE and value.strip():
                names.add(value.strip())
        return value

    for obj in objects:
        visit(obj)
    def alias(value):
        key = value.casefold()
        found = aliases.setdefault(key, f"Object-{len(aliases)+1:04d}")
        originals.setdefault(found, value)
        return found

    def address(match):
        value = match.group()
        try:
            ipaddress.ip_address(value)
        except ValueError:
            return value
        return alias(value)

    # Replace full identifiers before fragments. No substitutions in the original objects.
    words = [re.escape(x) for x in sorted(names,key=lambda x:(-len(x),x)) if x]
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(words) + r")(?!\w)",re.I) if words else None
    def transform(text):
        if text in names:
            return alias(text)
        text = ADDRESS.sub(address,text)
        text = CONTACT.sub(lambda m:alias(m.group()),text)
        if pattern:
            text = pattern.sub(lambda m:alias(m.group()),text)
        return text
    return tuple(visit(obj,transform=transform) for obj in objects), originals
