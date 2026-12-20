"""Standalone browser frontend. One process and one trusted operator per volume."""
import os
import secrets
from pathlib import Path

from fastapi.responses import HTMLResponse, RedirectResponse, Response
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import load_nutadoc
from nutaflow_desktop.projects import ProjectStore


class MemorySecrets:
    def __init__(self):
        self.items = {}

    def get_password(self, service, username):
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        self.items[service, username] = password

    def delete_password(self, service, username):
        self.items.pop((service, username), None)


def build():
    os.umask(0o077)
    root = Path(__file__).resolve().parents[1]
    data = Path(os.environ.get("NUTASTACK_DATA", "/data"))
    data.mkdir(parents=True, exist_ok=True)
    keyfile = data / "access-key"
    if not keyfile.exists():
        with keyfile.open("x") as f:
            f.write(secrets.token_urlsafe(32) + "\n")
    key = keyfile.read_bytes().strip()
    if len(key) < 32:
        raise RuntimeError("Invalid NutaStack access key")
    session = secrets.token_urlsafe(32)
    port = int(os.environ.get("NUTASTACK_PORT", "8080"))
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    cookie = f"nutaflow_desktop_{port}"
    app = create_app(
        config_store=ConfigStore(data_dir=data / "shared", secrets=MemorySecrets()),
        project_store=ProjectStore(data / "nutaflow/projects.sqlite3"),
        frontend_path=root / "live-source/static-index.html",
        vendor_path=root / "public-release/nutaflow-standalone/vendor",
        nutapi_path=root / "nutapi-web",
        nutapi_live_path=root / "nutapi-live/static",
        nutapi_design_css=root / "assets/nutastack-design.css",
        nutadoc_app=load_nutadoc(),
        session_token=session,
        allowed_hosts=hosts,
    )
    login = Path(__file__).with_name("login.html").read_text()
    headers = {"Cache-Control": "no-store", "X-Frame-Options": "DENY",
               "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"}

    @app.middleware("http")
    async def guard(request, call_next):
        host = request.headers.get("host")
        origin = request.headers.get("origin")
        path = request.url.path
        if host not in hosts or (origin and origin != f"http://{host}"):
            return Response(status_code=403)
        if path == "/healthz" and request.method == "GET":
            return await call_next(request)
        if path == "/login":
            if request.method == "GET":
                return HTMLResponse(login, headers=headers)
            if request.method != "POST" or origin != f"http://{host}":
                return Response(status_code=403)
            if not request.headers.get("content-type","").startswith("application/x-www-form-urlencoded"):
                return Response(status_code=415)
            from urllib.parse import parse_qs
            body = await request.body()
            value = parse_qs(body.decode(errors="replace")).get("key", [""])[0].strip()
            if not secrets.compare_digest(value.encode(), key):
                return HTMLResponse(login.replace("<!--error-->", "Zugangsschlüssel ungültig."), 401, headers=headers)
            response = RedirectResponse("/", status_code=303, headers=headers)
            response.set_cookie(cookie, session, httponly=True, samesite="strict", max_age=43200)
            return response
        if path == "/desktop/session":
            return Response(status_code=404)
        if not secrets.compare_digest(request.cookies.get(cookie, "").encode(), session.encode()):
            if request.method == "GET" and (path == "/" or "text/html" in request.headers.get("accept","")):
                return RedirectResponse("/login", status_code=303)
            return Response(status_code=401)
        return await call_next(request)

    return app
