from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class FeatureRequestCreate(BaseModel):
    # Max length is a light, non-invasive guard, not a moderation system -- see
    # app/featurerequests/store.py's module docstring for why NutaFlow's own
    # board eventually had to disable new submissions entirely (spam), which
    # this alone would not have prevented either.
    text: str = Field(min_length=1, max_length=2000)


class FeatureRequestOut(BaseModel):
    id: uuid.UUID
    username: str
    text: str
    created_at: datetime
