"""Past projects: finding similar ones (evidence) and measuring how we usually under-estimate."""
from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "will", "can", "all", "any",
    "must", "should", "each", "has", "have", "per", "not", "out", "its", "their", "into",
    "than", "one", "two", "three", "also", "such", "when", "within", "which", "who", "they",
}


class PastProject(BaseModel):
    id: str
    split: Literal["train", "test"]
    title: str
    summary: str
    tech_tags: list[str]
    story_points: int
    estimated_hours: int
    actual_hours: int
    contract_usd: int


def load_projects(path: Path) -> list[PastProject]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [PastProject(**p) for p in raw["projects"]]


def tokens(text: str) -> set[str]:
    return {t for t in TOKEN.findall(text.lower()) if len(t) > 2 and t not in STOPWORDS}


def similarity(rfp_tokens: set[str], project: PastProject) -> float:
    """Cosine similarity between two word sets: shared words / sqrt(size_a * size_b)."""
    p_tokens = tokens(" ".join([project.title, project.summary, " ".join(project.tech_tags)]))
    if not rfp_tokens or not p_tokens:
        return 0.0
    return len(rfp_tokens & p_tokens) / math.sqrt(len(rfp_tokens) * len(p_tokens))


def retrieve_similar(
    rfp_text: str, projects: list[PastProject], k: int = 3
) -> list[tuple[PastProject, float]]:
    """Top-k most similar TRAIN projects. Test projects are hidden so the accuracy check stays honest."""
    rfp_tokens = tokens(rfp_text)
    scored = [(p, similarity(rfp_tokens, p)) for p in projects if p.split == "train"]
    scored = [(p, s) for p, s in scored if s > 0]
    scored.sort(key=lambda ps: ps[1], reverse=True)
    return scored[:k]


def calibration_factor(projects: list[PastProject]) -> float:
    """Median of actual/estimated hours on train projects. 1.22 means we usually run 22% over."""
    ratios = [p.actual_hours / p.estimated_hours for p in projects if p.split == "train"]
    return round(statistics.median(ratios), 3) if ratios else 1.0
