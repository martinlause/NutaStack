"""Runtime configuration. One codebase, two operating modes, switched purely via
environment variables -- see the architecture guardrails in docs/phasenplan.md.

No mode-specific code should ever branch on `if standalone: ... elif server: ...` deep in
business logic -- branch once, here, into feature flags (`auth_enabled`, `storage_enabled`),
and let the rest of the app read those flags instead of the raw mode.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Mode(StrEnum):
    STANDALONE = "standalone"  # single binary/container, no auth, no persistence -- the default
    SERVER = "server"  # deployment with OIDC against your own IdP, optional snapshot storage


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NUTADOC_", env_file=".env", extra="ignore")

    mode: Mode = Mode.STANDALONE
    host: str = "127.0.0.1"
    port: int = 8080
    open_browser: bool = True

    # Feature flags -- default from `mode` (see _apply_mode_defaults below) but always
    # independently overridable, e.g. to run `server` mode locally without real OIDC.
    auth_enabled: bool | None = None
    storage_enabled: bool | None = None

    # Signs the Prism-connection session cookie (see app/prism/session.py). Empty by
    # default like NutaSwap's own session_secret_key -- fine for standalone
    # (single local user, process restart wipes the RAM-only credential store
    # anyway). A `server`-mode deployment with more than one replica MUST set this
    # via env so all replicas verify the same cookie.
    session_secret_key: str = ""
    prism_session_ttl_seconds: int = 1800

    # Folder for scheduled collections (app/watch.py). Empty: the feature is switched off and
    # nothing about a customer is ever written to disk.
    watch_dir: str = ""

    # Optional company/team byline shown on the Word export's cover page and footer
    # (see app/renderers/word.py). Empty by default -- a stock NutaDoc build (the
    # public single-binary included) never names any company on its own. A deployer
    # who wants their own name on generated documents sets this via env, e.g. in
    # their own Helm values, not by editing this source.
    document_byline: str = ""

    # Phase 3b: NutaFlow's in-cluster ClusterIP service, including its own ingress
    # path prefix (its own APIRouter is mounted under this same prefix, e.g.
    # "/nutaflow/api/..."). Only ever reachable from inside the cluster -- the
    # NutaFlow integration is unavailable in standalone by construction, not by
    # a mode check here (see app/api/nutaflow.py: it requires an X-Forwarded-User
    # header that only exists behind the shared server-mode ingress anyway).
    nutaflow_internal_url: str = "http://127.0.0.1:8080/nutaflow"

    # Phase 10: Feature-Request-Board, same pattern as NutaFlow's (see
    # docs/phasenplan.md Phase 10). This is a deliberate, isolated exception to
    # "Kein State in einer DB als Voraussetzung" -- that guardrail is about the
    # Collect/Snapshot/Render pipeline (a snapshot must work as a plain JSON file
    # with nothing else running), not a ban on a DB for an unrelated bolt-on
    # feature. `feature_requests_enabled` defaults from `mode` like the other
    # flags, but if the DB env vars are absent even in `server` mode the feature
    # degrades to "not available" (see app/db.py:db_configured) instead of
    # crashing the app -- same defensive pattern as the NutaFlow integration.
    feature_requests_enabled: bool | None = None
    db_host: str = ""
    db_port: str = "5432"
    db_name: str = ""
    db_user: str = ""
    db_password: str = ""

    # The external path NutaDoc is mounted under behind the shared ingress, e.g.
    # "/nutadoc" (see deploy/helm/nutadoc/templates/middleware.yaml's stripPrefix).
    # Empty for standalone (mounted at the domain root, no proxy involved).
    #
    # stripPrefix only rewrites INBOUND requests before they reach this app --
    # it does nothing about the HTML this app sends back. A leading-slash
    # reference like href="/static/style.css" is resolved by the *browser*
    # against the domain root, not against "/nutadoc/", so it silently missed
    # the ingress rule entirely once deployed behind a shared host with other
    # tools at other prefixes (found live: NutaDoc rendered with no CSS and no
    # Alpine.js at all through the real ingress, despite both loading fine
    # against the pod directly). Fixed by rendering every one of NutaDoc's own
    # static/script tags as a path *relative* to a single explicit
    # `<base href="{mount_prefix}/">` in index.html's <head> instead of
    # leading-slash paths -- see app/templates/index.html and app/static/app.js
    # (its own fetch() calls are relative for the same reason). Links to
    # *sibling* tools (the NutaStack switcher) stay absolute on purpose --
    # those intentionally point elsewhere on the shared host, not within this
    # app's own mount point.
    mount_prefix: str = ""

    # Download bundles can trail the web app release while cross-platform
    # renderer binaries are being built. Keep the UI links pinned to the bundle
    # version actually baked into the image.
    downloads_version: str = ""

    @model_validator(mode="after")
    def _apply_mode_defaults(self) -> Settings:
        # Only `server` mode has a real user/AD to authenticate against or a reason to persist
        # snapshots server-side -- standalone is single-user, file-in/file-out by design
        # (see architecture guardrails: "Kein State in einer DB als Voraussetzung").
        if self.auth_enabled is None:
            self.auth_enabled = self.mode == Mode.SERVER
        if self.storage_enabled is None:
            self.storage_enabled = self.mode == Mode.SERVER
        if self.feature_requests_enabled is None:
            self.feature_requests_enabled = self.mode == Mode.SERVER
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
