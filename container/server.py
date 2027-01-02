"""Standalone browser frontend. One process and one trusted operator per volume.

By default the server only answers on this computer (127.0.0.1 and localhost, plain HTTP).
NUTASTACK_HOSTS opens it to the network: it holds the names the server may be called by,
separated by commas. The browser must then come in over HTTPS on NUTASTACK_PORT.
"""
import html
import ipaddress
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.responses import HTMLResponse, RedirectResponse, Response
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import load_nutadoc
from nutaflow_desktop.projects import ProjectStore


class MemorySecrets:
    persistent = False

    def __init__(self):
        self.items = {}

    def get_password(self, service, username):
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        self.items[service, username] = password

    def delete_password(self, service, username):
        self.items.pop((service, username), None)


class NetworkHosts:
    """Host headers the server accepts in the network.

    Names must be listed, because a foreign name could point here (DNS rebinding).
    An IP address cannot be used for that, so the server stays reachable when DHCP moves it.
    """

    def __init__(self, names, port):
        self.names = {name.strip().lower() for name in names if name.strip()} | {"localhost"}
        self.port = port

    def __contains__(self, host):
        try:
            address = urlsplit(f"//{host}")
            name, port = address.hostname, address.port or 443
        except ValueError:
            return False
        if not name or port != self.port or address.netloc != host or "@" in host:
            return False
        try:
            ipaddress.ip_address(name)
            return True
        except ValueError:
            return name in self.names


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
    names = os.environ.get("NUTASTACK_HOSTS", "")
    scheme = "https" if names.strip() else "http"
    hosts = NetworkHosts(names.split(","), port) if names.strip() else {f"127.0.0.1:{port}", f"localhost:{port}"}
    # Browsers leave the standard port out of the address, and the cookie name follows the address.
    cookie = "nutaflow_desktop" if (scheme, port) == ("https", 443) else f"nutaflow_desktop_{port}"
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
    show_key = os.environ.get("NUTASTACK_SHOW_KEY", "docker compose exec nutastack cat /data/access-key")
    login = Path(__file__).with_name("login.html").read_text(encoding="utf-8").replace("<!--command-->", html.escape(show_key))
    headers = {"Cache-Control": "no-store", "X-Frame-Options": "DENY",
               "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"}

    @app.middleware("http")
    async def guard(request, call_next):
        host = request.headers.get("host")
        origin = request.headers.get("origin")
        path = request.url.path
        if host not in hosts or (origin and origin != f"{scheme}://{host}"):
            return Response(status_code=403)
        if path == "/healthz" and request.method == "GET":
            return await call_next(request)
        if path == "/login":
            if request.method == "GET":
                return HTMLResponse(login, headers=headers)
            if request.method != "POST" or origin != f"{scheme}://{host}":
                return Response(status_code=403)
            if not request.headers.get("content-type","").startswith("application/x-www-form-urlencoded"):
                return Response(status_code=415)
            from urllib.parse import parse_qs
            body = await request.body()
            value = parse_qs(body.decode(errors="replace")).get("key", [""])[0].strip()
            if not secrets.compare_digest(value.encode(), key):
                return HTMLResponse(login.replace("<!--error-->", "Zugangsschlüssel ungültig."), 401, headers=headers)
            response = RedirectResponse("/", status_code=303, headers=headers)
            response.set_cookie(cookie, session, httponly=True, samesite="strict",
                                secure=scheme == "https", max_age=43200)
            return response
        if path == "/desktop/session":
            return Response(status_code=404)
        if not secrets.compare_digest(request.cookies.get(cookie, "").encode(), session.encode()):
            if request.method == "GET" and (path == "/" or "text/html" in request.headers.get("accept","")):
                return RedirectResponse("/login", status_code=303)
            return Response(status_code=401)
        return await call_next(request)

    return app
