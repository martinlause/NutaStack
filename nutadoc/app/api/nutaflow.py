"""NutaFlow-Integration endpoints -- Phase 3b (see docs/phasenplan.md).

Stateless, like the textblocks endpoints: no server-side snapshot storage exists,
so the browser fetches a project's data here and merges it into its own held
snapshot (same pattern as Phase 5's Textbausteine).

Available only when the incoming request carries an X-Forwarded-User header --
set by the shared Traefik forwardauth middleware in `server`-mode deployments,
absent everywhere else (standalone, or a `server` instance not behind that
ingress). No mode check here on purpose: the header's presence IS the check.
"""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, HTTPException, Request

from app.collectors.base import utcnow
from app.models.snapshot import NutaFlowData, SourceInfo
from app.nutaflow.client import (
    NutaFlowProjectSummary,
    _map_project_data,
    get_project_data,
    list_projects,
)
from app.nutaflow.errors import (
    NutaFlowAuthError,
    NutaFlowError,
    NutaFlowNetworkError,
    NutaFlowNotFoundError,
    NutaFlowResponseError,
)
from app.nutaflow.flow import map_flow

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/nutaflow", tags=["nutaflow"])

_FORWARDED_USER_HEADER = "x-forwarded-user"


def _map_error(exc: NutaFlowError) -> HTTPException:
    if isinstance(exc, NutaFlowAuthError):
        return HTTPException(status_code=401, detail=str(exc))
    if isinstance(exc, NutaFlowNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, NutaFlowResponseError):
        return HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, NutaFlowNetworkError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))  # pragma: no cover -- exhaustive above


def _require_forwarded_user(request: Request) -> str:
    user = request.headers.get(_FORWARDED_USER_HEADER)
    if not user:
        raise HTTPException(
            status_code=403,
            detail=(
                "NutaFlow-Integration ist nur im server-Modus hinter SSO verfügbar "
                "(X-Forwarded-User fehlt)."
            ),
        )
    return user


@router.get("/available")
async def nutaflow_available(request: Request) -> dict[str, bool]:
    """Lets the frontend decide whether to show the NutaFlow section at all,
    instead of showing it and always failing in standalone."""
    return {"available": bool(request.headers.get(_FORWARDED_USER_HEADER))}


@router.get("/projects", response_model=list[NutaFlowProjectSummary])
async def get_nutaflow_projects(request: Request) -> list[NutaFlowProjectSummary]:
    user = _require_forwarded_user(request)
    settings = request.app.state.settings
    try:
        return await list_projects(settings.nutaflow_internal_url, user)
    except NutaFlowError as exc:
        log.warning("nutaflow_list_projects_failed", error=str(exc))
        raise _map_error(exc) from exc


@router.get("/projects/{project_id}", response_model=NutaFlowData)
async def get_nutaflow_project(project_id: str, request: Request) -> NutaFlowData:
    user = _require_forwarded_user(request)
    settings = request.app.state.settings
    try:
        return await get_project_data(settings.nutaflow_internal_url, project_id, user)
    except NutaFlowError as exc:
        log.warning("nutaflow_get_project_failed", project_id=project_id, error=str(exc))
        raise _map_error(exc) from exc


@router.post("/import")
async def import_nutaflow(payload: dict[str, Any]) -> dict[str, Any]:
    """Offline import uses only allowlisted fields; no raw project is persisted."""
    envelope = payload.get("nutaflowFlowExport")
    if isinstance(envelope, dict):
        try:
            data = NutaFlowData(
                source=SourceInfo(
                    namespace="nutaflow", api_version="flow-export", collected_at=utcnow()
                ),
                project_id="",
                project_name="Flow-Import",
                **map_flow(envelope, {}),
            )
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(422, "Die Flow-Datei hat ein ungültiges Datenformat.") from None
        if data.flow_unrecognized_count:
            data.warnings.append("Nicht vollständig interpretierte Flow-Regeln fachlich prüfen.")
        return {"kind": "flow", "data": data}
    project = payload if isinstance(payload.get("data"), dict) else {"data": payload}
    raw = project["data"]
    if raw.get("app") != "NutaFlow" and not any(
        k in raw for k in ("firewallMatrixRows", "flowDiscoveryParsed", "flowDiscoveryRaw")
    ):
        raise HTTPException(422, "Bitte einen NutaFlow-Projekt- oder Flow-Export auswählen.")
    try:
        data = _map_project_data(project, clock=utcnow)
    except (ValueError, TypeError, NutaFlowError):
        raise HTTPException(422, "Die NutaFlow-Datei hat ein ungültiges Datenformat.") from None
    return {"kind": "project", "data": data}
