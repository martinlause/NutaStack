"""Resolves a snapshot's free-text chapters into their final text -- the minimal
"preview" capability Phase 5 needs (see its DoD: "Platzhalter sind korrekt
aufgelöst"). This is deliberately NOT the Phase 6 document renderer: no
Markdown-to-HTML, no docx, no document template -- Phase 6 builds on this, it
doesn't duplicate it.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.textblocks.placeholders import build_placeholder_context, resolve_placeholders


@dataclass
class ResolvedChapter:
    id: str
    chapter: str
    title: str | None
    content_markdown: str
    order: int
    unresolved_placeholders: list[str]


def render_chapters(snapshot: Snapshot | VmwareSnapshot) -> list[ResolvedChapter]:
    """Visible free-text blocks, in order, with placeholders resolved against
    `snapshot`. Hidden blocks (`visible=False`) are omitted entirely -- see
    Phase 5: "Kapitel ein-/ausblenden und sortieren"."""
    context = build_placeholder_context(snapshot)
    visible_blocks = sorted(
        (b for b in snapshot.free_text_blocks if b.visible), key=lambda b: b.order
    )
    chapters = []
    for block in visible_blocks:
        resolved, unresolved = resolve_placeholders(block.content_markdown, context)
        chapters.append(
            ResolvedChapter(
                id=block.id,
                chapter=block.chapter,
                title=block.title,
                content_markdown=resolved,
                order=block.order,
                unresolved_placeholders=unresolved,
            )
        )
    return chapters
