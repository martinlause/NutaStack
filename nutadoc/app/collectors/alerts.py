"""alerts collector -- Alert configuration, PC-wide -- Phase 3c
(Prism-Element-v2-Fallback, see docs/pe-fallbacks.md). Field paths are best-effort,
NOT verified against a real Prism Central -- see docs/prism-v4-api-notes.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import AlertConfig, CollectionError, SourceInfo
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_NAMESPACE = "alerts"
_API_VERSION = "v2.0"

_ALERTS_CONFIG_PATH = "/alerts/configuration"


@dataclass
class AlertsResult(CollectorOutcome):
    alerts: AlertConfig | None = None


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> AlertsResult:
    try:
        host = client.pc_host()
    except PrismError as exc:
        return AlertsResult(
            alerts=None,
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"Alert-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            ],
        )

    try:
        config = await client.get_v2(host, _ALERTS_CONFIG_PATH)
    except PrismError as exc:
        return AlertsResult(
            alerts=None,
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"Alert-Konfiguration nicht verfuegbar: {exc}",
                    occurred_at=clock(),
                )
            ],
        )

    alerts = AlertConfig(
        source=SourceInfo(namespace=_NAMESPACE, api_version=_API_VERSION, collected_at=clock()),
        # Live-verified against a real PC: the field is "enable", not
        # "enable_alert_notification" -- "enable_pulse" doesn't appear in this
        # response shape at all (pulse_enabled stays best-effort/None).
        alerts_enabled=config.get("enable"),
        email_digest_enabled=config.get("enable_email_digest"),
        pulse_enabled=config.get("enable_pulse"),
        email_contacts=config.get("email_contact_list") or [],
    )
    return AlertsResult(alerts=alerts, errors=[])
