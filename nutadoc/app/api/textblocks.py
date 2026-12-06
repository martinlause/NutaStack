"""Textbaustein endpoints -- Phase 5 (see docs/phasenplan.md). Stateless: no
server-side snapshot storage exists (architecture guardrail "Kein State in einer
DB als Voraussetzung"), so /preview takes the full snapshot as its request body,
exactly as the browser already holds it after connecting/collecting or uploading
(Phase 4).
"""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel

from app.models.any_snapshot import AnySnapshot
from app.textblocks.loader import TextBlockTemplate, load_library
from app.textblocks.render import render_chapters

router = APIRouter(prefix="/api/textblocks", tags=["textblocks"])


class ResolvedChapterResponse(BaseModel):
    id: str
    chapter: str
    title: str | None = None
    content_markdown: str
    order: int
    unresolved_placeholders: list[str]


@router.get("/library", response_model=list[TextBlockTemplate])
async def library() -> list[TextBlockTemplate]:
    return load_library()


@router.post("/preview", response_model=list[ResolvedChapterResponse])
async def preview(snapshot: AnySnapshot) -> list[ResolvedChapterResponse]:
    return [ResolvedChapterResponse(**asdict(c)) for c in render_chapters(snapshot)]
