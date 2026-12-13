"""MCP-Endpunkt (Streamable HTTP, JSON-RPC) für Claude Code, Cursor u. a.

Lesende Werkzeuge laufen sofort. Ändernde Werkzeuge laufen in zwei Schritten: der Aufruf erzeugt nur die Vorschau (serverseitig,
wie im Chat) und liefert eine Bestätigungs-ID; erst `confirm_action` führt genau diese gespeicherte Aktion aus. Argumente
lassen sich beim Bestätigen nicht mehr ändern. Jede Aktion landet im Audit-Protokoll.
Anmeldung: Bearer-Token aus NUTALLM_MCP_TOKEN (Secret). Ohne Token ist der Endpunkt aus."""

from __future__ import annotations

import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any

from .agent import ACTION_TIMEOUT, Agent, _change_risk
from .tools import Tool, ToolError

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
PENDING_TTL = 600.0
MAX_PENDING = 3

CONFIRM = "confirm_action"
CANCEL = "cancel_action"


@dataclass
class _Pending:
    id: str
    tool: Tool
    args: dict[str, Any]
    conn: Any
    audit_id: int
    expires: float


class McpServer:
    def __init__(self, agent: Agent, token: str, user: str = "mcp") -> None:
        self.agent, self.token, self.user = agent, token, user
        self._pending: dict[str, _Pending] = {}

    # --- Anmeldung ------------------------------------------------------------------------------
    def authorized(self, header: str | None) -> bool:
        if not self.token or not header:
            return False
        scheme, _, given = header.partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(given.strip().encode(), self.token.encode())

    # --- Werkzeugliste --------------------------------------------------------------------------
    def _tools(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        has_write = False
        for name in self.agent.registry.names():
            t = self.agent.registry.get(name)
            if t is None or t.handler is None:
                continue
            write = t.requires_approval
            has_write = has_write or write
            desc = t.description
            if write:
                desc = (
                    "[ÄNDERND – erzeugt nur eine Vorschau; ausgeführt wird erst nach "
                    f"{CONFIRM} mit der Bestätigungs-ID] {desc}"
                )
            out.append(
                {
                    "name": t.name,
                    "description": desc,
                    "inputSchema": t.parameters,
                    "annotations": {
                        "readOnlyHint": not write,
                        "destructiveHint": write,
                        "openWorldHint": False,
                    },
                }
            )
        if has_write:
            ident = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
            out.append(
                {
                    "name": CONFIRM,
                    "description": "Führt eine zuvor vorbereitete ändernde Aktion aus. Nur aufrufen, wenn der Benutzer die Vorschau gesehen und ausdrücklich zugestimmt hat.",
                    "inputSchema": ident,
                    "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
                }
            )
            out.append(
                {
                    "name": CANCEL,
                    "description": "Verwirft eine vorbereitete ändernde Aktion, ohne etwas zu verändern.",
                    "inputSchema": ident,
                    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
                }
            )
        return out

    # --- Aufrufe --------------------------------------------------------------------------------
    def _purge(self) -> None:
        now = time.time()
        for pid in [p for p, v in self._pending.items() if v.expires < now]:
            self.agent.store.audit_update(self._pending.pop(pid).audit_id, "zeitüberschreitung")

    def _conn(self):
        return self.agent.connections.get(self.user, None) if self.agent.connections is not None else None

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """Gibt (Text, ist_Fehler) zurück."""
        self._purge()
        if name in (CONFIRM, CANCEL):
            return await self._decide(name, str(arguments.get("id", "")))
        tool = self.agent.registry.get(name)
        if tool is None or tool.handler is None:
            return f"Fehler: Das Werkzeug '{name}' gibt es nicht.", True
        try:
            args = self.agent.registry.parse_arguments(tool, json.dumps(arguments))
        except ToolError as exc:
            return f"Fehler: {exc}", True
        conn = self._conn()
        if not tool.requires_approval:
            text = await self.agent._run_readonly(tool, args, conn, self.user)
            return text, text.startswith("Fehler")
        return await self._prepare(tool, args, conn)

    async def _prepare(self, tool: Tool, args: dict[str, Any], conn) -> tuple[str, bool]:
        a = self.agent
        if tool.preview is None:
            return "Fehler: Für dieses ändernde Werkzeug fehlt die Vorschau; es wird nicht ausgeführt.", True
        if len(self._pending) >= MAX_PENDING:
            return (
                "Fehler: Es warten schon mehrere Aktionen auf Bestätigung. Erst diese bestätigen oder verwerfen.",
                True,
            )
        try:
            preview = await a._invoke(conn, tool.preview, args, 60, self.user)
        except ToolError as exc:
            return f"Fehler: {exc} (nichts wurde verändert)", True
        except Exception as exc:  # noqa: BLE001
            return f"Fehler bei der Vorschau: {type(exc).__name__}: {exc} (nichts wurde verändert)", True
        risk = _change_risk(tool.name, args, conn)
        preview = f"{preview}\n\n{risk}"
        if conn is not None:
            preview = f"Cluster: {conn.name} ({conn.host})\n{preview}"
        audit_id = a.store.audit_add(
            self.user,
            None,
            tool.name,
            args,
            f"[MCP] {preview}",
            f"{conn.name} ({conn.host})" if conn else None,
        )
        pid = uuid.uuid4().hex[:12]
        self._pending[pid] = _Pending(pid, tool, args, conn, audit_id, time.time() + PENDING_TTL)
        return (
            f"{preview}\n\nNOCH NICHTS VERÄNDERT. Zeige diese Vorschau dem Benutzer und führe die Aktion nur nach seiner "
            f'ausdrücklichen Zustimmung aus: {CONFIRM}(id="{pid}"). Verwerfen: {CANCEL}(id="{pid}"). '
            f"Gültig {int(PENDING_TTL // 60)} Minuten."
        ), False

    async def _decide(self, which: str, pid: str) -> tuple[str, bool]:
        a = self.agent
        p = self._pending.pop(pid, None)
        if p is None:
            return (
                "Fehler: Diese Bestätigungs-ID gibt es nicht (mehr) – vielleicht abgelaufen oder schon verwendet. Nichts wurde verändert.",
                True,
            )
        if which == CANCEL:
            a.store.audit_update(p.audit_id, "abgelehnt", "Verworfen (MCP). Nichts verändert.")
            return "Verworfen. Es wurde nichts verändert.", False
        a.store.audit_update(p.audit_id, "freigegeben")
        try:
            out = await a._invoke(p.conn, p.tool.handler, p.args, ACTION_TIMEOUT, self.user)
            text, err = f"Ausgeführt (bestätigt über MCP).\n{out}", False
        except ToolError as exc:
            text, err = f"Die Aktion ist fehlgeschlagen: {exc}", True
        except TimeoutError:
            text, err = (
                f"Die Aktion hat nicht rechtzeitig geantwortet ({int(ACTION_TIMEOUT)} s). Ergebnis unklar, bitte prüfen.",
                True,
            )
        except Exception as exc:  # noqa: BLE001
            text, err = f"Die Aktion ist fehlgeschlagen: {type(exc).__name__}: {exc}", True
        a.store.audit_update(p.audit_id, outcome=text)
        return a._limit(text), err

    # --- JSON-RPC -------------------------------------------------------------------------------
    async def handle(self, msg: Any) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Ungültige Anfrage"}}
        mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if "id" not in msg:  # Benachrichtigung, z. B. notifications/initialized
            return None

        def ok(result: dict[str, Any]) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": mid, "result": result}

        def fail(code: int, message: str) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

        if method == "initialize":
            want = params.get("protocolVersion")
            return ok(
                {
                    "protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "nutallm", "version": "1"},
                    "instructions": (
                        "Prism-, VMware- und Knowledge-Base-Werkzeuge von NutaLLM. Antworten nennen ihre Datenquelle. "
                        f"Ändernde Werkzeuge liefern nur eine Vorschau; ausgeführt wird erst nach {CONFIRM} und nur mit Zustimmung des Benutzers."
                    ),
                }
            )
        if method == "ping":
            return ok({})
        if method == "tools/list":
            return ok({"tools": self._tools()})
        if method == "tools/call":
            name, arguments = params.get("name"), params.get("arguments") or {}
            if not isinstance(name, str) or not isinstance(arguments, dict):
                return fail(-32602, "name (Text) und arguments (Objekt) erwartet")
            text, is_err = await self.call(name, arguments)
            return ok({"content": [{"type": "text", "text": text}], "isError": is_err})
        return fail(-32601, f"Methode '{method}' ist nicht bekannt")
