"""Placeholder resolution for Textbausteine (see docs/phasenplan.md Phase 5:
"Platzhalter in Bausteinen, die aus dem Snapshot gefüllt werden"). A placeholder
looks like `{{cluster_name}}`; anything not in the context is left untouched in the
output and reported back so the caller can flag it instead of silently shipping a
literal "{{typo}}" in the final text.

Convention for cluster-scoped placeholders (`cluster_name`, `aos_version`): they
refer to the FIRST cluster in the snapshot. Multi-cluster snapshots are common
enough that this is a real limitation, not a hypothetical one -- documented here
rather than guessed around; per-cluster chapter repetition is a reasonable Phase 6
extension once real usage shows it's needed.
"""

from __future__ import annotations

import re

from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")

_UNKNOWN = "unbekannt"


def build_placeholder_context(snapshot: Snapshot | VmwareSnapshot) -> dict[str, str]:
    if isinstance(snapshot, VmwareSnapshot):
        first = snapshot.clusters[0] if snapshot.clusters else None
        return {
            "customer_name": snapshot.metadata.customer_name,
            "created_by": snapshot.metadata.created_by,
            "created_at": snapshot.metadata.created_at.date().isoformat(),
            "vcenter_version": snapshot.metadata.vcenter_version,
            "datacenter_count": str(len(snapshot.datacenters)),
            "cluster_count": str(len(snapshot.clusters)),
            "host_count": str(len(snapshot.hosts)),
            "node_count": str(len(snapshot.hosts)),
            "vm_count": str(len(snapshot.vms)),
            "datastore_count": str(len(snapshot.datastores)),
            "cluster_name": first.name if first else _UNKNOWN,
        }
    first_cluster = snapshot.clusters[0] if snapshot.clusters else None
    node_count = sum(len(c.hosts) for c in snapshot.clusters)

    return {
        "customer_name": snapshot.metadata.customer_name,
        "created_by": snapshot.metadata.created_by,
        "created_at": snapshot.metadata.created_at.date().isoformat(),
        "pc_version": snapshot.metadata.pc_version,
        "cluster_count": str(len(snapshot.clusters)),
        "node_count": str(node_count),
        "cluster_name": first_cluster.name if first_cluster else _UNKNOWN,
        "aos_version": (first_cluster.aos_version or _UNKNOWN) if first_cluster else _UNKNOWN,
    }


def resolve_placeholders(text: str, context: dict[str, str]) -> tuple[str, list[str]]:
    """Returns (resolved_text, unresolved_placeholder_names). A name appears at
    most once in the unresolved list even if used multiple times in `text`."""
    unresolved: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in context:
            return context[name]
        if name not in unresolved:
            unresolved.append(name)
        return match.group(0)

    resolved = PLACEHOLDER_RE.sub(_replace, text)
    return resolved, unresolved
