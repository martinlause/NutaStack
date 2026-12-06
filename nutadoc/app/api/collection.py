"""Collection endpoints -- Phase 3 (see docs/phasenplan.md). Starts a collection run
against the currently connected Prism Central (Phase 1's session) and exposes its
progress via polling (Phase 3: "Fortschrittsmeldung ans Frontend (SSE oder
Polling)" -- polling chosen, see app/collectors/jobs.py).

Collection runs as a background asyncio task so /start can return immediately with
a job id; the task is kept in `request.app.state.background_tasks` so nothing
garbage-collects it mid-flight.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app import __version__
from app.api.prism import session_id_from_request
from app.collectors.jobs import CollectionJob, CollectionJobStore, JobStatus
from app.collectors.orchestrator import collector_names, run_collection
from app.models.snapshot import Snapshot, SnapshotMetadata
from app.prism.session import PrismSessionEntry, PrismSessionStore

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/collection", tags=["collection"])


class StartCollectionRequest(BaseModel):
    customer_name: str
    created_by: str
    collect_vms: bool = False
    audit_mode: bool = False


class StartCollectionResponse(BaseModel):
    job_id: str
    total: int
    steps: list[str]


class CollectionStatusResponse(BaseModel):
    status: JobStatus
    total: int
    completed: list[str]
    error_message: str | None = None


def _require_prism_session(request: Request) -> tuple[PrismSessionStore, PrismSessionEntry]:
    """Returns (store, entry) for the currently connected Prism session, or raises
    a 401 -- collection can't run without credentials, and those only exist behind
    Phase 1's session (see app/prism/session.py)."""
    store: PrismSessionStore = request.app.state.prism_sessions
    session_id = session_id_from_request(request)
    entry = store.get(session_id) if session_id else None
    if entry is None:
        raise HTTPException(
            401, "Keine aktive Prism-Central-Verbindung -- zuerst /api/prism/connect aufrufen."
        )
    return store, entry


@router.post("/start", response_model=StartCollectionResponse)
async def start_collection(
    body: StartCollectionRequest, request: Request
) -> StartCollectionResponse:
    _prism_store, entry = _require_prism_session(request)

    job_store: CollectionJobStore = request.app.state.collection_jobs
    steps = collector_names(collect_vms=body.collect_vms, audit_mode=body.audit_mode)
    job_id, job = job_store.create(total=len(steps))

    metadata = SnapshotMetadata(
        customer_name=body.customer_name,
        created_at=datetime.now(UTC),
        created_by=body.created_by,
        pc_version=entry.pc_version,
        nutadoc_version=__version__,
    )

    def _on_progress(name: str) -> None:
        job.completed.append(name)

    async def _run() -> None:
        try:
            snapshot = await run_collection(
                entry.client,
                metadata,
                collect_vms=body.collect_vms,
                audit_mode=body.audit_mode,
                on_progress=_on_progress,
            )
            job.snapshot = snapshot
            job.status = "done"
            log.info(
                "collection_done",
                job_id=job_id,
                cluster_count=len(snapshot.clusters),
                error_count=len(snapshot.collection_errors),
            )
        except Exception as exc:  # noqa: BLE001 -- must not crash the background task silently
            job.status = "failed"
            job.error_message = str(exc)
            log.warning("collection_failed", job_id=job_id, error=str(exc))

    task = asyncio.create_task(_run())
    request.app.state.background_tasks.add(task)
    task.add_done_callback(request.app.state.background_tasks.discard)

    return StartCollectionResponse(job_id=job_id, total=job.total, steps=steps)


@router.get("/{job_id}/status", response_model=CollectionStatusResponse)
async def collection_status(job_id: str, request: Request) -> CollectionStatusResponse:
    job = get_job_or_404(request, job_id)
    return CollectionStatusResponse(
        status=job.status, total=job.total, completed=job.completed, error_message=job.error_message
    )


@router.get("/{job_id}/snapshot", response_model=Snapshot)
async def collection_snapshot(job_id: str, request: Request) -> Snapshot:
    job = get_job_or_404(request, job_id)
    if job.status == "running":
        raise HTTPException(409, "Collection ist noch nicht abgeschlossen.")
    if job.status == "failed" or not isinstance(job.snapshot, Snapshot):
        raise HTTPException(502, job.error_message or "Collection ist fehlgeschlagen.")
    return job.snapshot


def get_job_or_404(request: Request, job_id: str) -> CollectionJob:
    job_store: CollectionJobStore = request.app.state.collection_jobs
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(404, "Unbekannte Collection-Job-Id.")
    return job
