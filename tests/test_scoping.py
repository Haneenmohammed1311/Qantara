import json

import pytest

from app.services.llm import LLMError
from app.services.projects import load_projects
from app.services.retrieval import KeywordRetriever
from app.services.rfp import load_rfp, segment_rfp
from app.services.scoping import MAX_ATTEMPTS, ScopingError, load_cached_scope, scope_rfp
from tests.conftest import DATA
from tests.fakes import FakeLLM

PROJECTS = load_projects(DATA / "past_projects.json")
RETRIEVER = KeywordRetriever(PROJECTS)
RFP = load_rfp("rfp_1", DATA)
GOOD = (DATA / "cache" / "scope_rfp_1.json").read_text(encoding="utf-8")


def bad_clause():
    d = json.loads(GOOD)
    d["epics"][0]["rfp_clause_refs"] = ["9.9"]
    return json.dumps(d)


def test_valid_answer_passes_first_time():
    llm = FakeLLM([GOOD])
    out = scope_rfp(RFP, llm, PROJECTS, RETRIEVER)
    assert out.attempts == 1 and len(out.scope.epics) == 8


def test_prompt_contains_rfp_segments_and_evidence():
    llm = FakeLLM([GOOD])
    scope_rfp(RFP, llm, PROJECTS, RETRIEVER)
    prompt = llm.prompts[0]
    assert "[3.2]" in prompt  # segments are shown with their ids
    assert "Al Noor Home Goods" in prompt and "P01" in prompt


def test_invented_clause_triggers_retry_with_the_error():
    llm = FakeLLM([bad_clause(), GOOD])
    out = scope_rfp(RFP, llm, PROJECTS, RETRIEVER)
    assert out.attempts == 2
    assert "rejected" in llm.prompts[1] and "9.9" in llm.prompts[1]


def test_broken_json_triggers_retry():
    out = scope_rfp(RFP, FakeLLM(["not json at all", GOOD]), PROJECTS, RETRIEVER)
    assert out.attempts == 2


def test_unknown_or_hidden_project_id_is_rejected():
    d = json.loads(GOOD)
    d["epics"][0]["similar_project_ids"] = ["P03"]  # a test-split project the model must not see
    llm = FakeLLM([json.dumps(d), GOOD])
    assert scope_rfp(RFP, llm, PROJECTS, RETRIEVER).attempts == 2


def test_gives_up_after_max_attempts():
    llm = FakeLLM([bad_clause()] * MAX_ATTEMPTS)
    with pytest.raises(ScopingError):
        scope_rfp(RFP, llm, PROJECTS, RETRIEVER)
    assert len(llm.prompts) == MAX_ATTEMPTS


def test_model_errors_propagate():
    with pytest.raises(LLMError):
        scope_rfp(RFP, FakeLLM([LLMError("down")]), PROJECTS, RETRIEVER)


@pytest.mark.parametrize("rfp_id", ["rfp_1", "rfp_2", "rfp_real_challengegov"])
def test_saved_fallback_scopes_are_valid_against_their_rfp(rfp_id):
    """The hand-written fallbacks must pass the same checks as live model output."""
    text = load_rfp(rfp_id, DATA)
    raw = (DATA / "cache" / f"scope_{rfp_id}.json").read_text(encoding="utf-8")
    out = scope_rfp(text, FakeLLM([raw]), PROJECTS, RETRIEVER)
    assert out.attempts == 1


def test_scope_is_cleaned_after_validation():
    """The real saved scope cites headings like '3.1' in every item. They are removed."""
    text = load_rfp("rfp_real_challengegov", DATA)
    raw = (DATA / "cache" / "scope_rfp_real_challengegov.json").read_text(encoding="utf-8")
    out = scope_rfp(text, FakeLLM([raw]), PROJECTS, RETRIEVER)
    assert out.notes
    for epic in out.scope.epics:
        assert "3.1" not in epic.rfp_clause_refs and len(epic.rfp_clause_refs) <= 10


def test_missing_cache_returns_none():
    assert load_cached_scope("nope", DATA / "cache") == (None, None)
    assert load_cached_scope(None, DATA / "cache") == (None, None)


def test_saved_scope_with_matching_fingerprint_is_trusted():
    scope, warning = load_cached_scope("rfp_1", DATA / "cache", segment_rfp(RFP))
    assert scope is not None and warning is None


def test_saved_scope_is_rejected_when_the_rfp_changed():
    scope, warning = load_cached_scope("rfp_1", DATA / "cache", segment_rfp(RFP + "\n\n12. A new clause was added."))
    assert scope is None and "out of date" in warning


def test_saved_scope_without_fingerprint_is_used_with_a_warning(tmp_path):
    data = json.loads(GOOD)
    data.pop("_segmentation", None)
    (tmp_path / "scope_x.json").write_text(json.dumps(data), encoding="utf-8")
    scope, warning = load_cached_scope("x", tmp_path, segment_rfp(RFP))
    assert scope is not None and "no fingerprint" in warning


def test_real_rfq_prompt_has_ids_and_a_reasonable_size():
    text = load_rfp("rfp_real_challengegov", DATA)
    llm = FakeLLM(["{}", "{}"])
    with pytest.raises(ScopingError):
        scope_rfp(text, llm, PROJECTS, RETRIEVER)
    prompt = llm.prompts[0]
    assert "[3.1]" in prompt and "[3.2]" in prompt
    assert len(prompt) < 120_000  # fits comfortably in one model request
