"""Turn an RFP into a validated scope. The model proposes, our code checks.

Flow: find clauses -> find similar past projects -> ask the model -> validate -> retry once.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app.schemas.scope import ScopeResult
from app.services.llm import LLMClient
from app.services.projects import PastProject
from app.services.quality import clean_scope
from app.services.retrieval import Retriever
from app.services.rfp import Segment, render_segments, resolve_ref, segment_rfp, segmentation_fingerprint

MAX_ATTEMPTS = 2  # first try + one retry with the error message

SYSTEM = """You are a careful senior software estimator at an Egyptian software house.
You read a client's RFP and break it into delivery items (epics) with hour estimates.

Rules:
1. Use ONLY requirements that appear in the RFP. Never invent requirements.
2. Every epic must list the ids of the RFP segments it comes from. Segment ids are the labels in
   square brackets, for example [3.2] or [S5]. Cite only ids that appear in the RFP text.
   Ignore administrative parts (how to submit, invoicing, evaluation, legal terms) and scope only
   the software work the client wants delivered.
3. Give three whole-hour estimates per epic: optimistic <= likely <= pessimistic.
4. Use the similar past projects as evidence. Reference them by id in similar_project_ids, and
   compare their actual hours with their estimated hours when you estimate.
5. Put things the RFP leaves unclear in assumptions, and delivery dangers in risks.
6. Set confidence between 0 and 1. Lower it when the RFP is vague or the evidence is weak.
7. Return JSON only, matching the schema."""


class ScopingError(Exception):
    """The model never produced a valid scope."""


@dataclass
class ScopingOutcome:
    scope: ScopeResult
    similar: list[tuple[PastProject, float]]
    attempts: int
    notes: list[str] = field(default_factory=list)


def build_prompt(segments: list[Segment], similar: list[tuple[PastProject, float]]) -> str:
    if similar:
        evidence = "\n".join(
            f"- {p.id}: {p.title}. {p.summary} Estimated {p.estimated_hours} h, actual {p.actual_hours} h."
            for p, _ in similar
        )
    else:
        evidence = "- No similar past projects were found."
    return (
        f"Similar past projects:\n{evidence}\n\n"
        f"RFP, one segment per line, each starting with its id in square brackets:\n<<<\n{render_segments(segments)}\n>>>"
    )


def validate_scope(raw_json: str, segment_ids: set[str], known_project_ids: set[str]) -> ScopeResult:
    """Schema check first, then checks the schema cannot express. Raises ValueError on any problem."""
    scope = ScopeResult.model_validate_json(raw_json)  # ValidationError is a ValueError
    problems: list[str] = []
    for epic in scope.epics:
        for ref in epic.rfp_clause_refs:
            if resolve_ref(ref, segment_ids) is None:
                problems.append(f"epic '{epic.title}' cites segment '{ref}' which is not in the RFP")
        for pid in epic.similar_project_ids:
            if pid not in known_project_ids:
                problems.append(f"epic '{epic.title}' cites unknown project '{pid}'")
    if problems:
        raise ValueError("; ".join(problems))
    return scope


def scope_rfp(
    rfp_text: str, llm: LLMClient, projects: list[PastProject], retriever: Retriever
) -> ScopingOutcome:
    segments = segment_rfp(rfp_text)
    segment_ids = {s.id for s in segments}
    similar = retriever.search(rfp_text)
    known_ids = {p.id for p in projects if p.split == "train"}
    prompt = build_prompt(segments, similar)
    schema = ScopeResult.model_json_schema(mode="validation")  # input shape only, no computed fields

    last_error: str | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        user_prompt = prompt
        if last_error:
            user_prompt += f"\n\nYour previous answer was rejected because: {last_error}\nReturn corrected JSON only."
        raw = llm.generate_json(SYSTEM, user_prompt, schema)  # LLMError propagates to the caller
        try:
            scope = validate_scope(raw, segment_ids, known_ids)
        except ValueError as exc:
            last_error = str(exc)[:600]
            continue
        scope, notes = clean_scope(scope, segments)
        return ScopingOutcome(scope=scope, similar=similar, attempts=attempt, notes=notes)
    raise ScopingError(f"No valid scope after {MAX_ATTEMPTS} attempts: {last_error}")


def load_cached_scope(
    rfp_id: str | None, cache_dir: Path, segments: list[Segment] | None = None
) -> tuple[ScopeResult | None, str | None]:
    """Return (scope, warning). A saved scope is only trusted if the RFP was cut the same way when it
    was saved, because its citations are segment ids."""
    if not rfp_id:
        return None, None
    path = cache_dir / f"scope_{rfp_id}.json"
    if not path.is_file():
        return None, None
    data = json.loads(path.read_text(encoding="utf-8"))
    scope = ScopeResult.model_validate(data)
    if segments is None:
        return scope, None
    saved = data.get("_segmentation")
    if saved is None:
        return scope, ("The saved scope has no fingerprint, so I cannot confirm it matches the current RFP text. "
                       "Re-save it with try_scope --save.")
    if saved != segmentation_fingerprint(segments):
        return None, ("The saved scope is out of date because the RFP text or the way it is cut has changed. "
                      "Re-save it with try_scope --save.")
    return scope, None
