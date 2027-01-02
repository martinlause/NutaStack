"""auth collector -- Authentication/Directory Services, PC-wide. The v4 identity API is
asked first; v2 only when a Prism Central does not have it.

Treated as a PC-level setting (queried against the PC host itself, not a specific
cluster's VIP) -- in practice this is usually configured once centrally on PC, see
docs/pe-fallbacks.md for the reasoning versus the per-cluster Data Protection case.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
from dataclasses import dataclass
from typing import Any

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.collectors.v4 import Reader, enum
from app.models.snapshot import (
    AuthenticationConfig,
    CollectionError,
    DirectoryService,
    LocalPrismAccount,
    SourceInfo,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_NAMESPACE = "authentication"
_API_VERSION = "v2.0"

_AUTHCONFIG_PATH = "/authconfig"
_DIRECTORIES_PATH = "/authconfig/directories"
_CLUSTERS_PATH = "/api/clustermgmt/v4.0/config/clusters"
_HOSTS_PATH_TMPL = "/api/clustermgmt/v4.0/config/clusters/{ext_id}/hosts"


def _parse_local_accounts(
    output: str, cluster_uuid: str, cluster_name: str, source: SourceInfo
) -> list[LocalPrismAccount]:
    accounts = []
    fields: dict[str, str] = {}

    def flush() -> None:
        username = fields.get("user name") or fields.get("username") or fields.get("user")
        if not username:
            fields.clear()
            return
        raw_roles = fields.get("roles") or fields.get("role") or ""
        accounts.append(
            LocalPrismAccount(
                source=source,
                cluster_uuid=cluster_uuid,
                cluster_name=cluster_name,
                username=username,
                display_name=(fields.get("full name") or fields.get("display name") or None),
                roles=[role.strip() for role in re.split(r"[,;]", raw_roles) if role.strip()],
                enabled=fields.get("enabled") or fields.get("user state") or fields.get("status"),
            )
        )
        fields.clear()

    for line in output.splitlines():
        match = re.match(r"\s*([^:]+?)\s*:\s*(.*?)\s*$", line)
        if not match:
            if not line.strip():
                flush()
            continue
        key = re.sub(r"[^a-z0-9]+", " ", match.group(1).casefold()).strip()
        value = match.group(2).strip()
        if key in {"user name", "username", "user"} and any(
            name in fields for name in ("user name", "username", "user")
        ):
            flush()
        if key and value:
            fields[key] = value
    flush()
    return accounts


async def _local_accounts(
    client: PrismClient, source: SourceInfo, clock: Clock
) -> tuple[list[LocalPrismAccount], list[CollectionError], str]:
    creds = client.cvm_cli_credentials
    if not creds:
        return [], [], ""
    try:
        import asyncssh
    except ImportError:
        return [], [], "Nicht abgefragt: Server-Installation benötigt das optionale asyncssh-Paket."

    errors: list[CollectionError] = []
    accounts: list[LocalPrismAccount] = []
    try:
        clusters = await client.get_v4_paginated(_CLUSTERS_PATH)
    except PrismError as exc:
        return (
            [],
            [
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"PE-Cluster für Kontenabruf nicht lesbar: {exc}",
                    occurred_at=clock(),
                )
            ],
            "Fehler bei der Clusterermittlung.",
        )

    for cluster in clusters:
        config = cluster.get("config") or {}
        if "PRISM_CENTRAL" in (config.get("clusterFunction") or []):
            continue
        cluster_uuid = str(cluster.get("extId") or "")
        cluster_name = str(cluster.get("name") or cluster_uuid or "Cluster")
        try:
            hosts = await client.get_v4_paginated(_HOSTS_PATH_TMPL.format(ext_id=cluster_uuid))
            cvm_ip = next(
                (
                    (host.get("controllerVm") or {})
                    .get("externalAddress", {})
                    .get("ipv4", {})
                    .get("value")
                    or (host.get("controllerVm") or {}).get("ipv4", {}).get("value")
                    for host in hosts
                    if (host.get("controllerVm") or {})
                    .get("externalAddress", {})
                    .get("ipv4", {})
                    .get("value")
                    or (host.get("controllerVm") or {}).get("ipv4", {}).get("value")
                ),
                None,
            )
            if not cvm_ip or not ipaddress.ip_address(cvm_ip).is_private:
                raise ValueError("Keine private CVM-IP aus Prism Central ermittelt.")
            async with asyncssh.connect(
                str(cvm_ip),
                username=creds[0],
                password=creds[1],
                known_hosts=None,
                connect_timeout=15,
            ) as connection:
                result = await asyncio.wait_for(
                    connection.run("ncli user list", check=False), timeout=60
                )
            def _as_text(value: bytes | str | None) -> str:
                if isinstance(value, bytes):
                    return value.decode("utf-8", errors="replace")
                return value or ""

            stderr_text = _as_text(result.stderr)
            output = _as_text(result.stdout) + ("\n" + stderr_text if stderr_text else "")
            # Do not persist any credential-like line even if a future CLI version adds one.
            output = re.sub(
                r"(?im)^\s*(?:password|secret|token|credential|password[_ -]?hash)\s*:\s*.*$",
                "",
                output,
            )
            accounts.extend(_parse_local_accounts(output, cluster_uuid, cluster_name, source))
        except Exception as exc:  # noqa: BLE001 -- one PE failure must not block other clusters
            errors.append(
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=cluster_uuid or None,
                    message=(
                        f"Lokale Prism-Element-Konten für {cluster_name} nicht gelesen: "
                        f"{type(exc).__name__}: {exc}"
                    ),
                    occurred_at=clock(),
                )
            )
    status = (
        f"{len(accounts)} lokales Konto/Konten gelesen."
        if not errors
        else f"{len(accounts)} Konto/Konten gelesen; bei {len(errors)} Cluster(n) gab es Fehler."
    )
    return accounts, errors, status


@dataclass
class AuthResult(CollectorOutcome):
    authentication: AuthenticationConfig | None = None


def _directory_from_v2(entity: dict[str, Any], *, source: SourceInfo) -> DirectoryService:
    return DirectoryService(
        source=source,
        name=entity.get("name", ""),
        directory_type=entity.get("directory_type", ""),
        connection_type=entity.get("connection_type", ""),
        directory_url=entity.get("directory_url", ""),
        domain=entity.get("domain", ""),
    )


def _directory_from_v4(entity: dict[str, Any], *, source: SourceInfo) -> DirectoryService:
    url = entity.get("url") or ""
    return DirectoryService(
        source=source,
        name=entity.get("name") or "",
        directory_type=enum(entity.get("directoryType")) or "",
        connection_type="LDAPS" if url.casefold().startswith("ldaps") else "LDAP" if url else "",
        directory_url=", ".join([url, *(entity.get("secondaryUrls") or [])]).strip(", "),
        domain=entity.get("domainName") or "",
    )


async def _legacy(
    client: PrismClient, host: str, errors: list[CollectionError], clock: Clock
) -> tuple[SourceInfo, list[str], list[DirectoryService]]:
    """The same settings from a Prism Central without the v4 identity API."""
    source = SourceInfo(namespace=_NAMESPACE, api_version=_API_VERSION, collected_at=clock())
    types: list[str] = []
    directories: list[DirectoryService] = []
    try:
        types = (await client.get_v2(host, _AUTHCONFIG_PATH)).get("auth_type_list") or []
        directories = [
            _directory_from_v2(d, source=source)
            for d in await client.get_v2_entities(host, _DIRECTORIES_PATH)
        ]
    except PrismError as exc:
        errors.append(
            CollectionError(
                namespace=_NAMESPACE, cluster_uuid=None, occurred_at=clock(),
                message=f"Authentifizierungs-Konfiguration nicht verfuegbar: {exc}",
            )
        )
    return source, types, directories


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> AuthResult:
    try:
        host = client.pc_host()
    except PrismError as exc:
        return AuthResult(
            authentication=None,
            errors=[
                CollectionError(
                    namespace=_NAMESPACE,
                    cluster_uuid=None,
                    message=f"Authentication-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            ],
        )

    errors: list[CollectionError] = []
    reader = Reader(client, clock)
    raw_directories, raw_providers, raw_cards = await asyncio.gather(
        reader.list("iam", "authn/directory-services", area=_NAMESPACE),
        reader.list("iam", "authn/saml-identity-providers", area=_NAMESPACE),
        reader.list("iam", "authn/cert-auth-providers", area=_NAMESPACE),
    )
    if raw_directories is not None:
        errors.extend(reader.errors)
        source = SourceInfo(
            namespace="iam", api_version=await client.v4_version("iam"), collected_at=clock()
        )
        directories = [
            _directory_from_v4(d, source=source) for d in raw_directories
        ] + [
            DirectoryService(
                source=source, name=p.get("name") or "", directory_type="SAML", connection_type="",
                directory_url=p.get("entityIssuer") or p.get("idpMetadataUrl") or "", domain="",
            )
            for p in raw_providers or []
        ]
        authentication_types = [
            label for label, present in (
                ("Local", True), ("Directory", raw_directories), ("SAML", raw_providers),
                ("Certificate", raw_cards),
            ) if present
        ]
    else:
        source, authentication_types, directories = await _legacy(client, host, errors, clock)

    local_accounts, account_errors, account_status = await _local_accounts(client, source, clock)
    errors.extend(account_errors)

    authentication = AuthenticationConfig(
        source=source,
        authentication_types=authentication_types,
        directories=directories,
        local_accounts=local_accounts,
        local_accounts_status=account_status,
    )
    return AuthResult(authentication=authentication, errors=errors)
