import json

from coffee.config import SETTINGS
from coffee.portfolio import OUTPUT, budget_rules, calibration, model_facts, news_facts


def test_site_numbers_match_the_served_model_and_the_opening_log():
    """모델이나 노트북 결과를 바꾸고 화면 자료를 다시 만들지 않으면 실패한다. `python -m coffee.portfolio`로 고친다."""
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    assert data["model_version"] == SETTINGS["model_version"]
    assert data["gain"] == model_facts() and data["calibration"] == calibration()
    assert data["budget_rules"] == budget_rules()
    assert {key: data["news"][key] for key in ("same_day", "lag")} == news_facts()
