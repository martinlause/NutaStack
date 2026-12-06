"""In-memory collection-job store backing the progress-polling endpoints (see
docs/phasenplan.md Phase 3: "Fortschrittsmeldung ans Frontend (SSE oder
Polling)"). Polling was chosen over SSE -- simpler to implement, test, and run
through a corporate proxy, and the plan explicitly allows either.

RAM-only like app/prism/session.py, for the same reason: no DB is a
precondition (architecture guardrail), and a job only matters for the lifetime of
one browser session's collection run anyway.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Literal

from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot

JobStatus = Literal["running", "done", "failed"]


@dataclass
class CollectionJob:
    total: int
    completed: list[str] = field(default_factory=list)
    status: JobStatus = "running"
    snapshot: Snapshot | VmwareSnapshot | None = None
    error_message: str | None = None


class CollectionJobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, CollectionJob] = {}

    def create(self, total: int) -> tuple[str, CollectionJob]:
        job_id = secrets.token_urlsafe(16)
        job = CollectionJob(total=total)
        self._jobs[job_id] = job
        return job_id, job

    def get(self, job_id: str) -> CollectionJob | None:
        return self._jobs.get(job_id)

    def __len__(self) -> int:
        return len(self._jobs)
