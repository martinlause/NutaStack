"""Diff export -- Phase 7 (see docs/phasenplan.md: "Diff als eigener Export
('Änderungen seit Übergabe')"). One Markdown document, same rationale as Phase 6's
Markdown renderer (simple, portable, no extra dependency) -- HTML/Word diff exports
can follow the same pattern later if colleagues ask for them.
"""

from __future__ import annotations

from app.diff.models import EntityDiff, SnapshotDiff

_STATUS_LABELS = {"added": "Hinzugefügt", "removed": "Entfernt", "changed": "Geändert"}


def _format_value(value: object) -> str:
    if value is None:
        return "–"
    return str(value)


def _render_entity(entity: EntityDiff) -> str:
    lines = [f"- **{entity.entity_type}** `{entity.label}` ({entity.key})"]
    for change in entity.changes:
        lines.append(
            f"  - `{change.field}`: {_format_value(change.before)} → {_format_value(change.after)}"
        )
    return "\n".join(lines)


def render_diff_markdown(diff: SnapshotDiff) -> str:
    lines: list[str] = [
        "# Änderungen seit Übergabe",
        "",
        f"Von: **{diff.from_customer}** ({diff.from_created_at})  ",
        f"Nach: **{diff.to_customer}** ({diff.to_created_at})",
        "",
    ]

    if not diff.entities:
        lines.append("Keine Änderungen festgestellt.")
        return "\n".join(lines)

    for status in ("added", "removed", "changed"):
        group = [e for e in diff.entities if e.status == status]
        if not group:
            continue
        lines.append(f"## {_STATUS_LABELS[status]} ({len(group)})\n")
        lines.extend(_render_entity(e) for e in group)
        lines.append("")

    lines.append("---")
    lines.append(
        "Ignorierte Felder (Rauschen, nicht als Änderung gewertet): "
        + ", ".join(diff.ignored_fields)
    )

    return "\n".join(lines)
