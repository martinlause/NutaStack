"""alerts collector -- who is told about alerts, PC-wide. v4 first, v2 when it is missing."""

from __future__ import annotations

from dataclasses import dataclass

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.v4 import Reader, flag, managed_clusters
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
    reader = Reader(client, clock)
    raw = await reader.one("monitoring", "serviceability/alerts/email-config", area=_NAMESPACE)
    if isinstance(raw, dict) and raw:
        pulse = [
            state for c in await managed_clusters(reader, _NAMESPACE)
            if (state := flag(((c.get("config") or {}).get("pulseStatus") or {}).get("isEnabled"))) is not None
        ]
        return AlertsResult(
            errors=reader.errors,
            alerts=AlertConfig(
                source=SourceInfo(
                    namespace="monitoring", api_version=await client.v4_version("monitoring"),
                    collected_at=clock(),
                ),
                alerts_enabled=flag(raw.get("isEnabled")),
                email_digest_enabled=flag(raw.get("isEmailDigestEnabled")),
                pulse_enabled=all(pulse) if pulse else None,
                email_contacts=[str(x) for x in raw.get("emailContactList") or []],
            ),
        )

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
