"""외부 API 없이 쓰는 합성 데이터와, 그 데이터로 학습한 작은 모델."""
import numpy as np
import pandas as pd
import pytest

from coffee.config import HORIZONS, REGIONS
from coffee.features import build_dataset
from coffee.model import LinearCenter, PriceRangeModel, TreeCenter
from coffee.prices import trading_sessions


def make_sources(start="2009-01-01", end="2016-12-31", seed=0) -> dict:
    rng = np.random.default_rng(seed)
    sessions = trading_sessions(start, end)

    def walk(n, step):
        return np.exp(np.cumsum(rng.normal(0, step, n)))

    close = 100 * walk(len(sessions), 0.02)
    sources = {"prices": pd.DataFrame({"date": sessions, "open": close, "high": close * 1.01,
                                       "low": close * 0.99, "close": close, "volume": 1000}),
               "fx_cop": pd.DataFrame({"date": sessions, "close": 3000 * walk(len(sessions), 0.01)})}
    days = pd.date_range(start, end, freq="D")
    for name in ("brl", "oil"):
        sources[f"macro_{name}"] = pd.DataFrame({"date": days, "release_date": days + pd.Timedelta(days=1),
                                                 "value": 5 + np.cumsum(rng.normal(0, 0.01, len(days)))})
    months = pd.date_range("2008-01-01", end, freq="MS")
    sources["macro_freight"] = pd.DataFrame({"date": months, "release_date": months + pd.Timedelta(days=45),
                                             "value": 100 + np.cumsum(rng.normal(0, 1, len(months)))})
    sources["enso"] = pd.DataFrame({"date": months, "release_date": months + pd.DateOffset(months=2),
                                    "value": rng.normal(0, 1, len(months))})
    weather_days = pd.date_range("1998-01-01", end, freq="D")  # 직전 10년 평년을 만들 수 있게 먼저 시작한다
    for region in REGIONS:
        n = len(weather_days)
        sources[f"weather_{region['id']}"] = pd.DataFrame({
            "date": weather_days, "PRECTOTCORR": rng.gamma(1.0, 3.0, n), "T2M": 20 + rng.normal(0, 2, n),
            "T2M_MIN": 10 + rng.normal(0, 3, n), "T2M_MAX": 28 + rng.normal(0, 3, n)})
    return sources


@pytest.fixture
def sources():
    return make_sources()


@pytest.fixture(scope="session")
def trained():
    """(표, 지평별 모델). 2015년까지 배운 모델이라 2016년은 처음 보는 기간이다."""
    data = build_dataset(make_sources())
    models = {h: PriceRangeModel(h, TreeCenter() if h == 60 else LinearCenter(), first_error_year=2014).fit(data, "2015-12-31")
              for h in HORIZONS}
    return data, models
