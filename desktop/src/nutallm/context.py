"""Kontext-Verwaltung für ein Modell mit nur 16.384 Token.

- Tool-Ausgaben werden hart gekürzt (mit Hinweis, wie man mehr bekommt).
- Vor jedem Modellaufruf wird der Verlauf auf das Budget zugeschnitten: ganze ältere "Runden"
  (Benutzerfrage + Antworten + Tool-Ergebnisse) fallen zuerst weg, Tool-Aufruf und Ergebnis bleiben
  immer zusammen, die aktuelle Runde bleibt erhalten und wird notfalls durch Kürzen der größten
  Tool-Ergebnisse passend gemacht.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

CHARS_PER_TOKEN = 3.0  # nur noch für die Rückrechnung beim Kürzen (truncate_text)
MESSAGE_OVERHEAD = 6
SAFETY = 1.15  # Zuschlag, damit die Schätzung eher zu hoch als zu niedrig liegt
_PIECES = re.compile(r"[A-Za-zÄÖÜäöüß]+|\d|[^\sA-Za-zÄÖÜäöüß\d]")


def estimate_tokens(text: str) -> int:
    """Schätzt die Tokenzahl nach Inhalt. Eine feste Zeichen/Token-Rate ist falsch: Fließtext braucht ~3,4 Zeichen pro Token,
    Listen mit IPs, Ziffern und Trennzeichen nur ~1,4 (gemessen am Gateway). Wörter zählen ~1 Token je 4 Buchstaben, jede
    Ziffer und jedes Satzzeichen 1 Token. Mit Sicherheitszuschlag; an echten usage-Werten des Modells kalibriert."""
    if not text:
        return 0
    n = 0
    for m in _PIECES.finditer(text):
        t = m.group(0)
        n += max(1, math.ceil(len(t) / 4.0)) if t[0].isalpha() else 1
    return math.ceil(n * SAFETY)


def message_tokens(m: dict[str, Any]) -> int:
    n = MESSAGE_OVERHEAD + estimate_tokens(m.get("content") or "")
    if m.get("tool_calls"):
        n += estimate_tokens(json.dumps(m["tool_calls"], ensure_ascii=False))
    return n


def truncate_text(text: str, max_tokens: int, hint: str = "") -> str:
    """Kürzt auf max_tokens (geschätzt). Der Hinweis sagt dem Modell, dass etwas fehlt und wie es mehr bekommt."""
    limit = int(max_tokens * CHARS_PER_TOKEN)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    nl = cut.rfind("\n")
    if nl > limit * 0.6:  # lieber an einer Zeilengrenze abschneiden
        cut = cut[:nl]
    omitted = len(text) - len(cut)
    return f"{cut}\n… [gekürzt: {omitted} Zeichen weggelassen{'; ' + hint if hint else ''}]"


def split_turns(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Eine Runde beginnt mit einer Benutzernachricht und enthält alles bis zur nächsten."""
    turns: list[list[dict[str, Any]]] = []
    for m in messages:
        if m["role"] == "user" or not turns:
            turns.append([])
        turns[-1].append(m)
    return turns


def _clean(m: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in m.items() if not k.startswith("_")}


def fit_messages(
    system: str,
    history: list[dict[str, Any]],
    *,
    context_tokens: int,
    reply_reserve: int,
    extra_tokens: int = 0,
    scale: float = 1.0,
) -> tuple[list[dict[str, Any]], int]:
    """Gibt (Nachrichten fürs Modell, Anzahl weggelassener Runden) zurück."""
    # scale > 1: das Modell hat uns gemeldet, dass unsere Schätzung zu niedrig war (siehe agent.py) -> Budget entsprechend enger
    budget = int(
        (context_tokens - reply_reserve - extra_tokens / scale - estimate_tokens(system) - MESSAGE_OVERHEAD)
        / scale
    )
    turns = split_turns(history)
    kept: list[list[dict[str, Any]]] = []
    used = 0
    for turn in reversed(turns):
        cost = sum(message_tokens(m) for m in turn)
        if kept and used + cost > budget:
            break
        kept.insert(0, turn)
        used += cost
    dropped = len(turns) - len(kept)

    flat = [_clean(m) for t in kept for m in t]
    # Aktuelle Runde zu groß? Größte Tool-Ergebnisse schrittweise halbieren.
    guard = 0
    while sum(message_tokens(m) for m in flat) > budget and guard < 40:
        guard += 1
        tools = [m for m in flat if m["role"] == "tool" and estimate_tokens(m["content"]) > 200]
        if not tools:
            break
        big = max(tools, key=lambda m: len(m["content"]))
        big["content"] = truncate_text(
            big["content"], max(150, estimate_tokens(big["content"]) // 2), "weiter gekürzt (Kontext voll)"
        )

    note = (
        f"\n\nHinweis: {dropped} ältere Gesprächsrunde(n) wurden aus Platzgründen weggelassen."
        if dropped
        else ""
    )
    return [{"role": "system", "content": system + note}, *flat], dropped
