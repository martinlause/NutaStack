"""Wissensquelle NutaVault (Nutanix-KB-Artikel). NutaVault läuft im selben Cluster und vertraut dem Header
X-Forwarded-User (wie jede App hinter Kommander-ForwardAuth); wir sprechen den Service direkt an."""

from __future__ import annotations

import html
import re

import httpx

from .config import Settings
from .tools import Tool, ToolError, ToolRegistry

_ARTICLE = re.compile(r"(?is)<article[^>]*class=\"content\"[^>]*>(.*?)</article>")
_DROP = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>")


class KBClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(
            base_url=settings.nutavault_url.rstrip("/"),
            headers={"X-Forwarded-User": settings.nutavault_user},
            transport=transport,
            timeout=httpx.Timeout(30.0, connect=10.0),
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, **params: str) -> httpx.Response:
        try:
            r = await self._client.get(path, params={k: v for k, v in params.items() if v})
        except httpx.HTTPError as exc:
            raise ToolError(
                f"NutaVault ist nicht erreichbar ({type(exc).__name__}). Wissenssuche gerade nicht möglich."
            ) from exc
        if r.status_code == 404:
            raise ToolError("Dieser Artikel ist in NutaVault nicht vorhanden.")
        if r.status_code >= 400:
            raise ToolError(f"NutaVault meldet HTTP {r.status_code}.")
        return r

    async def search(self, query: str, product: str | None = None, version: str | None = None) -> str:
        data = (await self._get("/search", q=query, product=product or "", version=version or "")).json()
        hits = data.get("results", [])
        if not hits:
            return (
                f"Keine KB-Treffer für '{query}' im NutaVault-Index. Andere Stichwörter "
                "(englisch, Fehlertext, Alert-Name, KB-Nummer) probieren. Quelle: NutaVault RAG."
            )
        lines = [f"{len(hits)} KB-Treffer für '{query}' aus NutaVault RAG (mit kb_read den Volltext lesen):"]
        for h in hits[:8]:
            snippet = re.sub(r"\s+", " ", h.get("snippet", ""))[:160]
            lines.append(
                f"- [KB-{h['kb_number']}: {h.get('title') or '(ohne Titel)'}](/nutavault/kb/{h['kb_number']}) "
                f"(Stand {h.get('stand', '')[:10]}) – {snippet}"
            )
        lines.append("Quelle: NutaVault RAG · Nutanix Knowledge Base; Link öffnet den Artikel in NutaVault.")
        return "\n".join(lines)

    async def read(self, kb_number: str, offset: int = 0, max_chars: int = 4500) -> str:
        num = re.sub(r"\D", "", kb_number)
        if not num:
            raise ToolError("kb_number muss eine KB-Nummer sein, z. B. 1540.")
        page = (await self._get(f"/kb/{num}")).text
        m = _ARTICLE.search(page)
        body = m.group(1) if m else page
        text = html.unescape(
            re.sub(r"(?s)<[^>]+>", " ", re.sub(r"(?i)<(br|/p|/li|/h\d|/tr)[^>]*>", "\n", _DROP.sub("", body)))
        )
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        total = len(text)
        chunk = text[offset : offset + max_chars]
        more = (
            f"\n… [Textstück {offset}–{offset + len(chunk)} von {total} Zeichen; weiter mit offset={offset + len(chunk)}]"
            if offset + len(chunk) < total
            else ""
        )
        return f"KB-{num} (Quelle: NutaVault · [Artikel öffnen](/nutavault/kb/{num}))\n{chunk}{more}"


def register_kb_tools(reg: ToolRegistry, kb: KBClient) -> None:
    async def kb_search(query: str, product: str | None = None, version: str | None = None) -> str:
        return await kb.search(query, product, version)

    async def kb_read(kb_number: str, offset: int = 0) -> str:
        return await kb.read(kb_number, offset)

    reg.register(
        Tool(
            "kb_search",
            "Primäre Wissensquelle für Nutanix-Fachfragen: durchsucht den indizierten NutaVault-RAG-Bestand. Bei Troubleshooting, Alerts, Fehlern, Konfiguration und Empfehlungen zuerst nutzen. Treffer enthalten einen klickbaren NutaVault-Artikelpfad; KB-Nummer und Quelle in der Antwort zitieren. Keine Treffer niemals durch Vermutungen ersetzen.",
            {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "product": {"type": "string", "description": "optional, z. B. AOS"},
                    "version": {"type": "string", "description": "optional, z. B. 7.0"},
                },
                "required": ["query"],
            },
            kb_search,
        )
    )
    reg.register(
        Tool(
            "kb_read",
            "Liest den Volltext eines Nutanix-KB-Artikels aus NutaVault. Nach kb_search für die relevanten Treffer verwenden; Quelle und klickbaren NutaVault-Link in der Antwort nennen. Lange Artikel kommen stückweise; offset für den nächsten Teil.",
            {
                "type": "object",
                "properties": {"kb_number": {"type": "string"}, "offset": {"type": "integer"}},
                "required": ["kb_number"],
            },
            kb_read,
        )
    )
