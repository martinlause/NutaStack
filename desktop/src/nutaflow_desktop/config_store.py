from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol


class SecretBackend(Protocol):
    def get_password(self, service: str, username: str) -> str | None: ...
    def set_password(self, service: str, username: str, password: str) -> None: ...
    def delete_password(self, service: str, username: str) -> None: ...


def default_data_dir() -> Path:
    if sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return root / "NutaStack"


def migrate_legacy_data(data_dir: Path | None = None) -> Path:
    """Copy the previous NutaFlow desktop data into NutaStack once, without removing it."""
    target = data_dir or default_data_dir()
    legacy = target.parent / "NutaFlow"
    shared = target / "shared"
    flow = target / "nutaflow"
    shared.mkdir(parents=True, exist_ok=True)
    flow.mkdir(parents=True, exist_ok=True)
    pairs = (
        (legacy / "desktop.json", shared / "desktop.json"),
        (legacy / "projects.sqlite3", flow / "projects.sqlite3"),
    )
    for source, destination in pairs:
        if source.is_file() and not destination.exists():
            shutil.copy2(source, destination)
    return target


@dataclass
class PrismProfile:
    id: str
    name: str
    hosts: list[str]
    username: str
    verify_tls: bool = True
    last_used_at: str | None = None

    @classmethod
    def create(cls, *, name: str, hosts: list[str], username: str, verify_tls: bool = True) -> PrismProfile:
        return cls(id=str(uuid.uuid4()), name=name, hosts=hosts, username=username, verify_tls=verify_tls)


@dataclass
class AIConnection:
    provider: str = "openai"
    name: str = ""
    base_url: str = ""
    model: str = ""
    verify_tls: bool = True
    has_secret: bool = False


@dataclass
class DesktopConfig:
    schema_version: int = 1
    prism_profiles: list[PrismProfile] = field(default_factory=list)
    ai: AIConnection = field(default_factory=AIConnection)


class ConfigStore:
    PRISM_SERVICE = "NutaStack Live Preview/PrismCentral"
    AI_SERVICE = "NutaStack Live Preview/AI"
    AI_ACCOUNT = "active"

    def __init__(self, *, data_dir: Path | None = None, secrets: SecretBackend | None = None) -> None:
        self.data_dir = data_dir or default_data_dir()
        self.path = self.data_dir / "desktop.json"
        if secrets is None:
            import keyring

            secrets = keyring
        self.secrets = secrets
        # False for a store that forgets everything when the program ends.
        self.keeps_secrets = getattr(secrets, "persistent", True)

    def load(self) -> DesktopConfig:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError, TypeError):
            return DesktopConfig()
        profiles = []
        for item in raw.get("prism_profiles", []):
            try:
                profiles.append(
                    PrismProfile(
                        id=str(item["id"]),
                        name=str(item["name"]),
                        hosts=[str(host) for host in item.get("hosts", [])],
                        username=str(item.get("username", "")),
                        verify_tls=bool(item.get("verify_tls", True)),
                        last_used_at=item.get("last_used_at"),
                    )
                )
            except (KeyError, TypeError):
                continue
        ai_raw = raw.get("ai") or {}
        ai = AIConnection(
            provider=str(ai_raw.get("provider", "openai")),
            name=str(ai_raw.get("name", "")),
            base_url=str(ai_raw.get("base_url", "")),
            model=str(ai_raw.get("model", "")),
            verify_tls=bool(ai_raw.get("verify_tls", True)),
            has_secret=bool(ai_raw.get("has_secret", False)),
        )
        return DesktopConfig(schema_version=1, prism_profiles=profiles, ai=ai)

    def save(self, config: DesktopConfig) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "prism_profiles": [asdict(profile) for profile in config.prism_profiles],
            "ai": asdict(config.ai),
        }
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            temporary.chmod(0o600)
        except OSError:
            pass
        temporary.replace(self.path)

    def prism_password(self, profile_id: str) -> str | None:
        return self.secrets.get_password(self.PRISM_SERVICE, profile_id)

    def save_prism_profile(self, profile: PrismProfile, password: str | None = None) -> PrismProfile:
        config = self.load()
        profiles = [item for item in config.prism_profiles if item.id != profile.id]
        profiles.append(profile)
        config.prism_profiles = profiles
        if password:
            self.secrets.set_password(self.PRISM_SERVICE, profile.id, password)
        self.save(config)
        return profile

    def delete_prism_profile(self, profile_id: str) -> bool:
        config = self.load()
        found = any(profile.id == profile_id for profile in config.prism_profiles)
        config.prism_profiles = [profile for profile in config.prism_profiles if profile.id != profile_id]
        if found:
            self.save(config)
            self._delete_secret(self.PRISM_SERVICE, profile_id)
        return found

    def ai_secret(self) -> str | None:
        return self.secrets.get_password(self.AI_SERVICE, self.AI_ACCOUNT)

    def save_ai(self, connection: AIConnection, api_key: str | None = None) -> AIConnection:
        config = self.load()
        if api_key:
            self.secrets.set_password(self.AI_SERVICE, self.AI_ACCOUNT, api_key)
            connection.has_secret = True
        elif not connection.has_secret:
            self._delete_secret(self.AI_SERVICE, self.AI_ACCOUNT)
        config.ai = connection
        self.save(config)
        return connection

    def clear_ai(self) -> None:
        config = self.load()
        config.ai = AIConnection()
        self._delete_secret(self.AI_SERVICE, self.AI_ACCOUNT)
        self.save(config)

    def _delete_secret(self, service: str, account: str) -> None:
        try:
            self.secrets.delete_password(service, account)
        except Exception:
            pass
