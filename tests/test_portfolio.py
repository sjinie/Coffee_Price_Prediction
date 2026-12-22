import json

from coffee.config import HORIZONS, SETTINGS
from coffee.portfolio import BUDGET_RUN, NEWS_RUN, OUTPUT, _opened


def test_site_data_describes_the_served_model_and_matches_the_opening_log():
    """모델을 바꾸고 화면 자료를 다시 만들지 않으면 실패한다. 화면 자료를 갱신해서 고친다."""
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    assert data["model_version"] == SETTINGS["model_version"]
    lag = _opened(NEWS_RUN)["앞뒤"]
    assert data["news"]["lag"]["r"] == [round(lag[str(k)], 3) for k in data["news"]["lag"]["k"]]
    for h in HORIZONS:
        said, happened = _opened(BUDGET_RUN)[f"{h}|확률"]["10%"]
        assert data["calibration"][str(h)][2] == [round(said, 3), round(happened, 3)]
