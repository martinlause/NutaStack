"""Cluster-Verbindungen: ein Standard-Cluster aus der Konfiguration ("Test-Cluster") plus Verbindungen, die Benutzer zur
Laufzeit mit eigenen Zugangsdaten herstellen (Prism Central + optional CLI-Zugang für Prism Central und Prism Element).

Sicherheit: Zugangsdaten leben nur im Arbeitsspeicher dieses Prozesses, pro Benutzer getrennt; sie werden nie gespeichert,
nie ins Protokoll geschrieben, nie an das Modell gegeben und nie von der API zurückgeliefert. Sie verfallen nach TTL oder
beim Neustart. Ziele müssen "normale" Hosts sein (kein Loopback/Link-Local/Metadaten-Adresse), und es werden nur die festen
Ports 9440 (Prism) und 22 (SSH) angesprochen, damit die App nicht als Scanner missbraucht werden kann."""

from __future__ import annotations

import asyncio
import contextvars
import ipaddress
import re
import socket
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from .config import Settings
from .prism import PrismClient
from .tools import ToolError
from .tools_ssh import CliCreds, HostDirectory, SSHRunner
from .vmware import VmwareClient

DEFAULT_ID = "default"
_HOST = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")


@dataclass
class Connection:
    id: str
    name: str
    host: str
    prism: PrismClient | None
    directory: HostDirectory | None
    runner: SSHRunner | None
    owner: str | None = None  # None = Standard-Cluster (für alle)
    default: bool = False
    verify_tls: bool = False
    has_pc_cli: bool = False
    has_pe_cli: bool = False
    provider: str = "nutanix"
    vmware: VmwareClient | None = None
    mcp_bridge: Any = None
    created: float = field(default_factory=time.time)

    def public(self) -> dict[str, Any]:
        """Alles, was die Oberfläche sehen darf. Nie Passwörter."""
        return {
            "id": self.id,
            "name": self.name,
            "host": self.host,
            "default": self.default,
            "cli_pc": self.has_pc_cli,
            "cli_pe": self.has_pe_cli,
            "verify_tls": self.verify_tls,
            "provider": self.provider,
            "platform": "VMware vCenter" if self.provider == "vmware" else "Nutanix",
            "version": self.vmware.version if self.vmware else None,
        }

    async def aclose(self) -> None:
        if self.mcp_bridge:
            await self.mcp_bridge.aclose()
        if self.prism:
            await self.prism.aclose()
        if self.vmware:
            await self.vmware.aclose()


current_connection: contextvars.ContextVar[Connection | None] = contextvars.ContextVar(
    "current_connection", default=None
)


# Benutzer des laufenden Zuges: Werkzeuge, die eine ZWEITE Verbindung brauchen (z. B. Ziel-Prism-Central beim
# Recovery-Plan-Mapping), finden sie darüber unter den eigenen Verbindungen des Benutzers.
current_user: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_user", default=None)


class _Proxy:
    """Leitet Zugriffe an die Verbindung des laufenden Zuges weiter, damit die Werkzeuge nicht wissen müssen, welcher Cluster aktiv ist."""

    def __init__(self, manager: ConnectionManager, attr: str) -> None:
        self._m, self._attr = manager, attr

    def _target(self) -> Any:
        conn = current_connection.get() or self._m.default
        if conn is None:
            raise ToolError(
                "Es ist kein Cluster verbunden. Wähle oben einen Cluster aus oder verbinde einen mit Benutzer und Passwort."
            )
        target = getattr(conn, self._attr)
        if target is None:
            if self._attr == "prism" and conn.provider == "vmware":
                raise ToolError(
                    "Der ausgewählte Endpunkt ist ein vCenter. Wähle für Prism-Werkzeuge einen Nutanix-Cluster aus."
                )
            if self._attr == "vmware" and conn.provider != "vmware":
                raise ToolError(
                    "Der ausgewählte Endpunkt ist Nutanix. Wähle für VMware-Werkzeuge ein vCenter aus."
                )
            raise ToolError(
                f"Für den Cluster '{conn.name}' ist dieser Zugang nicht eingerichtet (CLI-Zugang beim Verbinden angeben)."
            )
        return target

    def __getattr__(self, name: str) -> Any:
        return getattr(self._target(), name)


class _RunnerProxy(_Proxy):
    async def __call__(self, host: str, command: str, timeout: int = 60) -> str:
        return await self._target()(host, command, timeout)


class ConnectionManager:
    def __init__(self, settings: Settings, *, ttl_seconds: float = 12 * 3600, max_per_user: int = 5) -> None:
        self.settings, self.ttl, self.max_per_user = settings, ttl_seconds, max_per_user
        self._custom: dict[str, dict[str, Connection]] = defaultdict(dict)
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self.default: Connection | None = self._make_default()
        self.prism = _Proxy(self, "prism")
        self.vmware = _Proxy(self, "vmware")
        self.directory = _Proxy(self, "directory")
        self.runner = _RunnerProxy(self, "runner")

    # --- Standard-Cluster -------------------------------------------------------------------------
    def _make_default(self) -> Connection | None:
        s = self.settings
        if not (s.prism_host and (s.prism_user or s.prism_api_key.get_secret_value())):
            return None
        prism = PrismClient(s)
        directory = HostDirectory(prism)
        runner = (
            SSHRunner(s, kind_of=directory.kind_of)
            if (s.ssh_password.get_secret_value() or s.ssh_key_file)
            else None
        )
        return Connection(
            DEFAULT_ID,
            s.default_cluster_name,
            s.prism_host,
            prism,
            directory,
            runner,
            default=True,
            verify_tls=s.prism_verify_tls,
        )

    # --- Zugriff ------------------------------------------------------------------------------------
    def _purge(self) -> list[Connection]:
        now, dead = time.time(), []
        for user, conns in list(self._custom.items()):
            for cid, c in list(conns.items()):
                if now - c.created > self.ttl:
                    dead.append(conns.pop(cid))
            if not conns:
                self._custom.pop(user, None)
        return dead

    def list(self, user: str) -> list[Connection]:
        for c in self._purge():
            asyncio.get_running_loop().create_task(c.aclose())
        out = [self.default] if self.default else []
        return out + list(self._custom.get(user, {}).values())

    def get(self, user: str, cluster_id: str | None) -> Connection | None:
        """None, wenn nicht vorhanden oder abgelaufen. Nur eigene Verbindungen und der Standard sind erreichbar."""
        if not cluster_id or cluster_id == DEFAULT_ID:
            return self.default
        self._purge()
        return self._custom.get(user, {}).get(cluster_id)

    async def delete(self, user: str, cluster_id: str) -> bool:
        conn = self._custom.get(user, {}).pop(cluster_id, None)
        if conn:
            await conn.aclose()
        return conn is not None

    # --- Verbinden ------------------------------------------------------------------------------------
    @staticmethod
    async def check_host(host: str, port: int = 9440) -> str:
        host = (host or "").strip().lower()
        host = re.sub(r"^https?://", "", host).split("/")[0]
        if not _HOST.match(host):
            raise ToolError(
                "Die Adresse ist ungültig. Nur Hostname oder IP eintragen, ohne https://, Port oder Pfad (z. B. pc.kunde.local oder 10.0.0.5)."
            )
        loop = asyncio.get_running_loop()
        try:
            infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ToolError(
                f"Der Name '{host}' ist von der App aus nicht auflösbar. Tippfehler? Sonst die IP-Adresse verwenden."
            ) from exc
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
                raise ToolError(
                    f"Die Adresse {ip} ist für Cluster-Verbindungen nicht erlaubt (Loopback/Link-Local/reserviert)."
                )
        return host

    def _rate_limit(self, user: str) -> None:
        now, q = time.time(), self._attempts[user]
        while q and now - q[0] > 600:
            q.popleft()
        if len(q) >= 8:
            raise ToolError(
                "Zu viele Verbindungsversuche in kurzer Zeit. Bitte ein paar Minuten warten (Schutz vor gesperrten Konten)."
            )
        q.append(now)

    async def connect(
        self,
        user: str,
        *,
        host: str,
        prism_user: str,
        prism_password: str,
        prism_api_key: str = "",
        name: str = "",
        verify_tls: bool = True,
        pc_cli: CliCreds | None = None,
        pe_cli: CliCreds | None = None,
    ) -> Connection:
        """Legt eine Verbindung an, nachdem Prism-Anmeldung (und, falls angegeben, die CLI-Zugänge) einmal erfolgreich geprüft wurden."""
        if not prism_api_key and (not prism_user.strip() or not prism_password):
            raise ToolError("Bitte Prism-Benutzer und Passwort oder einen API-Schlüssel angeben.")
        if prism_api_key and (prism_user.strip() or prism_password):
            raise ToolError("Bitte entweder API-Schlüssel oder Benutzer und Passwort angeben.")
        self._purge()
        if len(self._custom.get(user, {})) >= self.max_per_user:
            raise ToolError(f"Es sind schon {self.max_per_user} Cluster verbunden. Erst einen trennen.")
        self._rate_limit(user)
        host = await self.check_host(host)
        prism_args = {
            "host": host,
            "user": prism_user.strip(),
            "password": prism_password,
            "verify_tls": verify_tls,
        }
        if prism_api_key:
            prism_args["api_key"] = prism_api_key
        prism = PrismClient(self.settings, **prism_args)
        try:
            clusters = await prism.list(
                "cluster", length=20
            )  # ein einziger Test-Aufruf (kein Wiederholen: Konten könnten sich sperren)
            directory = HostDirectory(prism)
            label = next(
                (
                    c["status"].get("name")
                    for c in clusters
                    if "PRISM_CENTRAL"
                    not in (c["status"].get("resources", {}).get("config", {}).get("service_list") or [])
                ),
                None,
            )
            runner = (
                SSHRunner(self.settings, pe=pe_cli, pc=pc_cli, kind_of=directory.kind_of)
                if (pc_cli or pe_cli)
                else None
            )
            conn = Connection(
                uuid.uuid4().hex[:12],
                (name or "").strip()[:60] or label or host,
                host,
                prism,
                directory,
                runner,
                owner=user,
                verify_tls=verify_tls,
                has_pc_cli=bool(pc_cli and pc_cli.password),
                has_pe_cli=bool(pe_cli and pe_cli.password),
            )
            if runner:
                await self._test_cli(conn, host)
        except BaseException:
            await prism.aclose()
            raise
        self._custom[user][conn.id] = conn
        return conn

    async def connect_vcenter(
        self,
        user: str,
        *,
        host: str,
        username: str,
        password: str,
        name: str = "",
        verify_tls: bool = False,
    ) -> Connection:
        """Verbindet ein vCenter mit im Arbeitsspeicher gehaltenen Zugangsdaten."""
        if not username.strip() or not password:
            raise ToolError("Bitte vCenter-Benutzer und Passwort angeben.")
        self._purge()
        if len(self._custom.get(user, {})) >= self.max_per_user:
            raise ToolError(f"Es sind schon {self.max_per_user} Verbindungen verbunden. Erst eine trennen.")
        self._rate_limit(user)
        host = await self.check_host(host, port=443)
        client = VmwareClient(host, username.strip(), password, verify_tls)
        try:
            await client.connect()
            try:
                clusters = await client.get("/vcenter/cluster")
            except ToolError:
                clusters = []
            detected = (
                next((str(c.get("name")) for c in clusters if c.get("name")), None)
                if isinstance(clusters, list)
                else None
            )
            conn = Connection(
                uuid.uuid4().hex[:12],
                (name or "").strip()[:60] or detected or host,
                host,
                None,
                None,
                None,
                owner=user,
                verify_tls=verify_tls,
                provider="vmware",
                vmware=client,
            )
        except BaseException:
            await client.aclose()
            raise
        self._custom[user][conn.id] = conn
        return conn

    async def _test_cli(self, conn: Connection, pc_host: str) -> None:
        """Je ein harmloser Befehl (`true`) pro angegebenem CLI-Zugang: Prism Central und die erste CVM von Prism Element."""
        if conn.has_pc_cli:
            await conn.runner(pc_host, "true", 20)  # type: ignore[misc]
        if conn.has_pe_cli:
            for h in await conn.prism.list("host", length=50):
                cvm = (h["status"].get("resources", {}).get("controller_vm") or {}).get("ip")
                if cvm and cvm != pc_host and conn.directory.kind_of(cvm) == "pe":
                    await conn.runner(cvm, "true", 20)  # type: ignore[misc]
                    break
            else:
                raise ToolError(
                    "Für den Prism-Element-CLI-Test wurde keine CVM gefunden. Hat dieser Prism Central schon einen Cluster registriert?"
                )

    async def aclose(self) -> None:
        for conns in self._custom.values():
            for c in conns.values():
                await c.aclose()
        if self.default:
            await self.default.aclose()
