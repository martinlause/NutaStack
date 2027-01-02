"""Prism Central connection endpoints -- Phase 1 (see docs/phasenplan.md).

Credentials are accepted once via POST /connect, used to open a PrismClient, and
then never touched again by this module -- only the resulting session id (in a
signed cookie via Starlette's SessionMiddleware) identifies the connection on
later requests. See app.prism.session for the RAM-only, TTL-based store behind it.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.prism.client import PrismClient, PrismCredentials
from app.prism.errors import (
    PrismAuthError,
    PrismError,
    PrismNetworkError,
    PrismNotFoundError,
    PrismPermissionError,
    PrismResponseError,
)
from app.prism.session import SESSION_COOKIE_KEY, PrismSessionStore

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/prism", tags=["prism"])
SESSION_HEADER = "X-NutaDoc-Session"


def session_id_from_request(request: Request) -> str | None:
    """Resolve browser-cookie sessions and file:// standalone sessions alike."""
    return request.headers.get(SESSION_HEADER) or request.session.get(SESSION_COOKIE_KEY)


class PrismConnectRequest(BaseModel):
    host: str
    username: str
    password: str
    verify_ssl: bool = False
    cvm_cli_username: str | None = None
    cvm_cli_password: str | None = None
    ndb_host: str | None = None
    ndb_username: str | None = None
    ndb_password: str | None = None


class PrismClusterSummary(BaseModel):
    uuid: str
    name: str
    aos_version: str | None = None


class PrismConnectResponse(BaseModel):
    pc_version: str
    clusters: list[PrismClusterSummary]


def _map_error(exc: PrismError) -> HTTPException:
    if isinstance(exc, PrismAuthError):
        return HTTPException(status_code=401, detail=str(exc))
    if isinstance(exc, PrismPermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, PrismNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PrismResponseError):
        return HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, PrismNetworkError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))  # pragma: no cover -- exhaustive above


def _response(pc_version: str, clusters: list[dict]) -> PrismConnectResponse:
    return PrismConnectResponse(
        pc_version=pc_version,
        clusters=[PrismClusterSummary(**c) for c in clusters],
    )


@router.post("/connect")
async def connect(
    body: PrismConnectRequest, request: Request, response: Response
) -> PrismConnectResponse:
    store: PrismSessionStore = request.app.state.prism_sessions

    # A stale session from an earlier connect attempt on this browser session must
    # be closed first, so we never leak an open httpx client + old credentials.
    existing_id = request.session.get(SESSION_COOKIE_KEY)
    if existing_id:
        await store.remove(existing_id)
        request.session.pop(SESSION_COOKIE_KEY, None)

    credentials = PrismCredentials(
        host=body.host,
        username=body.username,
        password=body.password,
        verify_ssl=body.verify_ssl,
        cvm_cli_username=body.cvm_cli_username,
        cvm_cli_password=body.cvm_cli_password,
        ndb_host=body.ndb_host,
        ndb_username=body.ndb_username,
        ndb_password=body.ndb_password,
    )
    client = PrismClient(credentials)
    try:
        session = await client.connect()
    except PrismError as exc:
        await client.aclose()
        log.warning("prism_connect_failed", host=body.host, error=str(exc))
        raise _map_error(exc) from exc

    session_id = store.create(client, session.pc_version, session.clusters)
    request.session[SESSION_COOKIE_KEY] = session_id
    response.headers[SESSION_HEADER] = session_id
    log.info(
        "prism_connect_ok",
        host=session.used_host,
        pc_version=session.pc_version,
        cluster_count=len(session.clusters),
    )
    return _response(session.pc_version, session.clusters)


@router.get("/status")
async def status(request: Request) -> PrismConnectResponse | None:
    store: PrismSessionStore = request.app.state.prism_sessions
    session_id = session_id_from_request(request)
    entry = store.get(session_id) if session_id else None
    if entry is None:
        return None
    return _response(entry.pc_version, entry.clusters)


@router.post("/disconnect")
async def disconnect(request: Request) -> dict[str, str]:
    store: PrismSessionStore = request.app.state.prism_sessions
    session_id = session_id_from_request(request)
    request.session.pop(SESSION_COOKIE_KEY, None)
    if session_id:
        await store.remove(session_id)
    return {"status": "disconnected"}
