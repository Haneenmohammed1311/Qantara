from app.services.projects import calibration_factor, load_projects, retrieve_similar
from app.services.rfp import load_rfp
from tests.conftest import DATA

PROJECTS = load_projects(DATA / "past_projects.json")


def ids(rfp):
    return [p.id for p, _ in retrieve_similar(load_rfp(rfp, DATA), PROJECTS)]


def test_store_rfp_finds_store_project():
    assert "P01" in ids("rfp_1")


def test_dispatch_rfp_finds_delivery_project():
    assert "P05" in ids("rfp_2")


def test_test_projects_are_never_returned():
    for rfp in ("rfp_1", "rfp_2"):
        assert not {"P03", "P06", "P10"} & set(ids(rfp))


def test_calibration_factor_is_median_of_train_ratios():
    assert calibration_factor(PROJECTS) == 1.22


def test_calibration_defaults_to_one_without_data():
    assert calibration_factor([]) == 1.0
