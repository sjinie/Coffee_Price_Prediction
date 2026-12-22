import json

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from coffee import evaluate
from coffee.evaluate import GRID, block_bootstrap, compare, open_check_period, quantile_loss, walk_forward
from coffee.model import LinearCenter, NoChange, PriceRangeModel


def test_quantile_loss_is_close_to_the_exact_crps_and_prefers_the_right_distribution():
    y = np.random.default_rng(0).normal(0, 1, 20_000)
    right = quantile_loss(y, np.tile(norm.ppf(GRID), (len(y), 1))).mean()
    exact = y * (2 * norm.cdf(y) - 1) + 2 * norm.pdf(y) - 1 / np.sqrt(np.pi)  # 정규분포 예측의 CRPS(Gneiting·Raftery 2007)
    assert right == pytest.approx(exact.mean(), rel=0.06)  # 5–95% 분위만 쓰는 근삿값이라 꼬리만큼 다르다
    assert right < quantile_loss(y, np.tile(norm.ppf(GRID, scale=2), (len(y), 1))).mean()
    assert right < quantile_loss(y, np.tile(norm.ppf(GRID, loc=1), (len(y), 1))).mean()


def test_walk_forward_predicts_each_year_with_the_past_only(trained):
    data, _ = trained
    make = lambda: PriceRangeModel(20, LinearCenter(), first_error_year=2013)
    table = walk_forward(data, make, years=(2014, 2015))
    changed = data.copy()
    changed.loc[changed["target_date_20"] >= "2014-01-01", "y_20"] = 9.9  # 2014년이 되기 전에는 몰랐던 결과를 모두 바꾼다
    again = walk_forward(changed, make, years=(2014, 2015))
    pd.testing.assert_frame_equal(table.loc["2014"].drop(columns=["y", "crps"]), again.loc["2014"].drop(columns=["y", "crps"]))
    assert not table.loc["2015"].equals(again.loc["2015"])  # 2015년의 예측은 2014년의 결과를 배웠으므로 달라진다
    assert data.loc[table.index[-1], "target_date_20"] <= pd.Timestamp("2015-12-31")  # 마지막 해를 넘는 결과는 채점하지 않는다


def test_compare_needs_the_same_days_and_reports_zero_against_itself(trained):
    data, _ = trained
    table = walk_forward(data, lambda: PriceRangeModel(20, NoChange(), first_error_year=2013), years=(2014,))
    result = compare(table, table, block=20)
    assert result["vs_reference_pct"] == 0 and 0 <= result["coverage80"] <= 1
    with pytest.raises(ValueError, match="날짜"):
        compare(table, table.iloc[1:], block=20)


def test_block_bootstrap_is_wider_for_overlapping_values():
    noise = np.random.default_rng(1).normal(size=2000)
    smooth = pd.Series(noise).rolling(40, min_periods=1).mean().to_numpy()
    one, block = (np.ptp(block_bootstrap(smooth, size)) for size in (1, 40))
    assert block > 3 * one


def test_check_period_is_logged_even_when_it_fails_and_opens_once(monkeypatch, tmp_path):
    monkeypatch.setattr(evaluate, "OPENINGS", tmp_path / "openings.jsonl")
    assert open_check_period("a", "후보", "이유", lambda years: {"years": len(years)}) == {"years": 5}
    with pytest.raises(ZeroDivisionError):
        open_check_period("b", "후보", "이유", lambda years: 1 / 0)
    with pytest.raises(RuntimeError, match="이미"):
        open_check_period("a", "후보", "이유", lambda years: {})
    lines = [json.loads(line) for line in (tmp_path / "openings.jsonl").read_text().splitlines()]
    assert [(line["run"], line["error"]) for line in lines] == [("a", None), ("b", "ZeroDivisionError")]
