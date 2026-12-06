"""Feature-Request-Board endpoints -- Phase 10 (see docs/phasenplan.md:
"Feature-Request-Button wie in NutaFlow, damit Kollegen-Input zentral
eingeht").

Same availability pattern as app/api/nutaflow.py: no mode check here on
purpose. Two independent things must both be true for the board to work --
an X-Forwarded-User header (only present behind the shared server-mode
ingress) AND a configured DB pool (app.state.db_pool, see app/db.py) -- and
the /available endpoint reports the combination so the frontend can hide the
button entirely instead of showing it and always failing in standalone
or in a server deployment that opted out of the DB.
"""

from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, HTTPException, Request
from psycopg_pool import AsyncConnectionPool

from app.featurerequests.models import FeatureRequestCreate, FeatureRequestOut
from app.featurerequests.store import (
    FeatureRequestNotFoundError,
    create_feature_request,
    delete_feature_request,
    list_feature_requests,
)

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/feature-requests", tags=["feature-requests"])

_FORWARDED_USER_HEADER = "x-forwarded-user"


def _require_forwarded_user(request: Request) -> str:
    user = request.headers.get(_FORWARDED_USER_HEADER)
    if not user:
        raise HTTPException(
            status_code=403,
            detail=(
                "Feature-Request-Board ist nur im server-Modus hinter SSO verfügbar "
                "(X-Forwarded-User fehlt)."
            ),
        )
    return user


def _require_pool(request: Request) -> AsyncConnectionPool:
    pool = request.app.state.db_pool
    if pool is None:
        raise HTTPException(
            status_code=503,
            detail="Feature-Request-Board ist auf dieser Instanz nicht konfiguriert (keine DB).",
        )
    return pool


@router.get("/available")
async def feature_requests_available(request: Request) -> dict[str, bool | str | None]:
    """Lets the frontend decide whether to show the board button at all, and
    who "you" are for it -- the frontend needs this to only offer a delete
    button on the current user's own entries (same as NutaFlow's board)."""
    user = request.headers.get(_FORWARDED_USER_HEADER)
    has_pool = request.app.state.db_pool is not None
    available = bool(user) and has_pool
    return {"available": available, "username": user if available else None}


@router.get("", response_model=list[FeatureRequestOut])
async def get_feature_requests(request: Request) -> list[FeatureRequestOut]:
    _require_forwarded_user(request)
    pool = _require_pool(request)
    return await list_feature_requests(pool)


@router.post("", response_model=FeatureRequestOut, status_code=201)
async def post_feature_request(
    body: FeatureRequestCreate, request: Request
) -> FeatureRequestOut:
    user = _require_forwarded_user(request)
    pool = _require_pool(request)
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="text darf nicht leer sein")
    return await create_feature_request(pool, username=user, text=text)


@router.delete("/{fr_id}", status_code=204)
async def remove_feature_request(fr_id: uuid.UUID, request: Request) -> None:
    user = _require_forwarded_user(request)
    pool = _require_pool(request)
    try:
        await delete_feature_request(pool, fr_id=fr_id, username=user)
    except FeatureRequestNotFoundError as exc:
        log.warning("feature_request_delete_failed", fr_id=str(fr_id), error=str(exc))
        raise HTTPException(status_code=404, detail=str(exc)) from exc
