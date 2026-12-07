import pytest
from pydantic import ValidationError

from app.schemas.scope import Epic, ScopeResult


def epic(**over):
    data = dict(
        title="Catalogue and search",
        description="Product catalogue with variants and bilingual search.",
        rfp_clause_refs=["3.2"],
        story_points=13,
        hours_optimistic=8,
        hours_likely=12,
        hours_pessimistic=22,
    )
    data.update(over)
    return Epic(**data)


def test_pert_hours_computed_in_code():
    # (8 + 4*12 + 22) / 6 = 13.0
    assert epic().expected_hours == 13.0


@pytest.mark.parametrize(
    "over",
    [
        dict(rfp_clause_refs=[]),  # no evidence from the RFP
        dict(story_points=41),
        dict(story_points=0),
        dict(hours_optimistic=30),  # optimistic > likely
        dict(hours_pessimistic=5),  # pessimistic < likely
    ],
)
def test_bad_epics_are_rejected(over):
    with pytest.raises(ValidationError):
        epic(**over)


def test_scope_needs_at_least_one_epic():
    with pytest.raises(ValidationError):
        ScopeResult(summary="A short summary here.", epics=[], duration_weeks=16, confidence=0.8)


def test_total_hours_and_confidence_gate():
    s = ScopeResult(
        summary="Online store for a retailer.", epics=[epic(), epic(title="Checkout flow")],
        duration_weeks=16, confidence=0.65,
    )
    assert s.total_expected_hours == 26.0
    assert s.needs_senior_review(0.70) is True
    assert s.needs_senior_review(0.60) is False


def test_confidence_out_of_range_rejected():
    with pytest.raises(ValidationError):
        ScopeResult(summary="A short summary here.", epics=[epic()], duration_weeks=16, confidence=1.4)
