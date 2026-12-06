# ruff: noqa: E501
"""Browser mini-GUI for `nutadoc-collect` (`nutadoc-collect --gui`).

A small local web page instead of command-line arguments: pick Prism Central or vCenter, fill in
address / user / password / customer, press start, watch the progress, get the snapshot file.
It is the same collection code as the command line -- this module only adds the form.

Standard library only (no web framework, no CDN, no assets): one page, a few JSON endpoints.

Security, because a form that takes a password must be careful:
- listens on 127.0.0.1 only, on a random free port; nothing is reachable from the network
- every request needs a random token (put into the URL that is opened in the browser) -- other
  local programs and web pages cannot talk to the server without it
- the Host header must be the local address (blocks DNS-rebinding), and a browser Origin must be it too
- the password lives only in memory for the duration of the collection: never written to disk,
  never logged (this server logs nothing), never sent back, never part of the snapshot
- only one collection at a time; the server ends with the "Beenden" button or Ctrl+C
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import secrets
import threading
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

from app.collect_cli import _collect, _collect_vmware, default_output_name
from app.collectors.orchestrator import collector_names as nutanix_steps
from app.collectors.vmware.orchestrator import collector_names as vmware_steps
from app.prism.errors import PrismError
from app.vmware.errors import VmwareError

_TOKEN_HEADER = "X-NutaDoc-Token"  # noqa: S105 -- a header name, not a secret
_MAX_BODY = 64 * 1024


@dataclass
class _Job:
    status: str = "idle"  # idle | running | done | failed
    steps: list[str] = field(default_factory=list)
    completed: list[str] = field(default_factory=list)
    message: str = ""
    output: str = ""
    summary: str = ""
    errors: list[dict[str, str]] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def public(self) -> dict[str, Any]:
        with self.lock:
            return {
                "status": self.status,
                "steps": list(self.steps),
                "completed": list(self.completed),
                "message": self.message,
                "output": Path(self.output).name,
                "summary": self.summary,
                "errors": list(self.errors),
            }


class _State:
    def __init__(
        self,
        output_dir: Path,
        verify_ssl: bool,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None,
    ) -> None:
        self.token = secrets.token_urlsafe(24)
        self.output_dir = output_dir
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self.transport = transport
        self.job = _Job()
        self.port = 0

    def allowed_hosts(self) -> set[str]:
        return {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}


def _run_job(state: _State, form: dict[str, Any], password: str) -> None:
    """Runs one collection in a worker thread. `password` is a local, not stored anywhere else."""
    job = state.job
    platform = form["platform"]
    args = argparse.Namespace(
        host=form["host"],
        username=form["username"],
        customer=form["customer"],
        include_vms=form["include_vms"],
        audit_mode=form["audit_mode"],
        skip_vms=not form["include_vms"],
        skip_soap=form["skip_soap"],
        verify_ssl=form["verify_ssl"] or state.verify_ssl,
        timeout=state.timeout,
        created_by=getpass.getuser(),
    )

    def progress(name: str) -> None:
        with job.lock:
            job.completed.append(name)

    def announce(text: str) -> None:
        with job.lock:
            job.message = text

    try:
        if platform == "vmware":
            snapshot: Any = asyncio.run(
                _collect_vmware(
                    args,
                    password,
                    transport=state.transport,
                    on_progress=progress,
                    announce=announce,
                )
            )
            summary = (
                f"{len(snapshot.clusters)} Cluster, {len(snapshot.hosts)} Hosts, "
                f"{len(snapshot.vms)} VMs"
            )
        else:
            snapshot = asyncio.run(
                _collect(
                    args,
                    password,
                    transport=state.transport,
                    on_progress=progress,
                    announce=announce,
                )
            )
            summary = f"{len(snapshot.clusters)} Cluster, {sum(len(c.hosts) for c in snapshot.clusters)} Hosts"
        state.output_dir.mkdir(parents=True, exist_ok=True)
        target = state.output_dir / default_output_name(platform, form["customer"])
        if form["audit_mode"] and platform == "nutanix":
            target = target.with_name(target.name.replace(".snapshot.json", ".audit.json"))
        target.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")
        with job.lock:
            job.output = str(target)
            job.summary = summary
            job.errors = [
                {"namespace": e.namespace, "message": e.message} for e in snapshot.collection_errors
            ]
            job.status = "done"
    except (PrismError, VmwareError) as exc:
        with job.lock:
            job.status, job.message = "failed", f"Fehler: {exc}"
    except Exception as exc:  # noqa: BLE001 -- the page must show any failure, not hang
        with job.lock:
            job.status, job.message = "failed", f"Unerwarteter Fehler: {exc}"


def _validate(form: Any) -> tuple[dict[str, Any], str] | str:
    """Returns (cleaned form, password) or an error text. The password is kept apart from the form
    so it only ever travels as the worker thread's argument."""
    if not isinstance(form, dict):
        return "Ungültige Anfrage."
    platform = form.get("platform")
    if platform not in ("nutanix", "vmware"):
        return "Bitte Prism Central oder vCenter wählen."
    clean: dict[str, Any] = {"platform": platform}
    for key, label in (
        ("host", "Adresse"),
        ("username", "Benutzername"),
        ("customer", "Kundenname"),
    ):
        value = form.get(key)
        if not isinstance(value, str) or not value.strip():
            return f"Bitte {label} angeben."
        clean[key] = value.strip()
    if not isinstance(form.get("password"), str) or not form["password"]:
        return "Bitte das Passwort angeben."
    clean["include_vms"] = bool(form.get("include_vms", platform == "vmware"))
    clean["audit_mode"] = bool(form.get("audit_mode", False)) if platform == "nutanix" else False
    clean["skip_soap"] = bool(form.get("skip_soap", False))
    clean["verify_ssl"] = bool(form.get("verify_ssl", False))
    return clean, form["password"]


def _make_handler(state: _State) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "NutaDocCollect"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return  # logs nothing: the address contains the token, the body the password

        # -- helpers ------------------------------------------------------------------
        def _send(
            self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; base-uri 'none'",
            )
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: Any) -> None:
            self._send(status, json.dumps(payload).encode(), "application/json; charset=utf-8")

        def _local(self) -> bool:
            if self.headers.get("Host", "") not in state.allowed_hosts():
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in {f"http://{h}" for h in state.allowed_hosts()}

        def _authorized(self) -> bool:
            if not self._local():
                return False
            supplied = (
                self.headers.get(_TOKEN_HEADER)
                or parse_qs(urlsplit(self.path).query).get("t", [""])[0]
            )
            return secrets.compare_digest(supplied, state.token)

        def _deny(self) -> None:
            self._send(403, b"Zugriff verweigert.", "text/plain; charset=utf-8")

        # -- routes -------------------------------------------------------------------
        def do_GET(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            if not self._authorized():
                return self._deny()
            if path == "/":
                page = _PAGE.replace("__TOKEN__", state.token)
                return self._send(200, page.encode(), "text/html; charset=utf-8")
            if path == "/api/status":
                return self._json(200, state.job.public())
            if path == "/download":
                with state.job.lock:
                    output = state.job.output
                if state.job.status != "done" or not output:
                    return self._json(404, {"message": "Keine Datei vorhanden."})
                data = Path(output).read_bytes()
                return self._send(
                    200,
                    data,
                    "application/json",
                    {"Content-Disposition": f'attachment; filename="{Path(output).name}"'},
                )
            return self._json(404, {"message": "Nicht gefunden."})

        def do_POST(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            if not self._authorized():
                return self._deny()
            length = int(self.headers.get("Content-Length") or 0)
            if length > _MAX_BODY:
                return self._json(413, {"message": "Anfrage zu groß."})
            raw = self.rfile.read(length) if length else b""
            if path == "/api/quit":
                self._json(200, {"status": "bye"})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            if path != "/api/start":
                return self._json(404, {"message": "Nicht gefunden."})
            try:
                checked = _validate(json.loads(raw or b"{}"))
            except ValueError:
                checked = "Ungültige Anfrage."
            if isinstance(checked, str):
                return self._json(400, {"message": checked})
            form, password = checked
            job = state.job
            with job.lock:
                if job.status == "running":
                    return self._json(409, {"message": "Es läuft bereits eine Sammlung."})
                steps = (
                    vmware_steps(
                        collect_vms=form["include_vms"], collect_soap=not form["skip_soap"]
                    )
                    if form["platform"] == "vmware"
                    else nutanix_steps(
                        collect_vms=form["include_vms"], audit_mode=form["audit_mode"]
                    )
                )
                job.status, job.steps, job.completed = "running", steps, []
                job.message, job.output, job.summary, job.errors = "Verbinde ...", "", "", []
            threading.Thread(target=_run_job, args=(state, form, password), daemon=True).start()
            return self._json(200, {"steps": steps})

    return Handler


def build_server(
    *,
    output_dir: str | Path = ".",
    verify_ssl: bool = False,
    timeout: float = 30.0,
    transport: httpx.AsyncBaseTransport | None = None,
    port: int = 0,
) -> tuple[ThreadingHTTPServer, _State]:
    state = _State(Path(output_dir), verify_ssl, timeout, transport)
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(state))
    server.daemon_threads = True
    state.port = server.server_address[1]
    return server, state


def run_gui(
    *,
    output_dir: str | Path = ".",
    open_browser: bool = True,
    verify_ssl: bool = False,
    timeout: float = 30.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    server, state = build_server(
        output_dir=output_dir, verify_ssl=verify_ssl, timeout=timeout, transport=transport
    )
    url = f"http://127.0.0.1:{state.port}/?t={state.token}"
    print("NutaDoc-Collect läuft lokal. Öffne diese Adresse im Browser (nur dieser Rechner):")
    print(f"  {url}")
    print('Beenden: Knopf "Beenden" im Browser oder Strg+C hier.')
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Abgebrochen.")
    finally:
        server.server_close()
    return 0


_PAGE = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NutaDoc-Collect</title>
<style>
/*@KIT_BEGIN*/
/* NutaStack UI-Kit "Leitstand" (v1) -- gemeinsames Design aller Nuta*-Werkzeuge (Quelle: NutaFlow v2.51).
   Verwendung: <body class="ns"> + dieses Stylesheet. Klassen: ns-header, ns-brand, ns-logo, ns-title, ns-tag, ns-actions,
   ns-card (oder .card), ns-btn / .btn (.secondary .small .warn), ns-table, ns-chip, ns-hint, ns-modal, ns-footer.
   Farben/Abstände nur über die Variablen unten ändern. Hell/Dunkel über :root[data-theme="light"|"dark"]. */
:root {
  --bg:#060a12; --panel:#0c1322; --panel2:#101a2e; --muted:#8a97ab; --text:#ecf1f7; --text2:#c5cfdc;
  --brand:#2dd4bf; --brand2:#38bdf8; --violet:#a78bfa; --err:#ef4444; --ok:#22c55e; --warn:#f59e0b;
  --brand-text:var(--brand); --brand2-text:var(--brand2); --warn-text:var(--warn); --err-text:var(--err); --ok-text:var(--ok);
  --border:rgba(148,163,184,.16); --border2:rgba(148,163,184,.28); --hover:rgba(56,189,248,.09); --card-bg:rgba(255,255,255,.02);
  --glass:linear-gradient(180deg, rgba(255,255,255,.045), rgba(255,255,255,.015));
  --glow:rgba(45,212,191,.40); --grid:rgba(56,189,248,.055); --shadow:0 18px 40px -22px rgba(0,0,0,.7);
  --field:#080e1b; --code:#0b111c; --hh:64px;
  --mono:ui-monospace,"Cascadia Code","SF Mono",Menlo,Consolas,monospace;
  color-scheme:dark;
}
:root[data-theme="light"] {
  --bg:#eef2f8; --panel:#ffffff; --panel2:#f1f5fb; --muted:#596579; --text:#0f172a; --text2:#334155;
  --brand-text:#0f766e; --brand2-text:#0369a1; --warn-text:#92400e; --err-text:#b91c1c; --ok-text:#15803d;
  --border:rgba(15,23,42,.12); --border2:rgba(15,23,42,.22); --hover:rgba(3,105,161,.08); --card-bg:rgba(0,0,0,.03);
  --violet:#6d28d9; --glass:linear-gradient(180deg, #ffffff, #fbfcfe);
  --glow:rgba(15,118,110,.28); --grid:rgba(15,23,42,.055); --shadow:0 14px 30px -20px rgba(15,23,42,.35);
  --field:#ffffff; --code:#eef1f5; color-scheme:light;
}

/* Opt-in visual layer. Classic remains the unchanged base CSS above. */
html[data-look="neo"][data-theme="dark"] {
  --bg:#0b0f19; --panel:#111827; --panel2:#172037; --field:#11192b;
  --text:#f5f8ff; --text2:#c6d1e3; --muted:#9eacc2;
  --border:rgba(199,222,255,.13); --border2:rgba(199,222,255,.22);
  --glass:linear-gradient(145deg,rgba(33,45,72,.74),rgba(14,22,39,.66));
  --shadow:0 28px 64px -36px rgba(0,0,0,.9),inset 0 1px rgba(255,255,255,.06);
}
html[data-look="neo"][data-theme="dark"] body.ns {
  font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
  background:
    radial-gradient(ellipse 800px 540px at 8% 0%,rgba(12,196,232,.16),transparent 70%),
    radial-gradient(ellipse 760px 520px at 92% 16%,rgba(135,79,239,.19),transparent 72%),
    radial-gradient(ellipse 560px 430px at 50% 100%,rgba(32,105,224,.10),transparent 75%),
    #0b0f19;
  background-attachment:fixed;
}
html[data-look="neo"][data-theme="dark"] .ns-header {
  background:rgba(11,15,25,.74);border-color:rgba(207,229,255,.10);
  backdrop-filter:blur(22px) saturate(1.4);
}
html[data-look="neo"][data-theme="dark"] .ns-main {max-width:1500px;padding-top:clamp(30px,4vw,62px)}
html[data-look="neo"][data-theme="dark"] .ns-card,
html[data-look="neo"][data-theme="dark"] body.ns .card {
  background:var(--glass);border:1px solid rgba(212,231,255,.13);
  border-radius:22px;box-shadow:var(--shadow);backdrop-filter:blur(16px);
  -webkit-backdrop-filter:blur(16px);
  transition:transform .42s cubic-bezier(.2,.8,.2,1),border-color .25s ease,box-shadow .42s ease;
}
html[data-look="neo"][data-theme="dark"] .ns-card:hover,
html[data-look="neo"][data-theme="dark"] body.ns .card:hover {
  border-color:rgba(81,219,244,.38);
  box-shadow:0 32px 74px -38px rgba(0,0,0,.96),0 0 35px -24px rgba(43,211,244,.7),inset 0 1px rgba(255,255,255,.1);
}
html[data-look="neo"][data-theme="dark"] .ns-card::before,
html[data-look="neo"][data-theme="dark"] .ns-card::after,
html[data-look="neo"][data-theme="dark"] body.ns .card::before,
html[data-look="neo"][data-theme="dark"] body.ns .card::after {opacity:.25}
html[data-look="neo"][data-theme="dark"] .ns-btn,
html[data-look="neo"][data-theme="dark"] body.ns .btn {
  border-radius:12px;transition:transform .38s cubic-bezier(.2,.8,.2,1),filter .2s ease,box-shadow .38s ease;
}
html[data-look="neo"][data-theme="dark"] .ns-btn:hover:not(:disabled),
html[data-look="neo"][data-theme="dark"] body.ns .btn:hover:not(:disabled) {
  transform:translateY(-2px);filter:brightness(1.12);box-shadow:0 12px 30px -14px rgba(45,212,191,.65);
}
html[data-look="neo"][data-theme="dark"] .ns-title,
html[data-look="neo"][data-theme="dark"] .hero h1,
html[data-look="neo"][data-theme="dark"] .hero h2 {
  background:linear-gradient(100deg,#fff 5%,#daeaff 50%,#70e9f5 76%,#a78bfa);
  -webkit-background-clip:text;background-clip:text;color:transparent;
}
html[data-look="neo"][data-theme="dark"] .hero h1,
html[data-look="neo"][data-theme="dark"] .hero h2 {font-weight:800;letter-spacing:-.055em}
html[data-look="neo"][data-theme="dark"] .ns-look-toggle {border:1px solid rgba(159,184,224,.3)}
@media(prefers-reduced-motion:reduce){
  html[data-look="neo"] *,html[data-look="neo"] *::before,html[data-look="neo"] *::after{
    animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important;
  }
}
*, *::before, *::after { box-sizing:border-box; }
html { -webkit-text-size-adjust:100%; }
[hidden] { display:none !important; }
body.ns {
  margin:0; min-height:100vh; color:var(--text);
  font-family:system-ui,-apple-system,"Segoe UI",Roboto,Ubuntu,"Noto Sans",Arial,sans-serif; line-height:1.5;
  background:
    radial-gradient(900px 520px at 8% -8%, rgba(56,189,248,.13), transparent 62%),
    radial-gradient(800px 480px at 105% 0%, rgba(167,139,250,.12), transparent 60%),
    linear-gradient(var(--grid) 1px, transparent 1px) 0 0/34px 34px,
    linear-gradient(90deg, var(--grid) 1px, transparent 1px) 0 0/34px 34px,
    var(--bg);
  background-attachment:fixed;
}
:where(body.ns a) { color:var(--brand2-text); }  /* Spezifität 0: jede Komponenten-Regel (Buttons, Wechsler) gewinnt */
body.ns ::selection { background:color-mix(in srgb, var(--brand2) 35%, transparent); }
body.ns :focus-visible { outline:2px solid var(--brand2); outline-offset:2px; border-radius:6px; }

/* ---- Kopfzeile ---- */
.ns-header, body.ns > header {
  position:sticky; top:0; z-index:30; min-height:var(--hh); display:flex; align-items:center; flex-wrap:wrap; gap:12px;
  padding:10px clamp(14px,2.5vw,32px); border-bottom:1px solid var(--border);
  background:color-mix(in srgb, var(--bg) 78%, transparent); backdrop-filter:blur(14px) saturate(1.3); -webkit-backdrop-filter:blur(14px) saturate(1.3);
}
.ns-brand { display:inline-flex; align-items:center; gap:12px; color:inherit; text-decoration:none; }
.ns-logo { width:38px; height:38px; flex:none; filter:drop-shadow(0 4px 14px rgba(167,139,250,.5)); }
.ns-title { margin:0; font-size:19px; font-weight:750; letter-spacing:-.01em; line-height:1.1;
  background:linear-gradient(90deg, var(--text) 30%, var(--brand-text)); -webkit-background-clip:text; background-clip:text; color:transparent; }
.ns-title small, .ns-ver { font:600 10.5px var(--mono); letter-spacing:.04em; padding:2px 7px; border:1px solid var(--glow); border-radius:999px;
  margin-left:6px; vertical-align:middle; -webkit-text-fill-color:var(--brand-text); color:var(--brand-text); }
.ns-tag { font:11.5px var(--mono); letter-spacing:.02em; color:var(--muted); border:1px solid var(--border); padding:6px 10px; border-radius:10px; }
.ns-actions { margin-left:auto; display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
@media (max-width:1100px){ .ns-tag.hide-narrow { display:none; } }
@media (max-width:760px){ .ns-header, body.ns > header { position:static; } }

/* ---- Inhalt, Karten, Überschriften ---- */
.ns-main { max-width:1560px; margin:0 auto; padding:26px clamp(16px,3vw,44px) 60px; }
.ns-card, body.ns .card { position:relative; background:var(--glass); border:1px solid var(--border); border-radius:16px; padding:20px 22px; box-shadow:var(--shadow); }
.ns-card::before, .ns-card::after, body.ns .card::before, body.ns .card::after { content:""; position:absolute; width:12px; height:12px; pointer-events:none; opacity:.75; }
.ns-card::before, body.ns .card::before { top:-1px; left:-1px; border-top:2px solid var(--brand); border-left:2px solid var(--brand); border-top-left-radius:16px; }
.ns-card::after, body.ns .card::after { right:-1px; bottom:-1px; border-bottom:2px solid var(--brand2); border-right:2px solid var(--brand2); border-bottom-right-radius:16px; }
.ns-card + .ns-card, body.ns .card + .card { margin-top:18px; }
.ns-h2, body.ns .card > h2, body.ns h2.ns-h2 { display:flex; align-items:baseline; flex-wrap:wrap; gap:4px 12px; margin:0 0 14px; font-size:17px; font-weight:700; letter-spacing:-.01em; color:var(--text); }
.ns-h2::before, body.ns .card > h2::before { content:""; flex:none; align-self:center; width:9px; height:9px; border-radius:3px; transform:rotate(45deg);
  background:linear-gradient(135deg, var(--brand), var(--brand2)); box-shadow:0 0 12px var(--glow); }
.ns-h2 small, body.ns .card > h2 small { font:400 11.5px/1.5 var(--mono); color:var(--muted); letter-spacing:0; }
.ns-eyebrow, .ns-label { font:700 10.5px var(--mono); letter-spacing:.09em; text-transform:uppercase; color:var(--muted); }
.ns-hint, body.ns .hint { color:var(--muted); font-size:12px; }

/* ---- Schaltflächen ---- */
.ns-btn, body.ns .btn { display:inline-flex; align-items:center; justify-content:center; gap:7px; min-height:36px; padding:9px 15px; border:0; border-radius:11px; cursor:pointer;
  background:linear-gradient(90deg, var(--brand) 0%, var(--brand2) 100%); color:#051014; font:700 13px/1.2 inherit; text-decoration:none; letter-spacing:.005em;
  white-space:nowrap; box-shadow:0 8px 18px -10px var(--glow); transition:transform .06s ease, filter .15s ease, background-color .15s ease, border-color .15s ease; }
.ns-btn:hover:not(:disabled), body.ns .btn:hover:not(:disabled) { transform:translateY(-1px); filter:brightness(1.06); }
.ns-btn:active:not(:disabled), body.ns .btn:active:not(:disabled) { transform:translateY(0); }
.ns-btn.secondary, .ns-btn.warn, body.ns .btn.secondary, body.ns .btn.warn { background:color-mix(in srgb, var(--panel2) 80%, transparent); color:var(--text); border:1px solid var(--border2); box-shadow:none; font-weight:600; }
.ns-btn.secondary:hover:not(:disabled), .ns-btn.warn:hover:not(:disabled), body.ns .btn.secondary:hover:not(:disabled), body.ns .btn.warn:hover:not(:disabled) { filter:none; border-color:var(--brand2); background:var(--hover); }
.ns-btn.small, body.ns .btn.small { min-height:32px; padding:6px 11px; font-size:12px; }
.ns-btn:disabled, body.ns .btn:disabled, body.ns button:disabled { cursor:not-allowed; opacity:.55; }
@media (max-width:760px){ .ns-btn, body.ns .btn { min-height:44px; } .ns-btn.small, body.ns .btn.small { min-height:40px; } }

/* ---- Formularfelder ---- */
body.ns input[type="text"], body.ns input[type="password"], body.ns input[type="search"], body.ns input[type="email"], body.ns input[type="url"], body.ns input[type="number"], body.ns input:not([type]), body.ns textarea, body.ns select {
  width:100%; padding:8px 11px; background:var(--field); color:var(--text); border:1px solid var(--border2); border-radius:10px; font:inherit; font-size:13px; outline:none; transition:border-color .15s, box-shadow .15s; }
body.ns input:focus, body.ns textarea:focus, body.ns select:focus { border-color:var(--brand2); box-shadow:0 0 0 3px color-mix(in srgb, var(--brand2) 22%, transparent); }
body.ns ::placeholder { color:color-mix(in srgb, var(--muted) 80%, transparent); }
body.ns label.fl, .ns-field-label { display:flex; align-items:center; gap:6px; margin:6px 0 3px; font:600 10.5px var(--mono); letter-spacing:.07em; text-transform:uppercase; color:var(--muted); }
@media (max-width:760px){ body.ns input, body.ns select, body.ns textarea { font-size:16px; } }

/* ---- Tabellen, Code, Chips, Badges ---- */
.ns-table, body.ns table.ns-table { width:100%; border-collapse:collapse; }
.ns-table th, body.ns table.ns-table th { text-align:left; padding:8px 10px; font:700 10.5px var(--mono); letter-spacing:.07em; text-transform:uppercase; color:var(--muted); border-bottom:1px solid var(--border2); }
.ns-table td, body.ns table.ns-table td { padding:8px 10px; font-size:12.5px; border-bottom:1px solid var(--border); vertical-align:top; }
.ns-table tr:hover td { background:var(--hover); }
.ns-tablewrap { border:1px solid var(--border); border-radius:12px; overflow:auto; background:var(--field); }
body.ns code, body.ns pre { font-family:var(--mono); }
body.ns code { background:var(--code); padding:1px 6px; border-radius:6px; font-size:12.5px; color:var(--brand-text); }
body.ns pre { background:var(--code); border:1px solid var(--border); padding:10px 12px; border-radius:10px; overflow:auto; }
body.ns pre code { background:none; padding:0; color:var(--text); }
.ns-chip { display:inline-flex; align-items:center; gap:7px; padding:5px 12px; border-radius:999px; font-size:12.5px; color:var(--text2); border:1px solid var(--border2); background:color-mix(in srgb, var(--panel2) 70%, transparent); }
.ns-chip.on { box-shadow:0 0 0 1px color-mix(in srgb, var(--brand) 55%, transparent), 0 8px 22px -12px var(--glow); }
.ns-badge { display:inline-block; font:600 10px var(--mono); padding:2px 8px; border-radius:999px; border:1px solid var(--border2); color:var(--muted); }
.ns-badge.ok { color:var(--ok-text); border-color:color-mix(in srgb, var(--ok) 50%, transparent); }
.ns-badge.warn { color:var(--warn-text); border-color:color-mix(in srgb, var(--warn) 50%, transparent); }
.ns-badge.err { color:var(--err-text); border-color:color-mix(in srgb, var(--err) 50%, transparent); }
.ns-dot { width:8px; height:8px; border-radius:50%; background:var(--muted); display:inline-block; }
.ns-dot.ok { background:var(--ok); box-shadow:0 0 8px var(--ok); } .ns-dot.warn { background:var(--warn); box-shadow:0 0 8px var(--warn); } .ns-dot.err { background:var(--err); box-shadow:0 0 8px var(--err); }

/* ---- Dialog ---- */
.ns-modal { position:fixed; inset:0; z-index:9000; display:flex; align-items:center; justify-content:center; padding:20px; background:rgba(0,0,0,.65); backdrop-filter:blur(3px); }
.ns-modal[hidden] { display:none; }
.ns-modal-box { width:min(780px,100%); max-height:90vh; overflow:auto; background:var(--panel); border:1px solid var(--border2); border-radius:16px; padding:20px 22px; box-shadow:0 24px 60px -20px rgba(0,0,0,.8); }

/* ---- Seitenleiste (optional) ---- */
.ns-rail { position:sticky; top:var(--hh); align-self:flex-start; max-height:calc(100vh - var(--hh)); overflow-y:auto; width:248px; flex:none; padding:18px 12px; border-right:1px solid var(--border); display:flex; flex-direction:column; gap:3px; counter-reset:nsnav; }
.ns-navitem { counter-increment:nsnav; position:relative; display:flex; align-items:center; gap:10px; width:100%; min-height:40px; padding:9px 11px; border-radius:11px; border:1px solid transparent; background:transparent; color:var(--text2); font:inherit; font-size:13px; text-align:left; cursor:pointer; text-decoration:none; white-space:nowrap; overflow:hidden; }
.ns-navitem::after { content:counter(nsnav, decimal-leading-zero); margin-left:auto; font:600 10px var(--mono); color:var(--muted); opacity:.7; }
.ns-navitem:hover { background:var(--hover); color:var(--text); }
.ns-navitem.on { color:var(--text); font-weight:650; border-color:var(--glow); background:linear-gradient(90deg, color-mix(in srgb, var(--brand) 20%, transparent), color-mix(in srgb, var(--brand2) 5%, transparent)); }
.ns-navicon { display:inline-flex; align-items:center; justify-content:center; width:24px; height:24px; border-radius:8px; flex:none; color:var(--brand-text); background:color-mix(in srgb, var(--brand) 11%, transparent); }
.ns-navitem.on .ns-navicon { background:linear-gradient(135deg, var(--brand), var(--brand2)); color:#04121a; }
@media (max-width:760px){ .ns-rail { position:sticky; top:0; width:100%; max-height:none; flex-direction:row; overflow-x:auto; overflow-y:hidden; padding:8px 12px; border-right:0; border-bottom:1px solid var(--border); background:color-mix(in srgb, var(--bg) 85%, transparent); backdrop-filter:blur(12px); z-index:25; } .ns-navitem { width:auto; flex:none; min-height:44px; } .ns-navitem::after { display:none; } }

/* ---- Wechsler (NutaStack-Menü) und Theme-Schalter -- Bausteine aus nutastack-switch.js ---- */
.ns-switch { position:relative; }
.ns-switch-btn { display:inline-flex; align-items:center; gap:8px; min-height:36px; padding:5px 12px 5px 6px; border-radius:11px; cursor:pointer; background:color-mix(in srgb, var(--panel2) 80%, transparent); color:var(--text); border:1px solid var(--border2); font:600 12.5px/1 inherit; }
.ns-switch-btn:hover { border-color:var(--brand2); background:var(--hover); }
.ns-switch-btn .ns-mark { width:24px; height:24px; }
.ns-switch-menu { position:absolute; right:0; top:calc(100% + 8px); z-index:60; min-width:240px; padding:8px; border-radius:14px; background:var(--panel); border:1px solid var(--border2); box-shadow:0 22px 50px -18px rgba(0,0,0,.75); }
.ns-switch-menu[hidden] { display:none; }
.ns-switch-label { padding:6px 10px 4px; font:700 10px var(--mono); letter-spacing:.1em; text-transform:uppercase; color:var(--muted); }
.ns-switch-item { display:flex; align-items:center; gap:11px; padding:8px 10px; border-radius:10px; color:var(--text); text-decoration:none; font-size:13.5px; font-weight:600; }
.ns-switch-item:hover { background:var(--hover); }
.ns-switch-item.current { background:linear-gradient(90deg, color-mix(in srgb, var(--brand) 16%, transparent), transparent); box-shadow:inset 2px 0 0 var(--brand); cursor:default; }
.ns-switch-item small { display:block; font-weight:400; font-size:11px; color:var(--muted); }
.ns-lang { display:inline-flex; align-items:center; margin-left:8px; }
.ns-lang select { min-height:36px; padding:5px 26px 5px 10px; border-radius:11px; cursor:pointer; font:600 13px var(--sans, inherit); color:var(--text); background-color:color-mix(in srgb, var(--panel2) 80%, transparent); border:1px solid var(--border2); width:auto; }
.ns-lang select:hover { border-color:var(--brand2); background-color:var(--hover); }
.ns-mark { width:30px; height:30px; flex:none; }
.ns-theme { min-width:36px; }

/* ---- Fuß ---- */
.ns-footer { padding:28px clamp(16px,3vw,44px) 40px; color:var(--muted); font-size:12.5px; border-top:1px solid var(--border); }
.ns-footer a { color:var(--brand2-text); }

@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration:.001ms !important; animation-iteration-count:1 !important; transition-duration:.001ms !important; scroll-behavior:auto !important; } }

/* NutaStack product labs: shared progressive-disclosure drawer. */
.ns-labs-trigger{gap:6px}.ns-labs-trigger svg{width:15px;height:15px}
.ns-labs-drawer{position:fixed;inset:0 0 0 auto;z-index:9000;width:min(520px,100vw);padding:18px;overflow:auto;background:color-mix(in srgb,var(--panel) 94%,transparent);border-left:1px solid var(--border2);box-shadow:-28px 0 70px -36px #000;backdrop-filter:blur(22px);transform:translateX(102%);transition:transform .25s ease}
.ns-labs-drawer.open{transform:none}.ns-labs-backdrop{position:fixed;inset:0;z-index:8999;background:rgba(0,0,0,.55);backdrop-filter:blur(2px)}
.ns-labs-head{display:flex;align-items:start;justify-content:space-between;gap:14px;margin-bottom:18px}.ns-labs-head h2{margin:0;font-size:20px}.ns-labs-head p{margin:3px 0 0;color:var(--muted);font-size:12px}
.ns-labs-section{margin-top:14px;padding:16px;border:1px solid var(--border);border-radius:15px;background:var(--card-bg)}.ns-labs-section h3{margin:0 0 10px;font-size:14px}.ns-labs-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.ns-labs-card{padding:11px;border:1px solid var(--border);border-radius:11px;background:var(--field);font-size:12px;overflow-wrap:anywhere}.ns-labs-card b,.ns-labs-card small{display:block}.ns-labs-card small{margin-top:3px;color:var(--muted)}
.ns-labs-command{width:100%;margin-bottom:9px}.ns-labs-actions{display:flex;gap:8px;flex-wrap:wrap}.ns-labs-actions button{min-height:40px}.ns-labs-board{display:grid;grid-template-columns:repeat(3,minmax(120px,1fr));gap:8px;overflow:auto}.ns-labs-column{padding:8px;border:1px solid var(--border);border-radius:10px;background:var(--field)}.ns-labs-column>strong{display:block;margin-bottom:7px;font-size:11px;color:var(--muted)}
.ns-labs-matrix{display:grid;gap:6px}.ns-labs-row{display:grid;grid-template-columns:minmax(110px,1fr) 82px;gap:8px;align-items:center;font-size:12px}.ns-labs-meter{height:8px;border-radius:9px;background:var(--panel2);overflow:hidden}.ns-labs-meter i{display:block;height:100%;background:linear-gradient(90deg,var(--brand),var(--brand2))}
@media(max-width:600px){.ns-labs-drawer{padding:14px}.ns-labs-grid{grid-template-columns:1fr}.ns-labs-board{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){.ns-labs-drawer{transition:none}}


@media (prefers-color-scheme: light){:root{
  --bg:#eef2f8; --panel:#ffffff; --panel2:#f1f5fb; --muted:#596579; --text:#0f172a; --text2:#334155;
  --brand-text:#0f766e; --brand2-text:#0369a1; --warn-text:#92400e; --err-text:#b91c1c; --ok-text:#15803d;
  --border:rgba(15,23,42,.12); --border2:rgba(15,23,42,.22); --hover:rgba(3,105,161,.08); --card-bg:rgba(0,0,0,.03);
  --violet:#6d28d9; --glass:linear-gradient(180deg, #ffffff, #fbfcfe);
  --glow:rgba(15,118,110,.28); --grid:rgba(15,23,42,.055); --shadow:0 14px 30px -20px rgba(15,23,42,.35);
  --field:#ffffff; --code:#eef1f5; color-scheme:light;}}
/*@KIT_END*/

/* Collector-Seite: einfache Elemente (button, label, ul ...) auf Kit-Variablen abbilden */
body.ns .sub{color:var(--muted);margin:0 0 18px}
body.ns main.ns-main{max-width:720px;padding-top:22px}
body.ns .card{margin-bottom:16px}
body.ns label{display:block;font-weight:600;font-size:13px;margin:12px 0 4px;color:var(--text2)}
body.ns .row label,body.ns .seg label{font-weight:400}
body.ns input[type=text],body.ns input[type=password]{margin-bottom:2px}
body.ns .hint{color:var(--muted);font-size:12px;margin-top:3px}
body.ns .row{display:flex;gap:10px;align-items:center;margin-top:10px}
body.ns .row label{margin:0}
body.ns input[type=checkbox],body.ns input[type=radio]{width:auto;accent-color:var(--brand)}
body.ns .seg{display:flex;gap:8px}
body.ns .seg label{flex:1;margin:0;border:1px solid var(--border2);border-radius:11px;padding:10px;text-align:center;font-weight:600;cursor:pointer;background:var(--field)}
body.ns .seg input{position:absolute;opacity:0}
body.ns .seg label:has(input:checked){border-color:var(--brand2);box-shadow:0 0 0 1px color-mix(in srgb,var(--brand2) 45%,transparent),0 8px 22px -14px var(--glow)}
body.ns button{font:inherit;font-size:13px;font-weight:700;padding:10px 16px;min-height:38px;border-radius:11px;border:0;cursor:pointer;color:#051014;background:linear-gradient(90deg,var(--brand),var(--brand2));box-shadow:0 8px 18px -10px var(--glow)}
body.ns button:hover:not(:disabled){filter:brightness(1.06)}
body.ns button.secondary{background:color-mix(in srgb,var(--panel2) 80%,transparent);color:var(--text);border:1px solid var(--border2);box-shadow:none;font-weight:600}
body.ns button:disabled{opacity:.5;cursor:default}
body.ns .actions{display:flex;gap:10px;margin-top:16px;flex-wrap:wrap}
body.ns ul{list-style:none;padding:0;margin:8px 0}body.ns li{padding:3px 0;color:var(--muted)}body.ns li.done{color:var(--ok-text)}
body.ns .msg{padding:10px 12px;border-radius:10px;margin-top:12px}
body.ns .msg.bad{border:1px solid var(--err);color:var(--err-text)}body.ns .msg.ok{border:1px solid var(--ok);color:var(--ok-text)}
body.ns details{margin-top:10px;color:var(--muted)}body.ns code{word-break:break-all}
[hidden]{display:none!important}
</style></head><body class="ns">
<header class="ns-header"><span class="ns-brand"><svg class="ns-logo" viewBox="0 0 48 48" width="38" height="38" aria-hidden="true"><defs><linearGradient id="la" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2dd4bf"/><stop offset=".55" stop-color="#38bdf8"/><stop offset="1" stop-color="#a78bfa"/></linearGradient><linearGradient id="lb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#101a2e"/><stop offset="1" stop-color="#0a1020"/></linearGradient></defs><rect x="1.5" y="1.5" width="45" height="45" rx="13" fill="url(#lb)" stroke="url(#la)" stroke-width="1.6"/><g transform="translate(12 12)" fill="none" stroke="url(#la)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6M9 9h2"/></g></svg><h1 class="ns-title">NutaDoc-Collect</h1></span><span class="ns-tag">lokal · nur lesend</span></header>
<main class="ns-main">
<p class="sub">Liest eine Umgebung <b>nur lesend</b> aus und speichert eine Snapshot-Datei. Alles läuft lokal auf diesem Rechner.</p>
<form id="form" class="card" autocomplete="off">
  <div class="seg" role="radiogroup" aria-label="Plattform">
    <label><input type="radio" name="platform" value="nutanix" checked><span>Nutanix Prism Central</span></label>
    <label><input type="radio" name="platform" value="vmware"><span>VMware vCenter</span></label>
  </div>
  <label for="host" id="hostLabel">Prism-Central-Adresse</label>
  <input type="text" id="host" required spellcheck="false" placeholder="pc.kunde.local">
  <div class="hint" id="hostHint">Hostname oder IP; bei mehreren VIPs durch Komma getrennt.</div>
  <label for="username">Benutzername</label>
  <input type="text" id="username" required spellcheck="false" autocomplete="off">
  <div class="hint" id="userHint">Ein Read-only-Konto genügt.</div>
  <label for="password">Passwort</label>
  <input type="password" id="password" required autocomplete="new-password">
  <div class="hint">Wird nur im Arbeitsspeicher gehalten, nie gespeichert oder protokolliert.</div>
  <label for="customer">Kundenname</label>
  <input type="text" id="customer" required>
  <div class="row" id="rowVms"><input type="checkbox" id="vms"><label for="vms" id="vmsLabel">VMs mit erfassen</label></div>
  <div id="auditBox"><div class="row"><input type="checkbox" id="audit"><label for="audit"><b>Audit-Modus</b> – prüffähige JSON-Datei</label></div><div class="hint">Erfasst zusätzlich VMs, Images und Vollständigkeitsnachweise für Rollen, Kapazität, Netzwerk und Sicherheit.</div></div>
  <div class="row" id="rowSoap" hidden><input type="checkbox" id="soap" checked><label for="soap">Erweiterte Erfassung (Host-Hardware, HA/DRS, vDS, Alarme, Rollen, Lizenzen)</label></div>
  <div class="row"><input type="checkbox" id="verify"><label for="verify">Zertifikat prüfen (aus lassen bei selbstsigniertem Zertifikat)</label></div>
  <div class="actions"><button type="submit" id="start">Sammeln starten</button><button type="button" class="secondary" id="quit">Beenden</button></div>
</form>
<div id="msg" class="msg bad" hidden></div>
<section id="progress" class="card" hidden><b id="status">Sammle Daten ...</b><ul id="steps"></ul></section>
<section id="result" class="card" hidden>
  <b>Fertig</b><p id="summary"></p>
  <p>Datei gespeichert in diesem Ordner: <code id="file"></code></p>
  <div class="actions"><a id="download" href="#"><button type="button">Datei herunterladen</button></a><button type="button" class="secondary" id="again">Weitere Sammlung</button></div>
  <details id="errDetails" hidden><summary id="errSummary"></summary><ul id="errors"></ul></details>
</section>
</main>
<script>
const T="__TOKEN__";
const $=id=>document.getElementById(id);
const api=(path,opt={})=>fetch(path,{...opt,headers:{"X-NutaDoc-Token":T,"Content-Type":"application/json"}});
function platform(){return document.querySelector('input[name=platform]:checked').value}
function syncPlatform(){
  const vm=platform()==="vmware";
  $("hostLabel").textContent=vm?"vCenter-Adresse":"Prism-Central-Adresse";
  $("host").placeholder=vm?"vcenter.kunde.local":"pc.kunde.local";
  $("hostHint").textContent=vm?"Hostname oder IP, optional mit :Port.":"Hostname oder IP; bei mehreren VIPs durch Komma getrennt.";
  $("userHint").textContent=vm?"Mit SSO-Domäne, z. B. user@vsphere.local. Ein Read-only-Konto genügt.":"Ein Read-only-Konto genügt.";
  $("vms").checked=vm; $("vmsLabel").textContent=vm?"VMs mit erfassen (empfohlen, dauert bei großen Umgebungen länger)":"VMs mit erfassen (standardmäßig aus)";
  $("rowSoap").hidden=!vm;
  $("auditBox").hidden=vm;
}
document.querySelectorAll('input[name=platform]').forEach(r=>r.addEventListener("change",syncPlatform));
syncPlatform();
$("audit").addEventListener("change",()=>{if($("audit").checked)$("vms").checked=true});
function showMsg(text){const m=$("msg");m.textContent=text;m.hidden=!text}
let timer=null;
function render(s){
  $("steps").replaceChildren(...s.steps.map(n=>{const li=document.createElement("li");li.textContent=n;if(s.completed.includes(n))li.className="done";return li}));
  $("status").textContent=s.status==="running"?(s.message||"Sammle Daten ..."):"";
  if(s.status==="failed"){clearInterval(timer);$("progress").hidden=true;showMsg(s.message);$("start").disabled=false;$("password").value="";}
  if(s.status==="done"){clearInterval(timer);$("progress").hidden=true;$("start").disabled=false;
    $("result").hidden=false;$("summary").textContent=s.summary;$("file").textContent=s.output;$("download").href="/download?t="+encodeURIComponent(T);
    const e=$("errDetails");e.hidden=!s.errors.length;$("errSummary").textContent=s.errors.length+" Bereich(e) mit Hinweisen";
    $("errors").replaceChildren(...s.errors.map(x=>{const li=document.createElement("li");li.textContent=x.namespace+": "+x.message;return li}));}
}
async function poll(){const r=await api("/api/status");if(r.ok)render(await r.json())}
$("form").addEventListener("submit",async ev=>{
  ev.preventDefault();showMsg("");$("result").hidden=true;
  const body=JSON.stringify({platform:platform(),host:$("host").value,username:$("username").value,password:$("password").value,customer:$("customer").value,
    include_vms:$("vms").checked,audit_mode:$("audit").checked,skip_soap:!$("soap").checked,verify_ssl:$("verify").checked});
  $("start").disabled=true;
  const r=await api("/api/start",{method:"POST",body});
  $("password").value="";
  if(!r.ok){$("start").disabled=false;showMsg((await r.json()).message||"Fehler");return}
  $("progress").hidden=false;timer=setInterval(poll,700);poll();
});
$("again").addEventListener("click",()=>{$("result").hidden=true;$("password").focus()});
$("quit").addEventListener("click",async()=>{await api("/api/quit",{method:"POST"});document.body.textContent="NutaDoc-Collect wurde beendet. Du kannst dieses Fenster schließen."});
</script></body></html>
"""
