"""FastAPI entry point. Mode-switch happens once here (via Settings, see config.py) --
routers/features read `settings.auth_enabled`/`settings.storage_enabled`, never the raw
mode string, so adding a fourth mode later never means hunting through business logic
for `if mode == ...` branches.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.api.collection import router as collection_router
from app.api.demo import router as demo_router
from app.api.diff import router as diff_router
from app.api.export import router as export_router
from app.api.feature_requests import router as feature_requests_router
from app.api.nutaflow import router as nutaflow_router
from app.api.prism import router as prism_router
from app.api.textblocks import router as textblocks_router
from app.api.vmware import router as vmware_router
from app.api.watch import router as watch_router
from app.collectors.jobs import CollectionJobStore
from app.config import Mode, Settings, get_settings
from app.db import open_pool
from app.logging_setup import configure_logging
from app.paths import app_dir
from app.prism.session import PrismSessionStore
from app.vmware.session import VmwareSessionStore
from app.watch import Watches

log = structlog.get_logger(__name__)

_APP_DIR = app_dir()
_STATIC_DIR = _APP_DIR / "static"
_TEMPLATES_DIR = _APP_DIR / "templates"
_DOWNLOADS_DIR = _APP_DIR / "downloads"


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    # None when the Feature-Request-Board isn't configured (standalone, or a
    # server deployment without the DB) -- see app/db.py and
    # app/api/feature_requests.py for how that degrades instead of crashing.
    app.state.db_pool = await open_pool(settings)
    app.state.watches.start()
    yield
    await app.state.watches.stop()
    if app.state.db_pool is not None:
        await app.state.db_pool.close()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(json_output=settings.mode.value != "standalone")

    app = FastAPI(title="NutaDoc", version=__version__, lifespan=_lifespan)
    app.state.settings = settings
    app.state.prism_sessions = PrismSessionStore(ttl_seconds=settings.prism_session_ttl_seconds)
    app.state.vmware_sessions = VmwareSessionStore(
        ttl_seconds=settings.prism_session_ttl_seconds
    )
    app.state.collection_jobs = CollectionJobStore()
    # Scheduled collections need a folder. NutaStack sets it for its own users, see app/watch.py.
    app.state.watches = Watches()
    if settings.watch_dir and settings.mode != Mode.SERVER:
        app.state.watches.configure(Path(settings.watch_dir))
    # Real value is set by _lifespan() at startup (opened pool, or None if the
    # Feature-Request-Board isn't configured) -- defaulted here too so
    # app.state.db_pool always exists even for a TestClient used without
    # triggering the lifespan (see tests/api/test_feature_requests_routes.py).
    app.state.db_pool = None
    # Holds references to in-flight collection background tasks (see
    # app/api/collection.py) so nothing garbage-collects them mid-run.
    app.state.background_tasks = set()

    # Signs only the session-id cookie -- the Prism credentials it points to live
    # exclusively in app.state.prism_sessions (RAM), never in the cookie itself.
    app.add_middleware(
        SessionMiddleware, secret_key=settings.session_secret_key or "dev-insecure-key"
    )
    if settings.mode != Mode.SERVER:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["null", "http://127.0.0.1:18766", "http://localhost:18766"],
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "X-NutaDoc-Session"],
            expose_headers=["X-NutaDoc-Session"],
        )
    app.include_router(prism_router)
    app.include_router(collection_router)
    app.include_router(vmware_router)
    app.include_router(textblocks_router)
    app.include_router(nutaflow_router)
    app.include_router(export_router)
    app.include_router(diff_router)
    app.include_router(demo_router)
    app.include_router(feature_requests_router)
    app.include_router(watch_router)

    # Neither StaticFiles nor a plain HTMLResponse set Cache-Control -- browsers
    # then apply their own heuristic caching (roughly: reuse a response for a
    # while based on its Last-Modified age) and can keep serving yesterday's
    # style.css/app.js/index.html after a redeploy until the user notices and
    # hard-refreshes. "no-cache" still lets the browser keep a cached copy, but
    # forces a conditional GET (If-None-Match) on every load, so a real change
    # is picked up on the very next normal reload -- negligible cost for a
    # low-traffic internal tool, and it never needs a manual cache-bust step
    # for every future deploy.
    @app.middleware("http")
    async def _no_cache_static_and_html(request: Request, call_next):
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")
    # The "⬇ Standalone" menu's release ZIPs (app/templates/index.html), baked
    # into the image at build time (see deploy/Dockerfile) instead of linked to
    # github.com -- necessary while the repo is private. Mounted only if present
    # so local dev / a standalone binary without the ZIPs baked in still starts;
    # a stale link just 404s like any other missing static file.
    if _DOWNLOADS_DIR.is_dir():
        app.mount("/downloads", StaticFiles(directory=str(_DOWNLOADS_DIR)), name="downloads")
    templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "nutadoc_version": __version__,
                "downloads_version": settings.downloads_version or __version__,
                "download_files": {path.name for path in _DOWNLOADS_DIR.glob("*.zip")},
                "mount_prefix": settings.mount_prefix,
                "server_mode": settings.mode == Mode.SERVER,
                "app_mode": settings.mode.value,
            },
        )

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok", "mode": settings.mode.value, "version": __version__}

    log.info("nutadoc_starting", mode=settings.mode.value, host=settings.host, port=settings.port)
    return app


app = create_app()


def run() -> None:
    """Entry point for `uv run nutadoc` / the `nutadoc` console script, and for the
    Phase 8 PyInstaller single-binary (see build/nutadoc.spec). Passes the `app`
    object directly rather than the "app.main:app" import-string form -- more
    robust inside a frozen binary, and reload=False makes no functional
    difference here anyway."""
    import sys
    import threading
    import webbrowser

    import uvicorn

    settings = get_settings()

    # Older standalone binaries opened the served UI automatically. The new
    # HTML + helper entrypoint disables this via NUTADOC_OPEN_BROWSER=false;
    # keeping the switch preserves the convenient behavior for custom builds.
    if (
        getattr(sys, "frozen", False)
        and settings.mode.value == "standalone"
        and settings.open_browser
    ):
        url = f"http://{settings.host}:{settings.port}/"
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    uvicorn.run(app, host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()
