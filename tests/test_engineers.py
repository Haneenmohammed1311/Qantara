from app.services.engineers import load_engineers
from tests.conftest import DATA


def test_sample_engineers_load_and_contain_the_planted_cases():
    people = {e.id: e for e in load_engineers(DATA / "engineers.json")}
    assert len(people) == 10
    assert people["E03"].level == "junior" and people["E03"].weeks_at_next_level_rubric >= 8  # promotion case
    assert people["E07"].throughput_trend < 0.6 and people["E07"].after_hours_change_pct > 15  # retention case
