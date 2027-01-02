from __future__ import annotations

import json
from urllib.error import HTTPError, URLError

import asyncio
import base64
import hashlib
import hmac
import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import ai_extract
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from nutaflow_desktop.ai_providers import ProviderConnection, ProviderError, call_provider, test_provider
from nutaflow_desktop.config_store import AIConnection, ConfigStore, PrismProfile
from nutaflow_desktop.desktop_update import DesktopUpdate
from nutaflow_desktop.prism import PrismError, import_prism_central
from nutaflow_desktop.projects import ProjectConflict, ProjectStore, project_progress, sanitize_project


# Turns on the transition between the tools. It stands inline at the top of every page: from a style sheet it can
# arrive after the browser has looked for it, and Chromium then drops the transition with an error.
TRANSITION_RULE = (
    "@media (min-width:901px) and (prefers-reduced-motion:no-preference) {@view-transition {navigation:auto}}"
)
TRANSITION_HASH = base64.b64encode(hashlib.sha256(TRANSITION_RULE.encode()).digest()).decode()


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    data: dict[str, Any]


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    data: dict[str, Any] | None = None
    base: str | None = None


class ProfileInput(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=120)
    hosts: list[str]
    username: str = Field(min_length=1, max_length=200)
    password: str = ""
    verify_tls: bool = True
    save_password: bool = True


class PrismConnectInput(BaseModel):
    profile_id: str | None = None
    hosts: list[str] = []
    username: str = ""
    password: str = ""
    verify_tls: bool = True


class AIInput(BaseModel):
    provider: str
    name: str = ""
    base_url: str
    model: str
    verify_tls: bool = True
    api_key: str = ""
    save_secret: bool = True


class AIRole(BaseModel):
    key: str
    label: str
    kind: str
    vlan: bool = False


class AIProduct(BaseModel):
    id: str
    name: str


class AIExtractInput(BaseModel):
    text: str
    roles: list[AIRole]
    products: list[AIProduct] = []
    transient: AIInput | None = None


class NutaDocPrismConnectInput(BaseModel):
    host: str
    username: str
    password: str = ""
    verify_ssl: bool = False
    cvm_cli_username: str | None = None
    cvm_cli_password: str | None = None
    ndb_host: str | None = None
    ndb_username: str | None = None
    ndb_password: str | None = None


class TextMessage(BaseModel):
    role: Literal["system", "user"]
    content: str = Field(max_length=20000)


class TextSuggestionInput(BaseModel):
    messages: list[TextMessage] = Field(min_length=1, max_length=4)


def _profile_payload(store: ConfigStore, profile: PrismProfile) -> dict[str, Any]:
    payload = profile.__dict__.copy()
    try:
        payload["has_password"] = bool(store.prism_password(profile.id))
    except Exception:
        payload["has_password"] = False
    return payload


def _provider_connection(data: AIInput | None, store: ConfigStore) -> ProviderConnection:
    if data is not None:
        api_key = data.api_key
        return ProviderConnection(data.provider, data.base_url, data.model, data.verify_tls, api_key)
    saved = store.load().ai
    try:
        api_key = store.ai_secret() or ""
    except Exception:
        api_key = ""
    return ProviderConnection(saved.provider, saved.base_url, saved.model, saved.verify_tls, api_key)


def create_app(
    *,
    config_store: ConfigStore | None = None,
    project_store: ProjectStore | None = None,
    frontend_path: Path | None = None,
    assets_path: Path | None = None,
    vendor_path: Path | None = None,
    nutapi_path: Path | None = None,
    nutapi_design_css: Path | None = None,
    nutapi_live_path: Path | None = None,
    nutadoc_app: Any | None = None,
    session_token: str = "development",
    allowed_hosts: set[str] | None = None,
    desktop_update: DesktopUpdate | None = None,
    request_update_restart: Callable[[Path], None] | None = None,
) -> FastAPI:
    app = FastAPI(title="NutaStack Desktop", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config_store = config_store or ConfigStore()
    app.state.project_store = project_store or ProjectStore()
    app.state.frontend_path = frontend_path
    app.state.assets_path = assets_path or Path(__file__).with_name("static")
    app.state.vendor_path = vendor_path
    app.state.nutapi_path = nutapi_path
    app.state.nutapi_design_css = nutapi_design_css
    app.state.session_token = session_token
    app.state.allowed_hosts = allowed_hosts or {"testserver"}
    language_path = app.state.config_store.data_dir / "language.txt"
    language_codes = frozenset("de en fr es it pt nl pl cs sv da fi el ro hu uk tr ru zh hes".split())
    language_script = '<script src="/stack-language.js"></script>'
    shared_lock = asyncio.Lock()
    shared: dict[str, Any] = {}

    def session_cookie(request: Request) -> str:
        # Browsers share cookies across ports on the same host.
        port = request.url.port
        return f"nutaflow_desktop_{port}" if port else "nutaflow_desktop"

    @app.middleware("http")
    async def desktop_guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        host = request.headers.get("host", "")
        if host not in request.app.state.allowed_hosts:
            return Response("Forbidden host", status_code=403)
        origin = request.headers.get("origin")
        if origin and origin not in {f"http://{host}", f"https://{host}"}:
            return Response("Forbidden origin", status_code=403)
        public = request.url.path in {"/healthz", "/desktop/session", "/", "/desktop.js", "/desktop.css", "/stack.css"}
        protected_api = request.url.path.startswith(("/api/", "/nutaflow/api/", "/nutadoc/api/", "/nutapi/api/", "/nutacheck/api/", "/nutallm/"))
        document = request.headers.get("sec-fetch-dest") == "document" or (
            "text/html" in request.headers.get("accept", "") and request.method == "GET"
        )
        if (protected_api and not public) or (document and request.url.path not in {"/desktop/session", "/healthz"}):
            cookie = request.cookies.get(session_cookie(request), "")
            if not cookie.isascii() or not hmac.compare_digest(cookie, request.app.state.session_token):
                message = "Die lokale NutaStack-Sitzung fehlt oder ist abgelaufen."
                if document:
                    return HTMLResponse(
                        '<!doctype html><html lang="de"><meta charset="utf-8"><title>NutaStack</title>'
                        '<main style="font:18px/1.6 system-ui;max-width:36em;margin:12vh auto;padding:2em">'
                        '<h1>NutaStack</h1><p>' + message + '</p>'
                        '<p>Beende NutaStack und starte die Anwendung erneut. '
                        'Verwende den automatisch geöffneten Tab.</p></main></html>',
                        status_code=403, headers={"Cache-Control": "no-store"},
                    )
                return JSONResponse({"detail": message}, status_code=403)
        if request.url.path.startswith('/nutallm/'):
            request.scope['headers'] = [(k,v) for k,v in request.scope['headers'] if k.lower()!=b'x-forwarded-user'] + [(b'x-forwarded-user',b'desktop')]
        response = await call_next(request)
        if request.url.path.rstrip('/') == '/nutallm' and 'text/html' in response.headers.get('content-type',''):
            body = b''.join([chunk async for chunk in response.body_iterator]).decode()
            body = body.replace('<script src="static/nutastack-switch.js?v=20261013"></script>','')
            body = body.replace('</head>','<script defer src="/nutallm-desktop.js"></script></head>')
            headers=dict(response.headers)
            headers.pop('content-length',None)
            headers['cache-control']='no-store'
            # NutaLLM allows no inline styles. This one rule is let through by its hash.
            headers['content-security-policy']=headers.get('content-security-policy','').replace("style-src 'self'",f"style-src 'self' 'sha256-{TRANSITION_HASH}'")
            return HTMLResponse(add_navigation(body,'nutallm',request),headers=headers)

        if request.url.path.rstrip("/") == "/nutadoc" and "text/html" in response.headers.get("content-type", ""):
            chunks = [chunk async for chunk in response.body_iterator]
            body = b"".join(chunks).decode("utf-8")
            body = body.replace(
                '<h2>Dokumentvorschau</h2>',
                '<button type="button" class="btn secondary" '
                '@click="reportPreview = \'\'; $nextTick(() => document.getElementById(\'reportProfile\')?.focus())">'
                '← Zurück zu den Reportoptionen</button><h2>Dokumentvorschau</h2>',
                1,
            )
            body = body.replace("</body>", '<script defer src="/nutadoc-desktop.js"></script></body>', 1)
            headers = dict(response.headers)
            headers.pop("content-length", None)
            headers["cache-control"] = "no-store"
            return HTMLResponse(add_navigation(body, "nutadoc", request), status_code=response.status_code, headers=headers)
        return response

    def add_navigation(html: str, current: str, request: Request) -> str:
        items = (
            ("home", "/", "NutaStack"),
            ("nutacheck", "/nutacheck/", "NutaCheck"),
            ("nutaflow", "/nutaflow/", "NutaFlow"),
            ("nutadoc", "/nutadoc/", "NutaDoc"),
            ("nutapi", "/nutapi/", "NutAPI"),
            ("nutallm", "/nutallm/", "NutaLLM"),
        )
        links = []
        for key, url, label in items:
            active = ' aria-current="page"' if key == current else ""
            links.append(f'<a href="{url}"{active}>{label}</a>')
        from nutaflow_desktop.updates import CURRENT_TAG

        version = CURRENT_TAG.removeprefix("v")
        information = (
            '<p class="side-version" data-no-i18n>NutaStack · X-Mas Edition '
            f'<span class="stack-version-number">{version}</span></p>'
        )
        nav = '<nav class="stack-navigation" aria-label="NutaStack">' + "".join(links) + information + "</nav>"
        # The project state comes with the page, so the sidebar is complete at the first paint.
        # It holds customer names and is therefore only sent within a valid session.
        cookie = request.cookies.get(session_cookie(request), "")
        if cookie.isascii() and hmac.compare_digest(cookie, app.state.session_token):
            state = json.dumps(workspace_state()).replace("<", "\\u003c")
            nav += f'<script type="application/json" id="stack-state">{state}</script>'
        shell = '<link rel="stylesheet" href="/stack-shell.css"><link rel="stylesheet" href="/stack-side.css"><link rel="stylesheet" href="/stack-look.css"><link rel="stylesheet" href="/stack-extras.css"><script defer src="/stack-extras.js"></script><script defer src="/stack-season.js"></script>'
        if 'rel="icon"' not in html:
            # Seen in the browser tab of the server edition.
            shell += (
                "<link rel=\"icon\" href=\"data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none'"
                " stroke='%232f9e5b' stroke-width='2' stroke-linejoin='round'><path d='M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5'/></svg>\">"
            )
        # The first paint waits for the whole document, so a page change goes from one finished page to the next.
        shell += '<link rel="expect" href="#stack-end" blocking="render">'
        start, end, rest = html.rpartition("</body>")
        html = start + ('<i id="stack-end" hidden></i>' if end else "") + end + rest
        html = html.replace("<head>", f"<head><style>{TRANSITION_RULE}</style>" + language_script, 1).replace("</head>", shell + "</head>", 1)
        return re.sub(r"<body(?:\s[^>]*)?>", lambda match: match[0] + nav, html, count=1)

    @app.get('/nutallm-desktop.js')
    async def llm_desktop_script():
        return Response((app.state.assets_path/'nutallm-desktop.js').read_text(encoding='utf-8'), media_type='application/javascript')

    @app.get('/ai-settings.js')
    async def global_ai_script(request: Request) -> Response:
        return Response((request.app.state.assets_path/'ai-settings.js').read_text(encoding='utf-8'), media_type='application/javascript')

    @app.get('/fonts/{name}')
    async def font(name: str, request: Request) -> Response:
        fonts = {path.name: path for path in (request.app.state.assets_path / 'fonts').glob('*.woff2')}
        if name not in fonts:
            raise HTTPException(404, 'Schrift nicht gefunden')
        return Response(fonts[name].read_bytes(), media_type='font/woff2',
                        headers={'Cache-Control': 'private, max-age=604800'})

    @app.get('/stack-home.js')
    @app.get('/stack-side.css')
    @app.get('/stack-look.css')
    @app.get('/stack-extras.css')
    @app.get('/stack-extras.js')
    @app.get('/stack-season.js')
    @app.get('/stack-games-core.js')
    @app.get('/stack-games.js')
    async def shared_extras_asset(request: Request) -> Response:
        name=request.url.path.removeprefix('/')
        kind='text/css' if name.endswith('.css') else 'application/javascript'
        return Response((request.app.state.assets_path/name).read_text(encoding='utf-8'), media_type=kind)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/desktop/session", include_in_schema=False)
    async def desktop_session(token: str, request: Request) -> Response:
        if not hmac.compare_digest(token, request.app.state.session_token):
            raise HTTPException(403, "Ungültige Desktop-Sitzung")
        response = RedirectResponse("/", status_code=302)
        response.set_cookie(
            session_cookie(request), token, httponly=True, samesite="strict", secure=False, path="/", max_age=12 * 60 * 60
        )
        return response

    workspace_path = language_path.with_name("workspace.json")

    def read_workspace():
        try:
            return json.loads(workspace_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @app.put("/api/desktop/workspace", status_code=204)
    async def workspace(data: dict[str, Any], request: Request):
        key = str(data.get("id", ""))
        if key:
            try:
                request.app.state.project_store.get(key)
            except KeyError:
                raise HTTPException(404, "Unknown project")
        state = read_workspace()
        if "activity" in data:
            from nutaflow_desktop.projects import utc_now
            activity = data["activity"]
            if not key or not isinstance(activity, str) or activity not in {
                "home","products","network","extract","diagram","hardware","rack","reconcile","foundation","options","rules",
                "flowdiscovery","review","pcimport","doc","simulation","live"
            }:
                raise HTTPException(422, "Invalid activity")
            state.setdefault("activities", {})[key] = {"page": activity, "time": utc_now()}
        elif "grinch" in data:
            if not isinstance(data["grinch"], bool):
                raise HTTPException(422, "Invalid holiday preference")
            state["grinch"] = data["grinch"]
        elif "theme" in data:
            if data["theme"] not in ("light", "dark", "auto"):
                raise HTTPException(422, "Invalid theme")
            state["theme"] = data["theme"]
        elif "export" in data:
            if not key or not isinstance(data["export"], str) or len(data["export"]) > 64:
                raise HTTPException(422, "Invalid export timestamp")
            state.setdefault("exports", {})[key] = data["export"]
        elif "templates" in data:
            templates = data["templates"]
            allowed = {"title", "resource", "field", "op", "value", "sort", "limit", "fields"}
            if not key or not isinstance(templates, list) or len(templates) > 50 or any(
                not isinstance(t, dict) or set(t) != allowed or
                not isinstance(t["fields"], list) or len(t["fields"]) > 64 or
                not all(isinstance(v, str) and len(v) <= 256 for v in
                        [*t["fields"], *(t[f] for f in allowed - {"fields"})])
                for t in templates
            ):
                raise HTTPException(422, "Invalid query templates")
            state.setdefault("templates", {})[key] = templates
        else:
            state["project"] = key
        write_workspace(state)

    def write_workspace(state):
        workspace_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = workspace_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        tmp.replace(workspace_path)

    def matrix_file(key):
        from hashlib import sha256
        return workspace_path.parent / ("matrix-" + sha256(key.encode()).hexdigest() + ".json")

    @app.api_route("/api/desktop/matrix/{key}", methods=["GET", "PUT"])
    async def matrix_history(key: str, request: Request):
        try:
            project = request.app.state.project_store.get(key)
        except KeyError:
            raise HTTPException(404, "Unknown project")
        path = matrix_file(key)
        if request.method == "GET":
            return json.loads(path.read_text()) if path.exists() else {}
        item = await request.json()
        if not isinstance(item, dict) or not isinstance(item.get("environments"), list):
            raise HTTPException(422, "Missing environments")
        if len(json.dumps(item)) > 32_000_000:
            raise HTTPException(413, "Matrix too large")
        for entry in item["environments"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("rows"), list) or not all(
                isinstance(row, dict) for row in entry["rows"]
            ):
                raise HTTPException(422, "Invalid matrix")
        record = sanitize_project(item)
        record["revision"] = project["updated_at"] if item.get("saved") else "draft"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record), encoding="utf-8")
        tmp.replace(path)
        return {"revision": record["revision"]}

    @app.get("/api/desktop/workspace")
    async def active_workspace():
        return workspace_state()

    def workspace_state() -> dict[str, Any]:
        state = read_workspace()
        projects = app.state.project_store.list()
        key = state.get("project")
        active = next((p for p in projects if p["id"] == key), None)
        environment = ""
        source = "NutaFlow"
        progress = {}
        if active:
            data = app.state.project_store.get(key)["data"]
            source = data.get("inputSource") or "NutaFlow"
            progress = project_progress(data)
            environment = next((e.get("name", "") for e in data.get("environments") or []
                                if isinstance(e, dict) and e.get("id") == data.get("activeEnvId")), "")
        for project in projects:
            project["activity"] = state.get("activities", {}).get(project["id"])
            history = matrix_file(project["id"])
            if history.exists():
                project["matrix"] = json.loads(history.read_text())["revision"]
        return {"projects": projects, "active": active, "environment": environment, "source":source, "progress": progress,
                "grinch": state.get("grinch", False),
                "theme": state.get("theme", "auto"), "exports": state.get("exports", {}),
                "templates": state.get("templates", {}).get(key, []) if active else []}

    @app.get("/stack-language.js")
    async def stack_language_script(request: Request) -> Response:
        saved = language_path.read_text(encoding="utf-8").strip() if language_path.is_file() else None
        settings = json.dumps({"saved": saved if saved in language_codes else None})
        parts = ("stack-language.js", "suite-text.js", "stack-motion.js", "stack-catalog.js", "stack-side.js", "workspace.js")
        script = "\n;".join((request.app.state.assets_path / part).read_text(encoding="utf-8") for part in parts)
        return Response(f"window.nutaStackDesktopLanguage = {settings};\n{script}",
                        media_type="application/javascript", headers={"Cache-Control": "no-store"})

    @app.put("/api/desktop/language", status_code=204)
    async def save_language(data: dict[str, str]) -> Response:
        language = data.get("language")
        if language not in language_codes:
            raise HTTPException(422, "Unknown language")
        language_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = language_path.with_suffix(".tmp")
        temporary.write_text(language + "\n", encoding="utf-8")
        temporary.replace(language_path)
        return Response(status_code=204)

    @app.get("/nutapi-language.js")
    async def nutapi_language_script(request: Request) -> Response:
        script = request.app.state.assets_path / "nutapi-language.js"
        return Response(script.read_bytes(), media_type="application/javascript")

    @app.get("/portal-language.js")
    async def portal_language_script(request: Request) -> Response:
        script = request.app.state.assets_path / "portal-language.js"
        return Response(script.read_bytes(), media_type="application/javascript")

    @app.get("/updates.js")
    async def updates_script(request: Request) -> Response:
        script = request.app.state.assets_path / "updates.js"
        return Response(script.read_bytes(), media_type="application/javascript")

    @app.get("/api/desktop/updates")
    async def desktop_updates() -> Response:
        import httpx

        from nutaflow_desktop.updates import CURRENT_TAG, check_update

        try:
            if desktop_update is not None and request_update_restart is not None:
                selected = desktop_update.ready()
                if selected is not None:
                    return JSONResponse({
                        "status": "ready", "current": CURRENT_TAG,
                        "latest": desktop_update.ready_version(selected), "can_install": True,
                    }, headers={"Cache-Control": "no-store"})
            result = await check_update()
            result["can_install"] = bool(desktop_update and request_update_restart and result.get("signature_url"))
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise HTTPException(502, "Update-Prüfung fehlgeschlagen. Prüfe die Verbindung zu GitHub und versuche es erneut.") from error

    @app.post("/api/desktop/updates/install", status_code=202)
    async def install_desktop_update() -> Response:
        if desktop_update is None or request_update_restart is None:
            raise HTTPException(409, "In-app installation is unavailable")
        try:
            selected = await asyncio.to_thread(desktop_update.prepare)
        except Exception as error:
            logging.getLogger(__name__).warning("Desktop update preparation failed (%s)", type(error).__name__)
            raise HTTPException(502, "Update preparation failed") from error
        if selected is None:
            raise HTTPException(409, "No signed update is available")
        return JSONResponse(
            {"latest": desktop_update.ready_version(selected)},
            status_code=202,
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(request_update_restart, selected),
        )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        path = request.app.state.assets_path / "portal.html"
        from nutaflow_desktop.updates import CURRENT_TAG

        html = path.read_text(encoding="utf-8").replace("__NUTASTACK_BUILD__", CURRENT_TAG.removeprefix("v"))
        return HTMLResponse(add_navigation(html, "home", request), headers={"Cache-Control": "no-store"})

    @app.get("/nutaflow/", response_class=HTMLResponse)
    async def nutaflow_index(request: Request) -> HTMLResponse:
        if request.query_params.get('settings') == 'ai':
            return RedirectResponse('/#ai-settings',status_code=303)
        path = request.app.state.frontend_path
        if path is None or not path.is_file():
            raise HTTPException(500, "NutaFlow-Oberfläche fehlt")
        html = path.read_text(encoding="utf-8").replace('<body class="nf-nkp">', '<body>', 1)
        html = html.replace(
            "https://cdn.jsdelivr.net/npm/exceljs@4.4.0/dist/exceljs.min.js", "/vendor/exceljs.min.js"
        ).replace("https://cdn.jsdelivr.net/npm/docx@8.5.0/build/index.iife.js", "/vendor/docx.iife.js")
        additions = '<link rel="stylesheet" href="/desktop.css"><script defer src="/desktop.js"></script>'
        html = html.replace("</head>", additions + "</head>", 1)
        return HTMLResponse(add_navigation(html, "nutaflow", request), headers={"Cache-Control": "no-store"})

    @app.get("/nutaflow/3d/index.html")
    async def flow_explorer(request: Request) -> HTMLResponse:
        path = request.app.state.assets_path / "flow-explorer.html"
        return HTMLResponse(path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})

    @app.get("/nutaflow/3d/flow-game.js")
    @app.get("/nutaflow/3d/flow-guide.js")
    @app.get("/nutaflow/3d/flow-sound.js")
    @app.get("/nutaflow/3d/flow-trench.js")
    @app.get("/nutaflow/3d/flow-flight.js")
    @app.get("/nutaflow/3d/flow-game.css")
    @app.get("/nutaflow/3d/flow-drive.js")
    @app.get("/nutaflow/3d/flow-city.js")
    @app.get("/nutaflow/3d/flow-threats.js")
    @app.get("/nutaflow/3d/flow-map.js")
    @app.get("/nutaflow/3d/flow-show.js")
    @app.get("/nutaflow/3d/flow-quality.js")
    @app.get("/nutaflow/3d/flow-car.js")
    @app.get("/nutaflow/3d/flow-drive-sound.js")
    @app.get("/nutaflow/3d/flow-levels.js")
    @app.get("/nutaflow/3d/flow-worlds.js")
    @app.get("/nutaflow/3d/flow-signs.js")
    @app.get("/nutaflow/3d/flow-neon.js")
    @app.get("/nutaflow/3d/flow-glider.js")
    @app.get("/nutaflow/3d/flow-life.js")
    @app.get("/nutaflow/3d/flow-crypt.js")
    @app.get("/nutaflow/3d/flow-crypt-map.js")
    @app.get("/nutaflow/3d/flow-crypt-look.js")
    @app.get("/nutaflow/3d/flow-crypt-beings.js")
    @app.get("/nutaflow/3d/flow-crypt-loot.js")
    @app.get("/nutaflow/3d/flow-crypt-sound.js")
    @app.get("/nutaflow/3d/flow-levels.css")
    @app.get("/nutaflow/3d/flow-drive.css")
    @app.get("/nutaflow/3d/flow-crypt.css")
    @app.get("/nutaflow/3d/three.min.js")
    async def flow_game(request: Request) -> Response:
        path = request.app.state.assets_path / request.url.path.rpartition("/")[2]
        kind = "text/css" if path.suffix == ".css" else "application/javascript"
        return Response(path.read_bytes(), media_type=kind, headers={"Cache-Control": "no-cache"})

    @app.get("/nutaflow/3d/levels/{name}.webp")
    async def flow_level(name: str, request: Request) -> Response:
        path = request.app.state.assets_path / "levels" / f"{name}.webp"
        # Only names of levels, so nobody reaches other files.
        if not name.isalnum() or not path.is_file():
            raise HTTPException(404)
        return Response(path.read_bytes(), media_type="image/webp", headers={"Cache-Control": "no-cache"})

    @app.get("/nutaflow/nutaflow-logo-full.webp")
    async def nutaflow_logo(request: Request) -> Response:
        logo = request.app.state.frontend_path.with_name("nutaflow-logo-full.webp")
        return Response(logo.read_bytes(), media_type="image/webp")

    @app.get("/license", response_class=HTMLResponse)
    async def license_page() -> HTMLResponse:
        from html import escape
        from nutaflow_desktop.launcher import resource_path

        folder = resource_path("licenses")
        project = folder / "LICENSE"
        if not project.is_file():
            project = resource_path("LICENSE")
        license_text = escape(project.read_text(encoding="utf-8"))
        return HTMLResponse(
            '<!doctype html><html lang="de"><head><meta charset="utf-8"><title>MIT-Lizenz · NutaStack</title>'
            '<link rel="stylesheet" href="/stack.css"></head><body><main>'
            '<p><a href="/">← NutaStack</a></p><h1>MIT-Lizenz</h1>'
            f'<pre style="white-space:pre-wrap">{license_text}</pre></main></body></html>'
        )

    @app.get("/stack-shell.css")
    async def stack_shell_css(request: Request) -> Response:
        css = (request.app.state.assets_path / "stack-shell.css").read_bytes()
        return Response(css, media_type="text/css")

    @app.get("/stack.css")
    async def stack_css(request: Request) -> Response:
        return Response(
            (request.app.state.assets_path / "stack.css").read_text(encoding="utf-8"),
            media_type="text/css",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/stack-prism.js")
    async def stack_prism_js(request: Request) -> Response:
        source = request.app.state.assets_path / "stack-prism.js"
        return Response(source.read_text(encoding="utf-8"), media_type="application/javascript")

    @app.get("/desktop.js")
    async def desktop_js(request: Request) -> Response:
        return Response(
            (request.app.state.assets_path / "desktop.js").read_text(encoding="utf-8"),
            media_type="application/javascript",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/desktop.css")
    async def desktop_css(request: Request) -> Response:
        return Response(
            (request.app.state.assets_path / "desktop.css").read_text(encoding="utf-8"),
            media_type="text/css",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/nutadoc-desktop.js")
    async def nutadoc_desktop_js(request: Request) -> Response:
        script = (request.app.state.assets_path / "nutadoc-desktop.js").read_text(encoding="utf-8")
        return Response(script, media_type="application/javascript", headers={"Cache-Control": "no-store"})

    @app.get("/vendor/{filename}")
    async def frontend_vendor(filename: str, request: Request) -> Response:
        if filename not in {"exceljs.min.js", "docx.iife.js"} or request.app.state.vendor_path is None:
            raise HTTPException(404)
        return Response(
            (request.app.state.vendor_path / filename).read_bytes(),
            media_type="application/javascript",
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )

    @app.get("/nutacheck/", response_class=HTMLResponse)
    async def nutacheck_index(request: Request) -> HTMLResponse:
        html = (request.app.state.assets_path / "nutacheck.html").read_text(encoding="utf-8")
        return HTMLResponse(add_navigation(html, "nutacheck", request), headers={"Cache-Control": "no-store"})

    @app.get("/nutacheck/{filename}")
    async def nutacheck_asset(filename: str, request: Request) -> Response:
        types = {"nutacheck.js": "application/javascript", "nutacheck.css": "text/css"}
        if filename not in types:
            raise HTTPException(404)
        return Response((request.app.state.assets_path / filename).read_bytes(), media_type=types[filename],
                        headers={"Cache-Control": "no-store"})

    @app.get("/nutacheck/api/prefill")
    async def nutacheck_prefill(request: Request) -> dict[str, Any]:
        from nutaflow_desktop.nutacheck import prefill

        key = read_workspace().get("project")
        try:
            project = request.app.state.project_store.get(key) if key else None
        except KeyError:
            project = None
        return {"project": project["name"], **prefill(project["data"])} if project else {"project": None}

    @app.post("/nutacheck/api/run")
    async def nutacheck_run(request: Request) -> Response:
        from starlette.concurrency import run_in_threadpool
        from nutaflow_desktop.nutacheck import CheckInputError, run

        raw = await request.body()
        try:
            body = json.loads(raw) if len(raw) <= 65536 else None
            if not isinstance(body, dict):
                raise CheckInputError("input")
            return JSONResponse(await run_in_threadpool(run, body))
        except CheckInputError as error:
            return JSONResponse({"code": error.code, "value": error.value}, status_code=422)
        except ValueError:
            return JSONResponse({"code": "input", "value": ""}, status_code=422)

    @app.get("/nutapi/", response_class=HTMLResponse)
    async def nutapi_index(request: Request) -> HTMLResponse:
        root = request.app.state.nutapi_path
        if root is None or not (root / "index.html").is_file():
            raise HTTPException(500, "NutAPI-Oberfläche fehlt")
        html = (root / "index.html").read_text(encoding="utf-8")
        html = html.replace("<html ", '<html data-stack-surface="nutapi" ', 1)
        html = html.replace('<body class="simulator">', '<body class="simulator stack-api-simulator">', 1)
        # The vendored website nav also links to its public-site-only sibling sections
        # (API Bible, NKP & NAI, About) that this desktop build doesn't bundle.
        # The desktop shell supplies the navigation for this view.
        html = re.sub(
            r'<nav class="navlinks"[^>]*>.*?</nav>',
            "",
            html,
            count=1,
            flags=re.DOTALL,
        )
        html = html.replace('href="../"', 'href="/"').replace('href="../#projects"', 'href="/"')
        html = html.replace('href="../#project-nutapi"', 'href="/"')
        html = html.replace(
            '<a href="../api-bible/" data-i18n="docs">Mehr in der API Bible →</a>',
            '<a href="https://nutastack.de/api-bible/" target="_blank" rel="noopener noreferrer" data-i18n="docs">Mehr in der API Bible →</a>',
        )
        html = html.replace("</main>", '<p><a href="/nutapi/live/">Prism live abfragen</a></p></main>', 1)
        for label in ("build", "resource", "request", "copy", "results"):
            html = html.replace(f'data-i18n="{label}"', f'data-i18n="{label}" data-nutapi-locale="{label}"', 1)
        html = html.replace('>← Zurück zu NutaStack</a>', '><span data-nutapi-locale="home">← Zurück zu NutaStack</span></a>')
        html = html.replace("</head>", '<script defer src="/nutapi-language.js"></script></head>', 1)
        return HTMLResponse(add_navigation(html, "nutapi", request), headers={"Cache-Control": "no-store"})

    @app.get("/nutapi/style.css")
    async def nutapi_css(request: Request) -> Response:
        css = (request.app.state.nutapi_path / "style.css").read_text(encoding="utf-8")
        return Response(css, media_type="text/css")

    @app.get("/nutapi/app.js")
    async def nutapi_js(request: Request) -> Response:
        script = (request.app.state.nutapi_path / "app.js").read_text(encoding="utf-8")
        return Response(script, media_type="application/javascript")

    @app.get("/nutapi/live/", response_class=HTMLResponse)
    async def nutapi_live(request: Request) -> HTMLResponse:
        if nutapi_live_path is None:
            raise HTTPException(404)
        html = (nutapi_live_path / "index.html").read_text(encoding="utf-8")
        for text, label in (("Abfrage zusammenstellen", "build"), ("Was möchtest du abfragen?", "resource"),
                            ("Der API-Aufruf", "request"), ("Ergebnis", "results")):
            html = html.replace(f">{text}<", f'><span data-nutapi-locale="{label}">{text}</span><', 1)
        html = html.replace("</head>", '<script defer src="/nutapi-language.js"></script></head>', 1)
        return HTMLResponse(add_navigation(html, "nutapi", request), headers={"Cache-Control": "no-store"})

    @app.get("/nutapi/live/{filename}")
    async def nutapi_live_asset(filename: str) -> Response:
        types = {"app.js": "application/javascript", "extras.js": "application/javascript",
                 "profiles.js": "application/javascript", "style.css": "text/css"}
        if nutapi_live_path is None or filename not in types:
            raise HTTPException(404)
        return Response((nutapi_live_path / filename).read_bytes(), media_type=types[filename])

    @app.post("/nutapi/api/query")
    async def nutapi_query(request: Request) -> Response:
        from starlette.concurrency import run_in_threadpool
        from nutaflow_desktop.nutapi import run_query
        from nutaflow_desktop.prism import normalize_host

        try:
            raw = await request.body()
            if len(raw) > 16384:
                raise ValueError("Anfrage zu groß.")
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError("Ungültige Anfrage.")
            if body.get("profile_id"):
                credentials = PrismConnectInput(profile_id=body["profile_id"], password=body.get("password", ""))
                hosts, username, password, verify = prism_credentials(credentials, request)
                host = body.get("profile_host")
                if body.get("target") != "Prism Central" or host not in hosts:
                    raise ValueError("Bitte einen Prism-Central-Host aus dem Profil wählen.")
                body.update(url=f"https://{normalize_host(host)}", username=username,
                            password=password, verify=verify)
            if not body.get("username") or not body.get("password"):
                raise ValueError("Prism-Benutzer und Kennwort erforderlich.")
            return JSONResponse(await run_in_threadpool(run_query, body))
        except HTTPException as error:
            return JSONResponse({"error": error.detail}, status_code=error.status_code)
        except HTTPError as error:
            return JSONResponse({"error": f"Prism antwortet mit HTTP {error.code}."}, status_code=502)
        except (URLError, OSError):
            return JSONResponse({"error": "Prism nicht erreichbar. Adresse, Netzwerk und Zertifikat prüfen."}, status_code=502)
        except (ValueError, KeyError, TypeError) as error:
            return JSONResponse({"error": str(error)}, status_code=400)

    @app.post("/nutapi/api/xlsx")
    async def nutapi_xlsx(request: Request) -> Response:
        from starlette.concurrency import run_in_threadpool
        from nutaflow_desktop.nutapi import make_xlsx

        try:
            raw = await request.body()
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError("Export zu groß.")
            payload = json.loads(raw)
            return Response(await run_in_threadpool(make_xlsx, payload["items"]),
                            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        except (ValueError, KeyError, TypeError) as error:
            return JSONResponse({"error": str(error)}, status_code=400)

    @app.get("/assets/nutastack-design.css")
    async def nutapi_design(request: Request) -> Response:
        path = request.app.state.nutapi_design_css
        if path is None or not path.is_file():
            raise HTTPException(404)
        return Response(path.read_text(encoding="utf-8"), media_type="text/css")

    @app.get("/api/desktop/projects")
    async def list_projects(request: Request) -> list[dict[str, Any]]:
        return request.app.state.project_store.list()

    @app.get("/nutaflow/api/whoami")
    async def nutaflow_whoami() -> dict[str, str]:
        return {"user": "Lokal"}

    def native_project_summary(item: dict[str, Any]) -> dict[str, Any]:
        data = item.get("data") or {}
        return {
            "id": item["id"], "name": item["name"], "username": "Lokal",
            "created_at": item["created_at"], "updated_at": item["updated_at"],
            "version": data.get("version"), "productsOn": data.get("productsOn", {}),
        }

    @app.get("/nutaflow/api/projects")
    async def native_list_projects(request: Request) -> list[dict[str, Any]]:
        store: ProjectStore = request.app.state.project_store
        return [native_project_summary(store.get(item["id"])) for item in store.list()]

    @app.post("/api/desktop/projects", status_code=201)
    async def create_project(data: ProjectInput, request: Request) -> dict[str, Any]:
        return request.app.state.project_store.create(data.name, data.data)

    @app.post("/nutaflow/api/projects", status_code=201)
    async def native_create_project(data: ProjectInput, request: Request) -> dict[str, Any]:
        return {**request.app.state.project_store.create(data.name, data.data), "username": "Lokal"}

    @app.get("/api/desktop/projects/{project_id}")
    async def get_project(project_id: str, request: Request) -> dict[str, Any]:
        try:
            return request.app.state.project_store.get(project_id, touch=True)
        except KeyError as exc:
            raise HTTPException(404, "Projekt nicht gefunden") from exc

    @app.get("/api/desktop/projects/{project_id}/export")
    async def export_project(project_id: str, request: Request) -> dict[str, Any]:
        try:
            project = request.app.state.project_store.get(project_id)
        except KeyError as exc:
            raise HTTPException(404, "Projekt nicht gefunden") from exc
        return sanitize_project(project["data"])

    @app.get("/nutaflow/api/projects/{project_id}")
    async def native_get_project(project_id: str, request: Request) -> dict[str, Any]:
        project = await get_project(project_id, request)
        return {**project, "username": "Lokal"}

    @app.put("/api/desktop/projects/{project_id}")
    async def update_project(project_id: str, data: ProjectUpdate, request: Request) -> dict[str, Any]:
        try:
            return request.app.state.project_store.update(project_id, name=data.name, data=data.data, base=data.base)
        except ProjectConflict as exc:
            raise HTTPException(409, "Projekt wurde in einem anderen Fenster geändert") from exc
        except KeyError as exc:
            raise HTTPException(404, "Projekt nicht gefunden") from exc

    @app.put("/nutaflow/api/projects/{project_id}")
    async def native_update_project(project_id: str, data: ProjectUpdate, request: Request) -> dict[str, Any]:
        project = await update_project(project_id, data, request)
        return {**project, "username": "Lokal"}

    @app.post("/api/desktop/projects/{project_id}/duplicate", status_code=201)
    async def duplicate_project(project_id: str, request: Request) -> dict[str, Any]:
        try:
            return request.app.state.project_store.duplicate(project_id)
        except KeyError as exc:
            raise HTTPException(404, "Projekt nicht gefunden") from exc

    @app.delete("/api/desktop/projects/{project_id}", status_code=204)
    async def delete_project(project_id: str, request: Request) -> Response:
        if not request.app.state.project_store.delete(project_id):
            raise HTTPException(404, "Projekt nicht gefunden")
        state = read_workspace()
        matrix_file(project_id).unlink(missing_ok=True)
        for field in ("templates", "exports", "activities"):
            state.get(field, {}).pop(project_id, None)
        if state.get("project") == project_id:
            state.pop("project")
        write_workspace(state)
        return Response(status_code=204)

    @app.delete("/nutaflow/api/projects/{project_id}", status_code=204)
    async def native_delete_project(project_id: str, request: Request) -> Response:
        return await delete_project(project_id, request)

    @app.post("/api/desktop/projects/sanitize")
    async def sanitize(data: dict[str, Any]) -> dict[str, Any]:
        clean = sanitize_project(data)
        return {"data": clean, "secrets_removed": clean != data}

    @app.get("/api/desktop/prism/profiles")
    async def list_profiles(request: Request) -> list[dict[str, Any]]:
        store: ConfigStore = request.app.state.config_store
        return [_profile_payload(store, profile) for profile in store.load().prism_profiles]

    @app.put("/api/desktop/prism/profiles/{profile_id}")
    async def put_profile(profile_id: str, data: ProfileInput, request: Request) -> dict[str, Any]:
        store: ConfigStore = request.app.state.config_store
        profile = PrismProfile(profile_id, data.name, data.hosts, data.username, data.verify_tls)
        try:
            saved = store.save_prism_profile(profile, data.password if data.save_password else None)
        except Exception as exc:
            raise HTTPException(503, "Der Betriebssystem-Schlüsselbund ist nicht verfügbar.") from exc
        return _profile_payload(store, saved)

    @app.post("/api/desktop/prism/profiles", status_code=201)
    async def post_profile(data: ProfileInput, request: Request) -> dict[str, Any]:
        profile = PrismProfile.create(
            name=data.name, hosts=data.hosts, username=data.username, verify_tls=data.verify_tls
        )
        return await put_profile(profile.id, data, request)

    @app.delete("/api/desktop/prism/profiles/{profile_id}", status_code=204)
    async def remove_profile(profile_id: str, request: Request) -> Response:
        if not request.app.state.config_store.delete_prism_profile(profile_id):
            raise HTTPException(404, "Profil nicht gefunden")
        return Response(status_code=204)

    @app.post("/api/desktop/prism/connect")
    async def connect_prism(data: PrismConnectInput, request: Request) -> dict[str, Any]:
        hosts, username, password, verify_tls = prism_credentials(data, request)
        try:
            return await import_prism_central(hosts, username, password, verify_tls=verify_tls)
        except PrismError as exc:
            raise HTTPException(exc.status, exc.message) from exc

    def prism_credentials(data: PrismConnectInput, request: Request) -> tuple[list[str], str, str, bool]:
        store: ConfigStore = request.app.state.config_store
        hosts, username, password, verify_tls = data.hosts, data.username, data.password, data.verify_tls
        profile: PrismProfile | None = None
        if data.profile_id:
            profile = next((item for item in store.load().prism_profiles if item.id == data.profile_id), None)
            if profile is None:
                raise HTTPException(404, "Prism-Profil nicht gefunden")
            hosts, username, verify_tls = profile.hosts, profile.username, profile.verify_tls
            if not password:
                try:
                    password = store.prism_password(profile.id) or ""
                except Exception as exc:
                    raise HTTPException(503, "Der Betriebssystem-Schlüsselbund ist nicht verfügbar.") from exc
        return hosts, username, password, verify_tls

    @app.get("/api/desktop/prism/shared")
    async def shared_prism() -> dict[str, Any]:
        return shared.copy()

    @app.delete("/api/desktop/prism/shared", status_code=204)
    async def disconnect_shared_prism() -> Response:
        async with shared_lock:
            session_id = shared.pop("doc_session", None)
            shared.clear()
            if session_id and nutadoc_app is not None:
                await nutadoc_app.state.prism_sessions.remove(session_id)
        return Response(status_code=204)

    @app.post("/api/desktop/prism/shared")
    async def connect_shared_prism(data: PrismConnectInput, request: Request) -> dict[str, Any]:
        async with shared_lock:
            hosts, username, password, verify_tls = prism_credentials(data, request)
            old_session = shared.pop("doc_session", None)
            shared.clear()
            if old_session and nutadoc_app is not None:
                await nutadoc_app.state.prism_sessions.remove(old_session)
            shared["status"] = "loading"
            calls = [import_prism_central(hosts, username, password, verify_tls=verify_tls)]
            if nutadoc_app is not None:
                calls.append(nutadoc_prism_connect(NutaDocPrismConnectInput(
                    host=", ".join(hosts), username=username, password=password, verify_ssl=verify_tls,
                ), request))
            results = await asyncio.gather(*calls, return_exceptions=True)
            flow = results[0]
            if isinstance(flow, dict):
                shared["flow"] = flow
            if len(results) == 2 and isinstance(results[1], Response):
                from app.api.collection import StartCollectionRequest, start_collection

                session_id = results[1].headers["X-NutaDoc-Session"]
                shared["doc_session"] = session_id
                scope = dict(request.scope, app=nutadoc_app)
                scope["headers"] = [(b"x-nutadoc-session", session_id.encode("ascii"))]
                job = await start_collection(
                    StartCollectionRequest(customer_name=hosts[0], created_by=username, collect_vms=True),
                    Request(scope),
                )
                shared["doc_job"] = job.model_dump()
            shared["status"] = "ready" if "flow" in shared or "doc_job" in shared else "failed"
            shared["errors"] = [
                name for name, result in zip(("NutaFlow", "NutaDoc"), results, strict=False)
                if isinstance(result, BaseException)
            ]
            return shared.copy()

    @app.get("/api/desktop/ai")
    async def get_ai(request: Request) -> dict[str, Any]:
        store: ConfigStore = request.app.state.config_store
        ai = store.load().ai
        payload = ai.__dict__.copy()
        try:
            payload["has_secret"] = bool(store.ai_secret())
        except Exception:
            payload["has_secret"] = False
        payload["configured"] = bool(ai.base_url and ai.model)
        return payload

    @app.put("/api/desktop/ai")
    async def put_ai(data: AIInput, request: Request) -> dict[str, Any]:
        store: ConfigStore = request.app.state.config_store
        existing = store.load().ai
        connection = AIConnection(
            data.provider, data.name, data.base_url, data.model, data.verify_tls, existing.has_secret
        )
        try:
            store.save_ai(connection, data.api_key if data.save_secret else None)
        except Exception as exc:
            raise HTTPException(503, "Der Betriebssystem-Schlüsselbund ist nicht verfügbar.") from exc
        return await get_ai(request)

    @app.delete("/api/desktop/ai", status_code=204)
    async def delete_ai(request: Request) -> Response:
        request.app.state.config_store.clear_ai()
        return Response(status_code=204)

    @app.post("/api/desktop/ai/test")
    async def test_ai(data: AIInput, request: Request) -> dict[str, str]:
        connection = _provider_connection(data, request.app.state.config_store)
        if not connection.api_key and data.save_secret and connection.provider != "ollama":
            connection = ProviderConnection(
                connection.provider,
                connection.base_url,
                connection.model,
                connection.verify_tls,
                request.app.state.config_store.ai_secret() or "",
            )
        try:
            await test_provider(connection)
        except ProviderError as exc:
            raise HTTPException(exc.status, exc.message) from exc
        return {"status": "ok"}

    @app.post("/api/desktop/ai/extract")
    @app.post("/nutaflow/api/ai/extract")
    async def extract_ai(data: AIExtractInput, request: Request) -> dict[str, Any]:
        roles = [role.model_dump() for role in data.roles]
        products = [product.model_dump() for product in data.products]
        try:
            ai_extract.check_request(data.text, roles, products)
            messages = ai_extract.build_messages(data.text, roles, products)
            raw = await call_provider(_provider_connection(data.transient, request.app.state.config_store), messages)
            return ai_extract.validate(ai_extract.parse_model_json(raw), data.text, roles, products)
        except ai_extract.AIError as exc:
            raise HTTPException(exc.status, exc.message) from exc
        except ProviderError as exc:
            raise HTTPException(exc.status, exc.message) from exc

    @app.get("/nutaflow/api/ai/status")
    async def ai_status(request: Request) -> dict[str, bool]:
        ai = request.app.state.config_store.load().ai
        return {"enabled": bool(ai.base_url and ai.model)}

    @app.get("/nutaflow/api/ai/usage")
    async def ai_usage() -> dict[str, Any]:
        empty = {"requests": 0, "prompt": 0, "completion": 0}
        return {
            "active": 0, "live_tps": 0, "live_tokens": 0, "avg_tps": 0, "context": 0,
            "windows": {key: empty.copy() for key in ("1m", "5m", "1h", "24h")},
            "buckets": [{"prompt": 0, "completion": 0} for _ in range(30)], "recent": [],
        }

    # These routes intentionally precede the mounted NutaDoc app. They provide its
    # existing NutaFlow picker with a read-only view of the shared local library.
    @app.get("/nutadoc/api/nutaflow/available")
    async def nutadoc_nutaflow_available() -> dict[str, bool]:
        return {"available": True}

    @app.get("/nutadoc/api/nutaflow/projects")
    async def nutadoc_nutaflow_projects(request: Request) -> list[dict[str, Any]]:
        return [
            {"id": item["id"], "name": item["name"], "username": "Lokal", "updated_at": item["updated_at"]}
            for item in request.app.state.project_store.list()
        ]

    @app.get("/nutadoc/api/nutaflow/projects/{project_id}")
    async def nutadoc_nutaflow_project(project_id: str, request: Request) -> Any:
        try:
            project = request.app.state.project_store.get(project_id)
        except KeyError as exc:
            raise HTTPException(404, "Projekt nicht gefunden") from exc
        try:
            from app.collectors.base import utcnow
            from app.nutaflow.client import _map_project_data

            return _map_project_data(project, clock=utcnow)
        except (ValueError, TypeError, AttributeError) as exc:
            raise HTTPException(422, "Das lokale NutaFlow-Projekt kann nicht gelesen werden.") from exc

    @app.get("/nutadoc/api/texts/available")
    async def nutadoc_texts_available(request: Request) -> dict[str, Any]:
        ai = request.app.state.config_store.load().ai
        return {"available": bool(ai.base_url and ai.model), "suite": True, "model": ai.model, "provider": ai.name or ai.provider}

    @app.post("/nutadoc/api/texts/suggest")
    async def nutadoc_text_suggestion(data: TextSuggestionInput, request: Request) -> dict[str, str]:
        """Send exactly what the person saw on the page (masked facts) to the shared AI connection."""
        connection = _provider_connection(None, request.app.state.config_store)
        if not connection.base_url or not connection.model:
            raise HTTPException(409, "Bitte zuerst die KI-Anbindung in NutaStack einrichten.")
        try:
            text = await call_provider(connection, [m.model_dump() for m in data.messages])
        except ProviderError as exc:
            raise HTTPException(exc.status, exc.message) from exc
        if not text.strip():
            raise HTTPException(502, "Das KI-Modell hat leer geantwortet.")
        return {"text": text.strip()}

    @app.post("/nutadoc/api/prism/connect")
    async def nutadoc_prism_connect(data: NutaDocPrismConnectInput, request: Request) -> Response:
        password = data.password
        if not password:
            wanted_hosts = [value.strip() for value in data.host.split(",") if value.strip()]
            store: ConfigStore = request.app.state.config_store
            profile = next(
                (
                    item for item in store.load().prism_profiles
                    if item.username == data.username and item.hosts == wanted_hosts
                ),
                None,
            )
            if profile is not None:
                try:
                    password = store.prism_password(profile.id) or ""
                except Exception as exc:
                    raise HTTPException(503, "Der Betriebssystem-Schlüsselbund ist nicht verfügbar.") from exc
        if not password:
            raise HTTPException(
                422, "Passwort fehlt. Bitte ein gespeichertes Profil wählen oder ein Passwort eingeben."
            )
        try:
            from app.api.prism import _map_error
            from app.prism.client import PrismClient, PrismCredentials
            from app.prism.errors import PrismError as NutaDocPrismError

            client = PrismClient(
                PrismCredentials(
                    host=data.host,
                    username=data.username,
                    password=password,
                    verify_ssl=data.verify_ssl,
                    cvm_cli_username=data.cvm_cli_username,
                    cvm_cli_password=data.cvm_cli_password,
                    ndb_host=data.ndb_host,
                    ndb_username=data.ndb_username,
                    ndb_password=data.ndb_password,
                )
            )
            try:
                session = await client.connect()
            except NutaDocPrismError as exc:
                await client.aclose()
                raise _map_error(exc) from exc
            session_id = nutadoc_app.state.prism_sessions.create(client, session.pc_version, session.clusters)
            content = {
                "pc_version": session.pc_version,
                "clusters": [
                    {"uuid": item["uuid"], "name": item["name"], "aos_version": item.get("aos_version")}
                    for item in session.clusters
                ],
            }
            from fastapi.responses import JSONResponse

            return JSONResponse(content, headers={"X-NutaDoc-Session": session_id})
        except ImportError as exc:
            raise HTTPException(503, "NutaDoc-Prism-Integration ist nicht verfügbar.") from exc

    watches = getattr(nutadoc_app.state, "watches", None) if nutadoc_app is not None else None
    if nutadoc_app is not None:
        app.mount("/nutadoc", nutadoc_app, name="nutadoc")
    if watches is not None:
        store: ConfigStore = app.state.config_store
        # Passwords of schedules go to the keyring if the person wants that. The container has none and keeps them in RAM.
        watches.configure(store.data_dir / "nutadoc-automatik", store=store.secrets, persistent=store.keeps_secrets)

    from nutaflow_desktop.llm_bridge import create_desktop_llm
    llm_app = create_desktop_llm(app.state.config_store)
    app.mount('/nutallm', llm_app)
    original_lifespan = app.router.lifespan_context
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def lifespan(application):
        async with original_lifespan(application), llm_app.router.lifespan_context(llm_app):
            if watches is not None:
                watches.start()
            try:
                yield
            finally:
                if watches is not None:
                    await watches.stop()
    app.router.lifespan_context = lifespan
    return app
