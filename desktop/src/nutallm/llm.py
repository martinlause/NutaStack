"""Streaming-Client für eine OpenAI-kompatible Chat-API (hier: NAI-Gateway -> llama.cpp).

Liefert Ereignisse: {"type":"content","text"}, {"type":"tool_calls","calls":[ToolCall]}, {"type":"finish",...}.
Fehler werden in verständliches Deutsch übersetzt (LLMError), damit sie im Chat lesbar sind.
"""

from __future__ import annotations

import json
import re
import ssl
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from .config import Settings


class LLMError(Exception):
    """Fehler beim Modellaufruf, Text ist für Benutzer gedacht."""


class ContextOverflowError(LLMError):
    """Die Anfrage war größer als der Kontext des Modells. Trägt die echte Größe, damit die App gezielt kürzen kann."""

    def __init__(self, prompt_tokens: int, context_tokens: int, message: str) -> None:
        super().__init__(message)
        self.prompt_tokens, self.context_tokens = prompt_tokens, context_tokens


_OVERFLOW = re.compile(r"\((\d+) tokens\) exceeds the available context size \((\d+) tokens\)")


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON-Text, so wie vom Modell geliefert

    def as_message(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.name, "arguments": self.arguments},
        }


def _explain_http(status: int, body: str) -> str:
    detail = ""
    try:
        data = json.loads(body)
        err = data.get("error") if isinstance(data, dict) else None
        detail = (err.get("message") if isinstance(err, dict) else str(err or data.get("detail", ""))) or ""
    except ValueError:
        detail = body.strip()[:200]
    detail = f' Antwort: "{detail[:200]}"' if detail else ""
    if status == 401:
        return f"Das Modell hat den API-Schlüssel abgelehnt (HTTP 401).{detail}\nTipp: API-Schlüssel prüfen (in der Appliance unter KI-Anbindung, im Cluster im Secret)."
    if status == 404:
        return f"Der Modell-Endpoint wurde nicht gefunden (HTTP 404).{detail}\nTipp: Modellname und Adresse (NUTALLM_LLM_MODEL / _BASE_URL) prüfen."
    if status == 429:
        return f"Das Modell ist gerade ausgelastet (HTTP 429).{detail}\nTipp: Gleich nochmal versuchen."
    if status >= 500:
        return f"Der Modell-Server meldet einen Fehler (HTTP {status}).{detail}\nTipp: Läuft die VM nutallm und der Dienst llama-server?"
    return f"Das Modell hat die Anfrage abgelehnt (HTTP {status}).{detail}"


ANTHROPIC_VERSION = "2023-06-01"
_ANTHROPIC_OVERFLOW = re.compile(r"prompt is too long: (\d+) tokens > (\d+) maximum")
_STOP = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length", "tool_use": "tool_calls"}


def to_anthropic(messages: list[dict], tools: list[dict] | None) -> tuple[str, list[dict], list[dict]]:
    """OpenAI-Nachrichten und -Werkzeuge -> (system, messages, tools) im Claude-Format.

    Mehrere aufeinanderfolgende Werkzeug-Ergebnisse werden in EINE Nutzer-Nachricht gepackt (Claude verlangt, dass
    alle tool_result-Blöcke eines Zuges zusammen direkt nach den tool_use-Blöcken kommen)."""
    system: list[str] = []
    out: list[dict] = []
    for m in messages:
        role, content = m.get("role"), m.get("content")
        if role == "system":
            if content:
                system.append(str(content))
        elif role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": m.get("tool_call_id", ""),
                "content": str(content or ""),
            }
            if (
                out
                and out[-1]["role"] == "user"
                and isinstance(out[-1]["content"], list)
                and all(b.get("type") == "tool_result" for b in out[-1]["content"])
            ):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
        elif role == "assistant":
            blocks: list[dict] = []
            if content:
                blocks.append({"type": "text", "text": str(content)})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": tc.get("id", ""),
                        "name": fn.get("name", ""),
                        "input": args if isinstance(args, dict) else {},
                    }
                )
            if blocks:
                out.append({"role": "assistant", "content": blocks})
        else:  # user
            text = str(content or "")
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], str):
                out[-1]["content"] += "\n\n" + text
            else:
                out.append({"role": "user", "content": text})
    conv_tools = [
        {
            "name": t["function"]["name"],
            "description": t["function"].get("description", ""),
            "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}},
        }
        for t in (tools or [])
    ]
    return "\n\n".join(system), out, conv_tools


class LLMClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self._transport = transport
        self._client = self._build()

    def _build(self) -> httpx.AsyncClient:
        s = self.settings
        verify: bool | ssl.SSLContext = s.llm_verify_tls
        if s.llm_ca_file:
            verify = ssl.create_default_context(cafile=s.llm_ca_file)
        key = s.llm_api_key.get_secret_value()
        headers = (
            {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
            if s.llm_provider == "anthropic"
            else ({"Authorization": f"Bearer {key}"} if key else {})
        )
        return httpx.AsyncClient(
            base_url=s.llm_base_url.rstrip("/"),
            verify=verify,
            transport=self._transport,
            timeout=httpx.Timeout(s.llm_timeout_seconds, connect=15.0),
            headers=headers,
            trust_env=not s.appliance,  # die Appliance spricht nur die eingetragene Adresse an, keine Proxy-Variablen aus der Umgebung
        )

    async def reconfigure(self) -> None:
        """Nach geänderten Einstellungen (Appliance-Oberfläche) den HTTP-Client neu aufbauen."""
        old, self._client = self._client, self._build()
        await old.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def stream(self, messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[dict]:
        if self.settings.llm_provider == "anthropic":
            async for ev in self._stream_anthropic(messages, tools):
                yield ev
            return
        provider = self.settings.llm_provider
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            # OpenAI selbst verlangt bei neueren Modellen max_completion_tokens; llama.cpp/NAI kennen max_tokens
            ("max_completion_tokens" if provider == "openai" else "max_tokens"): self.settings.reply_reserve,
            # Zusatzfelder (z. B. chat_template_kwargs) kennt nur der lokale Modell-Server, api.openai.com lehnt sie ab
            **(self.settings.llm_extra_body if provider == "openai-compatible" else {}),
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        pending: dict[int, dict[str, str]] = {}
        finish: str | None = None
        usage: dict | None = None
        timings: dict | None = None
        try:
            async with self._client.stream("POST", "/chat/completions", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", errors="replace")
                    if resp.status_code == 400 and (m := _OVERFLOW.search(body)):
                        raise ContextOverflowError(
                            int(m.group(1)),
                            int(m.group(2)),
                            f"Die Anfrage ({m.group(1)} Token) ist größer als der Kontext des Modells ({m.group(2)} Token).",
                        )
                    raise LLMError(_explain_http(resp.status_code, body))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    if chunk.get("timings"):
                        timings = chunk["timings"]
                    choice = (chunk.get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        yield {"type": "content", "text": delta["content"]}
                    for tc in delta.get("tool_calls") or []:
                        slot = pending.setdefault(tc.get("index", 0), {"id": "", "name": "", "arguments": ""})
                        fn = tc.get("function") or {}
                        slot["id"] = tc.get("id") or slot["id"]
                        slot["name"] += fn.get("name") or ""
                        slot["arguments"] += fn.get("arguments") or ""
                    if choice.get("finish_reason"):
                        finish = choice["finish_reason"]
        except LLMError:
            raise
        except httpx.ConnectError as exc:
            raise LLMError(
                "Das Modell ist nicht erreichbar (Verbindung fehlgeschlagen).\n"
                f"Tipp: Läuft das NAI-Gateway, und stimmt die Adresse? ({exc})"
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError(
                "Das Modell antwortet nicht rechtzeitig (Zeitüberschreitung).\nTipp: Es kann überlastet sein, später nochmal versuchen."
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(
                f"Die Verbindung zum Modell ist abgebrochen ({type(exc).__name__}: {exc})."
            ) from exc

        if pending:
            calls = [
                ToolCall(
                    id=s["id"] or f"call_{uuid.uuid4().hex[:12]}",
                    name=s["name"],
                    arguments=s["arguments"] or "{}",
                )
                for _, s in sorted(pending.items())
            ]
            yield {"type": "tool_calls", "calls": calls}
        yield {"type": "finish", "reason": finish or "stop", "usage": usage, "timings": timings}

    async def _stream_anthropic(self, messages: list[dict], tools: list[dict] | None) -> AsyncIterator[dict]:
        system, conv, conv_tools = to_anthropic(messages, tools)
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "max_tokens": self.settings.reply_reserve,
            "messages": conv,
            "stream": True,
        }
        if system:
            payload["system"] = system
        if conv_tools:
            payload["tools"] = conv_tools
            payload["tool_choice"] = {"type": "auto"}
        blocks: dict[int, dict[str, str]] = {}
        finish: str | None = None
        in_tok = out_tok = 0
        try:
            async with self._client.stream("POST", "/messages", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", errors="replace")
                    if resp.status_code == 400 and (m := _ANTHROPIC_OVERFLOW.search(body)):
                        raise ContextOverflowError(
                            int(m.group(1)),
                            int(m.group(2)),
                            f"Die Anfrage ({m.group(1)} Token) ist größer als der Kontext des Modells ({m.group(2)} Token).",
                        )
                    raise LLMError(_explain_http(resp.status_code, body))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        ev = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    kind = ev.get("type")
                    if kind == "message_start":
                        in_tok = ((ev.get("message") or {}).get("usage") or {}).get("input_tokens", 0)
                    elif kind == "content_block_start":
                        cb = ev.get("content_block") or {}
                        if cb.get("type") == "tool_use":
                            blocks[ev.get("index", 0)] = {
                                "id": cb.get("id", ""),
                                "name": cb.get("name", ""),
                                "arguments": "",
                            }
                    elif kind == "content_block_delta":
                        d = ev.get("delta") or {}
                        if d.get("type") == "text_delta" and d.get("text"):
                            yield {"type": "content", "text": d["text"]}
                        elif d.get("type") == "input_json_delta":
                            slot = blocks.get(ev.get("index", 0))
                            if slot is not None:
                                slot["arguments"] += d.get("partial_json", "")
                    elif kind == "message_delta":
                        finish = (ev.get("delta") or {}).get("stop_reason") or finish
                        out_tok = (ev.get("usage") or {}).get("output_tokens", out_tok)
                    elif kind == "error":
                        err = ev.get("error") or {}
                        raise LLMError(
                            f"Claude meldet einen Fehler ({err.get('type', 'unbekannt')}): {str(err.get('message', ''))[:200]}"
                        )
        except LLMError:
            raise
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Claude (api.anthropic.com) ist nicht erreichbar.\nTipp: Ausgehendes HTTPS und DNS bzw. Proxy der Appliance prüfen. ({exc})"
            ) from exc
        except httpx.TimeoutException as exc:
            raise LLMError(
                "Das Modell antwortet nicht rechtzeitig (Zeitüberschreitung).\nTipp: Später nochmal versuchen."
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(
                f"Die Verbindung zum Modell ist abgebrochen ({type(exc).__name__}: {exc})."
            ) from exc
        if blocks:
            yield {
                "type": "tool_calls",
                "calls": [
                    ToolCall(
                        id=b["id"] or f"call_{uuid.uuid4().hex[:12]}",
                        name=b["name"],
                        arguments=b["arguments"] or "{}",
                    )
                    for _, b in sorted(blocks.items())
                ],
            }
        yield {
            "type": "finish",
            "reason": _STOP.get(finish or "end_turn", "stop"),
            "usage": {
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "total_tokens": in_tok + out_tok,
            },
            "timings": None,
        }
