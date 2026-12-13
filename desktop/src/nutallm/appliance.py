"""Appliance (OVA beim Kunden): Modellanbindung in der Oberfläche eintragen, verschlüsselt unter /data ablegen.

Der API-Schlüssel steht nie im Klartext auf der Platte (AES-256-GCM, Schlüssel nur für root/den Dienst lesbar) und wird nie an
den Browser zurückgegeben (nur "ist gesetzt"). Gespeichert wird erst, wenn eine Testfrage an das Modell gelingt."""

from __future__ import annotations

import json
import os
import ssl
from pathlib import Path
from urllib.parse import urlparse

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import SecretStr

from .config import Settings

PROVIDERS = {
    "builtin": {
        "label": "Eingebautes Modell (CPU, läuft in dieser Appliance)",
        "base_url": "",
        "model": "",
        "context": 20480,
        "rounds": 6,
    },
    "anthropic": {
        "label": "Claude (Anthropic)",
        "base_url": "https://api.anthropic.com/v1",
        "model": "claude-sonnet-5-5",
        "context": 200000,
        "rounds": 12,
    },
    "openai": {
        "label": "OpenAI / ChatGPT",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-5.5",
        "context": 128000,
        "rounds": 12,
    },
    "openai-compatible": {
        "label": "Lokales Modell (OpenAI-kompatibel)",
        "base_url": "http://MODELLSERVER:11434/v1",
        "model": "",
        "context": 16384,
        "rounds": 6,
    },
}
_AAD = b"nutallm-appliance-config-v1"
FIELDS = (
    "llm_provider",
    "llm_base_url",
    "llm_model",
    "llm_verify_tls",
    "llm_ca_file",
    "context_tokens",
    "max_tool_rounds",
)


class ApplianceConfigError(RuntimeError):
    """Meldung ist für den Anwender gedacht."""


def validate(
    settings: Settings, *, provider: str, base_url: str, model: str, ca_pem: str, context_tokens: int
) -> dict:
    if provider not in PROVIDERS:
        raise ApplianceConfigError("Unbekannter Anbieter.")
    if provider == "builtin":
        if not settings.builtin_llm:
            raise ApplianceConfigError("Diese Appliance hat kein eingebautes Modell (Variante CPU).")
        return {
            "llm_provider": "builtin",
            "llm_base_url": settings.builtin_llm_url,
            "llm_model": settings.builtin_llm_model,
            "context_tokens": settings.builtin_llm_context,
            "max_tool_rounds": PROVIDERS["builtin"]["rounds"],
        }
    base_url = (base_url or "").strip().rstrip("/")
    u = urlparse(base_url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or len(base_url) > 500:
        raise ApplianceConfigError(
            "Die Adresse ist ungültig. Beispiel: https://api.anthropic.com/v1 oder http://10.0.0.5:11434/v1"
        )
    if u.scheme == "http" and provider != "openai-compatible":
        raise ApplianceConfigError("Claude und OpenAI werden nur über HTTPS angesprochen.")
    if u.scheme == "http" and not settings.allow_insecure_http:
        raise ApplianceConfigError(
            "Unverschlüsseltes HTTP ist ausgeschaltet. Bitte den Modellserver per HTTPS erreichbar machen (oder NUTALLM_ALLOW_INSECURE_HTTP=true setzen)."
        )
    if not model.strip() or len(model) > 200:
        raise ApplianceConfigError("Bitte einen Modellnamen angeben.")
    if not 4096 <= int(context_tokens) <= 2_000_000:
        raise ApplianceConfigError("Das Kontextfenster muss zwischen 4096 und 2.000.000 Token liegen.")
    if ca_pem.strip():
        if len(ca_pem) > 100_000 or "BEGIN CERTIFICATE" not in ca_pem:
            raise ApplianceConfigError(
                "Das CA-Zertifikat muss im PEM-Format vorliegen (-----BEGIN CERTIFICATE-----)."
            )
        try:
            ssl.create_default_context(cadata=ca_pem)
        except (ssl.SSLError, ValueError):
            raise ApplianceConfigError("Das CA-Zertifikat ist ungültig.") from None
    return {
        "llm_provider": provider,
        "llm_base_url": base_url,
        "llm_model": model.strip(),
        "context_tokens": int(context_tokens),
        "max_tool_rounds": PROVIDERS[provider]["rounds"],
    }


class ApplianceConfig:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.path = Path(settings.appliance_config_path)
        self.key_path = Path(settings.appliance_key_path)
        self.ca_path = self.path.with_name("llm-ca.pem")

    def builtin_defaults(self) -> dict:
        s = self.settings
        return {
            "llm_provider": "builtin",
            "llm_base_url": s.builtin_llm_url,
            "llm_model": s.builtin_llm_model,
            "llm_api_key": "builtin",
            "llm_verify_tls": True,
            "llm_ca_file": "",
            "context_tokens": s.builtin_llm_context,
            "max_tool_rounds": PROVIDERS["builtin"]["rounds"],
        }

    def load(self) -> None:
        if not self.path.exists():
            if self.settings.builtin_llm:  # ohne eigene Einstellung gilt das eingebaute Modell
                self.apply(self.builtin_defaults())
            return
        try:
            data = json.loads(
                AESGCM(self.key_path.read_bytes()).decrypt(
                    self.path.read_bytes()[:12], self.path.read_bytes()[12:], _AAD
                )
            )
        except (OSError, ValueError, TypeError, InvalidTag):
            raise ApplianceConfigError(
                "Die gespeicherte Modell-Konfiguration ist beschädigt. Bitte neu eintragen (Datei unter /data löschen)."
            ) from None
        self.apply(data)

    def apply(self, data: dict) -> None:
        for f in FIELDS:
            if f in data:
                setattr(self.settings, f, data[f])
        if "llm_api_key" in data:
            self.settings.llm_api_key = SecretStr(data["llm_api_key"])
        self.settings.llm_extra_body = {}  # fremde Modell-Server bekommen keine NAI-spezifischen Zusatzfelder

    def public(self) -> dict:
        s = self.settings
        return {
            "provider": s.llm_provider
            if s.llm_api_key.get_secret_value() or s.llm_provider != "openai-compatible"
            else "",
            "base_url": s.llm_base_url,
            "model": s.llm_model,
            "verify_tls": s.llm_verify_tls,
            "context_tokens": s.context_tokens,
            "has_ca": bool(s.llm_ca_file),
            "builtin_enabled": s.builtin_llm,
            "builtin_active": s.builtin_llm and s.llm_provider == "builtin",
            "api_key_set": bool(s.llm_api_key.get_secret_value()),
            "configured": self.is_configured(),
            "providers": {k: v for k, v in PROVIDERS.items() if k != "builtin" or s.builtin_llm},
        }

    def is_configured(self) -> bool:
        if self.settings.builtin_llm and self.settings.llm_provider == "builtin":
            return True
        return self.path.exists() and bool(self.settings.llm_api_key.get_secret_value())

    def candidate(
        self, *, provider, base_url, model, api_key, verify_tls, ca_pem, context_tokens
    ) -> tuple[Settings, dict]:
        """Prüft die Eingaben und liefert Einstellungen zum Ausprobieren (noch nichts gespeichert)."""
        values = validate(
            self.settings,
            provider=provider,
            base_url=base_url,
            model=model,
            ca_pem=ca_pem,
            context_tokens=context_tokens,
        )
        key = (api_key or "").strip() or self.settings.llm_api_key.get_secret_value()
        if provider == "builtin":
            key = "builtin"
        if not key:
            raise ApplianceConfigError(
                "Bitte einen API-Schlüssel eintragen (bei einem lokalen Modell ohne Schlüssel irgendeinen Text, z. B. 'none')."
            )
        values.update({"llm_api_key": key, "llm_verify_tls": bool(verify_tls)})
        ca_file = ""
        if ca_pem.strip():
            ca_file = str(self.ca_path)
        values["llm_ca_file"] = ca_file
        trial = self.settings.model_copy(
            update={
                **{k: v for k, v in values.items() if k != "llm_api_key"},
                "llm_api_key": SecretStr(key),
                "llm_extra_body": {},
            }
        )
        return trial, {**values, "_ca_pem": ca_pem.strip()}

    def persist(self, values: dict) -> None:
        ca_pem = values.pop("_ca_pem", "")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if ca_pem:
            self.ca_path.write_text(ca_pem + "\n")
            os.chmod(self.ca_path, 0o644)
        if self.key_path.exists():
            key = self.key_path.read_bytes()
        else:
            key = AESGCM.generate_key(bit_length=256)
            fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(key)
        nonce = os.urandom(12)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(
                nonce + AESGCM(key).encrypt(nonce, json.dumps(values, separators=(",", ":")).encode(), _AAD)
            )
        tmp.replace(self.path)
        self.apply(values)
