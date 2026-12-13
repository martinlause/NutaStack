"""FastAPI-App: Chat-Oberfläche, Streaming-Endpunkt (SSE), Gesprächsverwaltung.

Anmeldung: In NKP setzt Kommander-ForwardAuth (Traefik) den Header X-Forwarded-User, bevor eine Anfrage hier ankommt.
Fehlt der Header im Modus "forwardauth", wird abgelehnt (fail closed). Lokal: NUTALLM_AUTH_MODE=none.
"""

from __future__ import annotations

import html
import json
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr, model_validator

from .agent import LLM, Agent
from .appliance import ApplianceConfig, ApplianceConfigError
from .approvals import ApprovalBroker
from .config import Settings, get_settings
from .db import Store
from .info import build_info
from .llm import LLMClient, LLMError
from .mcp import McpServer
from .registry import build_registry
from .templates import BY_ID, TEMPLATES
from .tools import ToolError, ToolRegistry
from .tools_recovery import plan_names
from .tools_ssh import CliCreds

STATIC_DIR = Path(__file__).parent / "static"


class TemplateRunIn(BaseModel):
    template: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=1, max_length=32)
    params: dict = Field(default_factory=dict)
    conversation_id: str | None = Field(default=None, max_length=64)
    cluster_id: str | None = Field(default=None, max_length=64)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = Field(default=None, max_length=64)
    cluster_id: str | None = Field(default=None, max_length=64)  # None/"default" = Standard-Cluster
    lang: str | None = Field(
        default=None, pattern=r"^[a-z]{2,3}$"
    )  # Sprache der Oberfläche -> Antwortsprache des Modells


class ConnectIn(BaseModel):
    """Zugangsdaten eines Clusters. Passwörter nur als SecretStr, damit sie nirgends versehentlich ausgegeben werden."""

    name: str = Field(default="", max_length=60)
    host: str = Field(min_length=1, max_length=253)
    prism_user: str = Field(default="", max_length=128)
    prism_password: SecretStr = Field(default=SecretStr(""), max_length=256)
    prism_api_key: SecretStr = Field(default=SecretStr(""), max_length=2000)
    verify_tls: bool = True
    pc_cli_user: str = Field(default="nutanix", max_length=64)
    pc_cli_password: SecretStr = Field(default=SecretStr(""), max_length=256)
    pe_cli_user: str = Field(default="nutanix", max_length=64)
    pe_cli_password: SecretStr = Field(default=SecretStr(""), max_length=256)

    @model_validator(mode="after")
    def validate_prism_auth(self):
        key = self.prism_api_key.get_secret_value()
        password = self.prism_password.get_secret_value()
        if bool(key) == bool(self.prism_user.strip() and password):
            raise ValueError("Bitte entweder Benutzer und Passwort oder einen API-Schlüssel angeben.")
        if key and (self.prism_user.strip() or password):
            raise ValueError("API-Schlüssel darf nicht mit Benutzer oder Passwort kombiniert werden.")
        return self


class ConnectVcenterIn(BaseModel):
    """Kurzlebige vCenter-Zugangsdaten; Passwort nur als SecretStr."""

    name: str = Field(default="", max_length=60)
    host: str = Field(min_length=1, max_length=253)
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=256)
    verify_tls: bool = False


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|deny)$")


class RenameIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class ReportIn(BaseModel):
    model_config = {"extra": "forbid"}
    title: str = Field(min_length=1, max_length=120)
    tool: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=20000)
    cluster: str | None = Field(default=None, max_length=200)


class FeedbackIn(BaseModel):
    model_config = {"extra": "forbid"}
    message_id: int | None = None
    rating: int = Field(ge=1, le=5)
    note: str = Field(default="", max_length=1000)


class FavoriteIn(BaseModel):
    model_config = {"extra": "forbid"}
    label: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=8000)


class TrendIn(BaseModel):
    model_config = {"extra": "forbid"}
    cluster: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    message_id: int | None = None


class ApplianceLLMIn(BaseModel):
    model_config = {"extra": "forbid"}
    provider: str = Field(max_length=40)
    base_url: str = Field(max_length=500)
    model: str = Field(max_length=200)
    api_key: str = Field(default="", max_length=2000)
    verify_tls: bool = True
    ca_pem: str = Field(default="", max_length=100_000)
    context_tokens: int = Field(ge=4096, le=2_000_000)


class ScheduleIn(BaseModel):
    model_config = {"extra": "forbid"}
    label: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=8000)
    cadence: str = Field(pattern="^(daily|weekly|monthly)$")
    cluster: str | None = Field(default=None, max_length=200)


def create_app(
    settings: Settings | None = None,
    llm: LLM | None = None,
    registry: ToolRegistry | None = None,
    probe_transport=None,  # nur für Tests: Transport für die Testfrage beim Speichern der KI-Anbindung
) -> FastAPI:
    settings = settings or get_settings()
    if settings.auth_mode != "forwardauth" and os.environ.get("NUTALLM_ALLOW_INSECURE_DEV") != "1":
        # nutallm läuft nur hinter der Kommander-Anmeldung in NKP. "none" gibt es nur für automatische Tests.
        raise RuntimeError(
            "nutallm startet nur mit NUTALLM_AUTH_MODE=forwardauth (Anmeldung über Kommander in NKP)."
        )
    store = Store(settings.db_path)
    appliance_cfg = ApplianceConfig(settings) if settings.appliance else None
    if appliance_cfg:
        appliance_cfg.load()
    own_llm = llm is None
    llm = llm or LLMClient(settings)
    clients: list = []
    if registry is None:
        registry, clients = build_registry(settings)
    broker = ApprovalBroker()
    agent = Agent(settings, store, llm, registry, broker)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if own_llm:
            await llm.aclose()  # type: ignore[attr-defined]
        for c in clients:
            await c.aclose()
        store.close()

    app = FastAPI(title="nutallm", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Cache-Control"] = resp.headers.get("Cache-Control", "no-store")
        return resp

    def get_user(request: Request) -> str:
        if settings.auth_mode == "none":
            return settings.dev_user
        user = (request.headers.get("x-forwarded-user") or "").strip()
        if not user:
            raise HTTPException(status_code=401, detail="Nicht angemeldet (Header X-Forwarded-User fehlt).")
        return user[:200]

    r = APIRouter()

    @r.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok"}

    @r.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    @r.get("/api/me")
    async def me(user: str = Depends(get_user)) -> dict:
        return {
            "user": user,
            "model": settings.llm_model,
            "context_tokens": settings.context_tokens,
            "tools": agent.registry.names(),
            "actions_enabled": settings.actions_enabled,
            "appliance": appliance_cfg.public() if appliance_cfg else None,
            "info": build_info(settings, agent.registry.names()),
        }

    if appliance_cfg:

        @r.get("/api/appliance/builtin")
        async def appliance_builtin(user: str = Depends(get_user)) -> dict:
            """Zustand des eingebauten CPU-Modells: bereit, oder Text des Einrichtungsskripts (Download, Prüfung, Start)."""
            if not settings.builtin_llm:
                raise HTTPException(404, "Kein eingebautes Modell in dieser Appliance.")
            ready = False
            try:
                health = settings.builtin_llm_url.rsplit("/v1", 1)[0] + "/health"
                async with httpx.AsyncClient(timeout=3.0, transport=probe_transport) as hc:
                    ready = (await hc.get(health)).status_code == 200
            except httpx.HTTPError:
                ready = False
            try:
                text = Path(settings.builtin_status_file).read_text(encoding="utf-8").strip()[:300]
            except OSError:
                text = ""
            return {
                "ready": ready,
                "status": "bereit" if ready else (text or "Das eingebaute Modell wird eingerichtet …"),
                "model": settings.builtin_llm_model,
                "threads": os.cpu_count() or 1,
            }

        @r.get("/api/appliance/llm")
        async def appliance_get(user: str = Depends(get_user)) -> dict:
            return appliance_cfg.public()

        @r.put("/api/appliance/llm")
        async def appliance_put(body: ApplianceLLMIn, user: str = Depends(get_user)) -> dict:
            """Eingaben prüfen, eine Testfrage an das Modell stellen und erst bei Erfolg verschlüsselt speichern."""
            try:
                trial, values = appliance_cfg.candidate(**body.model_dump())
            except ApplianceConfigError as exc:
                raise HTTPException(422, str(exc)) from None
            if trial.llm_ca_file:  # für den Test muss die CA schon lesbar sein
                Path(trial.llm_ca_file).parent.mkdir(parents=True, exist_ok=True)
                Path(trial.llm_ca_file).write_text(values["_ca_pem"] + "\n")
            probe = LLMClient(trial, transport=probe_transport)
            try:
                answer = ""
                async for ev in probe.stream(
                    [{"role": "user", "content": "Antworte nur mit dem Wort: bereit"}]
                ):
                    if ev["type"] == "content":
                        answer += ev["text"]
                if not answer.strip():
                    raise HTTPException(
                        422, "Das Modell hat nicht geantwortet. Modellname und Adresse prüfen."
                    )
            except LLMError as exc:
                raise HTTPException(422, f"Test fehlgeschlagen: {exc}") from None
            finally:
                await probe.aclose()
            appliance_cfg.persist(values)
            await llm.reconfigure()  # type: ignore[attr-defined]
            store.audit_add(
                user,
                None,
                "appliance_llm_config",
                {"provider": body.provider, "model": body.model, "base_url": body.base_url},
                "KI-Anbindung der Appliance geändert",
            )
            return appliance_cfg.public()

    if not settings.appliance:
        ova_dir = Path(
            settings.appliance_dir
            or (Path(settings.appliance_ova_path).parent if settings.appliance_ova_path else "")
        )
        guide = STATIC_DIR / "INSTALL-APPLIANCE.md"
        _OVA_NAME = re.compile(r"^NutaLLM-Appliance[A-Za-z0-9._-]{0,60}\.ova$")

        def _ovas() -> list[Path]:
            if not settings.appliance_dir and not settings.appliance_ova_path:
                return []
            try:
                return sorted(p for p in ova_dir.iterdir() if p.is_file() and _OVA_NAME.match(p.name))
            except OSError:
                return []

        def _ova(name: str | None) -> Path:
            files = _ovas()
            if name:
                match = next((p for p in files if p.name == name), None)
            else:
                match = files[0] if len(files) == 1 else None
            if not match:
                raise HTTPException(404, "Diese Appliance ist hier nicht hinterlegt.")
            return match

        def _sha(p: Path) -> str:
            f = p.with_name(p.name + ".sha256")
            return f.read_text().split()[0] if f.is_file() else ""

        @r.get("/api/appliance-download/status")
        async def appliance_download_status(user: str = Depends(get_user)) -> dict:
            files = [
                {
                    "name": p.name,
                    "size_mb": round(p.stat().st_size / 1e6),
                    "sha256": _sha(p),
                    "cpu": "-CPU-" in p.name,
                }
                for p in _ovas()
            ]
            first = files[0] if files else {}
            return {
                "available": bool(files),
                "files": files,
                **{k: first[k] for k in ("name", "size_mb", "sha256") if k in first},
            }

        @r.get("/api/appliance-download")
        async def appliance_download(
            file: str | None = Query(default=None, max_length=100), user: str = Depends(get_user)
        ) -> FileResponse:
            p = _ova(file)
            return FileResponse(p, filename=p.name, media_type="application/vnd.vmware.ova")

        @r.get("/api/appliance-download/checksum")
        async def appliance_checksum(
            file: str | None = Query(default=None, max_length=100), user: str = Depends(get_user)
        ) -> FileResponse:
            p = _ova(file)
            f = p.with_name(p.name + ".sha256")
            if not f.is_file():
                raise HTTPException(404, "Keine Prüfsumme hinterlegt.")
            return FileResponse(f, filename=f.name, media_type="text/plain")

        @r.get("/api/appliance-download/guide")
        async def appliance_guide(user: str = Depends(get_user)) -> FileResponse:
            return FileResponse(
                guide, filename="NutaLLM-Appliance-Anleitung.md", media_type="text/markdown; charset=utf-8"
            )

    @r.get("/api/conversations")
    async def conversations(user: str = Depends(get_user)) -> list[dict]:
        return store.list_conversations(user)

    @r.get("/api/search")
    async def search_history(
        q: str = Query(min_length=1, max_length=120), user: str = Depends(get_user)
    ) -> list[dict]:
        return store.conversation_search(user, q)

    @r.get("/api/conversations/{cid}")
    async def conversation(cid: str, user: str = Depends(get_user)) -> dict:
        conv = store.get_conversation(user, cid)
        if not conv:
            raise HTTPException(404, "Gespräch nicht gefunden.")
        msgs = [{k: v for k, v in m.items() if k != "_id"} | {"id": m["_id"]} for m in store.messages(cid)]
        return {"conversation": conv, "messages": msgs}

    @r.patch("/api/conversations/{cid}")
    async def rename(cid: str, body: RenameIn, user: str = Depends(get_user)) -> dict:
        if not store.get_conversation(user, cid):
            raise HTTPException(404, "Gespräch nicht gefunden.")
        store.rename_conversation(user, cid, body.title)
        return {"ok": True}

    @r.delete("/api/conversations/{cid}")
    async def delete(cid: str, user: str = Depends(get_user)) -> dict:
        if not store.delete_conversation(user, cid):
            raise HTTPException(404, "Gespräch nicht gefunden.")
        return {"ok": True}

    # --- Cluster-Verbindungen --------------------------------------------------------------------
    def _manager():
        mgr = getattr(agent.registry, "connections", None)
        if mgr is None:
            raise HTTPException(404, "Cluster-Verbindungen sind in dieser Installation nicht verfügbar.")
        return mgr

    @r.get("/api/clusters")
    async def clusters(user: str = Depends(get_user)) -> dict:
        mgr = _manager()
        return {
            "clusters": [c.public() for c in mgr.list(user)],
            "profiles": store.connection_profile_list(user),
            "custom_enabled": settings.custom_clusters_enabled,
        }

    @r.post("/api/clusters")
    async def connect_cluster(body: ConnectIn, user: str = Depends(get_user)) -> dict:
        if not settings.custom_clusters_enabled:
            raise HTTPException(403, "Eigene Cluster-Verbindungen sind hier abgeschaltet.")
        pc = (
            CliCreds(body.pc_cli_user.strip() or "nutanix", body.pc_cli_password.get_secret_value())
            if body.pc_cli_password.get_secret_value()
            else None
        )
        pe = (
            CliCreds(body.pe_cli_user.strip() or "nutanix", body.pe_cli_password.get_secret_value())
            if body.pe_cli_password.get_secret_value()
            else None
        )
        try:
            conn = await _manager().connect(
                user,
                host=body.host,
                prism_user=body.prism_user,
                prism_password=body.prism_password.get_secret_value(),
                prism_api_key=body.prism_api_key.get_secret_value(),
                name=body.name,
                verify_tls=body.verify_tls,
                pc_cli=pc,
                pe_cli=pe,
            )
        except ToolError as exc:
            raise HTTPException(400, str(exc)) from exc
        store.connection_profile_save(
            user,
            "nutanix",
            conn.name,
            conn.host,
            body.prism_user.strip(),
            body.verify_tls,
            body.pc_cli_user.strip(),
            body.pe_cli_user.strip(),
        )
        return conn.public()

    @r.post("/api/clusters/vcenter")
    async def connect_vcenter(body: ConnectVcenterIn, user: str = Depends(get_user)) -> dict:
        if not settings.custom_clusters_enabled:
            raise HTTPException(403, "Eigene vCenter-Verbindungen sind hier abgeschaltet.")
        try:
            conn = await _manager().connect_vcenter(
                user,
                host=body.host,
                username=body.username,
                password=body.password.get_secret_value(),
                name=body.name,
                verify_tls=body.verify_tls,
            )
        except ToolError as exc:
            raise HTTPException(400, str(exc)) from exc
        store.connection_profile_save(
            user,
            "vmware",
            conn.name,
            conn.host,
            body.username.strip(),
            body.verify_tls,
        )
        return conn.public()

    @r.delete("/api/cluster-profiles/{profile_id}")
    async def delete_cluster_profile(profile_id: str, user: str = Depends(get_user)) -> dict:
        if not store.connection_profile_delete(user, profile_id):
            raise HTTPException(404, "Dieses gespeicherte Verbindungsprofil gibt es nicht (mehr).")
        return {"ok": True}

    @r.delete("/api/clusters/{cluster_id}")
    async def disconnect_cluster(cluster_id: str, user: str = Depends(get_user)) -> dict:
        if not await _manager().delete(user, cluster_id):
            raise HTTPException(
                404, "Diese Verbindung gibt es nicht (mehr). Der Standard-Cluster lässt sich nicht trennen."
            )
        return {"ok": True}

    @r.post("/api/approvals/{approval_id}")
    async def decide(approval_id: str, body: DecisionIn, user: str = Depends(get_user)) -> dict:
        if not broker.decide(user, approval_id, body.decision == "approve"):
            raise HTTPException(
                404,
                "Diese Freigabe gibt es nicht (mehr), sie gehört einem anderen Benutzer oder ist schon entschieden.",
            )
        return {"ok": True}

    @r.get("/api/audit")
    async def audit(user: str = Depends(get_user)) -> list[dict]:
        return store.audit_list(user)

    @r.get("/api/reports")
    async def reports(user: str = Depends(get_user)) -> list[dict]:
        return store.report_list(user)

    @r.get("/api/favorites")
    async def favorites(user: str = Depends(get_user)) -> list[dict]:
        return store.favorite_list(user)

    @r.post("/api/favorites")
    async def add_favorite(body: FavoriteIn, user: str = Depends(get_user)) -> dict:
        return store.favorite_add(user, body.label, body.prompt)

    @r.delete("/api/favorites/{favorite_id}")
    async def delete_favorite(favorite_id: int, user: str = Depends(get_user)) -> dict:
        if not store.favorite_delete(user, favorite_id):
            raise HTTPException(404, "Favorit nicht gefunden.")
        return {"ok": True}

    @r.post("/api/feedback")
    async def add_feedback(body: FeedbackIn, user: str = Depends(get_user)) -> dict:
        try:
            return store.feedback_add(user, body.message_id, body.rating, body.note)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @r.get("/api/trends")
    async def trends(cluster: str | None = None, user: str = Depends(get_user)) -> list[dict]:
        return store.trend_list(user, cluster)

    @r.post("/api/trends")
    async def save_trend(body: TrendIn, user: str = Depends(get_user)) -> dict:
        if body.message_id is not None and not store.tool_message_belongs(user, body.message_id):
            raise HTTPException(404, "Health-Check nicht gefunden.")
        return store.trend_add(user, body.cluster, body.content)

    @r.get("/api/schedules")
    async def schedules(user: str = Depends(get_user)) -> list[dict]:
        return store.schedule_list(user)

    @r.post("/api/schedules")
    async def add_schedule(body: ScheduleIn, user: str = Depends(get_user)) -> dict:
        return store.schedule_add(user, body.label, body.prompt, body.cadence, body.cluster)

    @r.delete("/api/schedules/{schedule_id}")
    async def delete_schedule(schedule_id: int, user: str = Depends(get_user)) -> dict:
        if not store.schedule_delete(user, schedule_id):
            raise HTTPException(404, "Berichtsvorlage nicht gefunden.")
        return {"ok": True}

    @r.post("/api/reports")
    async def save_report(body: ReportIn, user: str = Depends(get_user)) -> dict:
        if body.tool not in agent.registry.names():
            raise HTTPException(400, "Unbekanntes Werkzeug als Berichtsquelle.")
        return store.report_add(user, body.title, body.tool, body.content, body.cluster)

    @r.get("/api/usage")
    async def usage(user: str = Depends(get_user)) -> dict:
        return agent.meter.snapshot(user)

    @r.get("/api/templates")
    async def templates(user: str = Depends(get_user)) -> list[dict]:
        have = set(registry.names())
        return [t.public(have) for t in TEMPLATES]

    @r.get("/api/templates/plans")
    async def template_plans(
        cluster_id: str | None = Query(default=None, max_length=64), user: str = Depends(get_user)
    ) -> dict:
        """Namen der Recovery Plans des gewählten Prism Central, für die Auswahl im Formular."""
        mgr = _manager()
        conn = mgr.get(user, cluster_id)
        if conn is None:
            raise HTTPException(404, "Dieser Cluster ist nicht (mehr) verbunden.")
        try:
            return {"plans": await plan_names(mgr, conn)}
        except ToolError as exc:
            raise HTTPException(400, str(exc)) from exc

    @r.post("/api/templates/run")
    async def template_run(body: TemplateRunIn, user: str = Depends(get_user)) -> StreamingResponse:
        if body.template not in BY_ID:
            raise HTTPException(404, "Diese Vorlage gibt es nicht.")

        async def gen() -> AsyncIterator[str]:
            turn = agent.run_template(
                user, body.template, body.action, body.params, body.conversation_id, body.cluster_id
            )
            try:
                async for ev in turn:
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            finally:
                await turn.aclose()

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @r.post("/api/chat")
    async def chat(body: ChatIn, user: str = Depends(get_user)) -> StreamingResponse:
        async def gen() -> AsyncIterator[str]:
            turn = agent.run_turn(user, body.message, body.conversation_id, body.cluster_id, body.lang)
            try:
                async for ev in turn:
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            finally:
                await turn.aclose()  # bei Verbindungsabbruch sofort aufräumen (offene Freigaben, Audit)

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    prefix = settings.prefix
    local_kb = getattr(registry, "local_kb", None)
    if (
        local_kb is not None
    ):  # Appliance: KB-Artikel aus der lokalen Datei anzeigen (Links /nutavault/kb/<nr> aus kb_search)

        @app.get("/nutavault/kb/{number}", include_in_schema=False)
        async def local_kb_article(number: str, user: str = Depends(get_user)) -> HTMLResponse:
            row = local_kb.article(number) if re.fullmatch(r"\d{1,7}", number) else None
            if row is None:
                raise HTTPException(
                    status_code=404, detail="Dieser Artikel ist im lokalen KB-Bestand nicht vorhanden."
                )
            original = (
                row["url"]
                if str(row["url"]).startswith("https://portal.nutanix.com/")
                else f"https://portal.nutanix.com/kb/{row['kb_number']}"
            )
            e = html.escape
            page = (
                '<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f"<title>KB-{e(str(row['kb_number']))} · {e(row['title'] or '')}</title>"
                f'<link rel="stylesheet" href="{e(prefix)}/static/app.css"></head><body class="ns kbpage"><main class="kbpage-main">'
                f'<p class="kbpage-note">Lokale Kopie aus dem NutaVault-Bestand dieser Appliance (Stand {e((row["modified"] or "")[:10])}). '
                f'Verbindlich ist immer der Originalartikel: <a href="{e(original)}" target="_blank" rel="noopener noreferrer">{e(original)}</a></p>'
                f"<h1>KB-{e(str(row['kb_number']))}: {e(row['title'] or '')}</h1>"
                f'<p class="kbpage-meta">{e(row["products"] or "")}{" · " if row["products"] and row["versions"] else ""}{e(row["versions"] or "")}</p>'
                f'<pre class="kbpage-text">{e(row["text"] or "")}</pre></main></body></html>'
            )
            return HTMLResponse(page)

    mcp_token = settings.mcp_token.get_secret_value()
    if mcp_token:
        mcp = McpServer(agent, mcp_token, settings.mcp_user)

        @app.post(f"{prefix}/mcp", include_in_schema=False)
        async def mcp_endpoint(request: Request) -> Response:
            if not mcp.authorized(request.headers.get("authorization")):
                return JSONResponse(
                    {"detail": "Nicht angemeldet"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
                )
            try:
                msg = await request.json()
            except ValueError:
                return JSONResponse(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Kein gültiges JSON"}}
                )
            if isinstance(msg, list):
                outs = [o for o in [await mcp.handle(m) for m in msg] if o is not None]
                return JSONResponse(outs) if outs else Response(status_code=202)
            out = await mcp.handle(msg)
            return JSONResponse(out) if out is not None else Response(status_code=202)

        @app.get(f"{prefix}/mcp", include_in_schema=False)
        async def mcp_get() -> Response:
            return Response(status_code=405, headers={"Allow": "POST"})

    app.include_router(r, prefix=prefix)
    app.mount(f"{prefix}/static", StaticFiles(directory=STATIC_DIR), name="static")
    if prefix:

        @app.get(prefix, include_in_schema=False)
        async def _slash() -> RedirectResponse:
            return RedirectResponse(prefix + "/")

    @app.exception_handler(HTTPException)
    async def http_exc(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    app.state.agent, app.state.store = agent, store
    return app


def app_factory() -> FastAPI:  # uvicorn nutallm.main:app_factory --factory
    return create_app()
