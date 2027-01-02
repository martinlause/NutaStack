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
    """Bytes as TiB, presence as a word and lists without their Python form."""
    if value is None:
        return "—"
    if field in {"added", "removed"}:
        return "ja" if value else "—"  # a tick is missing in the fonts of some systems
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
             "subject","issuer","entity","ssh_keys","key_servers","approval_policies","clients","servers","time_machine","target",
             "reviewer","approved_by","owner","escalation_contact","principal"}
# Written by people, so names appear in other spellings and phone numbers in between.
WRITTEN = {"content_markdown","management_summary","decision_reasons","cabling_notes","installation_notes","operational_notes",
           "maintenance_window","startup_procedure","shutdown_procedure","backup_validation_notes","certificate_notes",
           "rack_details","description","notes"}
PHONE = re.compile(r"(?<![\w.,:/-])(?:\+|0)\d[\d ()/-]{5,}\d(?![\w.:])")
LEGAL = re.compile(r"[\s,]+(?:g?GmbH|mbH|AG|SE|KGaA|KG|OHG|UG|e\.\s?V\.|Ltd\.?|Inc\.?|LLC|B\.V\.|S\.A\.)(?:\s*&\s*Co\.?(?:\s*KGa?A?)?)?$", re.I)
UMLAUTS = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


def variants(record, field, value):
    """A name and the shorter forms that people use for it in a text."""
    yield value
    if field == "customer_name":
        yield LEGAL.sub("", value)
    elif field == "site":
        yield from (part.strip() for part in re.split(r"[,;/|]", value) if len(part.strip()) > 2)
    elif field == "name" and record in {"Cluster", "VmwareCluster", "Datacenter"}:
        # "NTX-RZ-NORD" is also called "RZ Nord".
        parts = re.split(r"[\s_-]+", value)
        yield from ("-".join(parts[i:]) for i in range(1, len(parts) - 1))


def plain(name):
    """The same key for "RZ Süd", "RZ-SUED" and "rz_süd"."""
    name = name.casefold()
    for short, long in UMLAUTS.items():
        name = name.replace(short, long)
    return re.sub(r"[\s_-]+", "-", name)


def spelling(name):
    """A pattern that finds a name with other separators and written-out umlauts."""
    found = re.sub(r"(?:\\?[\s_-])+", lambda _: r"[\s_-]+", re.escape(name))
    return re.sub("ä|ae|ö|oe|ü|ue|ß|ss", lambda m: next(f"(?:{a}|{b})" for a, b in UMLAUTS.items() if m.group().lower() in (a, b)), found, flags=re.I)


def masked_copies(*objects, extra=()):
    return mask(*objects, extra=extra)[0]


def mask(*objects, extra=()):
    """Masked copies, and the real name behind every alias."""
    aliases, originals = {}, {}
    names = set(extra)

    def visit(value, field="", transform=None, record=""):
        if isinstance(value, BaseModel):
            fields = {k: visit(getattr(value, k), k, transform, type(value).__name__) for k in type(value).model_fields}
            return value.model_copy(update=fields) if transform else None
        if isinstance(value, list):
            return [visit(v,field,transform,record) for v in value]
        if isinstance(value, dict):
            return {(transform(k) if transform and isinstance(k,str) else k): visit(v,"decision_reasons" if field == "decision_reasons" else k,transform)
                    for k,v in value.items()}
        if isinstance(value,str):
            if transform:
                if field in WRITTEN:
                    value = PHONE.sub(lambda m: alias(m.group()), value)
                return transform(value)
            if field in SENSITIVE and value.strip():
                names.update(variants(record, field, value.strip()))
        return value

    for obj in objects:
        visit(obj)
    def alias(value):
        key = plain(value)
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
    words = [spelling(x) for x in sorted(names,key=lambda x:(-len(x),x)) if x]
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
