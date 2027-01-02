"""Shared helpers for all Phase 6 renderers (see docs/phasenplan.md Phase 6).
Markdown/HTML/Word all format the same Snapshot data into different containers --
this module holds the formatting/grouping logic they'd otherwise all duplicate.

Renderers never talk to Prism or NutaFlow themselves, only to a Snapshot
(architecture guardrail "Collect -> Snapshot -> Render, strikt getrennt").
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.textblocks.render import ResolvedChapter, render_chapters


def bytes_to_gib(value: int | None) -> str:
    """Readable capacity. From 1 TiB on in TiB, below that in GiB."""
    if value is None:
        return "–"
    amount, unit = (value / 2**40, "TiB") if abs(value) >= 2**40 else (value / 2**30, "GiB")
    return f"{amount:.1f} {unit}".replace(".0 ", " ")


def bool_de(value: bool | None) -> str:
    if value is None:
        return "unbekannt"
    return "ja" if value else "nein"


def join_or_dash(values: list[str]) -> str:
    return ", ".join(values) if values else "–"


@dataclass
class ChapterGroup:
    """Resolved free-text blocks (see app.textblocks.render), grouped by their
    `chapter` field and kept in first-seen order -- one heading per group, one
    sub-heading per block inside it."""

    chapter: str
    blocks: list[ResolvedChapter]


def group_chapters(snapshot: Snapshot | VmwareSnapshot) -> list[ChapterGroup]:
    chapters = render_chapters(snapshot)
    groups: dict[str, ChapterGroup] = {}
    order: list[str] = []
    for block in chapters:
        if block.chapter not in groups:
            groups[block.chapter] = ChapterGroup(chapter=block.chapter, blocks=[])
            order.append(block.chapter)
        groups[block.chapter].blocks.append(block)
    return [groups[name] for name in order]
