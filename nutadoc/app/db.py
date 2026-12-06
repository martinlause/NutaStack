"""Postgres connection pool for the Feature-Request-Board -- Phase 10 (see
docs/phasenplan.md: "Feature-Request-Button wie in NutaFlow, damit
Kollegen-Input zentral eingeht").

Deliberately isolated from the Collect -> Snapshot -> Render pipeline: the
architecture guardrail "Kein State in einer DB als Voraussetzung" is about
NutaDoc's core function (a snapshot must work as a plain JSON file with
nothing else running), not a ban on a DB for an unrelated bolt-on feature
that only exists in `server` mode to begin with. Same CloudNativePG pattern
NutaFlow already uses (see deploy/helm/nutadoc/templates/postgresql.yaml).

If the DB env vars are absent -- even in `server` mode, e.g. a deployment
that opted out via `nutadoc.postgresql.enabled: false` -- `open_pool()`
returns None and the feature degrades to "not available" (see
app/api/feature_requests.py) instead of crashing the app. Same defensive
pattern as the NutaFlow integration (app/api/nutaflow.py), which degrades
the same way when the X-Forwarded-User header is absent.
"""

from __future__ import annotations

import structlog
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import Settings

log = structlog.get_logger(__name__)

# gen_random_uuid() is built into core Postgres since v13 -- no pgcrypto extension
# needed (same note as NutaFlow's own DDL).
_DDL = """
CREATE TABLE IF NOT EXISTS feature_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  username text NOT NULL,
  text text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
"""


def db_configured(settings: Settings) -> bool:
    return bool(settings.feature_requests_enabled and settings.db_host)


async def open_pool(settings: Settings) -> AsyncConnectionPool | None:
    """Opens the pool and ensures the schema exists. Returns None if the feature
    isn't configured -- callers must handle that (see app/main.py's lifespan)."""
    if not db_configured(settings):
        return None

    dsn = make_conninfo(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
    )
    pool = AsyncConnectionPool(
        dsn, min_size=1, max_size=5, kwargs={"row_factory": dict_row}, open=False
    )
    await pool.open(wait=True, timeout=30)
    async with pool.connection() as conn:
        await conn.execute(_DDL)
        await conn.commit()
    log.info("feature_request_db_connected", host=settings.db_host, dbname=settings.db_name)
    return pool
