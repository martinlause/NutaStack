"""Einstellungen aus Umgebungsvariablen (Präfix NUTALLM_). Geheimnisse kommen nur von dort, nie aus dem Code."""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NUTALLM_", env_file=".env", extra="ignore")

    # Web
    app_prefix: str = ""  # im Cluster "/nutallm"
    # "forwardauth": Benutzer kommt von Kommander (X-Forwarded-User), fehlt er -> 401 (fail closed).
    # "none": nur für lokale Entwicklung, immer dev_user.
    auth_mode: str = "forwardauth"
    dev_user: str = "dev"
    # MCP-Endpunkt (<prefix>/mcp) für Claude Code, Cursor u. a. Leer = aus. Anmeldung per Bearer-Token (Secret), nicht per Kommander.
    mcp_token: SecretStr = SecretStr("")
    mcp_user: str = "mcp"

    # Modell (OpenAI-kompatibel, hier das NAI-Gateway)
    # "openai-compatible" (NAI, Ollama, vLLM, LM Studio ...), "openai" (api.openai.com) oder "anthropic" (Claude)
    llm_provider: str = "openai-compatible"
    llm_base_url: str = "http://127.0.0.1:11434/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "nutallm"
    llm_verify_tls: bool = True
    llm_ca_file: str = ""  # optionale CA-Datei für die Prüfung des Gateway-Zertifikats
    llm_timeout_seconds: float = 300.0
    llm_max_parallel: int = 3  # der Modell-Server hat 4 Slots; einen lassen wir frei
    llm_extra_body: dict = {"chat_template_kwargs": {"enable_thinking": False}}

    # Appliance (OVA beim Kunden): Modellanbindung wird in der Oberfläche eingetragen und verschlüsselt unter /data abgelegt
    appliance: bool = False
    appliance_config_path: str = "/data/appliance-config.enc"
    appliance_key_path: str = "/data/appliance-config.key"
    # Eingebautes CPU-Modell (OVA-Variante "CPU"): llama-server läuft in derselben VM, die Einrichtung erledigt nutallm-llm-setup
    builtin_llm: bool = False
    builtin_llm_url: str = "http://127.0.0.1:8081/v1"
    builtin_llm_model: str = "qwen3-4b"
    builtin_llm_context: int = 20480
    builtin_status_file: str = "/data/llm-setup.status"
    appliance_dir: str = ""  # im Cluster: Ordner mit den OVAs zum Herunterladen (z. B. /data/appliance)
    appliance_ova_path: str = (
        ""  # im Cluster: OVA zum Herunterladen für Kunden (z. B. /data/appliance/NutaLLM-Appliance-0.1.0.ova)
    )
    allow_insecure_http: bool = (
        False  # erlaubt http:// für einen lokalen OpenAI-kompatiblen Endpoint (z. B. Ollama im LAN)
    )

    # Kontext. Alles hier ist einstellbar; bei einem stärkeren Modell reicht es, NUTALLM_CONTEXT_TOKENS zu erhöhen
    # (z. B. 131072) - die beiden Werte darunter passen sich dann selbst an, solange sie auf 0 stehen.
    context_tokens: int = 16384  # Kontextfenster des Modells (aktuell nutallm: 16384)
    reply_reserve_tokens: int = 0  # 0 = automatisch: 1/8 des Kontexts, mindestens 2000, höchstens 8000
    tool_output_max_tokens: int = 0  # 0 = automatisch: 1/10 des Kontexts, mindestens 1500, höchstens 12000
    max_tool_rounds: int = 6  # Werkzeug-Runden pro Frage; mit einem stärkeren Modell gern 10-15

    # Prism Central (nur lesen; eigenes Servicekonto, Zugang aus Secret/Umgebung)
    custom_clusters_enabled: bool = True  # Benutzer dürfen eigene Cluster mit Benutzer/Passwort verbinden
    default_cluster_name: str = (
        "Test-Cluster"  # Anzeigename des Standard-Clusters (prism_host) in der Oberfläche
    )
    prism_host: str = (
        ""  # z. B. 10.25.111.200 (leer = kein Standard-Cluster; Benutzer können eigene verbinden)
    )
    prism_user: str = ""
    prism_password: SecretStr = SecretStr("")
    prism_api_key: SecretStr = SecretStr("")
    prism_verify_tls: bool = True
    prism_ca_file: str = ""
    prism_timeout_seconds: float = 30.0

    # CVM-Diagnose per SSH (nur Befehle aus einer festen Liste, siehe tools_ssh.py)
    ssh_user: str = "nutanix"
    ssh_password: SecretStr = SecretStr("")
    ssh_key_file: str = ""
    ssh_timeout_seconds: float = 120.0

    # Ändernde Aktionen (nur mit Freigabe im Chat). Aus = der Agent kann nur lesen.
    actions_enabled: bool = True

    # Wissensquelle NutaVault (im Cluster direkt per Service; NutaVault vertraut dem Header X-Forwarded-User)
    nutavault_url: str = ""  # z. B. http://nutavault-api.nutavault.svc.cluster.local/nutavault
    nutavault_user: str = "nutallm-agent"
    # Alternative ohne NutaVault: lokale KB-Datei (SQLite, siehe kb_local.py). Wird nur genutzt, wenn nutavault_url leer ist.
    kb_pack_path: str = ""

    # Info-Kachel: einzelne Felder der Modellbeschreibung überschreiben (JSON), siehe info.py
    model_info: dict = {}

    # Speicher
    db_path: str = "nutallm.db"

    @property
    def reply_reserve(self) -> int:
        return self.reply_reserve_tokens or min(max(self.context_tokens // 8, 2000), 8000)

    @property
    def tool_output_limit(self) -> int:
        return self.tool_output_max_tokens or min(max(self.context_tokens // 10, 1500), 12000)

    @property
    def prefix(self) -> str:
        p = self.app_prefix.strip().rstrip("/")
        return p if not p or p.startswith("/") else "/" + p


@lru_cache
def get_settings() -> Settings:
    return Settings()
