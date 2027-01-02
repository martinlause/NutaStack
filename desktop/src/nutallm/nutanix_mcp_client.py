"""Optional, isolated read-only bridge to Nutanix' upstream MCP server."""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
from contextlib import asynccontextmanager
from importlib.util import find_spec
from pathlib import Path

from . import mcp_server
from .tools import ToolError
from .tools_prism import _redact_inventory

_MCP_SLOT = asyncio.Semaphore(1)

@asynccontextmanager
async def _server_streams(options):
    from mcp.client.stdio import stdio_client

    with open(os.devnull, "w") as errors:  # noqa: ASYNC230
        async with stdio_client(options, errlog=errors) as streams:
            yield streams


class NutanixMcpBridge:
    def __init__(self, prism):
        self.prism = prism
        self._tmp = tempfile.TemporaryDirectory(prefix="nutallm-mcp-")
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self._summary: dict | None = None

    def _environment(self):
        # Never pass the app's LLM keys, other user credentials, or caller-supplied server flags.
        env = {
            **mcp_server.environment(),
            "HOME": self._tmp.name,
            "READ_ONLY_MODE": "true",
            "PC_PORT": "9440",
            "PC_USERNAME": "",
            "PC_PASSWORD": "",
            "PC_API_KEY": "",
            "ARTIFACTS_DIR": str(Path(self._tmp.name) / "artifacts"),
            # The installed package can be read-only, for example in the container.
            "DEFAULT_ARTIFACTS_DIR": str(Path(self._tmp.name) / "default"),
            "LOG_DIR": str(Path(self._tmp.name) / "logs"),
            "NAMESPACE_OVERRIDE_LIST": "aiops,clustermgmt,datapolicies,dataprotection,files,iam,licensing,lifecycle,microseg,monitoring,multidomain,networking,objects,opsmgmt,prism,security,storage,vmm,volumes",
        }
        env.update(self.prism._mcp_auth)
        host, _, port = env["PC_HOST"].partition(":")
        if port not in ("", "9440"):
            raise ToolError("Der Nutanix-MCP-Server unterstützt nur Port 9440.")
        env["PC_HOST"] = host
        return env

    async def _prepare(self):
        if not (find_spec("mcp") and find_spec("src") and find_spec("src.cli")):
            raise ToolError("In dieser Installation fehlt der Nutanix-MCP-Server. NutaStack aktualisieren.")
        program, arguments = mcp_server.command("init")
        try:
            proc = await asyncio.create_subprocess_exec(
                program,
                *arguments,
                cwd=self._tmp.name,
                env=self._environment(),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                output, _ = await asyncio.wait_for(proc.communicate(), timeout=300)
            except BaseException:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
                raise
            if proc.returncode:
                raise ToolError(
                    "MCP-API-Beschreibungen konnten nicht geladen werden. Prism-Zugang und ausgehenden Zugriff auf das Nutanix Developer Portal prüfen."
                )
            summary = json.loads(output)
            if not summary.get("success"):
                raise ToolError(
                    "Keine passenden MCP-API-Beschreibungen verfügbar. Prism-Version und Netzwerkzugriff prüfen."
                )
            self._summary = summary
        except (OSError, ValueError) as exc:
            raise ToolError(
                "Nutanix-MCP-Initialisierung fehlgeschlagen; Installation und Verbindung prüfen."
            ) from exc

    async def ready(self):
        async with self._lock:
            if self._task is None or (self._task.done() and self._task.exception()):
                self._task = asyncio.create_task(self._prepare())
            task = self._task
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=45)
        except TimeoutError as exc:
            raise ToolError(
                "Nutanix MCP bereitet die API-Beschreibungen noch vor. Bitte die Frage gleich erneut stellen."
            ) from exc
        return self._summary

    async def call(
        self,
        mode: str,
        *,
        search: str = "",
        namespace: str = "",
        operation: str = "",
        parameters: dict | None = None,
    ):
        async with _MCP_SLOT:
            return await self._call(
                mode, search=search, namespace=namespace, operation=operation, parameters=parameters
            )

    async def _call(
        self,
        mode: str,
        *,
        search: str = "",
        namespace: str = "",
        operation: str = "",
        parameters: dict | None = None,
    ):
        await self.ready()
        from mcp import ClientSession, StdioServerParameters

        if namespace and not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", namespace):
            raise ToolError("Ungültiger MCP-Namespace.")
        program, arguments = mcp_server.command("serve")
        opts = StdioServerParameters(
            command=program,
            args=arguments,
            env=self._environment(),
            cwd=self._tmp.name,
        )
        try:
            async with _server_streams(opts) as (read, write):  # noqa: SIM117
                async with ClientSession(read, write) as session:
                    await session.initialize()

                    async def invoke(name: str, args: dict):
                        response = await session.call_tool(name, args)
                        payload = response.structuredContent
                        if response.isError or not isinstance(payload, dict) or not payload.get("ok"):
                            raise ToolError(
                                "Nutanix MCP konnte die Abfrage nicht ausführen. Operation, Berechtigung und Prism-Version prüfen."
                            )
                        return payload.get("payload")

                    if mode == "search":
                        args = {"search": search, "limit": 100}
                        if namespace:
                            args["namespace"] = namespace
                        result = await invoke("listOperations", args)
                        result = [item for item in result if str(item.get("method", "")).upper() == "GET"]
                    elif mode == "schema":
                        result = await invoke("getOperationSchema", {"operation": operation})
                        if result.get("method", "").upper() != "GET":
                            raise ToolError("Nur lesende MCP-Operationen sind verfügbar.")
                    elif mode == "execute":
                        info = await invoke("getOperationPermissions", {"operation": operation})
                        if info.get("method", "").upper() != "GET" or info.get("namespace") != namespace:
                            raise ToolError(
                                "Nur lesende MCP-Operationen im passenden Namespace sind erlaubt."
                            )
                        if (
                            not isinstance(parameters or {}, dict)
                            or "operation" in (parameters or {})
                            or "request_body" in (parameters or {})
                        ):
                            raise ToolError("Ungültige MCP-Parameter.")
                        result = await invoke(
                            namespace + "_execute", {"operation": operation, **(parameters or {})}
                        )
                        if isinstance(result, dict) and result.get("error"):
                            raise ToolError(
                                "Prism hat die MCP-Leseabfrage abgelehnt oder einen Fehler gemeldet. Berechtigung und Operation prüfen."
                            )
                    else:
                        raise ToolError("Unbekannte MCP-Aktion.")
            partial = self._summary or {}
            note = f"MCP-Beschreibungen: {partial.get('success', 0)} geladen, {partial.get('failed', 0)} fehlgeschlagen, {partial.get('not_available', 0)} nicht verfügbar."
            if mode == "search":
                note += " Suche auf die ersten 100 Treffer begrenzt."
            if mode == "execute":
                note += " API-Ergebnis kann nur eine Seite enthalten; Vollständigkeit anhand der Metadaten prüfen."
            return note + "\n" + json.dumps(_redact_inventory(result), ensure_ascii=False, default=str)
        except ToolError:
            raise
        except Exception as exc:
            pending = [exc]
            while pending:
                error = pending.pop()
                if isinstance(error, ToolError):
                    raise error from exc
                pending.extend(getattr(error, "exceptions", ()))
            raise ToolError(f"Nutanix-MCP-Verbindung fehlgeschlagen ({type(exc).__name__}).") from exc

    async def aclose(self):
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._tmp.cleanup()
