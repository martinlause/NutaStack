"""Read-only Nutanix MCP discovery and execution for the selected connection."""

from __future__ import annotations

from .connections import current_connection
from .nutanix_mcp_client import NutanixMcpBridge
from .tools import Tool, ToolError


def register_nutanix_mcp_tools(registry, manager):
    def bridge():
        conn = current_connection.get() or manager.default
        if conn is None or conn.provider != "nutanix" or conn.prism is None:
            raise ToolError("Bitte zuerst einen Nutanix-Prism-Central auswählen.")
        if conn.mcp_bridge is None:
            conn.mcp_bridge = NutanixMcpBridge(conn.prism)
        return conn.mcp_bridge

    async def search(search: str, namespace: str = "") -> str:
        return await bridge().call("search", search=search, namespace=namespace)

    async def schema(operation: str) -> str:
        return await bridge().call("schema", operation=operation)

    async def execute(namespace: str, operation: str, parameters: dict | None = None) -> str:
        return await bridge().call("execute", namespace=namespace, operation=operation, parameters=parameters)

    registry.register(
        Tool(
            "nutanix_mcp_search",
            "Nutanix Technical Preview: lesende Prism-v4-Operationen für den gewählten Cluster suchen. Englische API-Stichwörter nutzen. Erst suchen, dann Schema prüfen, dann ausführen.",
            {
                "type": "object",
                "properties": {"search": {"type": "string"}, "namespace": {"type": "string"}},
                "required": ["search"],
            },
            search,
        )
    )
    registry.register(
        Tool(
            "nutanix_mcp_schema",
            "Schema einer gefundenen lesenden Nutanix-MCP-Operation und ihre Parameter prüfen.",
            {"type": "object", "properties": {"operation": {"type": "string"}}, "required": ["operation"]},
            schema,
        )
    )
    registry.register(
        Tool(
            "nutanix_mcp_read",
            "Gefundene Nutanix-MCP-GET-Operation im gewählten Cluster lesend ausführen. Zuvor Schema prüfen. Bei mehreren Ergebnisseiten _page und _limit verwenden und Unvollständigkeit nennen. Keine Änderungen möglich.",
            {
                "type": "object",
                "properties": {
                    "namespace": {"type": "string"},
                    "operation": {"type": "string"},
                    "parameters": {"type": "object"},
                },
                "required": ["namespace", "operation"],
            },
            execute,
        )
    )
