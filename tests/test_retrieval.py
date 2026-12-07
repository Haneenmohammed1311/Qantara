import chromadb
import pytest

from app.services import retrieval
from app.services.retrieval import ChromaRetriever, KeywordRetriever, chunk_rfp, make_retriever
from app.services.rfp import load_rfp
from tests.conftest import DATA
from tests.fakes import HashEmbedding


@pytest.fixture
def chroma(tmp_path, projects):
    return ChromaRetriever(projects, tmp_path / "chroma", HashEmbedding())


def ids(retriever, rfp):
    return [p.id for p, _ in retriever.search(load_rfp(rfp, DATA))]


def test_chroma_finds_the_store_project_for_the_store_rfp(chroma):
    assert "P01" in ids(chroma, "rfp_1")


def test_chroma_finds_the_delivery_project_for_the_dispatch_rfp(chroma):
    assert "P05" in ids(chroma, "rfp_2")


def test_test_projects_are_not_indexed(chroma):
    assert chroma._collection.count() == 9
    for rfp in ("rfp_1", "rfp_2"):
        assert not {"P03", "P06", "P10"} & set(ids(chroma, rfp))


def test_scores_are_similarities_between_0_and_1(chroma):
    for _, score in chroma.search(load_rfp("rfp_1", DATA)):
        assert 0 <= score <= 1


def test_second_start_does_not_re_embed(tmp_path, projects):
    path = tmp_path / "chroma"
    first = ChromaRetriever(projects, path, HashEmbedding())
    assert first.sync() == 0  # already in sync
    second = ChromaRetriever(projects, path, HashEmbedding())
    assert second.sync() == 0


def test_changed_project_is_embedded_again_and_removed_project_is_deleted(tmp_path, projects):
    path = tmp_path / "chroma"
    ChromaRetriever(projects, path, HashEmbedding())
    edited = [p.model_copy(update={"summary": "Completely new description of work."}) if p.id == "P01" else p
              for p in projects if p.id != "P12"]
    again = ChromaRetriever(edited, path, HashEmbedding())
    assert again._collection.count() == 8  # P12 removed
    assert set(again._collection.get()["ids"]) == {p.id for p in edited if p.split == "train"}


def test_empty_text_returns_nothing(chroma):
    assert chroma.search("") == []


def test_chunks_are_small_and_limited():
    text = "\n\n".join(f"Paragraph number {i} " + "word " * 60 for i in range(200))
    chunks = chunk_rfp(text, size=500, limit=40)
    assert len(chunks) == 40
    assert chunk_rfp("") == []


def test_real_rfq_can_be_searched(chroma):
    assert isinstance(chroma.search(load_rfp("rfp_real_challengegov", DATA)), list)


def test_keyword_mode_needs_no_chroma(tmp_path, projects):
    bundle = make_retriever("keyword", projects, tmp_path / "x", "unused")
    assert isinstance(bundle.retriever, KeywordRetriever) and bundle.warnings == []


def test_falls_back_to_keyword_with_a_warning_when_the_model_cannot_load(tmp_path, projects, monkeypatch):
    def boom(_name):
        raise OSError("model download failed")

    monkeypatch.setattr(retrieval, "build_embedding_function", boom)
    bundle = make_retriever("chroma", projects, tmp_path / "x", "some/model")
    assert isinstance(bundle.retriever, KeywordRetriever)
    assert "keyword search was used" in bundle.warnings[0]
