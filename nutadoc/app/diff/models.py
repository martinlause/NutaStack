"""Diff data model -- Phase 7 (see docs/phasenplan.md).

Scope: this compares environment-configuration entities (clusters, hosts, CVMs,
disks, storage containers, networking, licenses, VMs, authentication, alerts,
data protection). Deliberately NOT diffed: `free_text_blocks` (colleague-authored
content, not environment state), `collection_errors` (about the collection run,
not the environment), and `nutaflow` (a NutaFlow project's own data, not something
that "changed in the Nutanix environment" between two snapshots).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DiffStatus = Literal["added", "removed", "changed"]


class FieldChange(BaseModel):
    field: str
    before: Any = None
    after: Any = None


class EntityDiff(BaseModel):
    entity_type: str  # e.g. "cluster", "host", "license"
    key: str  # the identity value that matched this entity across both snapshots
    label: str  # human-friendly name for display
    status: DiffStatus
    changes: list[FieldChange] = Field(default_factory=list)  # only for "changed"


class SnapshotDiff(BaseModel):
    from_customer: str
    from_created_at: str
    to_customer: str
    to_created_at: str
    entities: list[EntityDiff] = Field(default_factory=list)
    # The full effective ignore list (defaults + caller-supplied additions) --
    # returned for transparency, so "kein Rauschen" is verifiable, not just claimed.
    ignored_fields: list[str] = Field(default_factory=list)
