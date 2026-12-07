import json

import pytest

from app.schemas.scope import ScopeResult
from app.services.projects import load_projects
from app.services.quality import (
    MAX_REFS, adjusted_confidence, analyze, clean_scope, coverage, evidence_strength,
    implied_engineers, is_heading, range_width,
)
from app.services.rfp import load_rfp, segment_rfp
from tests.conftest import DATA

RFP = load_rfp("rfp_1", DATA)
SEGS = segment_rfp(RFP)
GOOD = ScopeResult.model_validate_json((DATA / "cache" / "scope_rfp_1.json").read_text(encoding="utf-8"))
P = {p.id: p for p in load_projects(DATA / "past_projects.json")}


def with_refs(refs):
    d = json.loads(GOOD.model_dump_json())
    d["epics"][0]["rfp_clause_refs"] = refs
    return ScopeResult.model_validate(d)


def test_headings_are_detected():
    by_id = {s.id: s for s in SEGS}
    assert is_heading(by_id["3"])  # "3. Catalogue and Search"
    assert not is_heading(by_id["3.2"])


def test_short_requirements_with_a_full_stop_are_not_headings():
    by_id = {s.id: s for s in SEGS}
    assert not is_heading(by_id["7.4"])  # "7.4 Target availability of 99.5 percent."
    assert is_heading(segment_rfp("## 11.0 Minimum Security Requirements for Cloud-based Providers (Including SaaS)")[0])


def test_clean_scope_drops_heading_citations():
    cleaned, notes = clean_scope(with_refs(["3", "3.1", "3.2"]), SEGS)
    assert cleaned.epics[0].rfp_clause_refs == ["3.1", "3.2"]
    assert "dropped 1 heading" in notes[0]


def test_clean_scope_resolves_and_deduplicates():
    cleaned, _ = clean_scope(with_refs(["[3.1]", "3.1", "clause 3.2"]), SEGS)
    assert cleaned.epics[0].rfp_clause_refs == ["3.1", "3.2"]


def test_clean_scope_never_leaves_an_item_without_citations():
    cleaned, _ = clean_scope(with_refs(["3"]), SEGS)  # only a heading was cited
    assert cleaned.epics[0].rfp_clause_refs == ["3"]


def test_clean_scope_caps_the_number_of_citations():
    many = [s.id for s in SEGS if not is_heading(s)][: MAX_REFS + 5]
    cleaned, notes = clean_scope(with_refs(many), SEGS)
    assert len(cleaned.epics[0].rfp_clause_refs) == MAX_REFS
    assert "kept the first" in notes[0]


@pytest.mark.parametrize(
    "score,kind,expected",
    [(0.54, "semantic", "strong"), (0.44, "semantic", "weak"), (0.20, "semantic", "none"), (0.17, "keyword", "unknown")],
)
def test_evidence_strength(score, kind, expected):
    assert evidence_strength([(P["P01"], score)], kind) == expected


def test_no_matches_means_no_evidence():
    assert evidence_strength([], "semantic") == "none"


def test_weak_evidence_caps_the_models_confidence():
    assert GOOD.confidence == 0.78
    assert adjusted_confidence(GOOD, "strong") == 0.78
    assert adjusted_confidence(GOOD, "weak") == 0.75
    assert adjusted_confidence(GOOD, "none") == 0.60


def test_wide_ranges_lower_confidence():
    d = json.loads(GOOD.model_dump_json())
    for e in d["epics"]:
        e["hours_optimistic"], e["hours_likely"], e["hours_pessimistic"] = 10, 100, 300
    wide = ScopeResult.model_validate(d)
    assert range_width(wide) > 1.0
    assert adjusted_confidence(wide, "strong") == 0.73


def test_coverage_counts_and_lists_uncited_segments():
    cov = coverage(GOOD, SEGS)
    assert 0 < cov["cited_segments"] <= cov["content_segments"]
    assert all(set(u) == {"id", "snippet"} for u in cov["uncited_preview"])


def test_implied_engineers():
    assert implied_engineers(1134.6, 16, 40) == 1.8


def test_team_size_mismatch_is_flagged():
    a = analyze(GOOD, SEGS, [(P["P01"], 0.54)], "semantic", 1134.6, assumed_engineers=4, hours_per_week=40)
    assert any("full-time engineers" in w for w in a.warnings)
    ok = analyze(GOOD, SEGS, [(P["P01"], 0.54)], "semantic", 2500.0, assumed_engineers=4, hours_per_week=40)
    assert not any("full-time engineers" in w for w in ok.warnings)


def test_citations_show_text_for_every_cited_id():
    a = analyze(GOOD, SEGS, [(P["P01"], 0.54)], "semantic", 1000.0, 4, 40)
    assert a.citations["3.2"].startswith("3.2 Shoppers can search")
