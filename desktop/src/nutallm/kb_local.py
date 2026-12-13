"""Wissensquelle für die Appliance: Nutanix-KB-Artikel aus einer lokalen SQLite-Datei (FTS5, nur lesend).

Die Datei entsteht mit deploy/appliance/make-kb-pack.py aus dem NutaVault-Bestand. Dieselbe Schnittstelle wie KBClient
(search, read), damit kb_search und kb_read in beiden Betriebsarten gleich funktionieren. Links zeigen auf /nutavault/kb/<nr>;
in der Appliance liefert die App diese Seite selbst (siehe main.py)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .tools import ToolError

_TOKEN = re.compile(r"[A-Za-z0-9_.\-]{2,}")


def fts_query(text: str) -> str:
    """Freitext in eine sichere FTS5-Abfrage umwandeln (jedes Wort in Anführungszeichen, ODER-verknüpft)."""
    words = []
    for word in _TOKEN.findall(text)[:12]:
        word = word.strip(".-_")
        if word and word.lower() not in words:
            words.append(word.lower())
    return " OR ".join('"' + w.replace('"', "") + '"' for w in words)


class LocalKB:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self.count = self._db.execute("select count(*) from kb").fetchone()[0]

    async def aclose(self) -> None:
        self._db.close()

    def meta(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self._db.execute("select key, value from meta")}

    def article(self, kb_number: str) -> sqlite3.Row | None:
        num = re.sub(r"\D", "", kb_number)
        if not num:
            return None
        return self._db.execute("select * from kb where kb_number = ?", (num,)).fetchone()

    async def search(self, query: str, product: str | None = None, version: str | None = None) -> str:
        match = fts_query(query)
        num = re.sub(r"\D", "", query) if re.fullmatch(r"\s*(KB[-\s]?)?\d{3,6}\s*", query, re.IGNORECASE) else ""
        rows: list[sqlite3.Row] = []
        if num:
            direct = self.article(num)
            if direct is not None:
                rows.append(direct)
        if match:
            sql = (
                "select kb.*, snippet(kb_fts, 1, '', '', ' … ', 24) as snippet from kb_fts "
                "join kb on kb.rowid = kb_fts.rowid where kb_fts match ?"
            )
            args: list[str] = [match]
            if product:
                sql += " and kb.products like ?"
                args.append(f"%{product}%")
            if version:
                sql += " and kb.versions like ?"
                args.append(f"%{version}%")
            sql += " order by bm25(kb_fts, 8.0, 1.0) limit 8"
            try:
                found = self._db.execute(sql, args).fetchall()
            except sqlite3.OperationalError as exc:
                raise ToolError(f"Die lokale KB-Suche konnte nicht ausgeführt werden: {exc}") from exc
            rows += [r for r in found if r["kb_number"] not in {x["kb_number"] for x in rows}]
        if not rows:
            return (
                f"Keine KB-Treffer für '{query}' im lokalen KB-Bestand. Andere Stichwörter "
                "(englisch, Fehlertext, Alert-Name, KB-Nummer) probieren. Quelle: lokaler NutaVault-Bestand."
            )
        stand = self.meta().get("created", "")[:10]
        lines = [f"{len(rows[:8])} KB-Treffer für '{query}' aus dem lokalen KB-Bestand (mit kb_read den Volltext lesen):"]
        for h in rows[:8]:
            snippet = re.sub(r"\s+", " ", h["snippet"] if "snippet" in h.keys() else (h["text"] or "")[:160])[:160]
            lines.append(
                f"- [KB-{h['kb_number']}: {h['title'] or '(ohne Titel)'}](/nutavault/kb/{h['kb_number']}) "
                f"(Stand {(h['modified'] or '')[:10]}) – {snippet}"
            )
        lines.append(
            f"Quelle: lokaler NutaVault-Bestand (Stand der Sammlung {stand}); der Originalartikel im Nutanix-Portal ist verbindlich."
        )
        return "\n".join(lines)

    async def read(self, kb_number: str, offset: int = 0, max_chars: int = 4500) -> str:
        num = re.sub(r"\D", "", kb_number)
        if not num:
            raise ToolError("kb_number muss eine KB-Nummer sein, z. B. 1540.")
        row = self.article(num)
        if row is None:
            raise ToolError("Dieser Artikel ist im lokalen KB-Bestand nicht vorhanden.")
        text = row["text"] or ""
        total = len(text)
        chunk = text[offset : offset + max_chars]
        more = (
            f"\n… [Textstück {offset}–{offset + len(chunk)} von {total} Zeichen; weiter mit offset={offset + len(chunk)}]"
            if offset + len(chunk) < total
            else ""
        )
        return f"KB-{num} (Quelle: lokaler NutaVault-Bestand · [Artikel öffnen](/nutavault/kb/{num}))\n{chunk}{more}"
