"""Hardening, encryption, STIG results, certificates and passwords, read-only."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.v4 import (
    Reader,
    address,
    day,
    enum,
    flag,
    managed_clusters,
    moment,
    number,
    text,
)
from app.models.snapshot import (
    Certificate,
    ClusterSecurity,
    SecurityInventory,
    SourceInfo,
    StigFinding,
    SyslogServer,
    SystemPassword,
)
from app.prism.client import PrismClient

_MAX_STIGS = 600


@dataclass
class SecurityResult(CollectorOutcome):
    security: SecurityInventory | None = None
    certificates: list[Certificate] = field(default_factory=list)


def certificate_from_pem(
    pem: str, *, source: SourceInfo, cluster_uuid: str | None
) -> Certificate | None:
    """Only the facts on the certificate. The key is never part of the answer."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives.asymmetric import ec, rsa

        found = x509.load_pem_x509_certificate(pem.encode())
        key = found.public_key()
    except Exception:  # noqa: BLE001 -- an unreadable certificate is simply not documented
        return None

    def name(entry: Any) -> str:
        common = entry.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
        return str(common[0].value) if common else entry.rfc4514_string()

    kind = (
        f"RSA {key.key_size}" if isinstance(key, rsa.RSAPublicKey)
        else f"ECDSA {key.key_size}" if isinstance(key, ec.EllipticCurvePublicKey)
        else ""
    )
    return Certificate(
        source=source, cluster_uuid=cluster_uuid, subject=text(name(found.subject)),
        issuer=text(name(found.issuer)), purpose="Prism", key=kind,
        valid_from=found.not_valid_before_utc.date(), valid_until=found.not_valid_after_utc.date(),
    )


def _certificate(entity: dict[str, Any], *, source: SourceInfo, cluster: str) -> Certificate:
    detail = entity.get("certificateDetail") or {}
    dates = entity.get("certificateMetadata") or {}
    return Certificate(
        source=source, cluster_uuid=cluster,
        subject=text(detail.get("commonName") or detail.get("subject") or entity.get("description")),
        issuer=text(detail.get("issuer")), purpose=text(entity.get("purpose"), 120),
        key=(enum(detail.get("privateKeyAlgorithm")) or "").replace("_", " "),
        valid_from=day(dates.get("validFromTime")), valid_until=day(dates.get("validToTime")),
    )


async def _cluster(
    reader: Reader, raw: dict[str, Any], source: SourceInfo
) -> tuple[ClusterSecurity, list[Certificate]]:
    uid = raw["extId"]
    config, network = raw.get("config") or {}, raw.get("network") or {}
    base = f"config/clusters/{quote(uid, safe='')}"

    def read(resource: str):
        return reader.list("clustermgmt", f"{base}/{resource}", area="security", cluster=uid)

    syslog, certificates, encryption = await asyncio.gather(
        read("rsyslog-servers"),
        read("certificates"),
        reader.one("clustermgmt", f"{base}/encryption-config", area="security", cluster=uid),
    )
    encryption = encryption if isinstance(encryption, dict) else {}
    found = [_certificate(x, source=source, cluster=uid) for x in certificates or []]
    if not found:
        current = await reader.one("clustermgmt", f"{base}/ssl-certificate", area="security", cluster=uid)
        pem = current.get("publicCertificate") if isinstance(current, dict) else None
        single = certificate_from_pem(pem, source=source, cluster_uuid=uid) if isinstance(pem, str) else None
        found = [single] if single else []

    options = config.get("encryptionOption") or encryption.get("type") or []
    scope = config.get("encryptionScope") or encryption.get("scope") or []
    return ClusterSecurity(
        source=source,
        cluster_uuid=uid,
        name=text(raw.get("name")),
        encryption_options=[x for v in (options if isinstance(options, list) else [options]) if (x := enum(v))],
        encryption_scope=[x for v in (scope if isinstance(scope, list) else [scope]) if (x := enum(v))],
        encryption_in_transit={"ENABLED": True, "DISABLED": False}.get(
            enum(config.get("encryptionInTransitStatus")) or ""
        ),
        key_server=enum(network.get("keyManagementServerType"))
        or enum((encryption.get("kmsSpec") or {}).get("kmsType")),
        key_backup_at=moment(encryption.get("lastKeyBackupTime")),
        password_login=flag(config.get("isPasswordRemoteLoginEnabled")),
        remote_support=flag(config.get("isRemoteSupportEnabled")),
        ssh_keys=[text(k.get("name"), 120) for k in config.get("authorizedPublicKeyList") or [] if isinstance(k, dict)],
        syslog_servers=[
            SyslogServer(
                name=text(s.get("serverName"), 120), address=address(s.get("ipAddress")) or "",
                port=number(s.get("port")), protocol=enum(s.get("networkProtocol")),
            )
            for s in syslog or []
        ],
        log_forwarding=None if syslog is None else bool(syslog),
    ), found


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> SecurityResult:
    reader = Reader(client, clock)
    version = await client.v4_version("clustermgmt")
    source = SourceInfo(namespace="clustermgmt", api_version=version, collected_at=clock())
    found = await asyncio.gather(
        *(_cluster(reader, raw, source) for raw in await managed_clusters(reader, "security"))
    )
    clusters = {item.cluster_uuid: item for item, _ in found}
    certificates = [c for _, rows in found for c in rows]

    summaries, profiles, stigs, passwords, key_servers, approvals = await asyncio.gather(
        reader.list("security", "report/security-summaries", area="security"),
        reader.list("security", "config/security-profiles", area="security"),
        reader.list("security", "report/stigs", area="security", max_items=_MAX_STIGS),
        reader.list("clustermgmt", "config/system-user-passwords", area="security"),
        reader.one("security", "config/key-management-servers", area="security"),
        reader.one("security", "management/approval-policies", area="security"),
    )
    for profile in profiles or []:
        if item := clusters.get(profile.get("clusterExtId") or ""):
            item.profile = enum(profile.get("type"))
    for summary in summaries or []:
        item = clusters.get(summary.get("clusterExtId") or "")
        if item is None:
            continue
        config = summary.get("securityConfigSummary") or {}
        stig = summary.get("stigSummary") or {}
        item.secure_boot = flag(config.get("isSecureBootEnabled"))
        item.lockdown = flag(config.get("isClusterLockdownEnabled"))
        item.consent_banner = flag(config.get("isConsentBannerEnabled"))
        if (forwarding := flag(config.get("isLogForwardingEnabled"))) is not None:
            item.log_forwarding = forwarding
        item.stig_passed = number(stig.get("passedCount"))
        item.stig_failed = number(stig.get("failedCount"))
        item.stig_not_applicable = number(stig.get("notApplicableCount"))
        item.vulnerabilities = number((summary.get("vulnerabilitiesSummary") or {}).get("currentIssueCount"))
        item.refreshed_at = moment(summary.get("lastRefreshTime"))
    for entry in passwords or []:
        if item := clusters.get(entry.get("clusterExtId") or ""):
            item.passwords.append(
                SystemPassword(
                    username=text(entry.get("username"), 120), system=enum(entry.get("systemType")) or "",
                    address=address(entry.get("hostIp")) or "", status=enum(entry.get("status")) or "",
                    expires_at=moment(entry.get("expiryTime")),
                )
            )

    def names(rows: Any) -> list[str]:
        return [text(x.get("name"), 200) for x in rows if isinstance(x, dict) and x.get("name")] if isinstance(rows, list) else []

    report = SourceInfo(namespace="security", api_version=await client.v4_version("security"), collected_at=clock())
    return SecurityResult(
        errors=reader.errors,
        certificates=certificates,
        security=SecurityInventory(
            clusters=list(clusters.values()),
            stigs=[
                StigFinding(
                    source=report, rule_id=text(s.get("ruleId"), 120), title=text(s.get("title")),
                    severity=enum(s.get("severity")) or "", status=enum(s.get("status")) or "",
                    fix=text(s.get("fixText"), 800), cluster_uuids=[str(x) for x in s.get("affectedClusters") or []],
                )
                for s in stigs or []
                if s.get("affectedClusters")
            ],
            key_servers=names(key_servers),
            approval_policies=names(approvals),
        ) if clusters else None,
    )
