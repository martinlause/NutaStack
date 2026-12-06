"""vCenter endpoints -- connect, collect, poll: the VMware counterpart of app.api.prism
and app.api.collection. Credentials are accepted once at /connect, kept only in the RAM
session store (app.vmware.session) and never returned or logged."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app import __version__
from app.api.collection import (
    CollectionStatusResponse,
    StartCollectionResponse,
    get_job_or_404,
)
from app.api.prism import SESSION_HEADER
from app.collectors.jobs import CollectionJobStore
from app.collectors.vmware.orchestrator import collector_names, run_collection
from app.models.vmware_snapshot import VmwareSnapshot, VmwareSnapshotMetadata
from app.vmware.client import VmwareClient, VmwareCredentials
from app.vmware.errors import (
    VmwareAuthError,
    VmwareError,
    VmwareNetworkError,
    VmwareNotFoundError,
    VmwarePermissionError,
)
from app.vmware.session import SESSION_COOKIE_KEY, VmwareSessionEntry, VmwareSessionStore

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/vmware", tags=["vmware"])


class VmwareConnectRequest(BaseModel):
    host: str
    username: str
    password: str
    verify_ssl: bool = False


class VmwareClusterSummary(BaseModel):
    id: str
    name: str


class VmwareConnectResponse(BaseModel):
    vcenter_version: str
    clusters: list[VmwareClusterSummary]


class StartVmwareCollectionRequest(BaseModel):
    customer_name: str
    created_by: str
    collect_vms: bool = True


def _map_error(exc: VmwareError) -> HTTPException:
    if isinstance(exc, VmwareAuthError):
        return HTTPException(
            401,
            f"{exc} Der Benutzername braucht die SSO-Domäne, z. B. user@vsphere.local.",
        )
    if isinstance(exc, VmwarePermissionError):
        return HTTPException(403, str(exc))
    if isinstance(exc, VmwareNotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, VmwareNetworkError):
        return HTTPException(502, str(exc))
    return HTTPException(502, str(exc))


def _session_id(request: Request) -> str | None:
    return request.headers.get(SESSION_HEADER) or request.session.get(SESSION_COOKIE_KEY)


def _require_session(request: Request) -> VmwareSessionEntry:
    store: VmwareSessionStore = request.app.state.vmware_sessions
    session_id = _session_id(request)
    entry = store.get(session_id) if session_id else None
    if entry is None:
        raise HTTPException(
            401, "Keine aktive vCenter-Verbindung -- zuerst /api/vmware/connect aufrufen."
        )
    return entry


def _response(version: str, clusters: list[dict[str, str]]) -> VmwareConnectResponse:
    return VmwareConnectResponse(
        vcenter_version=version, clusters=[VmwareClusterSummary(**c) for c in clusters]
    )


@router.post("/connect")
async def connect(
    body: VmwareConnectRequest, request: Request, response: Response
) -> VmwareConnectResponse:
    store: VmwareSessionStore = request.app.state.vmware_sessions
    existing_id = request.session.get(SESSION_COOKIE_KEY)
    if existing_id:
        await store.remove(existing_id)
        request.session.pop(SESSION_COOKIE_KEY, None)

    client = VmwareClient(
        VmwareCredentials(
            host=body.host.strip(),
            username=body.username,
            password=body.password,
            verify_ssl=body.verify_ssl,
        )
    )
    try:
        session = await client.connect()
        clusters = [
            {"id": str(c.get("cluster", "")), "name": str(c.get("name", ""))}
            for c in (await client.get("/vcenter/cluster") or [])
            if isinstance(c, dict)
        ]
    except VmwareError as exc:
        await client.aclose()
        log.warning("vmware_connect_failed", host=body.host, error=str(exc))
        raise _map_error(exc) from exc

    session_id = store.create(client, session.version, clusters)
    request.session[SESSION_COOKIE_KEY] = session_id
    response.headers[SESSION_HEADER] = session_id
    log.info("vmware_connect_ok", host=session.used_host, version=session.version)
    return _response(session.version, clusters)


@router.get("/status")
async def status(request: Request) -> VmwareConnectResponse | None:
    store: VmwareSessionStore = request.app.state.vmware_sessions
    session_id = _session_id(request)
    entry = store.get(session_id) if session_id else None
    return _response(entry.version, entry.clusters) if entry else None


@router.post("/disconnect")
async def disconnect(request: Request) -> dict[str, str]:
    store: VmwareSessionStore = request.app.state.vmware_sessions
    session_id = _session_id(request)
    request.session.pop(SESSION_COOKIE_KEY, None)
    if session_id:
        await store.remove(session_id)
    return {"status": "disconnected"}


@router.post("/collection/start", response_model=StartCollectionResponse)
async def start_collection(
    body: StartVmwareCollectionRequest, request: Request
) -> StartCollectionResponse:
    entry = _require_session(request)
    job_store: CollectionJobStore = request.app.state.collection_jobs
    steps = collector_names(collect_vms=body.collect_vms)
    job_id, job = job_store.create(total=len(steps))
    metadata = VmwareSnapshotMetadata(
        customer_name=body.customer_name,
        created_at=datetime.now(UTC),
        created_by=body.created_by,
        vcenter_version=entry.version,
        nutadoc_version=__version__,
    )

    async def _run() -> None:
        try:
            snapshot = await run_collection(
                entry.client,
                metadata,
                collect_vms=body.collect_vms,
                on_progress=job.completed.append,
            )
            job.snapshot = snapshot
            job.status = "done"
            log.info(
                "vmware_collection_done",
                job_id=job_id,
                vm_count=len(snapshot.vms),
                error_count=len(snapshot.collection_errors),
            )
        except Exception as exc:  # noqa: BLE001 -- must not crash the background task silently
            job.status = "failed"
            job.error_message = str(exc)
            log.warning("vmware_collection_failed", job_id=job_id, error=str(exc))

    task = asyncio.create_task(_run())
    request.app.state.background_tasks.add(task)
    task.add_done_callback(request.app.state.background_tasks.discard)
    return StartCollectionResponse(job_id=job_id, total=job.total, steps=steps)


@router.get("/collection/{job_id}/status", response_model=CollectionStatusResponse)
async def collection_status(job_id: str, request: Request) -> CollectionStatusResponse:
    job = get_job_or_404(request, job_id)
    return CollectionStatusResponse(
        status=job.status, total=job.total, completed=job.completed, error_message=job.error_message
    )


@router.get("/collection/{job_id}/snapshot", response_model=VmwareSnapshot)
async def collection_snapshot(job_id: str, request: Request) -> VmwareSnapshot:
    job = get_job_or_404(request, job_id)
    if job.status == "running":
        raise HTTPException(409, "Collection ist noch nicht abgeschlossen.")
    if job.status == "failed" or not isinstance(job.snapshot, VmwareSnapshot):
        raise HTTPException(502, job.error_message or "Collection ist fehlgeschlagen.")
    return job.snapshot
