"""Scheduled collections: switch on, look at the history, open the newest document."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from app.api.prism import session_id_from_request
from app.models.report import ReportLanguage, ReportOptions
from app.models.snapshot import Snapshot, SnapshotMetadata
from app.prism.client import PrismCredentials
from app.renderers import render_html, render_pdf, render_word
from app.renderers.art.charts import KINDS
from app.renderers.i18n import tr
from app.renderers.workspace import masked_copies
from app.watch import Plan, Watch, Watches

router = APIRouter(prefix="/api/watch", tags=["watch"])
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class NewWatch(BaseModel):
    plan: Plan
    snapshot: Snapshot
    options: ReportOptions = Field(default_factory=ReportOptions)
    remember: bool = False


class NewLogin(BaseModel):
    username: str = Field(max_length=300)
    password: str = Field(min_length=1, max_length=1000)
    remember: bool = False


class NewTexts(BaseModel):
    metadata: SnapshotMetadata
    options: ReportOptions = Field(default_factory=ReportOptions)


def _watches(request: Request) -> Watches:
    found: Watches = request.app.state.watches
    if found.folder is None:
        raise HTTPException(404, "Die automatische Dokumentation ist hier nicht verfügbar.")
    return found


def _get(request: Request, uid: str) -> tuple[Watches, Watch]:
    store = _watches(request)
    try:
        return store, store.get(uid)
    except KeyError:
        raise HTTPException(404, "Dieser Zeitplan ist nicht mehr vorhanden.") from None


def _view(store: Watches, watch: Watch, language: str = "de") -> dict:
    """Everything the page shows. The login never leaves the server."""
    now = store._clock()
    data = watch.model_dump(mode="json", include={"id", "host", "username", "remember", "plan", "created_at", "runs"})
    for run in data["runs"]:
        run["items"] = [item | {"label": tr(language, *KINDS.get(item["kind"], (item["kind"].replace("_", " "),) * 3))} for item in run["items"][:60]]
    return data | {
        "name": watch.metadata.customer_name, "busy": store.busy(watch.id), "has_login": store.login(watch) is not None,
        "next": None if watch.plan.paused else watch.plan.next_due(now).isoformat(),
    }


@router.get("")
async def overview(request: Request, language: ReportLanguage = "de") -> dict:
    store: Watches = request.app.state.watches
    if store.folder is None:
        return {"available": False, "persistent": False, "watches": []}
    return {"available": True, "persistent": store.persistent, "watches": [_view(store, w, language) for w in store.list()]}


@router.post("")
async def add(body: NewWatch, request: Request) -> dict:
    store = _watches(request)
    session_id = session_id_from_request(request)
    entry = request.app.state.prism_sessions.get(session_id) if session_id else None
    if entry is None:
        raise HTTPException(401, "Die Verbindung zum Prism Central ist abgelaufen. Bitte neu verbinden und sammeln.")
    if not body.snapshot.clusters:
        raise HTTPException(422, "Der Snapshot enthält keinen Cluster.")
    found = {c.get("uuid") for c in entry.clusters}
    if found and not found & {c.uuid for c in body.snapshot.clusters}:
        raise HTTPException(409, "Der geöffnete Snapshot gehört nicht zum verbundenen Prism Central.")
    try:
        watch = await asyncio.to_thread(store.add, entry.client.credentials, body.plan, body.snapshot, body.options, body.remember)
    except Exception as exc:
        raise HTTPException(503, "Der Zeitplan konnte nicht gespeichert werden. Bitte Schlüsselbund und Datenordner prüfen.") from exc
    return _view(store, watch)


@router.put("/{uid}/plan")
async def change_plan(uid: str, body: Plan, request: Request) -> dict:
    store, watch = _get(request, uid)
    watch.plan = body
    store.save(watch)
    return _view(store, watch)


@router.put("/{uid}/texts")
async def change_texts(uid: str, body: NewTexts, request: Request) -> dict:
    store, watch = _get(request, uid)
    watch.metadata, watch.options = body.metadata, body.options
    store.save(watch)
    return _view(store, watch)


@router.put("/{uid}/login")
async def change_login(uid: str, body: NewLogin, request: Request) -> dict:
    store, watch = _get(request, uid)
    try:
        store.set_login(watch, PrismCredentials(host=watch.host, username=body.username, password=body.password, verify_ssl=watch.verify_ssl), body.remember)
    except Exception as exc:
        raise HTTPException(503, "Der Betriebssystem-Schlüsselbund ist nicht verfügbar.") from exc
    return _view(store, watch)


@router.post("/{uid}/run", status_code=202)
async def run_now(uid: str, request: Request) -> dict:
    store, watch = _get(request, uid)
    if store.login(watch) is None:
        raise HTTPException(409, "Für diesen Zeitplan fehlt das Passwort.")
    if not store.busy(uid):
        task = asyncio.create_task(store.run(uid))
        request.app.state.background_tasks.add(task)
        task.add_done_callback(lambda t: (request.app.state.background_tasks.discard(t), t.cancelled() or t.exception()))
        await asyncio.sleep(0)
    return _view(store, store.get(uid))


@router.delete("/{uid}", status_code=204)
async def remove(uid: str, request: Request) -> Response:
    store, _ = _get(request, uid)
    await asyncio.to_thread(store.remove, uid)
    return Response(status_code=204)


@router.get("/{uid}/snapshot")
async def snapshot(uid: str, request: Request, file: str = "") -> dict:
    """Newest state and the handover, to go on working with them in NutaDoc."""
    store, watch = _get(request, uid)
    try:
        now, before = await asyncio.to_thread(store.document, watch, file)
    except (KeyError, OSError, ValueError):
        raise HTTPException(404, "Dieser Stand ist nicht mehr gespeichert.") from None
    return {"snapshot": now.model_dump(mode="json"), "baseline": before.model_dump(mode="json") if before else None}


@router.get("/{uid}/document.{kind}")
async def document(uid: str, kind: str, request: Request, file: str = "") -> Response:
    store, watch = _get(request, uid)
    if kind not in {"html", "pdf", "docx"}:
        raise HTTPException(404, "Unbekanntes Format.")
    byline = request.app.state.settings.document_byline

    def make():
        now, before = store.document(watch, file)
        options = watch.options
        if options.masked:
            extra = options.extra_masks
            now, before = masked_copies(now, before, extra=extra) if before else (*masked_copies(now, extra=extra), None)
            options = options.model_copy(update={"logo_base64": ""})
        if kind == "html":
            return render_html(now, baseline=before, options=options)
        if kind == "pdf":
            return render_pdf(now, baseline=before, options=options)
        return render_word(now, byline=byline, baseline=before, options=options)

    try:
        content = await asyncio.to_thread(make)
    except (KeyError, OSError, ValueError):
        raise HTTPException(404, "Dieser Stand ist nicht mehr gespeichert.") from None
    headers = {"Cache-Control": "no-store"}
    if kind == "html":
        # The document runs its own scripts, but without access to NutaStack.
        return HTMLResponse(content, headers=headers | {"Content-Security-Policy": "sandbox allow-scripts allow-popups allow-downloads allow-modals"})
    if kind == "docx":
        headers["Content-Disposition"] = 'attachment; filename="nutadoc-aktuell.docx"'
    return Response(content, media_type="application/pdf" if kind == "pdf" else WORD, headers=headers)
