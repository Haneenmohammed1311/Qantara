from pathlib import Path

import pytest

from app.core.config import load_pricing_config
from app.services.projects import load_projects
from app.services.retrieval import KeywordRetriever, RetrieverBundle

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="session")
def cfg():
    return load_pricing_config(DATA / "config.json")


@pytest.fixture(scope="session")
def projects():
    return load_projects(DATA / "past_projects.json")


@pytest.fixture
def keyword_bundle(projects):
    return RetrieverBundle(KeywordRetriever(projects))
