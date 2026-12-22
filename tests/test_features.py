import numpy as np
import pandas as pd

from coffee.features import (CLIMATE, DRIVERS, MACRO, PRICE, SIGNS, VOLATILITY, build_dataset, clean_sources, daily_normal,
                             monthly_normal, replace_spikes, weather_rolling)

INPUTS = [*PRICE, *MACRO, *CLIMATE, *VOLATILITY, "sigma"]


def test_future_data_never_changes_past_features(sources):
    """기준일 뒤의 모든 원자료를 바꿔도 기준일까지의 입력은 한 칸도 달라지지 않아야 한다."""
    cutoff = pd.Timestamp("2016-06-30")
    before = build_dataset(sources)
    changed = {name: frame.copy() for name, frame in sources.items()}
    for frame in changed.values():
        later = frame["date"] > cutoff
        numeric = frame.select_dtypes("number").columns
        frame.loc[later, numeric] = frame.loc[later, numeric] * 1.7 + 3
    after = build_dataset(changed)
    pd.testing.assert_frame_equal(before.loc[:cutoff, INPUTS], after.loc[:cutoff, INPUTS])
    assert not before.loc["2016-10":, INPUTS].equals(after.loc["2016-10":, INPUTS])  # 바꾼 값이 실제로 들어갔다


def test_macro_value_is_used_only_from_the_day_after_release(sources):
    oil = sources["macro_oil"]
    oil["release_date"] = oil["date"] + pd.Timedelta(days=10)
    before = build_dataset(sources)["oil_chg_60"]
    oil.loc[oil["date"] >= "2016-03-01", "value"] += 0.2  # 오류 시세로 보지 않을 만큼만 올린다
    changed = (build_dataset(sources)["oil_chg_60"] - before).abs() > 0.1
    assert changed.idxmax() == pd.Timestamp("2016-03-14")  # 3/11(금) 공개 → 3/12(토)부터 → 첫 거래일 3/14(월)


def test_weather_is_used_four_days_after_observation(sources):
    before = build_dataset(sources)["br_tmin7_z_frost"]
    weather = sources["weather_br_cerrado"]
    weather.loc[weather["date"] == "2016-07-04", "T2M_MIN"] = -12.0
    changed = build_dataset(sources)["br_tmin7_z_frost"] != before
    assert changed[changed].index[0] == pd.Timestamp("2016-07-08")


def test_every_input_is_filled_and_grouped_once(sources):
    data = build_dataset(sources)
    assert data.loc["2016", INPUTS].notna().all().all()
    grouped = [name for group in DRIVERS.values() for name in group]
    assert sorted(grouped) == sorted([*PRICE, *MACRO, *CLIMATE])  # 화면의 요인 묶음이 모델 입력을 빠짐없이 한 번씩 담는다
    assert set(SIGNS) <= set(CLIMATE)


def test_one_day_quote_error_is_replaced_by_the_previous_value():
    rng = np.random.default_rng(0)
    values = pd.Series(1800 * np.exp(np.cumsum(rng.normal(0, 0.005, 400))))
    broken = values.copy()
    broken.iloc[300] = 3.67  # 페소 환율 2013-07-12의 실제 오류 시세
    fixed = replace_spikes(broken, log=True)
    assert fixed.iloc[300] == values.iloc[299]
    pd.testing.assert_series_equal(fixed.drop(300), values.drop(300))


def test_coffee_price_is_never_changed_and_negative_rain_is(sources):
    sources["prices"].loc[500, "close"] *= 10
    sources["weather_co_huila"].loc[100, "PRECTOTCORR"] = -5.0
    cleaned = clean_sources(sources)
    assert cleaned["prices"].equals(sources["prices"])
    assert cleaned["weather_co_huila"].loc[100, "PRECTOTCORR"] == sources["weather_co_huila"].loc[99, "PRECTOTCORR"]


def test_normals_use_only_the_previous_ten_years(sources):
    rolled = weather_rolling(sources["weather_br_cerrado"].set_index("date"))
    changed = rolled.copy()
    changed.loc["2016"] += 100
    for normal in (monthly_normal, lambda frame: daily_normal(frame)[0]):
        pd.testing.assert_frame_equal(normal(rolled).loc["2016"], normal(changed).loc["2016"])
    assert monthly_normal(rolled).loc["2004", "rain30"].isna().all()  # 자료가 8년이 안 되면 평년을 내지 않는다


def test_missing_weather_day_leaves_the_window_empty(sources):
    daily = sources["weather_br_cerrado"].set_index("date")
    daily.loc["2016-05-10", "PRECTOTCORR"] = np.nan
    rain = weather_rolling(daily)["rain30"]
    assert rain["2016-05-10":"2016-06-08"].isna().all() and rain.notna()["2016-06-09"]
