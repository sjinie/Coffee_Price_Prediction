"""묶음 학습 표(coffee.pooled) 계약 테스트.

아직 없는 coffee.pooled와 설정의 softs는 테스트 함수 안에서 가져온다.
"""
import numpy as np
import pandas as pd
import pytest

from conftest import make_sources
from coffee.features import RESEARCH_MIN_OBS, _price_features, candidate_features, trading_sessions
from coffee.rollover import adjusted_prices

NON_KC_ASSETS = ("sb", "cc", "ct", "oj")
EXPECTED_STANDARDIZED = [
    "ret_1", "ret_5", "ret_20", "ret_60", "ret_250", "ma_gap_60",
    "vol_5", "vol_20", "vol_60", "vol_ratio_5_60", "vol_ratio_20_60", "volume_chg",
    "cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60",
]
EXPECTED_COMMON_FEATURES = EXPECTED_STANDARDIZED + [
    "month_sin", "month_cos", "dow_1", "dow_2", "dow_3", "dow_4",
]


def _make_pooled_sources(start="2014-07-01", end="2016-12-31", seed=0) -> dict:
    """make_sources()에 네 자산(SB·CC·CT·OJ)의 합성 가격·COT를 더한다."""
    sources = make_sources(start=start, end=end, seed=seed)
    rng = np.random.default_rng(seed + 100)
    sessions = trading_sessions(start, end)
    tuesdays = pd.date_range(start, end, freq="W-TUE")
    for code in NON_KC_ASSETS:
        close = 50.0 * np.exp(np.cumsum(rng.normal(0.0, 0.02, len(sessions))))
        volume = rng.uniform(500.0, 5000.0, len(sessions))
        sources[f"soft_{code}_prices"] = pd.DataFrame({
            "date": sessions, "open": close, "high": close * 1.01,
            "low": close * 0.99, "close": close, "volume": volume,
        })
        n = len(tuesdays)
        sources[f"soft_{code}_cot"] = pd.DataFrame({
            "date": tuesdays,
            "noncomm_long": rng.uniform(20_000, 80_000, n),
            "noncomm_short": rng.uniform(20_000, 80_000, n),
            "comm_long": rng.uniform(50_000, 120_000, n),
            "comm_short": rng.uniform(50_000, 120_000, n),
            "open_interest": rng.uniform(150_000, 250_000, n),
        })
    return sources


def _pooled_only_keys(sources: dict) -> dict:
    """build_pooled가 읽기로 계약된 키만 추린 사본."""
    keys = ["prices", "candidate_cot", "candidate_dollar", "candidate_vix"]
    for code in NON_KC_ASSETS:
        keys.extend([f"soft_{code}_prices", f"soft_{code}_cot"])
    return {k: sources[k].copy() for k in keys}


def _copy_sources(sources: dict) -> dict:
    return {k: v.copy() for k, v in sources.items()}


def test_build_pooled_structure_columns_order_and_required_keys():
    """완료 기준 3(a): (날짜, 자산) 한 행, 날짜 오름차순·자산 순서, 필수 열과 누락 키 오류."""
    from coffee import pooled

    assert pooled.ASSETS == ["KC", "SB", "CC", "CT", "OJ"]
    assert pooled.STANDARDIZED == EXPECTED_STANDARDIZED
    assert len(pooled.COMMON_FEATURES) == 22
    assert pooled.COMMON_FEATURES == EXPECTED_COMMON_FEATURES
    assert pooled.STANDARDIZE_MIN == 250

    sources = _pooled_only_keys(_make_pooled_sources())
    df = pooled.build_pooled(sources, horizons=(5, 20))

    assert isinstance(df.index, pd.DatetimeIndex)
    assert df.index.name == "date"
    assert df.index.is_monotonic_increasing
    assert not pd.MultiIndex.from_arrays([df.index, df["asset"]]).has_duplicates

    for day in df.index.unique()[::25]:
        assert df.loc[day, "asset"].tolist() == pooled.ASSETS

    required = {
        "asset", "close", "log_price", "ret", "roll_day", "sigma",
        *pooled.COMMON_FEATURES,
        "y_5", "z_5", "target_date_5",
        "y_20", "z_20", "target_date_20",
    }
    assert required.issubset(df.columns)

    missing = _copy_sources(sources)
    del missing["soft_sb_prices"]
    with pytest.raises(KeyError):
        pooled.build_pooled(missing, horizons=(5, 20))


def test_build_pooled_kc_targets_match_dataset_build():
    """완료 기준 3(b): KC 행의 y_h, z_h, target_date_h는 coffee.dataset.build와 같다."""
    from coffee import dataset, pooled

    sources = _make_pooled_sources()
    horizons = (5, 20)
    expected = dataset.build(sources, horizons=horizons)
    df = pooled.build_pooled(sources, horizons=horizons)
    kc = df[df["asset"] == "KC"]

    target_cols = [col for h in horizons for col in (f"y_{h}", f"z_{h}", f"target_date_{h}")]
    pd.testing.assert_frame_equal(kc[target_cols], expected[target_cols])


def test_expanding_standardization_rule_for_all_16_features():
    """완료 기준 3(c): 표준화 피처 16개는 그 자산의 그 행까지 평균·표본표준편차(ddof=1)로 계산되고 250개 미만은 결측이다."""
    from coffee import pooled

    sources = _make_pooled_sources(start="2014-01-01", end="2017-06-30", seed=3)
    sessions = sources["prices"]["date"]
    n = len(sessions)
    t = np.arange(n, dtype=float)

    # 뒤쪽 구간에 뚜렷한 수준·추세 변화를 넣어 전체 기간 통계와 그 행까지 통계가 다르게 만든다
    rng = np.random.default_rng(7)
    log_ret = rng.normal(0.0, 0.015, n)
    log_ret[n - 200:] += 0.012
    close = 100.0 * np.exp(np.cumsum(log_ret))
    volume = 1000.0 + 300.0 * np.sin(t / 4.0) + np.where(t >= n - 200, 4000.0, 0.0)
    sources["prices"] = pd.DataFrame({
        "date": sessions, "open": close, "high": close * 1.01,
        "low": close * 0.99, "close": close, "volume": volume,
    })

    # 달러·COT도 뒤쪽 구간에 변화를 준다
    dollar_ret = rng.normal(0.0, 0.004, n)
    dollar_ret[n - 200:] += 0.006
    dollar = 95.0 * np.exp(np.cumsum(dollar_ret))
    sources["candidate_dollar"]["close"] = dollar
    cot = sources["candidate_cot"].copy()
    cot.loc[len(cot) - 40:, "noncomm_long"] *= 2.5
    sources["candidate_cot"] = cot

    df = pooled.build_pooled(sources, horizons=(5, 20))
    kc = df[df["asset"] == "KC"]

    # 표준화 전 원값을 정의대로 계산한다
    session_idx = trading_sessions(sessions.min(), sessions.max())
    close_s = sources["prices"].set_index("date")["close"].reindex(session_idx)
    adj = adjusted_prices(close_s)
    raw = _price_features(np.exp(adj["log_price"]), adj["ret"], RESEARCH_MIN_OBS)
    raw["ret_250"] = adj["log_price"] - adj["log_price"].shift(250)
    vol_s = sources["prices"].set_index("date")["volume"].reindex(session_idx).astype(float)
    vol_s = vol_s.where(vol_s > 0)
    raw["volume_chg"] = np.log(vol_s.rolling(5, min_periods=3).mean() / vol_s.rolling(60, min_periods=40).mean())
    cand = candidate_features(sources, session_idx)
    for col in ("cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60"):
        raw[col] = cand[col]

    for col in pooled.STANDARDIZED:
        raw_vals = raw[col].to_numpy(float)
        actual_vals = kc[col].to_numpy(float)
        valid_pos = np.flatnonzero(~np.isnan(raw_vals))
        assert len(valid_pos) >= 350, f"{col}: 유효 관측이 부족하다"

        # 250번째 유효 관측 이전은 모두 결측이어야 한다
        assert np.isnan(actual_vals[:valid_pos[249]]).all(), f"{col}: 250개 미만 구간에 값이 있다"

        for check_rank in (249, 320):
            pos = valid_pos[check_rank]
            prefix = raw_vals[:pos + 1]
            prefix = prefix[~np.isnan(prefix)]
            expected = (raw_vals[pos] - np.mean(prefix)) / np.std(prefix, ddof=1)
            assert np.isclose(actual_vals[pos], expected, rtol=1e-10, atol=1e-12), f"{col} at rank {check_rank}"

    # 전체 기간 표준화와 실제로 다른 값이 나오는지(뒤쪽 변화가 반영되지 않았는지) 확인한다
    for col in ("ret_250", "cot_net_oi", "dollar_chg_60", "volume_chg"):
        raw_vals = raw[col].to_numpy(float)
        pos = np.flatnonzero(~np.isnan(raw_vals))[249]
        full_z = (raw_vals[pos] - np.nanmean(raw_vals)) / np.nanstd(raw_vals, ddof=1)
        assert not np.isclose(kc[col].iloc[pos], full_z, rtol=1e-3, atol=1e-3), f"{col}: 전체 통계와 구분되지 않는다"

    # 표준편차가 0인 입력(상수 거래량 → volume_chg 전부 0)은 결측이 된다
    const_sources = _make_pooled_sources()
    const_kc = pooled.build_pooled(const_sources, horizons=(5, 20))
    assert const_kc.loc[const_kc["asset"] == "KC", "volume_chg"].isna().all()


def test_future_inputs_never_change_past_features():
    """완료 기준 3(d): 어느 행의 피처도 그 뒤 날짜의 입력을 바꿔서는 달라지지 않는다."""
    from coffee import pooled

    sources = _make_pooled_sources()
    rng = np.random.default_rng(11)
    sources["prices"]["volume"] = rng.uniform(500.0, 5000.0, len(sources["prices"]))

    before = pooled.build_pooled(sources, horizons=(5, 20))
    cutoff = before.index.unique()[-40]

    mutated = _copy_sources(sources)
    for key in ("prices", *(f"soft_{c}_prices" for c in NON_KC_ASSETS)):
        mask = mutated[key]["date"] > cutoff
        mutated[key].loc[mask, "close"] *= 3.0
        mutated[key].loc[mask, "volume"] *= 10.0
    for key in ("candidate_cot", *(f"soft_{c}_cot" for c in NON_KC_ASSETS)):
        mask = mutated[key]["date"] > cutoff
        mutated[key].loc[mask, "noncomm_long"] *= 5.0
    mutated["candidate_dollar"].loc[mutated["candidate_dollar"]["date"] > cutoff, "close"] *= 2.0
    mutated["candidate_vix"].loc[mutated["candidate_vix"]["date"] > cutoff, "value"] *= 2.0

    after = pooled.build_pooled(mutated, horizons=(5, 20))

    pd.testing.assert_frame_equal(
        before.loc[:cutoff, pooled.COMMON_FEATURES],
        after.loc[:cutoff, pooled.COMMON_FEATURES],
    )
    assert not before.loc[cutoff:, pooled.COMMON_FEATURES].equals(after.loc[cutoff:, pooled.COMMON_FEATURES])


def test_per_asset_cot_and_rollover_isolation_and_shared_dollar():
    """완료 기준 3(e): 자산마다 자기 COT·교체일 규칙을 쓰고, 달러 지수는 모든 자산에 영향을 준다."""
    from coffee import pooled, rollover
    from coffee.config import SETTINGS

    sources = _make_pooled_sources()
    base = pooled.build_pooled(sources, horizons=(5, 20))

    # 자산마다 자기 교체일 규칙이 쓰인다 (KC를 뺀 네 자산 모두)
    kc_roll = base.loc[base["asset"] == "KC", "roll_day"].to_numpy()
    for asset in ("SB", "CC", "CT", "OJ"):
        spec = SETTINGS["softs"][asset]
        prices = sources[f"soft_{asset.lower()}_prices"].set_index("date")["close"]
        sessions = trading_sessions(prices.index.min(), prices.index.max())
        expected_roll = rollover.roll_adjusted(
            prices.reindex(sessions),
            months=spec["delivery_months"],
            month_shift=spec["ltd_month_shift"],
            from_end=spec["ltd_from_end"],
        )["roll_day"]
        asset_roll = base.loc[base["asset"] == asset, "roll_day"]
        pd.testing.assert_series_equal(asset_roll, expected_roll)
        assert not (asset_roll.to_numpy() == kc_roll).all()

    # SB의 COT만 바꾸면 SB 행만 달라진다
    sb_cot_changed = _copy_sources(sources)
    mid = len(sb_cot_changed["soft_sb_cot"]) // 2
    sb_cot_changed["soft_sb_cot"].loc[mid:, "noncomm_long"] *= 3.0
    after_cot = pooled.build_pooled(sb_cot_changed, horizons=(5, 20))
    assert not base.loc[base["asset"] == "SB", "cot_net_oi"].equals(after_cot.loc[after_cot["asset"] == "SB", "cot_net_oi"])
    for other in ("KC", "CC", "CT", "OJ"):
        pd.testing.assert_frame_equal(
            base.loc[base["asset"] == other, pooled.COMMON_FEATURES],
            after_cot.loc[after_cot["asset"] == other, pooled.COMMON_FEATURES],
        )

    # CT의 가격만 바꾸면 CT 행만 달라진다
    ct_price_changed = _copy_sources(sources)
    mid_p = len(ct_price_changed["soft_ct_prices"]) // 2
    ct_price_changed["soft_ct_prices"].loc[mid_p:, "close"] *= 1.5
    after_price = pooled.build_pooled(ct_price_changed, horizons=(5, 20))
    assert not base.loc[base["asset"] == "CT", "ret_20"].equals(after_price.loc[after_price["asset"] == "CT", "ret_20"])
    for other in ("KC", "SB", "CC", "OJ"):
        pd.testing.assert_frame_equal(
            base.loc[base["asset"] == other, pooled.COMMON_FEATURES],
            after_price.loc[after_price["asset"] == other, pooled.COMMON_FEATURES],
        )

    # 달러 지수를 바꾸면 모든 자산이 달라진다
    dollar_changed = _copy_sources(sources)
    mid_d = len(dollar_changed["candidate_dollar"]) // 2
    dollar_changed["candidate_dollar"].loc[mid_d:, "close"] *= 1.4
    after_dollar = pooled.build_pooled(dollar_changed, horizons=(5, 20))
    for asset in pooled.ASSETS:
        assert not base.loc[base["asset"] == asset, "dollar_chg_20"].equals(
            after_dollar.loc[after_dollar["asset"] == asset, "dollar_chg_20"]
        )


def test_volume_chg_and_weekday_features_follow_definition():
    """완료 기준 3(f): volume_chg(0 이하·결측 제외, m5 최소 3·m60 최소 40)와 요일 열 넷이 정의대로다."""
    from coffee import pooled

    sources = _make_pooled_sources(start="2014-07-01", end="2016-12-31", seed=5)
    n = len(sources["prices"])
    idx = np.arange(n, dtype=float)
    volume = 1000.0 + 250.0 * np.sin(idx / 5.0) + idx

    # 250개 이상 쌓인 뒤의 경계 조건을 심는다
    # 1) 5일 창에 유효값이 2개뿐(3일이 0·음수·NaN) → m5 결측 → volume_chg 결측
    m5_fail_day = 360
    volume[m5_fail_day - 2] = 0.0
    volume[m5_fail_day - 1] = -10.0
    volume[m5_fail_day] = np.nan

    # 2) 5일 창에 유효값이 정확히 3개(2일이 0·NaN) → m5 계산 가능 → volume_chg 유효
    m5_pass_day = 380
    volume[m5_pass_day - 4] = 0.0
    volume[m5_pass_day - 2] = np.nan

    # 3) 60일 창에 유효값이 39개뿐(21일이 0) → m60 결측 → volume_chg 결측
    m60_fail_day = 460
    volume[m60_fail_day - 20 : m60_fail_day + 1] = 0.0

    sources["prices"]["volume"] = volume
    df = pooled.build_pooled(sources, horizons=(5, 20))
    kc = df[df["asset"] == "KC"]

    # 요일 열 넷(화·수·목·금 = 1.0, 월요일은 넷 다 0.0, 표준화하지 않는다)
    dow = df.index.dayofweek
    for k in (1, 2, 3, 4):
        expected_dow = (dow == k).astype(float)
        np.testing.assert_array_equal(df[f"dow_{k}"].to_numpy(), expected_dow)
    monday = df[dow == 0]
    assert len(monday) > 0
    assert (monday[["dow_1", "dow_2", "dow_3", "dow_4"]].to_numpy() == 0.0).all()

    # volume_chg 정의대로 직접 계산해 비교한다
    vol_s = pd.Series(volume, index=kc.index)
    valid_vol = vol_s.where(vol_s > 0)
    m5 = valid_vol.rolling(5, min_periods=3).mean()
    m60 = valid_vol.rolling(60, min_periods=40).mean()
    raw_vchg = np.log(m5 / m60)

    expanding_mean = raw_vchg.expanding(min_periods=250).mean()
    expanding_std = raw_vchg.expanding(min_periods=250).std(ddof=1)
    expected_vchg = ((raw_vchg - expanding_mean) / expanding_std.where(expanding_std > 0)).where(raw_vchg.notna())

    assert np.isnan(kc["volume_chg"].iloc[m5_fail_day])
    assert np.isfinite(kc["volume_chg"].iloc[m5_pass_day])
    assert np.isnan(kc["volume_chg"].iloc[m60_fail_day])
    pd.testing.assert_series_equal(kc["volume_chg"], expected_vchg, check_names=False)


def test_volume_chg_includes_positive_volume_when_close_is_nan():
    """완료 기준 3(f): 종가가 결측인 날의 양수 거래량도 volume_chg 평균에 포함된다."""
    from coffee import pooled

    sources = _make_pooled_sources()
    nan_pos = 390
    sources["soft_sb_prices"].loc[nan_pos, "close"] = np.nan
    sources["soft_sb_prices"].loc[nan_pos, "volume"] = 100_000.0

    df = pooled.build_pooled(sources, horizons=(5, 20))
    sb = df[df["asset"] == "SB"]

    raw_prices = sources["soft_sb_prices"].set_index("date")
    sessions = trading_sessions(raw_prices.index.min(), raw_prices.index.max())
    vol_s = raw_prices["volume"].reindex(sessions).astype(float)
    valid_vol = vol_s.where(vol_s > 0)
    m5 = valid_vol.rolling(5, min_periods=3).mean()
    m60 = valid_vol.rolling(60, min_periods=40).mean()
    raw_vchg = np.log(m5 / m60)

    expanding_mean = raw_vchg.expanding(min_periods=250).mean()
    expanding_std = raw_vchg.expanding(min_periods=250).std(ddof=1)
    expected_vchg = ((raw_vchg - expanding_mean) / expanding_std.where(expanding_std > 0)).where(raw_vchg.notna())

    next_day = sb.index[nan_pos + 1]
    assert sb.loc[next_day, "volume_chg"] == pytest.approx(expected_vchg.loc[next_day], rel=1e-10, abs=1e-12)
    pd.testing.assert_series_equal(sb["volume_chg"], expected_vchg, check_names=False)


def test_cot_skip_dates_from_settings_are_excluded_from_asset_features():
    """완료 기준 3(g): 설정의 cot_skip 집계일의 COT 행을 바꿔도 그 자산의 피처가 달라지지 않는다."""
    from coffee import pooled
    from coffee.config import SETTINGS

    assets_with_skip = [asset for asset, spec in SETTINGS["softs"].items() if spec["cot_skip"]]
    assert len(assets_with_skip) > 0

    for asset in assets_with_skip:
        skip_dates = [pd.Timestamp(d) for d in SETTINGS["softs"][asset]["cot_skip"]]
        start = (min(skip_dates) - pd.Timedelta(days=450)).strftime("%Y-%m-%d")
        end = (max(skip_dates) + pd.Timedelta(days=60)).strftime("%Y-%m-%d")
        sources = _make_pooled_sources(start=start, end=end, seed=13)

        cot_key = "candidate_cot" if asset == "KC" else f"soft_{asset.lower()}_cot"
        cot_dates = sources[cot_key]["date"]
        assert all(d in set(cot_dates) for d in skip_dates)

        before = pooled.build_pooled(sources, horizons=(5, 20))
        before_asset = before.loc[before["asset"] == asset, pooled.COMMON_FEATURES]

        # cot_skip 집계일 행을 크게 바꿔도 그 자산의 피처는 같다
        mutated_skip = _copy_sources(sources)
        mutated_skip[cot_key].loc[mutated_skip[cot_key]["date"].isin(skip_dates), "noncomm_long"] *= 10.0
        after_skip = pooled.build_pooled(mutated_skip, horizons=(5, 20))
        pd.testing.assert_frame_equal(
            before_asset,
            after_skip.loc[after_skip["asset"] == asset, pooled.COMMON_FEATURES],
        )

        # 반대로 cot_skip이 아닌 인접 집계일을 바꾸면 cot_net_oi가 달라진다
        normal_day = cot_dates[(cot_dates > max(skip_dates)) & (~cot_dates.isin(skip_dates))].iloc[0]
        mutated_normal = _copy_sources(sources)
        mutated_normal[cot_key].loc[mutated_normal[cot_key]["date"] == normal_day, "noncomm_long"] *= 10.0
        after_normal = pooled.build_pooled(mutated_normal, horizons=(5, 20))
        assert not before_asset["cot_net_oi"].equals(
            after_normal.loc[after_normal["asset"] == asset, "cot_net_oi"]
        )
