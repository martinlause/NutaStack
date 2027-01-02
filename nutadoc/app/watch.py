"""Documentation that keeps itself up to date: scheduled collections with a history.

Off by default. It needs a folder (``configure``), and one person has to switch it on for one
Prism Central. Snapshots then stay in that folder. Passwords do not: they live in RAM, or in the
secret store of the suite if the person asked for it.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import re
import secrets as random
import shutil
import time
from contextlib import suppress
from dataclasses import asdict
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import structlog
from pydantic import BaseModel, Field

from app import __version__
from app.collectors.orchestrator import run_collection
from app.diff.compare import compare_snapshots
from app.models.report import ReportOptions
from app.models.snapshot import HistoryEntry, HistoryItem, Snapshot, SnapshotMetadata
from app.prism.client import PrismClient, PrismCredentials

log = structlog.get_logger(__name__)
SERVICE = "NutaStack Live Preview/NutaDoc"
MAX_RUNS = 400
ATTEMPTS, PAUSE = 3, timedelta(hours=1)
# How full something is changes every night. The capacity chapter shows it, the history does not.
NOISE = {"used_bytes", "free_bytes", "usage_percent", "last_sync", "last_backup_at", "refreshed_at"}


class Run(BaseModel):
    at: datetime
    status: Literal["ok", "partial", "failed"]
    message: str = ""
    file: str = ""
    clusters: int = 0
    hosts: int = 0
    vms: int = 0
    gaps: list[str] = Field(default_factory=list)  # areas that could not be read
    added: int = 0
    removed: int = 0
    changed: int = 0
    items: list[HistoryItem] = Field(default_factory=list)


class Plan(BaseModel):
    every: Literal["day", "week"] = "day"
    weekday: int = Field(default=0, ge=0, le=6)  # Monday is 0
    hour: int = Field(default=2, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    zone: str = Field(default="", max_length=80)
    offset_minutes: int = Field(default=0, ge=-900, le=900)  # used when the zone is not known here
    keep: int = Field(default=60, ge=2, le=MAX_RUNS)
    collect_vms: bool = True
    paused: bool = False

    def last_due(self, now: datetime) -> datetime:
        try:
            zone = ZoneInfo(self.zone) if self.zone else timezone(timedelta(minutes=self.offset_minutes))
        except (KeyError, ValueError, OSError):
            zone = timezone(timedelta(minutes=self.offset_minutes))
        local = now.astimezone(zone)
        due = local.replace(hour=self.hour, minute=self.minute, second=0, microsecond=0)
        if self.every == "week":
            due -= timedelta(days=(due.weekday() - self.weekday) % 7)
        if due > local:
            due -= timedelta(days=7 if self.every == "week" else 1)
        return due.astimezone(UTC)

    def next_due(self, now: datetime) -> datetime:
        step = timedelta(days=7 if self.every == "week" else 1)
        # Noon to noon survives the change to summer time.
        found = self.last_due(now + step)
        return found if found > now else self.last_due(now + step + timedelta(hours=2))


class Watch(BaseModel):
    id: str
    host: str
    username: str
    verify_ssl: bool = False
    remember: bool = False
    plan: Plan = Field(default_factory=Plan)
    metadata: SnapshotMetadata
    options: ReportOptions = Field(default_factory=ReportOptions)
    created_at: datetime
    runs: list[Run] = Field(default_factory=list)


class MemoryStore:
    def __init__(self):
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service, name):
        return self.items.get((service, name))

    def set_password(self, service, name, value):
        self.items[service, name] = value

    def delete_password(self, service, name):
        self.items.pop((service, name), None)


def _write(path: Path, data: bytes) -> None:
    """Whole file or nothing, readable only by the owner."""
    temporary = path.with_name(path.name + ".tmp")
    handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "wb") as file:
        file.write(data)
    temporary.replace(path)


def gaps(snapshot: Snapshot) -> set[str]:
    return {e.namespace for e in snapshot.collection_errors}


def step(before: Snapshot, after: Snapshot, run: Run) -> None:
    """Note what changed. What could not be read this time does not count as removed."""
    diff = compare_snapshots(before, after, extra_ignored_fields=NOISE)
    lost, returned = gaps(after) - gaps(before), gaps(before) - gaps(after)
    for entity in diff.entities:
        if (entity.status == "removed" and lost) or (entity.status == "added" and returned):
            continue
        setattr(run, entity.status, getattr(run, entity.status) + 1)
        if len(run.items) < 200:
            run.items.append(HistoryItem(kind=entity.entity_type, name=entity.label, status=entity.status, fields=[c.field for c in entity.changes][:12]))


class Watches:
    def __init__(self, *, clock=lambda: datetime.now(UTC), client=PrismClient, collect=run_collection):
        self.folder: Path | None = None
        self.persistent = False
        self._clock, self._client, self._collect = clock, client, collect
        self._store = MemoryStore()
        self._memory = MemoryStore()
        self._busy: set[str] = set()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None

    def configure(self, folder: Path, *, store=None, persistent: bool = False) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):
            folder.chmod(0o700)
        self.folder, self.persistent = folder, persistent and store is not None
        if self.persistent:
            self._store = store

    # Files -----------------------------------------------------------------------

    def _home(self, uid: str) -> Path:
        if self.folder is None or not re.fullmatch(r"[a-z0-9]{16}", uid):
            raise KeyError(uid)
        return self.folder / uid

    def get(self, uid: str) -> Watch:
        try:
            return Watch.model_validate_json((self._home(uid) / "watch.json").read_bytes())
        except (OSError, ValueError) as exc:
            raise KeyError(uid) from exc

    def list(self) -> list[Watch]:
        found = []
        for path in sorted(self.folder.iterdir()) if self.folder else []:
            try:
                found.append(self.get(path.name))
            except KeyError:
                continue
        return sorted(found, key=lambda w: w.created_at)

    def save(self, watch: Watch) -> None:
        home = self._home(watch.id)
        home.mkdir(mode=0o700, exist_ok=True)
        _write(home / "watch.json", watch.model_dump_json().encode())

    def snapshot(self, watch: Watch, file: str = "") -> Snapshot:
        known = [r.file for r in watch.runs if r.file]
        file = file or (known[-1] if known else "")
        if file not in known:
            raise KeyError(file)
        return Snapshot.model_validate_json(gzip.decompress((self._home(watch.id) / file).read_bytes()))

    def handover(self, watch: Watch) -> Snapshot | None:
        """The first state. It is never cleaned up, because the document compares with it."""
        known = [r.file for r in watch.runs if r.file]
        return self.snapshot(watch, known[0]) if len(known) > 1 else None

    def _keep(self, watch: Watch, snapshot: Snapshot, run: Run) -> None:
        run.file = run.at.strftime("%Y%m%dT%H%M%S%fZ.json.gz")
        _write(self._home(watch.id) / run.file, gzip.compress(snapshot.model_dump_json().encode(), 6))

    def _clean(self, watch: Watch) -> None:
        stored = [r for r in watch.runs if r.file]
        for run in stored[1:-(watch.plan.keep - 1)] if len(stored) > watch.plan.keep else []:
            (self._home(watch.id) / run.file).unlink(missing_ok=True)
            run.file = ""
        first = watch.runs[:1]
        watch.runs = first + watch.runs[1:][-(MAX_RUNS - 1):]

    # Logins ----------------------------------------------------------------------

    def login(self, watch: Watch) -> PrismCredentials | None:
        raw = self._memory.get_password(SERVICE, watch.id)
        if not raw and watch.remember:
            try:
                raw = self._store.get_password(SERVICE, watch.id)
            except Exception as exc:  # noqa: BLE001 -- a locked keyring must not stop the others
                log.warning("watch_login_unreadable", error=type(exc).__name__)
        return PrismCredentials(**json.loads(raw)) if raw else None

    def set_login(self, watch: Watch, login: PrismCredentials, remember: bool) -> None:
        raw = json.dumps(asdict(login))
        self._memory.set_password(SERVICE, watch.id, raw)
        watch.remember = bool(remember and self.persistent)
        if watch.remember:
            self._store.set_password(SERVICE, watch.id, raw)
        elif self.persistent:
            with suppress(Exception):
                self._store.delete_password(SERVICE, watch.id)
        watch.host, watch.username, watch.verify_ssl = login.host, login.username, login.verify_ssl
        self.save(watch)

    # Actions ---------------------------------------------------------------------

    def add(self, login: PrismCredentials, plan: Plan, snapshot: Snapshot, options: ReportOptions, remember: bool) -> Watch:
        if self.folder is None:
            raise RuntimeError("no folder")
        now = self._clock()
        watch = Watch(id=random.token_hex(8), host=login.host, username=login.username, plan=plan, metadata=snapshot.metadata, options=options, created_at=now)
        run = self._describe(snapshot, now)
        self.save(watch)
        self._keep(watch, snapshot, run)
        watch.runs.append(run)
        try:
            self.set_login(watch, login, remember)
        except Exception:
            self.remove(watch.id)
            raise
        return watch

    def remove(self, uid: str) -> None:
        home = self._home(uid)
        for store in (self._memory, self._store):
            with suppress(Exception):
                store.delete_password(SERVICE, uid)
        shutil.rmtree(home, ignore_errors=True)

    def busy(self, uid: str) -> bool:
        return uid in self._busy

    def _describe(self, snapshot: Snapshot, now: datetime) -> Run:
        missing = sorted(gaps(snapshot))
        return Run(at=now, status="partial" if missing else "ok", gaps=missing, clusters=len(snapshot.clusters),
                   hosts=sum(len(c.hosts) for c in snapshot.clusters), vms=len(snapshot.vms))

    def _before(self, watch: Watch, missing: set[str]) -> Snapshot | None:
        """The newest state that lacks nothing the new one has. Otherwise simply the newest."""
        stored = [r for r in watch.runs if r.file]
        for run in reversed(stored[-10:]):
            if set(run.gaps) <= missing:
                return self.snapshot(watch, run.file)
        return self.snapshot(watch, stored[-1].file) if stored else None

    async def run(self, uid: str) -> Run:
        """Collect once. One collection at a time, so that Prism Central is not loaded twice."""
        if uid in self._busy:
            raise RuntimeError("busy")
        self._busy.add(uid)
        try:
            async with self._lock:
                watch, now = self.get(uid), self._clock()
                snapshot, run = None, Run(at=now, status="failed")
                login = self.login(watch)
                if login is None:
                    run.message = "login"
                else:
                    client = self._client(login)
                    try:
                        session = await client.connect()
                        snapshot = await self._collect(
                            client, watch.metadata.model_copy(update={"created_at": now, "pc_version": session.pc_version, "nutadoc_version": __version__}),
                            collect_vms=watch.plan.collect_vms,
                        )
                        run = self._describe(snapshot, now)
                        if not snapshot.clusters:
                            snapshot, run.status, run.message = None, "failed", "Prism Central hat keinen Cluster geliefert."
                    except Exception as exc:  # noqa: BLE001 -- a failed night must not end the schedule
                        run = Run(at=now, status="failed", message=str(exc)[:300] or type(exc).__name__)
                        log.warning("watch_run_failed", watch=uid, error=type(exc).__name__)
                    finally:
                        await client.aclose()
                # The person may have changed or deleted the schedule in the meantime.
                watch = self.get(uid)
                if snapshot is not None:
                    await asyncio.to_thread(self._finish, watch, snapshot, run)
                watch = self.get(uid)
                watch.runs.append(run)
                self._clean(watch)
                self.save(watch)
                return run
        finally:
            self._busy.discard(uid)

    def _finish(self, watch: Watch, snapshot: Snapshot, run: Run) -> None:
        before = self._before(watch, set(run.gaps))
        if before is not None:
            snapshot.nutaflow = snapshot.nutaflow or before.nutaflow
            snapshot.free_text_blocks = snapshot.free_text_blocks or before.free_text_blocks
            step(before, snapshot, run)
        self._keep(watch, snapshot, run)

    def document(self, watch: Watch, file: str = "") -> tuple[Snapshot, Snapshot | None]:
        """Newest state with the texts and the history of today, and the state of the handover."""
        snapshot = self.snapshot(watch, file)
        made = snapshot.metadata
        snapshot.metadata = watch.metadata.model_copy(update={"created_at": made.created_at, "pc_version": made.pc_version, "nutadoc_version": made.nutadoc_version})
        chosen = next((r for r in reversed(watch.runs) if r.file and file in ("", r.file)), None)
        snapshot.history = [
            HistoryEntry(at=r.at, status=r.status, added=r.added, removed=r.removed, changed=r.changed, items=r.items[:20])
            for r in watch.runs if chosen is None or r.at <= chosen.at
        ]
        return snapshot, self.handover(watch)

    def is_due(self, watch: Watch, now: datetime) -> bool:
        if watch.plan.paused or watch.id in self._busy:
            return False
        due = watch.plan.last_due(now)
        if due <= watch.created_at:
            return False
        tries = [r for r in watch.runs if r.at >= due]
        if any(r.status != "failed" for r in tries) or len(tries) >= ATTEMPTS:
            return False
        if tries and tries[-1].message == "login":
            return self.login(watch) is not None
        return not tries or now - tries[-1].at >= PAUSE

    async def tick(self) -> None:
        for watch in await asyncio.to_thread(self.list):
            if self.is_due(watch, self._clock()):
                with suppress(KeyError, RuntimeError, OSError):
                    await self.run(watch.id)

    def start(self) -> None:
        if self.folder is not None and self._task is None:
            self._task = asyncio.get_running_loop().create_task(self._loop())

    async def _loop(self) -> None:
        # A missed night is made up for shortly after the start.
        wait = 20.0
        while True:
            await asyncio.sleep(wait)
            started = time.monotonic()
            try:
                await self.tick()
            except Exception as exc:  # noqa: BLE001
                log.warning("watch_loop", error=type(exc).__name__)
            wait = max(5.0, 30.0 - (time.monotonic() - started))

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
