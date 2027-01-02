"""Export endpoints -- Phase 6 (see docs/phasenplan.md). Stateless, same pattern as
textblocks/preview: no server-side snapshot storage exists, so the browser posts
the full snapshot it already holds and gets a file back.
"""

from __future__ import annotations


from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from app.models.any_snapshot import AnySnapshot
from app.models.report import ReportLanguage, ReportOptions
from app.renderers import render_excel, render_html, render_markdown, render_pdf, render_summary, render_word
from app.renderers.enhancements import action_items
from app.renderers.insights import findings
from app.renderers.art import plans
from app.renderers.word import render_word_style_template

router = APIRouter(prefix="/api/export", tags=["export"])


class ExportRequest(BaseModel):
    snapshot: AnySnapshot
    baseline: AnySnapshot | None = None
    options: ReportOptions = ReportOptions()
    word_template_base64: str | None = Field(default=None, max_length=1_400_000)


def _unpack(
    body: AnySnapshot | ExportRequest,
) -> tuple[AnySnapshot, AnySnapshot | None, ReportOptions]:
    if isinstance(body, ExportRequest):
        if body.baseline is not None and type(body.snapshot) is not type(body.baseline):
            raise HTTPException(422, "Snapshots from different platforms")
        if body.options.masked:
            from app.renderers.workspace import masked_copies
            snapshot, baseline = masked_copies(body.snapshot, body.baseline, extra=body.options.extra_masks)
            # The logo names the customer as clearly as the text does.
            return snapshot, baseline, body.options.model_copy(update={"logo_base64": ""})
        return body.snapshot, body.baseline, body.options
    return body, None, ReportOptions()


_WORD_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.post("/review")
async def review_export(body: ExportRequest):
    from app.renderers.insights import evidence
    from app.renderers.workspace import change_groups
    snapshot, baseline, options = _unpack(body)
    groups = []
    if baseline:
        _, groups = change_groups(baseline, snapshot, options.drift_ignored_fields)
    status = {}
    if getattr(snapshot, "platform", None) != "vmware":
        status = {item.section:item.status for item in evidence(snapshot)}
    return {"groups": groups, "status": status}


@router.post("/actions")
async def list_actions(snapshot: AnySnapshot) -> list[dict[str, str]]:
    if getattr(snapshot, "platform", None) == "vmware":
        return []
    return action_items(snapshot, findings(snapshot))


@router.post("/decisions")
async def list_decisions(body: ExportRequest) -> list[dict[str, str]]:
    if getattr(body.snapshot, "platform", None) == "vmware":
        return []
    from app.renderers.suggest import decision_rows
    return decision_rows(body.snapshot, body.options.language)


class SuggestionRequest(ExportRequest):
    target: str = Field(max_length=80)


@router.post("/suggestion")
async def prepare_suggestion(body: SuggestionRequest) -> dict:
    """What a language model would receive: masked facts. This call sends nothing anywhere."""
    from app.renderers.suggest import request as prepare
    if getattr(body.snapshot, "platform", None) == "vmware":
        raise HTTPException(422, "Textvorschläge gibt es nur für Nutanix.")
    try:
        return prepare(body.snapshot, body.target, language=body.options.language, extra=body.options.extra_masks)
    except KeyError:
        raise HTTPException(404, "Unbekannter Text.") from None


@router.get("/word-template")
async def download_word_template(language: ReportLanguage = "de") -> Response:
    content = render_word_style_template(language=language)
    headers = {"Content-Disposition": 'attachment; filename="NutaDoc-Word-Vorlage-v1.docx"'}
    return Response(content=content, media_type=_WORD_MEDIA_TYPE, headers=headers)


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-") or "snapshot"


def _filename(snapshot: AnySnapshot, extension: str) -> str:
    return f"nutadoc-{_slug(snapshot.metadata.customer_name)}.{extension}"


@router.post("/markdown")
async def export_markdown(body: AnySnapshot | ExportRequest) -> PlainTextResponse:
    snapshot, baseline, options = _unpack(body)
    content = render_markdown(snapshot, baseline=baseline, options=options)
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "md")}"'}
    return PlainTextResponse(content, media_type="text/markdown; charset=utf-8", headers=headers)


@router.post("/html")
async def export_html(body: AnySnapshot | ExportRequest) -> HTMLResponse:
    snapshot, baseline, options = _unpack(body)
    content = render_html(snapshot, baseline=baseline, options=options)
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "html")}"'}
    return HTMLResponse(content, headers=headers)


@router.post("/word")
async def export_word(body: AnySnapshot | ExportRequest, request: Request) -> Response:
    # The byline is read from server-side settings, never a client-supplied value --
    # a deployer's own identity is a deployment fact (app/config.py's
    # `document_byline`), not something a browser request should be able to set.
    settings = request.app.state.settings
    snapshot, baseline, options = _unpack(body)
    template = body.word_template_base64 if isinstance(body, ExportRequest) else None
    try:
        content = render_word(
            snapshot,
            byline="" if options.masked else settings.document_byline,
            baseline=baseline,
            options=options,
            template_base64=None if options.masked else template,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "docx")}"'}
    return Response(content=content, media_type=_WORD_MEDIA_TYPE, headers=headers)


@router.post("/pdf")
async def export_pdf(body: AnySnapshot | ExportRequest) -> Response:
    snapshot, baseline, options = _unpack(body)
    content = render_pdf(snapshot, baseline=baseline, options=options)
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "pdf")}"'}
    return Response(content=content, media_type="application/pdf", headers=headers)


@router.post("/excel")
async def export_excel(body: AnySnapshot | ExportRequest) -> Response:
    snapshot, _baseline, _options = _unpack(body)
    content = render_excel(snapshot, _baseline, language=_options.language)
    customer = _slug(snapshot.metadata.customer_name)
    headers = {"Content-Disposition": f'attachment; filename="nutaview-{customer}.xlsx"'}
    return Response(content=content, media_type=_EXCEL_MEDIA_TYPE, headers=headers)


@router.post("/summary")
async def export_summary(body: AnySnapshot | ExportRequest) -> Response:
    snapshot, baseline, options = _unpack(body)
    content = render_summary(snapshot, baseline=baseline, options=options)
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "pdf")}"'}
    return Response(content=content, media_type="application/pdf", headers=headers)


@router.post("/plans.zip")
async def export_plans(body: AnySnapshot | ExportRequest) -> Response:
    """Every picture of the report as SVG, plus the plans for draw.io."""
    snapshot, baseline, options = _unpack(body)
    content = plans.archive(plans.collect(snapshot, baseline=baseline, options=options))
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "zip")}"'}
    return Response(content=content, media_type="application/zip", headers=headers)


@router.post("/plans.drawio")
async def export_drawio(body: AnySnapshot | ExportRequest) -> Response:
    snapshot, baseline, options = _unpack(body)
    content = plans.drawio(plans.collect(snapshot, baseline=baseline, options=options))
    if content is None:
        raise HTTPException(status_code=404, detail="Der Snapshot enthält keine Daten für einen Plan.")
    headers = {"Content-Disposition": f'attachment; filename="{_filename(snapshot, "drawio")}"'}
    return Response(content=content, media_type="application/vnd.jgraph.mxfile", headers=headers)


@router.post("/handover")
def handover(body: ExportRequest) -> Response:
    from app.renderers.handover import package
    snapshot, baseline, options = _unpack(body)
    return Response(package(snapshot, baseline, options), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="NutaStack-Handover.zip"'})
