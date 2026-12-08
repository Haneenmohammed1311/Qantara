from decimal import Decimal as D
from pathlib import Path

import pytest

from app.core.config import PricingConfig, load_pricing_config
from app.services.projects import load_projects
from app.services.retrieval import KeywordRetriever, RetrieverBundle

DATA = Path(__file__).resolve().parents[1] / "data"


def golden_config() -> PricingConfig:
    """Fixed numbers for hand-calculated tests. Editing data/config.json can never break these tests."""
    return PricingConfig(
        default_price_usd=D(36000), default_fx=D(55), labour_and_tools_base_egp=D(800000),
        default_payroll_increase=D("0.10"), overhead_pct_of_revenue=D("0.15"), target_margin=D("0.35"),
        retention_pool_share=D("0.30"), engineers=4, duration_months=4,
    )


@pytest.fixture(scope="session")
def cfg():
    return golden_config()


@pytest.fixture(scope="session")
def data_cfg():
    """The real data/config.json, for tests that check the shipped file."""
    return load_pricing_config(DATA / "config.json")


@pytest.fixture(scope="session")
def projects():
    return load_projects(DATA / "past_projects.json")


@pytest.fixture
def keyword_bundle(projects):
    return RetrieverBundle(KeywordRetriever(projects))
