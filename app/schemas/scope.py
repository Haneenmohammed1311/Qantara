"""The shape the AI must return when it scopes an RFP (used from T4).

The model proposes the three estimates and the evidence. Our code does the arithmetic
and rejects anything that breaks these rules.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, computed_field, model_validator


class Epic(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=10)
    rfp_clause_refs: list[str] = Field(
        min_length=1, description="Clause numbers in the RFP this item comes from, e.g. ['3.2']"
    )
    story_points: int = Field(ge=1, le=40)
    hours_optimistic: int = Field(ge=1)
    hours_likely: int = Field(ge=1)
    hours_pessimistic: int = Field(ge=1)
    similar_project_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ordered_estimates(self) -> "Epic":
        if not (self.hours_optimistic <= self.hours_likely <= self.hours_pessimistic):
            raise ValueError("hours must satisfy optimistic <= likely <= pessimistic")
        return self

    @computed_field  # PERT: (O + 4M + P) / 6, computed in code, never by the model
    @property
    def expected_hours(self) -> float:
        total = self.hours_optimistic + 4 * self.hours_likely + self.hours_pessimistic
        return round(total / 6, 1)


class ScopeResult(BaseModel):
    summary: str = Field(min_length=10)
    epics: list[Epic] = Field(min_length=1)
    assumptions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    duration_weeks: int = Field(ge=1, le=104)
    confidence: float = Field(ge=0, le=1)

    @computed_field
    @property
    def total_expected_hours(self) -> float:
        return round(sum(e.expected_hours for e in self.epics), 1)

    def needs_senior_review(self, gate: float) -> bool:
        """True when the AI is not confident enough to skip a senior check."""
        return self.confidence < gate
