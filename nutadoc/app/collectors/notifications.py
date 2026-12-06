"""Read-only SNMP and SMTP notification configuration from Prism Central."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import (
    CollectionError,
    SmtpConfig,
    SnmpConfig,
    SnmpTrapReceiver,
    SourceInfo,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError


@dataclass
class NotificationsResult(CollectorOutcome):
    snmp: SnmpConfig | None = None
    smtp: SmtpConfig | None = None


def _address(item: dict[str, Any]) -> str:
    return str(item.get("address") or item.get("ip_address") or item.get("host") or "")


def _smtp_config(raw: dict[str, Any], source: SourceInfo) -> SmtpConfig:
    server_value = raw.get("server") or raw.get("smtp_server") or raw.get("host")
    if isinstance(server_value, dict):
        server_block = server_value
        address = server_block.get("ip_address") or server_block.get("ipAddress") or {}
        server_value = (
            (address.get("ipv4") or {}).get("value")
            or (address.get("fqdn") or {}).get("value")
            or server_block.get("host")
            or server_block.get("server")
        )
        raw = {**server_block, **raw, "server": server_value}
    return SmtpConfig(
        source=source,
        server=server_value,
        port=raw.get("port") or raw.get("smtp_port"),
        secure_mode=(
            raw.get("secure_mode")
            or raw.get("security_mode")
            or raw.get("encryption")
            or raw.get("type")
        ),
        from_address=(
            raw.get("from_address")
            or raw.get("from_email_address")
            or raw.get("email_address")
        ),
        username=raw.get("username") or raw.get("user_name"),
    )


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> NotificationsResult:
    errors = []
    source = SourceInfo(namespace="notifications", api_version="v2.0", collected_at=clock())
    snmp = None
    smtp = None
    host = client.pc_host()
    try:
        raw = await client.get_v2(host, "/snmp")
        receivers = (
            raw.get("trap_receivers") or raw.get("trap_receiver_list") or raw.get("receivers") or []
        )
        snmp = SnmpConfig(
            source=source,
            enabled=raw.get("enabled", raw.get("enable")),
            transport=raw.get("transport_protocol") or raw.get("transport"),
            community_configured=bool(raw.get("community_string") or raw.get("community_name")),
            trap_receivers=[
                SnmpTrapReceiver(
                    address=_address(x),
                    port=x.get("port"),
                    version=x.get("version") or x.get("snmp_version"),
                    protocol=x.get("protocol") or x.get("transport_protocol"),
                )
                for x in receivers
            ],
        )
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace="snmp",
                message=f"SNMP-Konfiguration nicht verfügbar: {exc}",
                occurred_at=clock(),
            )
        )
    try:
        raw = await client.get_v2(host, "/smtp")
        smtp = _smtp_config(raw, source)
    except PrismError as exc:
        # AOS/PC 7.6 has no standalone /smtp resource.  The read-only cluster
        # configuration carries `smtp_server` instead; a null value means SMTP
        # is simply not configured and must not be reported as a collector error.
        try:
            cluster_config = await client.get_v2(host, "/cluster/")
            raw_smtp = cluster_config.get("smtp_server")
            if isinstance(raw_smtp, dict):
                smtp = _smtp_config(raw_smtp, source)
        except PrismError:
            errors.append(
                CollectionError(
                    namespace="smtp",
                    message=f"SMTP-Konfiguration nicht verfügbar: {exc}",
                    occurred_at=clock(),
                )
            )
    return NotificationsResult(snmp=snmp, smtp=smtp, errors=errors)
