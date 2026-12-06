"""Nutanix Files server and mount-target/share inventory."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.collectors.base import Clock, CollectorOutcome, utcnow
from app.models.snapshot import (
    CollectionError,
    FileClientException,
    FileServer,
    FileShare,
    FileShareAce,
    SourceInfo,
)
from app.prism.client import PrismClient
from app.prism.errors import PrismError

_SERVERS = "/api/files/v4.0/config/file-servers"
_LCM = "/api/lifecycle/v4.0/resources/entities"


@dataclass
class FilesResult(CollectorOutcome):
    file_servers: list[FileServer] = field(default_factory=list)


def _share(x, source):
    smb = x.get("smbProperties") or {}
    nfs = x.get("nfsProperties") or {}
    anon = nfs.get("anonymousIdentifier") or {}
    return FileShare(
        source=source,
        uuid=x.get("extId", ""),
        file_server_uuid=x.get("fileServerExtId", ""),
        name=x.get("name", ""),
        path=x.get("path"),
        description=x.get("description"),
        protocol=x.get("protocol"),
        secondary_protocols=x.get("secondaryProtocol") or [],
        share_type=x.get("type"),
        workload_type=x.get("workloadType"),
        consumer_type=x.get("consumerType"),
        state=x.get("state"),
        status=x.get("statusType"),
        max_size_gb=x.get("maxSizeGB"),
        compression_enabled=x.get("isCompressionEnabled"),
        previous_version_enabled=x.get("isPreviousVersionEnabled"),
        read_only=x.get("isReadOnly"),
        long_name_enabled=x.get("isLongNameEnabled"),
        access_based_enumeration=smb.get("isAccessBasedEnumerationEnabled"),
        continuous_availability=smb.get("isCaEnabled"),
        smb3_encryption=smb.get("isSmb3EncryptionEnabled"),
        share_acl=[
            FileShareAce(
                principal=a.get("userOrGroupName") or a.get("sid") or "",
                sid=a.get("sid"),
                permission_type=a.get("permissionType"),
                access_type=a.get("accessType"),
            )
            for a in (smb.get("shareACL") or [])
        ],
        nfs_access_type=nfs.get("accessType"),
        nfs_authentication_type=nfs.get("authenticationType"),
        nfs_squash_type=nfs.get("squashType"),
        nfs_tls_type=nfs.get("tlsType"),
        nfs_v4_acl_enabled=nfs.get("isV4AclEnabled"),
        nfs_anonymous_uid=anon.get("uid"),
        nfs_anonymous_gid=anon.get("gid"),
        client_exceptions=[
            FileClientException(clients=c.get("clients", ""), access_type=c.get("accessType"))
            for c in (nfs.get("clientExceptions") or [])
        ],
    )


def _server_ip(x, pc_hosts: set[str]):
    """Host aus den Links der Antwort -- aber nur, wenn er NICHT die Prism Central selbst ist.
    Live geprüft (PC 7.6): `links[].href` eines File Servers zeigt auf die PC, nicht auf den
    File Server; die v4-Antwort enthält sonst keine Server-IP. Ohne diesen Filter stünde die
    PC-Adresse als IP des File Servers im Dokument."""
    for link in x.get("links") or []:
        href = link.get("href") or ""
        host = urlparse(href).hostname
        if host and host not in pc_hosts:
            return host
    return None


async def collect(client: PrismClient, *, clock: Clock = utcnow) -> FilesResult:
    errors = []
    result = []
    versions = {}
    try:
        for e in await client.get_v4_paginated(_LCM):
            if e.get("entityType") == "SOFTWARE" and e.get("entityClass") == "File Server":
                loc = e.get("locationInfo") or {}
                versions[loc.get("uuid")] = e.get("entityVersion")
                if e.get("entityModel"):
                    versions[e.get("entityModel")] = e.get("entityVersion")
    except PrismError:
        pass
    try:
        servers = await client.get_v4_paginated(_SERVERS)
    except PrismError as exc:
        return FilesResult(
            errors=[
                CollectionError(
                    namespace="files",
                    message=f"Files-Server-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            ]
        )
    source = SourceInfo(namespace="files", api_version="v4.0", collected_at=clock())
    pc_hosts = {client.pc_host(), *client.hosts}
    for raw in servers:
        uid = raw.get("extId", "")
        try:
            shares = [
                _share(x, source)
                for x in await client.get_v4_paginated(f"{_SERVERS}/{uid}/mount-targets")
            ]
        except PrismError as exc:
            shares = []
            errors.append(
                CollectionError(
                    namespace="files",
                    cluster_uuid=uid,
                    message=f"Share-Abruf fehlgeschlagen: {exc}",
                    occurred_at=clock(),
                )
            )
        ip = _server_ip(raw, pc_hosts)
        result.append(
            FileServer(
                source=source,
                uuid=uid,
                name=raw.get("name", ""),
                version=versions.get(uid) or versions.get(raw.get("name")),
                ip_addresses=[ip] if ip else [],
                shares=shares,
            )
        )
    return FilesResult(file_servers=result, errors=errors)
