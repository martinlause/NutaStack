from __future__ import annotations

import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import quote

from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore, default_data_dir, migrate_legacy_data
from nutaflow_desktop.desktop_update import DesktopUpdate, launch_update
from nutaflow_desktop.projects import ProjectStore


def resource_path(name: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
    return root / name


class InstanceLock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.handle: Any = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+")
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            return False
        return True

    def release(self) -> None:
        if self.handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        finally:
            self.handle.close()
            self.handle = None


def bound_loopback_socket() -> tuple[socket.socket, int]:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    return listener, int(listener.getsockname()[1])


def wait_until_ready(url: str, timeout: float = 20) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=0.5) as response:  # noqa: S310 - fixed loopback URL
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Der lokale NutaStack-Dienst konnte nicht gestartet werden.")


def load_nutadoc() -> Any:
    if getattr(sys, "frozen", False):
        source = resource_path("")
    else:
        source = Path(os.environ.get("NUTADOC_SOURCE", str(resource_path("nutadoc"))))
    if not source.is_dir():
        return None
    os.environ["NUTADOC_MODE"] = "standalone"
    os.environ["NUTADOC_MOUNT_PREFIX"] = "/nutadoc"
    os.environ["NUTADOC_OPEN_BROWSER"] = "false"
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
    from app.main import create_app as create_nutadoc_app

    return create_nutadoc_app()


def run(*, browser: bool = False) -> None:
    import uvicorn

    data_dir = default_data_dir().with_name("NutaStack Live Preview")
    updates = None if browser else DesktopUpdate.from_installation(data_dir)
    try:
        selected = updates.ready() if updates else None
        if selected is not None:
            raise SystemExit(launch_update(selected, wait=True))
    except OSError as error:
        print(f"NutaStack konnte das bereitgestellte Update nicht starten: {error}", file=sys.stderr)

    lock = InstanceLock(data_dir / "instance.lock")
    if not lock.acquire():
        raise RuntimeError("NutaStack läuft bereits. Bitte verwende das vorhandene Fenster.")

    frontend = resource_path("nutaflow_ui/static-index.html")
    assets = resource_path("nutaflow_desktop_assets")
    vendor = resource_path("nutaflow_vendor")
    nutapi = resource_path("nutapi_source")
    nutapi_design = resource_path("nutapi_assets/nutastack-design.css")
    if not frontend.is_file():
        lock.release()
        raise RuntimeError(f"Desktop-Oberfläche fehlt: {frontend}")

    token = secrets.token_urlsafe(32)
    listener, port = bound_loopback_socket()
    host = f"127.0.0.1:{port}"
    window = None
    restart_path: Path | None = None

    def request_restart(selected: Path) -> None:
        nonlocal restart_path
        if window is not None and restart_path is None:
            restart_path = selected
            try:
                window.destroy()
            except Exception:
                restart_path = None
                raise

    application = create_app(
        config_store=ConfigStore(data_dir=data_dir / "shared"),
        project_store=ProjectStore(data_dir / "nutaflow" / "projects.sqlite3"),
        frontend_path=frontend,
        assets_path=assets,
        vendor_path=vendor,
        nutapi_path=nutapi,
        nutapi_design_css=nutapi_design,
        nutapi_live_path=resource_path("nutapi_live"),
        nutadoc_app=load_nutadoc(),
        session_token=token,
        allowed_hosts={host, f"localhost:{port}"},
        desktop_update=updates,
        request_update_restart=request_restart if updates else None,
    )
    server = uvicorn.Server(uvicorn.Config(application, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, name="nutaflow-api", daemon=True)
    thread.start()
    start_url = f"http://{host}/desktop/session?token={quote(token)}"

    def stop(*_: Any) -> None:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        lock.release()

    try:
        wait_until_ready(f"http://{host}/healthz")
        if browser:
            import webbrowser

            if not webbrowser.open(start_url):
                raise RuntimeError("Der Standardbrowser konnte nicht geöffnet werden.")
            print("NutaStack läuft im Browser. Zum Beenden Ctrl+C drücken.", flush=True)
            while thread.is_alive():
                thread.join(timeout=0.5)
        else:
            import traceback
            import webbrowser
            shown = threading.Event()
            try:
                import webview
                window = webview.create_window("NutaStack", start_url, width=1440, height=900, min_size=(1040, 680))
                def mark_visible():
                    shown.set()
                window.events.shown += mark_visible
                if updates:
                    threading.Thread(target=updates.check_in_background, name="nutastack-update", daemon=True).start()
                webview.settings["ALLOW_DOWNLOADS"] = True
                webview.start(debug=False, private_mode=False)
            except Exception:
                traceback.print_exc()
                shown.clear()
            if not shown.is_set():
                print("Desktop window unavailable, opening local browser")
                if not webbrowser.open(start_url):
                    raise RuntimeError("Browser konnte nicht geöffnet werden")
                while thread.is_alive():
                    thread.join(timeout=0.5)
    except KeyboardInterrupt:
        if not browser:
            raise
    finally:
        stop()
    if restart_path is not None:
        launch_update(restart_path, wait=False)


if __name__ == "__main__":
    run()
