"""Sample engineers for the retention radar (T10)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Engineer(BaseModel):
    id: str
    name: str
    level: Literal["junior", "mid", "senior"]
    monthly_gross_egp: int = Field(gt=0)
    tenure_months: int = Field(ge=0)
    months_since_raise: int = Field(ge=0)
    throughput_trend: float = Field(gt=0)  # 4-week mean / 12-week mean of merged work
    reviews_per_week: float = Field(ge=0)
    median_hours_to_first_review: int = Field(ge=0)
    after_hours_change_pct: int
    weeks_at_next_level_rubric: int = Field(ge=0)


def load_engineers(path: Path) -> list[Engineer]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Engineer(**e) for e in raw["engineers"]]
