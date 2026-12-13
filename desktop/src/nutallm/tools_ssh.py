"""CVM-/PCVM-Diagnose per SSH. KEINE freien Befehle: das Modell wählt eine Prüfung (check) aus einer festen Liste,
Argumente werden streng validiert und in vorgefertigte Befehlsvorlagen eingesetzt. Ziel-Hosts müssen CVMs oder
Prism-Central-VMs des Clusters sein (aus Prism ermittelt). Alles hier ist nur lesend."""

from __future__ import annotations

import asyncio
import re
import shlex
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import asyncssh

from .config import Settings
from .prism import PrismClient
from .tools import Tool, ToolError, ToolRegistry

Runner = Callable[[str, str, int], Awaitable[str]]  # (host, command, timeout) -> Ausgabe

SAFE_ROOTS = ("/home", "/home/nutanix", "/home/nutanix/data/logs", "/var/log", "/tmp", "/home/nutanix/tmp")
_PATH = re.compile(r"^/[A-Za-z0-9._/@+-]*$")
NCLI = {
    "cluster info": "cluster info",
    "host list": "host list",
    "disk list": "disk list",
    "software list": "software list",
    "alert list": "alert ls",
    "storage pool list": "storage-pool ls",
}
NCC_MODULES = (
    "disk_usage_check",
    "cluster_services_status",
    "cvm_memory_usage_check",
    "cvm_ntp_sync_check",
    "cvm_reboot_check",
    "dns_server_check",
    "host_disk_usage_check",
)
LOG_DIR = "/home/nutanix/data/logs"

# Verzeichnisse, in denen laut Nutanix KB 1540 ("/home voll") aufgeräumt werden darf (siehe tools_actions.DELETE_ROOTS: nur INHALTE, nie das
# Verzeichnis selbst). Hier zusätzlich als Quelle für die lesende Kandidatenliste.
CLEANUP_ROOTS = (
    "/home/nutanix/data/cores",
    "/home/nutanix/bundle_upload",
    "/home/nutanix/data/binary_logs",
    "/home/nutanix/data/log_collector",
    "/home/nutanix/software_downloads",
    "/home/nutanix/software_uncompressed",
    "/home/nutanix/foundation/isos",
    "/home/nutanix/foundation/tmp",
    "/home/nutanix/tmp",
)

CHECKS = {
    "df": "Plattenbelegung (df -h)",
    "du_top": "größte Verzeichnisse unter einem Pfad (arg = Pfad, z. B. /home)",
    "ls": "Verzeichnisinhalt mit Größe/Datum (arg = Pfad)",
    "tail_log": f"letzte Zeilen einer Logdatei unter {LOG_DIR} (arg = Dateiname, lines = Anzahl bis 200)",
    "list_logs": "größte Logdateien unter /home/nutanix/data/logs",
    "uptime_mem": "Laufzeit, Last, Arbeitsspeicher",
    "cluster_status": "Status der Cluster-Dienste je CVM (cluster status)",
    "ncli": "ncli-Abfrage, arg = " + " | ".join(NCLI),
    "ecli_tasks": "offene Tasks (ecli, nur auf Prism Central sinnvoll)",
    "ncc": "NCC-Gesundheitsprüfung, arg = " + " | ".join(NCC_MODULES),
}


def validate_path(path: str, roots: tuple[str, ...] = SAFE_ROOTS) -> str:
    if not path or not _PATH.match(path) or ".." in path.split("/"):
        raise ToolError("Ungültiger Pfad (nur absolute Pfade ohne Sonderzeichen und ohne '..').")
    p = path.rstrip("/") or "/"
    if not any(p == r or p.startswith(r + "/") for r in roots):
        raise ToolError(f"Pfad nicht erlaubt. Erlaubte Bereiche: {', '.join(roots)}.")
    return p


def build_command(check: str, arg: str | None, lines: int | None) -> tuple[str, int]:
    """Gibt (Befehl, Timeout in Sekunden) zurück oder wirft ToolError. Der Befehl enthält nur geprüfte Teile."""
    arg = (arg or "").strip()
    if check == "df":
        return "df -h", 30
    if check == "du_top":
        return f"du -xh {validate_path(arg or '/home')} --max-depth=2 2>/dev/null | sort -rh | head -25", 120
    if check == "ls":
        return f"ls -la --time-style=long-iso {validate_path(arg or '/home/nutanix')} | head -80", 30
    if check == "tail_log":
        if not re.fullmatch(r"[A-Za-z0-9._-]+", arg):
            raise ToolError(
                "arg muss ein Dateiname ohne Pfad sein (Datei liegt unter /home/nutanix/data/logs)."
            )
        n = max(1, min(int(lines or 80), 200))
        return f"tail -n {n} {LOG_DIR}/{arg}", 30
    if check == "list_logs":
        return f"ls -lS --time-style=long-iso {LOG_DIR} | head -25", 30
    if check == "uptime_mem":
        return "uptime; free -m", 30
    if check == "cluster_status":
        return "cluster status 2>&1 | head -80", 60
    if check == "ncli":
        if arg not in NCLI:
            raise ToolError(f"ncli-Abfrage nicht erlaubt. Erlaubt: {', '.join(NCLI)}.")
        return f"ncli {NCLI[arg]} 2>&1 | head -150", 90
    if check == "ecli_tasks":
        return "/usr/local/nutanix/bin/ecli task.list include_completed=false 2>&1 | head -40", 60
    if check == "ncc":
        if arg not in NCC_MODULES:
            raise ToolError(f"NCC-Modul nicht erlaubt. Erlaubt: {', '.join(NCC_MODULES)}.")
        return f"ncc health_checks system_checks {arg} 2>&1 | tail -60", 240
    raise ToolError(f"Unbekannte Prüfung '{check}'. Erlaubt: {', '.join(CHECKS)}.")


@dataclass
class CliCreds:
    """CLI-/SSH-Zugang (Benutzer + Passwort) für Prism Element (CVMs) oder Prism Central (PCVMs)."""

    user: str
    password: str


class SSHRunner:
    def __init__(
        self,
        settings: Settings,
        pe: CliCreds | None = None,
        pc: CliCreds | None = None,
        kind_of: Callable[[str], str] | None = None,
    ) -> None:
        """Ohne pe/pc: Zugang aus der Konfiguration (Standard-Cluster, für beide gleich, optional mit Schlüsseldatei).
        Mit pe/pc: je nach Ziel (kind_of(ip) -> "pc" | "pe") der passende CLI-Zugang eines vom Benutzer verbundenen Clusters."""
        self.s, self.pe, self.pc, self.kind_of = settings, pe, pc, kind_of
        self.custom = pe is not None or pc is not None

    def _creds(self, host: str) -> dict[str, Any]:
        s = self.s
        if not self.custom:
            kw: dict[str, Any] = {"username": s.ssh_user}
            if s.ssh_key_file:
                kw["client_keys"] = [s.ssh_key_file]
            elif s.ssh_password.get_secret_value():
                kw["password"] = s.ssh_password.get_secret_value()
                kw["client_keys"] = None
            else:
                raise ToolError(
                    "Für die CVM-Diagnose ist kein SSH-Zugang konfiguriert (Passwort oder Schlüssel fehlt)."
                )
            return kw
        kind = self.kind_of(host) if self.kind_of else "pe"
        creds = self.pc if kind == "pc" else self.pe
        if creds is None or not creds.password:
            what = "Prism Central" if kind == "pc" else "Prism Element (CVM)"
            raise ToolError(
                f"Für {what} ist bei diesem Cluster kein CLI-Zugang hinterlegt. Beim Verbinden des Clusters nachtragen."
            )
        return {"username": creds.user, "password": creds.password, "client_keys": None}

    async def __call__(self, host: str, command: str, timeout: int = 60) -> str:
        kw: dict[str, Any] = {**self._creds(host), "known_hosts": None, "connect_timeout": 15}
        try:
            async with asyncssh.connect(host, **kw) as conn:
                res = await asyncio.wait_for(
                    conn.run(f"bash -lc {_q(command)}", check=False), timeout=timeout
                )
        except asyncssh.PermissionDenied as exc:
            raise ToolError(f"SSH-Anmeldung an {host} abgelehnt. Servicekonto/Schlüssel prüfen.") from exc
        except (OSError, asyncssh.Error) as exc:
            raise ToolError(f"SSH-Verbindung zu {host} fehlgeschlagen: {type(exc).__name__}: {exc}") from exc
        except TimeoutError as exc:
            raise ToolError(f"Der Befehl auf {host} ist nach {timeout} s nicht fertig geworden.") from exc
        out = (res.stdout or "") + (("\n[stderr] " + res.stderr) if res.stderr else "")
        return out.strip() or f"(keine Ausgabe, Exit-Code {res.exit_status})"


def _q(cmd: str) -> str:
    return "'" + cmd.replace("'", "'\"'\"'") + "'"


def _redact_cli_accounts(output: str) -> str:
    """Keep account inventory useful while preventing accidental secret disclosure."""
    return re.sub(
        r"(?im)^(\s*(?:password|secret|token|credential|password[_ -]?hash)\s*:\s*).*$",
        r"\1[redacted]",
        output,
    )


class HostDirectory:
    """Erlaubte SSH-Ziele: CVMs und Prism-Central-VMs laut Prism (5 Minuten gecacht)."""

    def __init__(self, prism: PrismClient) -> None:
        self.prism, self._ts, self._map = prism, 0.0, {}
        self.pc_ips: set[str] = set()

    def kind_of(self, ip: str) -> str:
        """ "pc" für Prism-Central-VMs, sonst "pe" (CVM eines Prism Elements)."""
        return "pc" if ip in self.pc_ips or ip == self.prism.host else "pe"

    async def resolve(self, name: str) -> str:
        if time.time() - self._ts > 300 or not self._map:
            self._map = {}
            self.pc_ips = set()
            pc_clusters = {
                c["metadata"]["uuid"]
                for c in await self.prism.list("cluster", length=50)
                if "PRISM_CENTRAL"
                in (c["status"].get("resources", {}).get("config", {}).get("service_list") or [])
            }
            for h in await self.prism.list("host", length=200):
                st, res = h["status"], h["status"].get("resources", {})
                cvm = (res.get("controller_vm") or {}).get("ip")
                if cvm:
                    if (st.get("cluster_reference") or {}).get("uuid") in pc_clusters:
                        self.pc_ips.add(cvm)
                    for key in (cvm, st.get("name"), (res.get("hypervisor") or {}).get("ip")):
                        if key:
                            self._map[key.lower()] = cvm
            self._ts = time.time()
            self._map[self.prism.host.lower()] = self.prism.host  # Prism Central selbst
        key = name.strip().lower()
        if key not in self._map:
            raise ToolError(
                f"'{name}' ist kein bekannter CVM/Prism-Central-Host. Bekannt: {', '.join(sorted(set(self._map.values())))}. Mit cluster_overview nachsehen."
            )
        return self._map[key]


def format_cleanup_candidates(ip: str, raw: str) -> str:
    """Macht aus der Rohausgabe (df-Zeile, '## Pfad Größe', dann 'Größe<TAB>Pfad') eine lesbare Liste."""
    lines = [ln.rstrip() for ln in (raw or "").splitlines() if ln.strip()]
    df = next((ln for ln in lines if not ln.startswith(("## ", "du:")) and "/" in ln and "\t" not in ln), "")
    out = [
        f"[{ip}] Belegung /home: {' '.join(df.split())}"
        if df
        else f"[{ip}] Belegung /home: nicht ermittelbar"
    ]
    blocks: list[tuple[str, str, list[str]]] = []
    for ln in lines:
        if ln.startswith("## "):
            parts = ln[3:].rsplit(" ", 1)
            blocks.append((parts[0], parts[1] if len(parts) == 2 else "?", []))
        elif blocks and "\t" in ln:
            size, _, path = ln.partition("\t")
            blocks[-1][2].append(f"{size.strip():>6}  {path.strip()}")
    filled = [b for b in blocks if b[2]]
    if not filled:
        out.append(
            "Keine Aufräum-Kandidaten gefunden: die Verzeichnisse der KB 1540 sind leer oder nicht vorhanden."
        )
        return "\n".join(out)
    out.append(
        "Aufräum-Kandidaten laut Nutanix KB 1540 (die fünf größten Einträge je Verzeichnis, mit vollem Pfad zum Kopieren):"
    )
    for path, total, items in sorted(filled, key=lambda b: b[0]):
        out.append(f"\n{path}  (gesamt {total})")
        out.extend("  " + it for it in items)
    out.append(
        "\nGelöscht werden dürfen nur Einträge UNTER diesen Verzeichnissen, nie das Verzeichnis selbst. Vorher prüfen, ob eine Datei noch gebraucht wird "
        "(z. B. ein Core-Dump für einen offenen Support-Fall)."
    )
    return "\n".join(out)


def register_ssh_tools(reg: ToolRegistry, directory: HostDirectory, runner: Runner) -> None:
    async def cvm_diag(host: str, check: str, arg: str | None = None, lines: int | None = None) -> str:
        ip = await directory.resolve(host)
        cmd, timeout = build_command(check, arg, lines)
        out = await runner(ip, cmd, timeout)
        return f"[{ip}] {check}{' ' + arg if arg else ''}:\n{out}"

    reg.register(
        Tool(
            "cvm_diag",
            "Lesende Diagnose auf einer CVM oder Prism-Central-VM per SSH. Nur Prüfungen aus der Liste: "
            + "; ".join(f"{k} = {v}" for k, v in CHECKS.items()),
            {
                "type": "object",
                "properties": {
                    "host": {
                        "type": "string",
                        "description": "CVM-IP, Hostname (z. B. ntx-03) oder IP der Prism Central",
                    },
                    "check": {"type": "string", "enum": list(CHECKS)},
                    "arg": {
                        "type": "string",
                        "description": "Argument je nach Prüfung (Pfad, Dateiname, Modul, ncli-Abfrage)",
                    },
                    "lines": {"type": "integer", "description": "nur tail_log: Zeilenzahl bis 200"},
                },
                "required": ["host", "check"],
            },
            cvm_diag,
        )
    )

    async def cvm_cleanup_candidates(host: str) -> str:
        ip = await directory.resolve(host)
        roots = " ".join(shlex.quote(r) for r in CLEANUP_ROOTS)
        cmd = (
            "df -h /home | tail -1; for d in " + roots + '; do if [ -d "$d" ]; then '
            'echo "## $d $(du -sh "$d" 2>/dev/null | cut -f1)"; du -sh "$d"/* 2>/dev/null | sort -rh | head -5; fi; done'
        )
        return format_cleanup_candidates(ip, await runner(ip, cmd, 90))

    reg.register(
        Tool(
            "cvm_cleanup_candidates",
            "Lesend: zeigt auf einer CVM die Belegung von /home und je Aufräum-Verzeichnis der Nutanix-KB 1540 (cores, bundle_upload, binary_logs, "
            "log_collector, software_downloads …) die größten Einträge mit vollem Pfad. Grundlage, um danach mit file_delete_cvm (Freigabe) gezielt "
            "einzelne Einträge zu löschen. Löscht nichts.",
            {
                "type": "object",
                "properties": {"host": {"type": "string", "description": "CVM-IP oder Hostname"}},
                "required": ["host"],
            },
            cvm_cleanup_candidates,
        )
    )

    async def pe_users_list(host: str) -> str:
        ip = await directory.resolve(host)
        if directory.kind_of(ip) != "pe":
            raise ToolError(
                "Für lokale Prism-Element-Konten muss eine CVM eines Prism-Element-Clusters gewählt werden, nicht Prism Central."
            )
        out = await runner(ip, "ncli user list 2>&1 | head -150", 60)
        return f"[{ip}] Lokale Prism-Element-Konten (ncli user list, read-only):\n{_redact_cli_accounts(out)}"

    reg.register(
        Tool(
            "pe_users_list",
            "Listet lokale Benutzerkonten und Rollen des ausgewählten Prism-Element-Clusters read-only über eine CVM auf. Zuerst cluster_overview für eine CVM-IP/einen Hostnamen nutzen; Prism-Central-VMs werden abgewiesen. Keine Passwörter werden abgefragt oder geändert.",
            {
                "type": "object",
                "properties": {
                    "host": {
                        "type": "string",
                        "description": "CVM-IP oder CVM-Hostname aus cluster_overview",
                    }
                },
                "required": ["host"],
            },
            pe_users_list,
        )
    )
