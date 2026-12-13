"""Token-Zähler für Anfragen an das NAI-Gateway.

Quelle ist das `usage` der Gateway-Antwort (prompt_tokens / completion_tokens) und, falls vorhanden, die `timings` von
llama.cpp. Liefert das Gateway kein `usage`, wird geschätzt (Prompt: Schätzung, Ausgabe: Anzahl der Stream-Stücke) und die
Zeile als geschätzt markiert. Jede Anfrage landet in SQLite, damit die Summen einen Neustart überleben.

Gezählt wird nur, was nutallm selbst über das Gateway schickt, nicht der gesamte Verkehr anderer Clients."""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)
WINDOWS = {"1m": 60, "5m": 300, "1h": 3600, "24h": 86400}
LIVE_SECONDS = 4.0
SPARK_MINUTES = 30


class _Handle:
    def __init__(self, meter: UsageMeter, user: str, started: float, est_prompt: int) -> None:
        self.meter, self.user, self.started, self.est_prompt = meter, user, started, est_prompt
        self.ticks = 0
        self.first: float | None = None
        self.result: dict[str, Any] | None = None
        self._ended = False

    def tick(self, n: int = 1) -> None:
        now = self.meter.clock()
        if self.first is None:
            self.first = now
        self.ticks += n
        self.meter._live.append((now, n))

    def end(self, usage: dict | None, timings: dict | None = None, ok: bool = True) -> dict[str, Any] | None:
        if self._ended:
            return self.result
        self._ended = True
        self.meter._active -= 1
        if not ok and not self.ticks and not usage:
            return None  # fehlgeschlagen, ohne etwas zu verbrauchen (z. B. Verbindungsfehler)
        now = self.meter.clock()
        estimated = not (usage and usage.get("completion_tokens") is not None)
        prompt = int((usage or {}).get("prompt_tokens") or self.est_prompt)
        completion = int((usage or {}).get("completion_tokens") or self.ticks)
        secs = max(now - self.started, 0.001)
        gen_secs = max(now - (self.first or self.started), 0.001)
        tps = float((timings or {}).get("predicted_per_second") or 0) or completion / gen_secs
        self.result = {
            "ts": now,
            "user": self.user,
            "prompt": prompt,
            "completion": completion,
            "secs": round(secs, 2),
            "tps": round(tps, 1),
            "estimated": estimated,
            "ok": ok,
        }
        self.meter._record(self.result)
        return self.result


class UsageMeter:
    def __init__(self, store: Any | None = None, clock: Callable[[], float] = time.time) -> None:
        self.store, self.clock = store, clock
        self._active = 0
        self._live: deque[tuple[float, int]] = deque(maxlen=4000)
        self._rows: deque[dict[str, Any]] = deque(maxlen=20000)
        self._started = clock()
        if store is not None:
            for row in store.usage_since(clock() - WINDOWS["24h"]):
                self._rows.append(row)

    def begin(self, user: str, est_prompt: int = 0) -> _Handle:
        self._active += 1
        return _Handle(self, user, self.clock(), est_prompt)

    def _record(self, row: dict[str, Any]) -> None:
        self._rows.append(row)
        if self.store is not None:
            try:
                self.store.usage_add(row)
            except Exception:
                log.warning("Token-Verbrauch konnte nicht gespeichert werden", exc_info=True)

    def snapshot(self, user: str) -> dict[str, Any]:
        now = self.clock()
        while self._live and now - self._live[0][0] > LIVE_SECONDS:
            self._live.popleft()
        live_tokens = sum(n for _, n in self._live)
        live_tps = round(live_tokens / LIVE_SECONDS, 1) if self._active else 0.0
        windows: dict[str, dict[str, int]] = {}
        for key, span in WINDOWS.items():
            rows = [r for r in self._rows if now - r["ts"] <= span]
            windows[key] = {
                "requests": len(rows),
                "prompt": sum(r["prompt"] for r in rows),
                "completion": sum(r["completion"] for r in rows),
            }
        start = int(now // 60) * 60 - (SPARK_MINUTES - 1) * 60
        buckets = [{"t": start + i * 60, "prompt": 0, "completion": 0} for i in range(SPARK_MINUTES)]
        for r in self._rows:
            i = (int(r["ts"] // 60) * 60 - start) // 60
            if 0 <= i < SPARK_MINUTES:
                buckets[i]["prompt"] += r["prompt"]
                buckets[i]["completion"] += r["completion"]
        mine = [r for r in self._rows if r["user"] == user][-10:][::-1]
        recent_all = [r for r in self._rows if r["ok"] and r["completion"] > 0][-20:]
        avg_tps = round(sum(r["tps"] for r in recent_all) / len(recent_all), 1) if recent_all else 0.0
        return {
            "now": now,
            "active": self._active,
            "live_tps": live_tps,
            "avg_tps": avg_tps,
            "since_start": int(now - self._started),
            "windows": windows,
            "buckets": buckets,
            "recent": [
                {k: r[k] for k in ("ts", "prompt", "completion", "secs", "tps", "estimated", "ok")}
                for r in mine
            ],
        }
