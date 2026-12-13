"""Werkzeug-Registry. Jedes Werkzeug hat ein JSON-Schema, einen asynchronen Handler und ein Flag,
ob es nur nach Freigabe laufen darf (Phase 4). Ausgaben sind immer Text und werden gekürzt."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

Handler = Callable[..., Awaitable[str]]


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=lambda: {"type": "object", "properties": {}})
    handler: Handler | None = None
    requires_approval: bool = False
    # Nur für ändernde Werkzeuge: erzeugt serverseitig (nicht vom Modell) die Vorschau, die der Benutzer sieht,
    # und prüft vorab, ob die Aktion überhaupt möglich ist (wirft sonst ToolError, ohne dass gefragt wird).
    preview: Handler | None = None

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


class ToolError(Exception):
    """Fehler, dessen Text das Modell sehen darf (damit es den Aufruf korrigieren kann)."""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema() for t in self._tools.values()]

    @staticmethod
    def parse_arguments(tool: Tool, raw: str) -> dict[str, Any]:
        """Prüft Argumente gegen das Schema (Pflichtfelder, unbekannte Felder, einfache Typen)."""
        try:
            args = json.loads(raw or "{}")
        except ValueError as exc:
            raise ToolError(f"Die Argumente sind kein gültiges JSON: {exc}") from exc
        if not isinstance(args, dict):
            raise ToolError("Die Argumente müssen ein JSON-Objekt sein.")
        props = tool.parameters.get("properties", {})
        unknown = sorted(set(args) - set(props))
        if unknown:
            raise ToolError(
                f"Unbekannte Argumente: {', '.join(unknown)}. Erlaubt: {', '.join(props) or 'keine'}."
            )
        missing = [k for k in tool.parameters.get("required", []) if k not in args]
        if missing:
            raise ToolError(f"Pflichtargument fehlt: {', '.join(missing)}.")
        types = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        for k, v in args.items():
            want = props[k].get("type")
            if (
                want in types
                and not isinstance(v, types[want])
                or (want == "integer" and isinstance(v, bool))
            ):
                raise ToolError(f"Argument '{k}' muss vom Typ {want} sein.")
            if "enum" in props[k] and v not in props[k]["enum"]:
                raise ToolError(f"Argument '{k}' muss eines von {props[k]['enum']} sein.")
        return args


async def _zeit_jetzt(zone: str = "Europe/Berlin") -> str:
    try:
        now = datetime.now(ZoneInfo(zone))
    except Exception as exc:  # unbekannte Zeitzone
        raise ToolError(f"Unbekannte Zeitzone '{zone}'.") from exc
    return now.strftime("%Y-%m-%d %H:%M:%S %Z (%A)")


def default_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        Tool(
            name="zeit_jetzt",
            description="Aktuelles Datum und Uhrzeit (z. B. um Alert-Zeitpunkte einzuordnen).",
            parameters={
                "type": "object",
                "properties": {
                    "zone": {"type": "string", "description": "IANA-Zeitzone, Standard Europe/Berlin"}
                },
            },
            handler=_zeit_jetzt,
        )
    )
    return reg
