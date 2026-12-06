"""Shared types every Phase-3 collector uses -- see docs/phasenplan.md Phase 3:
"Pro Namespace ein Collector mit gleicher Signatur, unabhängig ausführbar und
einzeln testbar."

Each collector module exposes exactly one function:

    async def collect(client: PrismClient, *, clock: Clock = utcnow) -> <SomeResult>

`<SomeResult>` is a dataclass subclassing CollectorOutcome (always carries `errors`).
Every collector is fully self-contained -- it does its own PC-wide v4 call(s) and
reads each entity's own cluster reference field, rather than depending on another
collector's discovered cluster list. That's what makes "unabhängig ausführbar"
literally true, not just a testing convenience: clustermgmt failing outright still
lets networking/licensing/vmm report their own real data.

A collector never lets a namespace-level failure raise past `collect()` -- it
catches `PrismError` around each of its own calls and turns it into a
`CollectionError` (see Phase 3: "Ein Collector, der scheitert, blockiert nicht den
Rest"). Only something outside its control (e.g. the whole connection died) is
allowed to raise, since retrying other collectors against a dead connection
wouldn't produce anything useful either.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.models.snapshot import CollectionError

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class CollectorOutcome:
    errors: list[CollectionError] = field(default_factory=list)
