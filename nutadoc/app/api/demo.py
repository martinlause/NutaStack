"""The built-in example documentation. It contains invented data only and reaches no other system."""

from __future__ import annotations

from fastapi import APIRouter

from app.demo import Platform, load

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/{platform}")
def read_demo(platform: Platform) -> dict:
    snapshot, baseline = load(platform)
    return {"snapshot": snapshot.model_dump(mode="json"), "baseline": baseline.model_dump(mode="json")}
