"""Store functions for the Feature-Request-Board -- one function per operation
so tests can monkeypatch them the same way tests/api/test_nutaflow_routes.py
monkeypatches app.nutaflow.client's functions, without needing a real Postgres
in the unit-test suite.

Same shared-board semantics as NutaFlow's: every authenticated user sees every
entry (avoids duplicate suggestions -- that's the point of a shared board), may
create new ones, and may only delete their own.

NutaFlow's own board (see live-source/main.py) had to disable new submissions
entirely on 2026-09-09 after being flooded with AI-generated spam ("KI-Slop-
Annahmestop") -- existing entries stayed visible/deletable, only creation was
turned off. NutaDoc's board starts fresh with creation enabled; if the same
abuse shows up here, the fix is the same one-line HTTPException NutaFlow used,
not a redesign.
"""

from __future__ import annotations

import uuid
from typing import Any, cast

from psycopg_pool import AsyncConnectionPool

from app.featurerequests.models import FeatureRequestOut

# psycopg's static Row type defaults to a plain tuple -- the pool is actually
# configured with row_factory=dict_row at runtime (see app/db.py:open_pool),
# so every row really is a dict[str, Any]; these casts just tell mypy that.
_Row = dict[str, Any]


class FeatureRequestNotFoundError(Exception):
    """Raised when a delete targets a row that doesn't exist or isn't owned by
    the requesting user -- the API layer maps both cases to a 404, same as
    NutaFlow does, to avoid leaking whether a given id exists at all."""


async def list_feature_requests(pool: AsyncConnectionPool) -> list[FeatureRequestOut]:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT id, username, text, created_at FROM feature_requests ORDER BY created_at DESC",
        )
        rows = cast(list[_Row], await cur.fetchall())
    return [FeatureRequestOut(**row) for row in rows]


async def create_feature_request(
    pool: AsyncConnectionPool, *, username: str, text: str
) -> FeatureRequestOut:
    async with pool.connection() as conn:
        cur = await conn.execute(
            """INSERT INTO feature_requests (username, text)
               VALUES (%s, %s)
               RETURNING id, username, text, created_at""",
            (username, text),
        )
        row = cast(_Row | None, await cur.fetchone())
        await conn.commit()
    assert row is not None  # RETURNING on a successful INSERT always yields exactly one row
    return FeatureRequestOut(**row)


async def delete_feature_request(
    pool: AsyncConnectionPool, *, fr_id: uuid.UUID, username: str
) -> None:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM feature_requests WHERE id=%s AND username=%s", (fr_id, username)
        )
        await conn.commit()
    if cur.rowcount == 0:
        raise FeatureRequestNotFoundError(f"feature request {fr_id} not found or not owned by you")
