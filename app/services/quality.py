"""Checks computed in code, so we do not depend on the model grading itself."""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field

from app.schemas.scope import ScopeResult
from app.services.projects import PastProject
from app.services.rfp import Segment, resolve_ref

HEADING_WORDS = 7  # a short segment with no sentence ending is a heading, not a requirement (heuristic)
MAX_REFS = 10  # an epic that cites more than this is citing everything, which proves nothing
# Provisional: tuned on only two real examples (0.54 for a good match, 0.44 for a weak one). Re-tune with real data.
STRONG, WEAK = 0.50, 0.35
CONFIDENCE_CAP = {"strong": 1.0, "weak": 0.75, "none": 0.60}
WIDE_RANGE = 1.0  # average (pessimistic - optimistic) / likely above this lowers confidence


def is_heading(segment: Segment) -> bool:
    text = segment.text.strip()
    if text.startswith("#"):  # markdown heading, however long
        return True
    return len(text.split()) <= HEADING_WORDS and not text.endswith((".", "!", "?", ":", ";"))


def clean_scope(scope: ScopeResult, segments: list[Segment]) -> tuple[ScopeResult, list[str]]:
    """Make citations meaningful: drop headings and duplicates, cap the number per item."""
    by_id = {s.id: s for s in segments}
    ids = set(by_id)
    notes: list[str] = []
    epics = []
    for epic in scope.epics:
        resolved: list[str] = []
        for ref in epic.rfp_clause_refs:
            sid = resolve_ref(ref, ids)
            if sid and sid not in resolved:
                resolved.append(sid)
        specific = [r for r in resolved if not is_heading(by_id[r])]
        dropped = len(resolved) - len(specific)
        refs = specific or resolved  # never leave an item with no citation
        if dropped and specific:
            notes.append(f"'{epic.title}': dropped {dropped} heading citation(s).")
        if len(refs) > MAX_REFS:
            notes.append(f"'{epic.title}': cited {len(refs)} segments, kept the first {MAX_REFS}.")
            refs = refs[:MAX_REFS]
        epics.append(epic.model_copy(update={"rfp_clause_refs": refs}))
    return scope.model_copy(update={"epics": epics}), notes


def evidence_strength(similar: list[tuple[PastProject, float]], kind: str) -> str:
    if kind != "semantic":
        return "unknown"  # keyword scores are on a different scale
    if not similar:
        return "none"
    top = similar[0][1]
    return "strong" if top >= STRONG else "weak" if top >= WEAK else "none"


def range_width(scope: ScopeResult) -> float:
    return statistics.mean((e.hours_pessimistic - e.hours_optimistic) / e.hours_likely for e in scope.epics)


def adjusted_confidence(scope: ScopeResult, strength: str) -> float:
    value = scope.confidence
    if strength in CONFIDENCE_CAP:
        value = min(value, CONFIDENCE_CAP[strength])
    if range_width(scope) > WIDE_RANGE:
        value -= 0.05
    return round(max(0.0, value), 2)


def snippet(segment: Segment, n: int = 140) -> str:
    return segment.text if len(segment.text) <= n else segment.text[: n - 1].rstrip() + "…"


def coverage(scope: ScopeResult, segments: list[Segment], preview: int = 8) -> dict:
    ids = {s.id for s in segments}
    cited = {resolve_ref(r, ids) for e in scope.epics for r in e.rfp_clause_refs} - {None}
    content = [s for s in segments if not is_heading(s)]
    uncited = sorted((s for s in content if s.id not in cited), key=lambda s: len(s.text), reverse=True)
    return {
        "content_segments": len(content),
        "cited_segments": len(cited),
        "uncited_preview": [{"id": s.id, "snippet": snippet(s)} for s in uncited[:preview]],
    }


def implied_engineers(hours: float, weeks: int, hours_per_week: float) -> float:
    return round(hours / (weeks * hours_per_week), 1)


@dataclass
class Analysis:
    evidence: str
    adjusted_confidence: float
    implied_engineers: float
    citations: dict[str, str]
    coverage: dict
    warnings: list[str] = field(default_factory=list)


def analyze(
    scope: ScopeResult,
    segments: list[Segment],
    similar: list[tuple[PastProject, float]],
    kind: str,
    calibrated_hours: float,
    assumed_engineers: int,
    hours_per_week: float,
) -> Analysis:
    ids = {s.id for s in segments}
    by_id = {s.id: s for s in segments}
    evidence = evidence_strength(similar, kind)
    implied = implied_engineers(calibrated_hours, scope.duration_weeks, hours_per_week)
    warnings: list[str] = []
    if evidence in ("weak", "none"):
        top = f"{similar[0][1]:.2f}" if similar else "n/a"
        warnings.append(f"Weak evidence: the closest past project has similarity {top}. Treat the estimates with care.")
    if assumed_engineers and abs(implied - assumed_engineers) / assumed_engineers > 0.5:
        warnings.append(
            f"The scope implies about {implied} full-time engineers over {scope.duration_weeks} weeks, "
            f"but pricing assumes {assumed_engineers}. Check the team size or the duration."
        )
    cited = {resolve_ref(r, ids) for e in scope.epics for r in e.rfp_clause_refs} - {None}
    return Analysis(
        evidence=evidence,
        adjusted_confidence=adjusted_confidence(scope, evidence),
        implied_engineers=implied,
        citations={sid: snippet(by_id[sid]) for sid in sorted(cited)},
        coverage=coverage(scope, segments),
        warnings=warnings,
    )
