"""Snapshot comparison engine -- Phase 7 (see docs/phasenplan.md).

Each entity list (clusters, hosts, ...) is matched between the two snapshots by a
stable identity key (usually `uuid`), then diffed: keys only on one side become
`added`/`removed`, keys on both sides get their scalar fields compared field by
field. Nested entity lists (e.g. a Cluster's `hosts`) are never compared as part of
their parent's own field diff -- they get their own dedicated pass, scoped to
clusters that exist on both sides (a cluster that's only on one side already shows
up as one `added`/`removed` cluster entry; listing its hosts again as a second
wave of `added`/`removed` entries would be noise, not signal).

Known limitation ("dynamische IDs" in the Phasenplan wording): if a real entity
keeps its logical identity but its identifying field itself changes between runs
(e.g. a disk replaced in the same slot gets a new serial), it shows up as one
`removed` + one `added` rather than a single `changed` -- there's no way to tell
those apart from a re-collected Prism API response alone.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date, datetime

from pydantic import BaseModel

from app.diff.models import EntityDiff, FieldChange, SnapshotDiff
from app.models.snapshot import Cluster, License, Snapshot

# Always ignored, regardless of what the caller adds -- these change on every
# single collection run by construction and are never meaningful "did the
# environment change" signal (Phase 7: "Rauschen unterdrücken (Zeitstempel,
# Laufzeitwerte, dynamische IDs)").
DEFAULT_IGNORED_FIELDS: frozenset[str] = frozenset({"source", "collected_at", "created_at"})


def _is_nested(value: object) -> bool:
    """True for a field that holds other entities (BaseModel or list of BaseModel)
    -- these get their own dedicated diff pass, never a generic field-by-field one."""
    if isinstance(value, BaseModel):
        return True
    return isinstance(value, list) and bool(value) and isinstance(value[0], BaseModel)


def _jsonable(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", exclude={"source"})
    if isinstance(value, list):
        return [_jsonable(x) for x in value]
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def _field_diff(
    before: BaseModel, after: BaseModel, *, ignored_fields: frozenset[str]
) -> list[FieldChange]:
    changes: list[FieldChange] = []
    for field_name in type(before).model_fields:
        if field_name in ignored_fields:
            continue
        before_value = getattr(before, field_name)
        after_value = getattr(after, field_name)
        nested_values = {
            "ip_pools",
            "power_supplies",
            "share_acl",
            "client_exceptions",
            "trap_receivers",
        }
        if field_name not in nested_values and (
            _is_nested(before_value) or _is_nested(after_value)
        ):
            continue
        if before_value != after_value:
            changes.append(
                FieldChange(
                    field=field_name, before=_jsonable(before_value), after=_jsonable(after_value)
                )
            )
    return changes


def _diff_entity_list[T: BaseModel](
    entity_type: str,
    before: Iterable[T],
    after: Iterable[T],
    *,
    key_fn: Callable[[T], str],
    label_fn: Callable[[T], str],
    ignored_fields: frozenset[str],
) -> list[EntityDiff]:
    before_by_key = {key_fn(e): e for e in before}
    after_by_key = {key_fn(e): e for e in after}

    results: list[EntityDiff] = []
    for key in before_by_key.keys() - after_by_key.keys():
        entity = before_by_key[key]
        results.append(
            EntityDiff(entity_type=entity_type, key=key, label=label_fn(entity), status="removed")
        )
    for key in after_by_key.keys() - before_by_key.keys():
        entity = after_by_key[key]
        results.append(
            EntityDiff(entity_type=entity_type, key=key, label=label_fn(entity), status="added")
        )
    for key in before_by_key.keys() & after_by_key.keys():
        before_entity, after_entity = before_by_key[key], after_by_key[key]
        changes = _field_diff(before_entity, after_entity, ignored_fields=ignored_fields)
        if changes:
            results.append(
                EntityDiff(
                    entity_type=entity_type,
                    key=key,
                    label=label_fn(after_entity),
                    status="changed",
                    changes=changes,
                )
            )
    return results


def _fixed_label(label: str) -> Callable[[BaseModel], str]:
    return lambda _: label


def _license_key(lic: License) -> str:
    return f"{lic.cluster_uuid or '-'}:{lic.category}:{lic.license_type}"


def _diff_cluster_subtrees(
    before_cluster: Cluster, after_cluster: Cluster, *, ignored_fields: frozenset[str]
) -> list[EntityDiff]:
    """Hosts/CVMs/storage containers/disks/data protection for one cluster that
    exists on both sides -- see module docstring on why this only runs for
    matched clusters, not for a cluster only present on one side."""
    entities: list[EntityDiff] = []

    entities.extend(
        _diff_entity_list(
            "host",
            before_cluster.hosts,
            after_cluster.hosts,
            key_fn=lambda h: h.uuid,
            label_fn=lambda h: h.name,
            ignored_fields=ignored_fields,
        )
    )
    entities.extend(
        _diff_entity_list(
            "cvm",
            before_cluster.cvms,
            after_cluster.cvms,
            key_fn=lambda c: c.uuid,
            label_fn=lambda c: c.name,
            ignored_fields=ignored_fields,
        )
    )
    entities.extend(
        _diff_entity_list(
            "storage_container",
            before_cluster.storage_containers,
            after_cluster.storage_containers,
            key_fn=lambda c: c.uuid,
            label_fn=lambda c: c.name,
            ignored_fields=ignored_fields,
        )
    )

    before_hosts_by_uuid = {h.uuid: h for h in before_cluster.hosts}
    after_hosts_by_uuid = {h.uuid: h for h in after_cluster.hosts}
    for host_uuid in before_hosts_by_uuid.keys() & after_hosts_by_uuid.keys():
        entities.extend(
            _diff_entity_list(
                "disk",
                before_hosts_by_uuid[host_uuid].disks,
                after_hosts_by_uuid[host_uuid].disks,
                key_fn=lambda d: d.uuid,
                label_fn=lambda d: d.serial or d.uuid,
                ignored_fields=ignored_fields,
            )
        )

    if before_cluster.data_protection is not None and after_cluster.data_protection is not None:
        bdp, adp = before_cluster.data_protection, after_cluster.data_protection
        entities.extend(
            _diff_entity_list(
                "protection_domain",
                bdp.protection_domains,
                adp.protection_domains,
                key_fn=lambda p: p.name,
                label_fn=lambda p: p.name,
                ignored_fields=ignored_fields,
            )
        )
        entities.extend(
            _diff_entity_list(
                "remote_site",
                bdp.remote_sites,
                adp.remote_sites,
                key_fn=lambda r: r.name,
                label_fn=lambda r: r.name,
                ignored_fields=ignored_fields,
            )
        )
        entities.extend(
            _diff_entity_list(
                "protection_domain_schedule",
                bdp.schedules,
                adp.schedules,
                key_fn=lambda s: f"{s.protection_domain}:{s.schedule_type}",
                label_fn=lambda s: s.protection_domain,
                ignored_fields=ignored_fields,
            )
        )

    entities.extend(
        _diff_entity_list(
            "storage_pool",
            before_cluster.storage_pools,
            after_cluster.storage_pools,
            key_fn=lambda p: p.uuid,
            label_fn=lambda p: p.name,
            ignored_fields=ignored_fields,
        )
    )
    return entities


def compare_snapshots(
    before: Snapshot, after: Snapshot, *, extra_ignored_fields: Iterable[str] = ()
) -> SnapshotDiff:
    ignored = DEFAULT_IGNORED_FIELDS | frozenset(extra_ignored_fields)
    entities: list[EntityDiff] = []

    entities.extend(
        _diff_entity_list(
            "cluster",
            before.clusters,
            after.clusters,
            key_fn=lambda c: c.uuid,
            label_fn=lambda c: c.name,
            ignored_fields=ignored,
        )
    )

    before_clusters_by_uuid = {c.uuid: c for c in before.clusters}
    after_clusters_by_uuid = {c.uuid: c for c in after.clusters}
    for uuid in before_clusters_by_uuid.keys() & after_clusters_by_uuid.keys():
        entities.extend(
            _diff_cluster_subtrees(
                before_clusters_by_uuid[uuid], after_clusters_by_uuid[uuid], ignored_fields=ignored
            )
        )

    entities.extend(
        _diff_entity_list(
            "subnet",
            before.networking.subnets,
            after.networking.subnets,
            key_fn=lambda s: s.uuid,
            label_fn=lambda s: s.name,
            ignored_fields=ignored,
        )
    )
    entities.extend(
        _diff_entity_list(
            "virtual_switch",
            before.networking.virtual_switches,
            after.networking.virtual_switches,
            key_fn=lambda v: v.uuid,
            label_fn=lambda v: v.name,
            ignored_fields=ignored,
        )
    )
    entities.extend(
        _diff_entity_list(
            "vpc",
            before.networking.vpcs,
            after.networking.vpcs,
            key_fn=lambda v: v.uuid,
            label_fn=lambda v: v.name,
            ignored_fields=ignored,
        )
    )

    entities.extend(
        _diff_entity_list(
            "license",
            before.licenses,
            after.licenses,
            key_fn=_license_key,
            label_fn=lambda lic: f"{lic.category} {lic.license_type}",
            ignored_fields=ignored,
        )
    )
    entities.extend(
        _diff_entity_list(
            "vm",
            before.vms,
            after.vms,
            key_fn=lambda vm: vm.uuid,
            label_fn=lambda vm: vm.name,
            ignored_fields=ignored,
        )
    )

    if before.authentication is not None and after.authentication is not None:
        entities.extend(
            _diff_entity_list(
                "directory",
                before.authentication.directories,
                after.authentication.directories,
                key_fn=lambda d: d.name,
                label_fn=lambda d: d.name,
                ignored_fields=ignored,
            )
        )
        entities.extend(
            _diff_entity_list(
                "local_prism_account",
                before.authentication.local_accounts,
                after.authentication.local_accounts,
                key_fn=lambda account: f"{account.cluster_uuid}:{account.username}",
                label_fn=lambda account: f"{account.cluster_name} / {account.username}",
                ignored_fields=ignored,
            )
        )
        auth_changes = _field_diff(
            before.authentication, after.authentication, ignored_fields=ignored
        )
        if auth_changes:
            entities.append(
                EntityDiff(
                    entity_type="authentication",
                    key="authentication",
                    label="Authentication",
                    status="changed",
                    changes=auth_changes,
                )
            )

    if before.alerts is not None and after.alerts is not None:
        alert_changes = _field_diff(before.alerts, after.alerts, ignored_fields=ignored)
        if alert_changes:
            entities.append(
                EntityDiff(
                    entity_type="alerts",
                    key="alerts",
                    label="Alerts",
                    status="changed",
                    changes=alert_changes,
                )
            )

    # Additional inventory domains, with their own stable IDs and nested rules/shares.
    for field, kind in (
        ("software_inventory", "software"),
        ("security_policies", "security_policy"),
        ("file_servers", "file_server"),
        ("prism_centrals", "prism_central"),
        ("categories", "category"),
        ("volume_groups", "volume_group"),
        ("object_stores", "object_store"),
    ):
        old_items = getattr(before, field)
        new_items = getattr(after, field)
        entities.extend(
            _diff_entity_list(
                kind,
                old_items,
                new_items,
                key_fn=lambda x: x.uuid,
                label_fn=lambda x: (
                    getattr(x, "name", None)
                    or getattr(x, "product", None)
                    or f"{getattr(x, 'key', '')}: {getattr(x, 'value', '')}"
                ),
                ignored_fields=ignored,
            )
        )
        old_by_id = {x.uuid: x for x in old_items}
        for item in new_items:
            previous = old_by_id.get(item.uuid)
            if previous is None:
                continue
            for child_field, child_kind in (
                ("rules", "security_rule"),
                ("shares", "file_share"),
                ("backup_targets", "pc_backup"),
            ):
                if not hasattr(item, child_field):
                    continue
                entities.extend(
                    _diff_entity_list(
                        child_kind,
                        getattr(previous, child_field),
                        getattr(item, child_field),
                        key_fn=lambda x: x.uuid,
                        label_fn=lambda x: getattr(x, "name", None) or x.uuid,
                        ignored_fields=ignored,
                    )
                )
    # Services and protection. How full something is belongs to the capacity chapter, not to the changes.
    filling = ignored | {"used_bytes", "tiered_bytes", "objects", "object_count", "size_bytes", "time_machine"}

    def children(kind, pick, key, label, skip=ignored):
        entities.extend(_diff_entity_list(kind, pick(before), pick(after), key_fn=key, label_fn=label, ignored_fields=skip))

    for store in after.object_stores:
        for old_store in before.object_stores:
            if old_store.uuid == store.uuid:
                entities.extend(_diff_entity_list("bucket", old_store.buckets, store.buckets, key_fn=lambda b, s=store: f"{s.uuid}:{b.name}",
                                                  label_fn=lambda b, s=store: f"{s.name} / {b.name}", ignored_fields=filling))
    children("kubernetes_cluster", lambda s: s.kubernetes_clusters, lambda k: f"{k.cluster_uuid}:{k.name}", lambda k: k.name)
    known = {(k.cluster_uuid, k.name) for k in before.kubernetes_clusters}
    both = [k for k in after.kubernetes_clusters if (k.cluster_uuid, k.name) in known]
    for item in both:
        old = next(k for k in before.kubernetes_clusters if (k.cluster_uuid, k.name) == (item.cluster_uuid, item.name))
        entities.extend(_diff_entity_list("kubernetes_node", old.nodes, item.nodes, key_fn=lambda n: n.uuid, label_fn=lambda n: n.name, ignored_fields=ignored))
    if before.database_services and after.database_services:
        children("database", lambda s: [d for x in s.database_services for d in x.databases], lambda d: d.uuid, lambda d: d.name, filling)
    if before.security and after.security:
        children("cluster_security", lambda s: s.security.clusters, lambda c: c.cluster_uuid, lambda c: c.name or c.cluster_uuid,
                 ignored | {"refreshed_at"})
        children("certificate", lambda s: s.certificates, lambda c: f"{c.cluster_uuid}:{c.subject}:{c.purpose}", lambda c: c.subject or "–")
    if before.health and after.health:
        children("disabled_check", lambda s: s.health.checks_disabled, lambda c: c.title, lambda c: c.title)
    for field in ("snmp", "smtp"):
        old_config, new_config = getattr(before, field), getattr(after, field)
        entities.extend(
            _diff_entity_list(
                field,
                [old_config] if old_config is not None else [],
                [new_config] if new_config is not None else [],
                key_fn=_fixed_label(field),
                label_fn=_fixed_label(field.upper()),
                ignored_fields=ignored,
            )
        )

    entities.sort(key=lambda d: (d.entity_type, d.key))

    return SnapshotDiff(
        from_customer=before.metadata.customer_name,
        from_created_at=before.metadata.created_at.isoformat(),
        to_customer=after.metadata.customer_name,
        to_created_at=after.metadata.created_at.isoformat(),
        entities=entities,
        ignored_fields=sorted(ignored),
    )
