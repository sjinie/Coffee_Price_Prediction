"""화면의 연구 자료가 지금의 예측 방법과 맞는지 검사한다.

동결 모델, 피처, 평가 구간을 바꾸면 여기서 실패한다. AGENTS.md '예측 방법을 바꿀 때'에 따라
python -m coffee.portfolio를 다시 실행하고 frontend/src/research.js의 문장과 숫자를 고친다.
"""
import json
import re

import numpy as np
import pandas as pd
import pytest

from coffee.config import DEV_YEARS, HOLDOUT_YEARS, HORIZONS, ROOT, SETTINGS
from coffee.features import COMPRESSED_SERVING_FEATURES, COMPRESSED_SERVING_GROUPS
from coffee.models import HAR_FEATURES
from coffee.portfolio import EXPLORE_END, OUTPUT, horizon_moves, insight_results, news_lag


def test_research_data_matches_current_method():
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    assert data["model_version"] == SETTINGS["model_version"]
    assert data["feature_groups"] == COMPRESSED_SERVING_GROUPS
    flat = [name for group in data["feature_groups"].values() for name in group]
    assert len(flat) == len(COMPRESSED_SERVING_FEATURES) and set(flat) == set(COMPRESSED_SERVING_FEATURES)
    meta_path = ROOT / "model_artifacts" / SETTINGS["model_version"] / "distribution" / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["train_end"] <= f"{DEV_YEARS[-1]}-12-31"
    assert meta["data_end"][:10] <= f"{HOLDOUT_YEARS[-1]}-12-31"
    allowed = set(COMPRESSED_SERVING_FEATURES) | set(HAR_FEATURES) | {"sigma"}
    for h in HORIZONS:
        used = set(meta["horizons"][str(h)]["features"])
        assert used <= allowed
        assert data["moves"][str(h)]["rows"] <= 4300
    assert data["periods"]["development"] == [DEV_YEARS[0], DEV_YEARS[-1]]
    assert data["periods"]["holdout"] == [HOLDOUT_YEARS[0], HOLDOUT_YEARS[-1]]
    # 노트북 26·27을 다시 실행했으면 화면 자료도 다시 만들어야 한다
    assert data["insights"] == insight_results()
    assert len(data["insights"]["drivers"]["factors"]) == 13


def test_research_text_describes_current_model():
    text = (ROOT / "frontend" / "src" / "research.js").read_text(encoding="utf-8")
    assert re.search(r"MODEL_VERSION = '([^']+)'", text).group(1) == SETTINGS["model_version"]


def test_news_lag_finds_score_that_explains_yesterday():
    # 점수가 전날 수익률을 그대로 옮긴 것이면 k = -1에서 상관이 1이고 이후 수익률과는 거의 0이다
    days = pd.bdate_range("2024-01-01", periods=400)
    returns = pd.Series(np.random.default_rng(0).normal(0, 0.02, len(days)), index=days)
    close = 100 * np.exp(returns.cumsum())
    score = np.log(close).diff().shift(1)
    lag = news_lag(close, score)
    best = lag["k"][int(np.argmax(lag["r"]))]
    assert best == -1 and lag["r"][lag["k"].index(-1)] > 0.99
    assert max(abs(r) for k, r in zip(lag["k"], lag["r"]) if k > 0) < 0.2


def test_horizon_moves_use_model_targets_and_skip_missing_pairs():
    # 기준일과 목표일이 모두 탐색 마감(2021-12-31) 이하인 행만 세고, 종가가 없는 쌍(NaN)은 뺀다.
    origins = pd.to_datetime([
        "2021-12-02", "2021-12-03", "2021-12-06", "2021-12-07",
        "2021-12-20",   # 기준일은 탐색 안이지만 목표일이 2022년 → 제외
        "2022-01-03",   # 기준일 자체가 탐색 밖 → 제외
    ])
    targets = pd.to_datetime([
        "2021-12-27", "2021-12-30", "2021-12-31", "2021-12-31",
        "2022-01-17", "2022-02-01",
    ])
    returns = np.log([1.2, 0.8, np.nan, 1.05, 2.0, 2.0])  # 경계/구간 밖 극단 수익률(+100%)이 통계에 섞이면 안 된다
    cols = {f"y_{h}": returns for h in HORIZONS}
    cols.update({f"target_date_{h}": targets for h in HORIZONS})
    data = pd.DataFrame(cols, index=origins)

    assert EXPLORE_END == pd.Timestamp("2021-12-31")
    moves = horizon_moves(data)["20"]
    assert moves["rows"] == 3 and moves["q50"] == 5.0
    assert moves["big"] == round(2 / 3, 3)   # +20%, −20%가 10%를 넘는다

    with pytest.raises(ValueError, match="target_date"):
        horizon_moves(data.drop(columns=["target_date_20"]))
    with pytest.raises(ValueError, match="DatetimeIndex"):
        horizon_moves(data.reset_index(drop=True))
