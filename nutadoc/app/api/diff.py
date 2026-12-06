"""Snapshot-diff endpoints -- Phase 7 (see docs/phasenplan.md). Stateless, same
pattern as textblocks/export: no server-side snapshot storage, the browser posts
both snapshots it already holds (one freshly collected/uploaded, one loaded just
for the comparison).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.diff.compare import compare_snapshots
from app.diff.models import SnapshotDiff
from app.diff.render import render_diff_markdown
from app.diff.vmware_compare import compare_vmware_snapshots
from app.models.any_snapshot import AnySnapshot
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot

router = APIRouter(prefix="/api/diff", tags=["diff"])


class CompareRequest(BaseModel):
    before: AnySnapshot
    after: AnySnapshot
    # Phase 7: "Rauschen unterdrücken ... über eine konfigurierbare Ignore-Liste" --
    # additive to compare_snapshots()'s own always-on defaults (source/timestamps),
    # never a replacement for them.
    extra_ignored_fields: list[str] = Field(default_factory=list)


def _compare(body: CompareRequest) -> SnapshotDiff:
    if isinstance(body.before, VmwareSnapshot) and isinstance(body.after, VmwareSnapshot):
        return compare_vmware_snapshots(
            body.before, body.after, extra_ignored_fields=body.extra_ignored_fields
        )
    if isinstance(body.before, Snapshot) and isinstance(body.after, Snapshot):
        return compare_snapshots(
            body.before, body.after, extra_ignored_fields=body.extra_ignored_fields
        )
    raise HTTPException(
        422, "Die beiden Snapshots stammen von unterschiedlichen Plattformen (Nutanix / VMware)."
    )


@router.post("/compare", response_model=SnapshotDiff)
async def compare(body: CompareRequest) -> SnapshotDiff:
    return _compare(body)


@router.post("/export")
async def export_diff(body: CompareRequest) -> PlainTextResponse:
    content = render_diff_markdown(_compare(body))
    headers = {"Content-Disposition": 'attachment; filename="nutadoc-diff.md"'}
    return PlainTextResponse(content, media_type="text/markdown; charset=utf-8", headers=headers)
