"""기본 타깃(coffee.targets) 계약 테스트."""
import numpy as np
import pandas as pd

from coffee.config import HORIZONS
from coffee.features import trading_sessions
from coffee.targets import SIGMA_MIN, SIGMA_SPAN, base_targets, realized_sigma, three_class


def _make_adjusted(close: pd.Series, roll_days=()) -> pd.DataFrame:
    """coffee.rollover.adjusted_prices 계약과 같은 형식의 합성 보정 가격 표."""
    roll_day = pd.Series(close.index.isin(roll_days), index=close.index, dtype=bool)
    raw_ret = np.log(close.ffill()).diff()
    ret = raw_ret.where(close.notna() & ~roll_day)
    first_valid = close.first_valid_index()
    log_price = (np.log(close.loc[first_valid]) + ret.fillna(0.0).cumsum()).where(close.index >= first_valid)
    delivery_window = pd.Series(False, index=close.index, dtype=bool)
    return pd.DataFrame({
        "log_price": log_price,
        "ret": ret,
        "roll_day": roll_day,
        "delivery_window": delivery_window,
    }, index=close.index)


def _synthetic_close(sessions: pd.DatetimeIndex, seed: int = 0) -> pd.Series:
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.0, 0.02, len(sessions))
    steps[0] = 0.0
    return pd.Series(100.0 * np.exp(np.cumsum(steps)), index=sessions, name="close")


def test_realized_sigma_requires_min_observations_and_skips_nans():
    """σ_t는 유효 관측이 SIGMA_MIN개 이상일 때부터 나오고, NaN(교체일·결측일)은 건너뛴다."""
    assert SIGMA_SPAN == 20 and SIGMA_MIN == 20
    sessions = trading_sessions("2020-01-01", "2020-04-30")
    rng = np.random.default_rng(1)
    ret = pd.Series(rng.normal(0.0, 0.02, len(sessions)), index=sessions)
    ret.iloc[0] = np.nan   # 첫 거래일
    ret.iloc[5] = np.nan   # 초기 구간 안의 교체일·결측일
    ret.iloc[25] = np.nan  # SIGMA_MIN 이후의 교체일·결측일

    sigma = realized_sigma(ret)
    seen = ret.notna().cumsum()
    assert sigma[seen < SIGMA_MIN].isna().all()
    assert np.isfinite(sigma[seen >= SIGMA_MIN]).all()
    assert (sigma[seen >= SIGMA_MIN] > 0).all()
    assert np.isfinite(sigma.iloc[25]) and sigma.iloc[25] > 0  # NaN 당일도 결측이 되지 않는다

    # 단순 20일 이동 표준편차와 달리, EWMA는 20거래일 밖의 충격에도 지수 가중치가 남는다
    shock = pd.Series(0.0, index=sessions[:30])
    shock.iloc[0] = 0.5
    assert realized_sigma(shock).iloc[20] > 0


def test_realized_sigma_ignores_future_prices():
    """완료 기준 4(a): σ_t는 t 이후의 가격을 바꾸거나 잘라도 같다."""
    sessions = trading_sessions("2020-01-01", "2020-07-31")
    roll_days = [pd.Timestamp("2020-03-20")]
    close = _synthetic_close(sessions, seed=2)
    adjusted = _make_adjusted(close, roll_days=roll_days)

    cutoff = pd.Timestamp("2020-04-15")
    sigma_before = realized_sigma(adjusted["ret"])
    targets_before = base_targets(adjusted, close)
    assert sigma_before.loc[:cutoff].notna().any()

    close_changed = close.copy()
    later = close_changed.index > cutoff
    close_changed.loc[later] = close_changed.loc[later] * 3.0 + 25.0
    close_changed.iloc[sessions.get_loc(cutoff) + 2] = np.nan
    adjusted_changed = _make_adjusted(close_changed, roll_days=roll_days)

    pd.testing.assert_series_equal(realized_sigma(adjusted_changed["ret"]).loc[:cutoff], sigma_before.loc[:cutoff])
    pd.testing.assert_series_equal(realized_sigma(adjusted["ret"].loc[:cutoff]), sigma_before.loc[:cutoff])
    pd.testing.assert_series_equal(
        base_targets(adjusted_changed, close_changed).loc[:cutoff, "sigma"],
        targets_before.loc[:cutoff, "sigma"],
    )


def test_direction_labels_match_between_log_and_vol_normalized_returns():
    """완료 기준 4(b): y_h와 z_h가 모두 유효한 모든 행에서 상승/하락 라벨이 같다."""
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    close = _synthetic_close(sessions, seed=3)
    # 20거래일 수익률이 정확히 0인 행을 하나 넣어 경계(상승도 하락도 아님)까지 확인한다
    close.iloc[100] = close.iloc[80]
    adjusted = _make_adjusted(close)
    out = base_targets(adjusted, close)

    for h in HORIZONS:
        both = out[f"y_{h}"].notna() & out[f"z_{h}"].notna()
        y, z = out.loc[both, f"y_{h}"], out.loc[both, f"z_{h}"]
        assert len(y) > 0
        assert (y > 0).any() and (y < 0).any()
        assert ((y > 0) == (z > 0)).all()
        assert ((y < 0) == (z < 0)).all()
        assert np.allclose(z, y / out.loc[both, "sigma"])

    assert out["y_20"].iloc[80] == 0.0 and out["z_20"].iloc[80] == 0.0


def test_targets_beyond_data_end_are_missing():
    """완료 기준 4(c): 목표일(또는 다음 달 말)이 자료 끝을 넘는 행의 타깃은 결측이다."""
    # 5월 도중(2020-05-15)에 끝나는 축 (120거래일 타깃 유효 행도 함께 확인하도록 2019-09부터 시작)
    sessions = trading_sessions("2019-09-01", "2020-05-15")
    close = _synthetic_close(sessions, seed=4)
    adjusted = _make_adjusted(close)
    out = base_targets(adjusted, close)

    for h in HORIZONS:
        assert out[f"y_{h}"].iloc[-h:].isna().all()
        assert out[f"z_{h}"].iloc[-h:].isna().all()
        assert out[f"target_date_{h}"].iloc[-h:].isna().all()
        assert np.isfinite(out[f"y_{h}"].iloc[-h - 1])
        assert out[f"target_date_{h}"].iloc[-h - 1] == sessions[-1]

    # 4월 말 기준일: 다음 달(5월)이 축에 모두 없으므로 m_1과 target_date_m이 결측
    assert np.isnan(out.loc["2020-04-30", "m_1"]) and pd.isna(out.loc["2020-04-30", "target_date_m"])
    assert np.isnan(out.loc["2020-05-15", "m_1"]) and pd.isna(out.loc["2020-05-15", "target_date_m"])
    # 3월 말 기준일: 다음 달(4월) 전체가 축에 있으므로 값이 있다
    assert np.isfinite(out.loc["2020-03-31", "m_1"])
    assert out.loc["2020-03-31", "target_date_m"] == pd.Timestamp("2020-04-30")

    # 월말(2020-04-30)에 딱 맞게 끝나는 축: 3월 말은 유효하고 4월 말은 결측
    month_end_sessions = trading_sessions("2020-01-01", "2020-04-30")
    month_end_close = close.loc[month_end_sessions]
    month_end_out = base_targets(_make_adjusted(month_end_close), month_end_close)
    assert np.isfinite(month_end_out.loc["2020-03-31", "m_1"])
    assert month_end_out.loc["2020-03-31", "target_date_m"] == pd.Timestamp("2020-04-30")
    assert np.isnan(month_end_out.loc["2020-04-30", "m_1"])
    assert pd.isna(month_end_out.loc["2020-04-30", "target_date_m"])


def test_zero_or_missing_sigma_yields_nan_not_inf_for_z_targets():
    """완료 기준 4(d): σ_t가 0이거나 결측이면 z_h는 무한대가 아니라 결측이다."""
    sessions = trading_sessions("2020-01-01", "2020-06-30")
    values = np.full(len(sessions), 100.0)
    values[35:50] = 110.0  # 35거래일째 상승 → σ=0 구간 끝자락에서 y_5 > 0, 초기 σ=NaN 구간에서 y_20 > 0
    values[50:] = 90.0     # 50거래일째 하락 → σ=0 구간에서 y_20 < 0
    close = pd.Series(values, index=sessions, name="close")
    adjusted = _make_adjusted(close)
    out = base_targets(adjusted, close, horizons=(5, 20))

    # σ_t가 결측인데 y_20이 0이 아닌 행
    missing_sigma = out["sigma"].isna() & out["y_20"].notna() & (out["y_20"] != 0)
    assert missing_sigma.any()
    assert out.loc[missing_sigma, "z_20"].isna().all()

    # σ_t가 0인데 y_5 > 0, y_5 == 0, y_20 < 0인 행이 모두 존재하고 z는 전부 결측
    zero_sigma = out["sigma"] == 0.0
    assert zero_sigma.any()
    assert (out.loc[zero_sigma, "y_5"] > 0).any()
    assert (out.loc[zero_sigma, "y_5"] == 0).any()
    assert (out.loc[zero_sigma, "y_20"] < 0).any()
    assert out.loc[zero_sigma, "z_5"].isna().all()
    assert out.loc[zero_sigma, "z_20"].isna().all()

    assert not np.isinf(out["z_5"]).any() and not np.isinf(out["z_20"]).any()


def test_monthly_target_matches_formula_and_is_only_on_month_ends():
    """m_1은 ln(mean exp(L)) − L_t와 같고, 다음 달이 모두 있는 월말 기준일에만 값이 있다."""
    sessions = trading_sessions("2020-10-01", "2021-02-28")
    close = _synthetic_close(sessions, seed=5)

    # 11월 안의 종가 결측: 직전 날과 큰 차이를 두어 결측일 포함 여부가 평균에 드러나게 한다
    close.loc["2020-11-04"] = 250.0
    close.loc["2020-11-05"] = np.nan
    # 12월 교체일(+10% 점프): m_1이 원자료 종가가 아니라 보정 가격 L로 계산됨을 확인한다
    roll_day = pd.Timestamp("2020-12-21")
    close.loc[roll_day:] *= np.exp(0.10)
    # 2021년 1월 말(2021-01-29)은 기준일 종가가 결측 → 그날 m_1은 결측, target_date_m은 NaT
    close.loc["2021-01-29"] = np.nan

    adjusted = _make_adjusted(close, roll_days=[roll_day])
    out = base_targets(adjusted, close)

    expected_origins = {
        pd.Timestamp("2020-10-30"): (2020, 11, pd.Timestamp("2020-11-30")),
        pd.Timestamp("2020-11-30"): (2020, 12, pd.Timestamp("2020-12-31")),
        pd.Timestamp("2020-12-31"): (2021, 1, pd.Timestamp("2021-01-29")),  # 연도 경계
    }

    # 유효한 월말 기준일 외의 모든 행(월중, 종가 없는 월말, 다음 달이 축 밖인 2월 말)은 결측
    other = ~sessions.isin(expected_origins)
    assert out.loc[other, "m_1"].isna().all()
    assert out.loc[other, "target_date_m"].isna().all()

    for origin, (next_year, next_month, expected_target_date) in expected_origins.items():
        next_month_priced = (sessions.year == next_year) & (sessions.month == next_month) & close.notna()
        expected_m1 = np.log(np.exp(adjusted.loc[next_month_priced, "log_price"]).mean()) - adjusted.loc[origin, "log_price"]
        assert np.isclose(out.loc[origin, "m_1"], expected_m1)
        assert out.loc[origin, "target_date_m"] == expected_target_date

    # 11월 결측일(2020-11-05)의 유지된 L을 평균에 넣었을 때와는 값이 다르다
    nov_all = (sessions.year == 2020) & (sessions.month == 11)
    with_missing = np.log(np.exp(adjusted.loc[nov_all, "log_price"]).mean()) - adjusted.loc["2020-10-30", "log_price"]
    assert not np.isclose(out.loc["2020-10-30", "m_1"], with_missing)

    # 12월 교체일 점프 때문에 원자료 종가 기반 월평균 변화와는 값이 다르다
    dec_priced = (sessions.year == 2020) & (sessions.month == 12) & close.notna()
    raw_m1 = np.log(close.loc[dec_priced].mean() / close.loc["2020-11-30"])
    assert not np.isclose(out.loc["2020-11-30", "m_1"], raw_m1)


def test_y_targets_use_adjusted_log_price_and_require_actual_closes():
    """y_h는 보정 가격 차분이고, 교체일에는 결측이 아니며 기준일·목표일에 종가가 없으면 결측이다."""
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    close = _synthetic_close(sessions, seed=6)
    roll_day = pd.Timestamp("2020-03-20")
    close.loc[roll_day:] *= np.exp(0.10)
    missing_day = pd.Timestamp("2020-06-15")
    close.loc[missing_day] = np.nan

    adjusted = _make_adjusted(close, roll_days=[roll_day])
    out = base_targets(adjusted, close)

    expected_cols = {"sigma", "m_1", "target_date_m"} | {
        f"{prefix}_{h}" for h in HORIZONS for prefix in ("y", "z", "target_date")
    }
    assert set(out.columns) == expected_cols

    # 교체일을 가로지르거나 기준일·목표일이 교체일인 행: 보정 가격 차분이며 결측이 아니다
    roll_pos = sessions.get_loc(roll_day)
    for origin_pos in (roll_pos - 10, roll_pos, roll_pos - 20):
        expected_y20 = adjusted["log_price"].iloc[origin_pos + 20] - adjusted["log_price"].iloc[origin_pos]
        assert np.isclose(out["y_20"].iloc[origin_pos], expected_y20)
        assert out["target_date_20"].iloc[origin_pos] == sessions[origin_pos + 20]
    # 교체일을 가로지르는 구간은 원자료 종가 로그수익률과 다르다(+10% 점프 제외)
    raw_y20 = np.log(close.iloc[roll_pos + 10] / close.iloc[roll_pos - 10])
    assert not np.isclose(out["y_20"].iloc[roll_pos - 10], raw_y20)

    # 기준일 또는 목표일에 종가가 없으면 y_h와 z_h는 모두 결측이다
    miss_pos = sessions.get_loc(missing_day)
    assert np.isnan(out["y_20"].iloc[miss_pos]) and np.isnan(out["z_20"].iloc[miss_pos])
    assert np.isnan(out["y_20"].iloc[miss_pos - 20]) and np.isnan(out["z_20"].iloc[miss_pos - 20])


def test_three_class_splits_at_half_sqrt_horizon_with_edges_flat():
    edge = 0.5 * np.sqrt(4)
    z = np.array([edge + 1e-9, edge, 0.0, -edge, -edge - 1e-9, 3.0, -3.0])
    np.testing.assert_array_equal(three_class(z, 4), [1, 0, 0, 0, -1, 1, -1])


def test_three_class_keeps_nan():
    label = three_class(pd.Series([np.nan, 2.0, np.nan]), 1)
    assert label.dtype == float
    assert np.isnan(label[0]) and label[1] == 1 and np.isnan(label[2])
