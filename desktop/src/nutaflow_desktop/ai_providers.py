from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx


class ProviderError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class ProviderConnection:
    provider: str
    base_url: str
    model: str
    verify_tls: bool = True
    api_key: str = ""


def _error(response: httpx.Response) -> ProviderError:
    if response.status_code in (401, 403):
        return ProviderError(401, "Der KI-Anbieter hat den API-Schlüssel abgelehnt.")
    if response.status_code == 404:
        return ProviderError(404, "KI-Endpunkt oder Modell wurde nicht gefunden.")
    if response.status_code == 429:
        return ProviderError(429, "Der KI-Anbieter ist ausgelastet oder das Nutzungslimit wurde erreicht.")
    return ProviderError(502, f"Der KI-Anbieter meldet HTTP {response.status_code}.")


async def call_provider(
    connection: ProviderConnection,
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 1500,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    provider = connection.provider.lower()
    timeout = httpx.Timeout(120, connect=15)
    async with httpx.AsyncClient(verify=connection.verify_tls, timeout=timeout, transport=transport) as client:
        try:
            if provider in {"openai", "openai-compatible", "nutallm", "ollama"}:
                base = connection.base_url.rstrip("/")
                endpoint = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
                headers = {"Authorization": f"Bearer {connection.api_key}"} if connection.api_key and provider != "ollama" else {}
                payload: dict[str, Any] = {
                    "model": connection.model,
                    "messages": messages,
                    "temperature": 0,
                    "max_tokens": max_tokens,
                    "stream": False,
                }
                if provider == "nutallm":
                    payload["chat_template_kwargs"] = {"enable_thinking": False}
                response = await client.post(endpoint, json=payload, headers=headers)
                if response.status_code >= 400:
                    raise _error(response)
                return str(((response.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "")

            if provider == "anthropic":
                base = connection.base_url.rstrip("/") or "https://api.anthropic.com"
                endpoint = base if base.endswith("/v1/messages") else f"{base}/v1/messages"
                system = "\n".join(message["content"] for message in messages if message["role"] == "system")
                user_messages = [message for message in messages if message["role"] != "system"]
                response = await client.post(
                    endpoint,
                    json={
                        "model": connection.model,
                        "system": system,
                        "messages": user_messages,
                        "max_tokens": max_tokens,
                    },
                    headers={
                        "x-api-key": connection.api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                )
                if response.status_code >= 400:
                    raise _error(response)
                return "".join(
                    str(item.get("text", ""))
                    for item in response.json().get("content", [])
                    if item.get("type") == "text"
                )

            if provider == "gemini":
                base = connection.base_url.rstrip("/") or "https://generativelanguage.googleapis.com/v1beta"
                endpoint = f"{base}/models/{quote(connection.model, safe='')}:generateContent"
                system = "\n".join(message["content"] for message in messages if message["role"] == "system")
                contents = [
                    {
                        "role": "model" if message["role"] == "assistant" else "user",
                        "parts": [{"text": message["content"]}],
                    }
                    for message in messages
                    if message["role"] != "system"
                ]
                response = await client.post(
                    endpoint,
                    json={
                        "system_instruction": {"parts": [{"text": system}]},
                        "contents": contents,
                        "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens},
                    },
                    headers={"x-goog-api-key": connection.api_key, "content-type": "application/json"},
                )
                if response.status_code >= 400:
                    raise _error(response)
                candidates = response.json().get("candidates") or []
                parts = ((candidates[0] if candidates else {}).get("content") or {}).get("parts") or []
                return "".join(str(part.get("text", "")) for part in parts)
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(504, "Das KI-Modell antwortet nicht rechtzeitig.") from exc
        except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
            raise ProviderError(
                502, "Die KI-Verbindung ist fehlgeschlagen oder lieferte eine ungültige Antwort."
            ) from exc
    raise ProviderError(400, f"Unbekannter KI-Anbieter: {connection.provider}")


async def test_provider(connection: ProviderConnection, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
    result = await call_provider(
        connection,
        [{"role": "system", "content": "Antworte nur mit OK."}, {"role": "user", "content": "Verbindungstest"}],
        max_tokens=16,
        transport=transport,
    )
    if not result.strip():
        raise ProviderError(502, "Das KI-Modell hat leer geantwortet.")
