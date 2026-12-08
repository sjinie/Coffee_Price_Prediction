"""연구용 데이터셋(coffee.dataset.build)과 후보 피처(features.candidate_features, features._price_features)의 계약 테스트.

아직 없는 것(coffee.dataset, _price_features, candidate_features, 설정의 candidates)은 테스트 함수 안에서
가져온다. 그래야 운영 경로(build_dataset)의 회귀 테스트가 이 파일에서 따로 돌아간다.
"""
import numpy as np
import pandas as pd

from conftest import make_sources
from coffee.config import HORIZONS
from coffee.features import ALL_FEATURES, EXTRA_FEATURES, build_dataset, price_features, trading_sessions

# 이 Run 전의 코드(커밋 25eca82)로 build_dataset(make_sources())를 계산한 값: 열 → (값이 있는 행 수, 합)
BUILD_DATASET_SUMS = {
    "close": (632, 58434.0416840309),
    "ret_1": (631, -0.374128635924923),
    "ret_5": (627, -1.82728831945181),
    "ret_20": (612, -6.08753422892554),
    "ret_60": (572, -13.3915840074478),
    "vol_5": (627, 11.8858087635678),
    "log_vol_5": (627, -2530.34840342273),
    "vol_20": (612, 12.1783907743307),
    "log_vol_20": (612, -2404.08861103884),
    "vol_60": (572, 11.4950647428537),
    "log_vol_60": (572, -2236.77734382295),
    "ma_gap_60": (573, -9.54483316946895),
    "vol_ratio_5_60": (572, 547.292368956539),
    "vol_ratio_20_60": (572, 571.637222429285),
    "brl_chg_20": (610, -0.426234779414623),
    "cop_chg_20": (611, -6.02870190791551),
    "rate_chg_20": (610, -7.10034363818731),
    "oil_chg_20": (610, 8.28360037859461),
    "freight_chg_60": (572, -4.06479085435719),
    "brl_chg_60": (570, -1.87587048104363),
    "brl_chg_120": (510, -5.40386532820724),
    "cop_chg_60": (571, -18.0844786199638),
    "rate_chg_60": (570, -22.481377875667),
    "oil_chg_60": (570, 23.623975438921),
    "freight_chg_120": (512, -8.56452617814934),
    "br_sul_minas_rain_anom": (632, 3396.22546599367),
    "br_sul_minas_spi90": (632, 438.347335293423),
    "br_sul_minas_temp_anom": (632, 81.1322044463449),
    "br_sul_minas_heat_anom": (632, 408.667046188887),
    "br_sul_minas_cold_anom": (632, 91.4308716300462),
    "br_cerrado_rain_anom": (632, 526.643376992676),
    "br_cerrado_spi90": (632, 63.4085330897974),
    "br_cerrado_temp_anom": (632, 38.0895886547591),
    "br_cerrado_heat_anom": (632, -525.648286191006),
    "br_cerrado_cold_anom": (632, -59.0853915012698),
    "br_alta_mogiana_rain_anom": (632, -378.379810168026),
    "br_alta_mogiana_spi90": (632, 51.8004505102271),
    "br_alta_mogiana_temp_anom": (632, 34.1141604685774),
    "br_alta_mogiana_heat_anom": (632, 47.1289067217545),
    "br_alta_mogiana_cold_anom": (632, 57.4847925091509),
    "co_huila_rain_anom": (632, -753.076577242572),
    "co_huila_spi90": (632, -46.3262947956757),
    "co_huila_temp_anom": (632, -30.2241030089703),
    "co_huila_heat_anom": (632, -424.320315959532),
    "co_caldas_rain_anom": (632, -1202.89518991728),
    "co_caldas_spi90": (632, -139.534937161732),
    "co_caldas_temp_anom": (632, -23.5689254530413),
    "co_caldas_heat_anom": (632, -382.072494835531),
    "co_antioquia_rain_anom": (632, -542.74592916719),
    "co_antioquia_spi90": (632, 1.13493216773823),
    "co_antioquia_temp_anom": (632, 9.09247989170827),
    "co_antioquia_heat_anom": (632, 283.645203665448),
    "enso": (632, 6.12460623638435),
    "enso_chg_3m": (569, 100.004329293278),
    "br_rain90_z": (632, 184.149210654171),
    "br_temp30_z": (632, 143.124368450249),
    "br_heat30_z": (632, 5.10461937207825),
    "br_tmin7_z": (632, -528.173532952445),
    "co_rain90_z": (632, -60.6979021647131),
    "co_temp30_z": (632, -47.0160083835465),
    "br_drought_days90": (632, 0),
    "co_wet_days90": (632, 0),
    "br_cold_days30": (632, 2063),
    "br_tmin7_z_frost": (632, -180.550460820551),
    "br_rain30_z_flowering": (632, 59.9165839388532),
    "enso_state": (632, 41),
    "month_sin": (632, -84.3012701892219),
    "month_cos": (632, 14.8038475772933),
    "biennial_sin": (632, 69.1482118249319),
    "biennial_cos": (632, 92.5192210662663),
    "y_20": (612, -6.087534228925535),
    "v_20": (612, -2404.088611038841),
    "y_60": (572, -13.391584007447806),
    "v_60": (572, -2236.777343822951),
    "y_120": (512, -32.76938082791857),
    "v_120": (512, -1997.5572787102628),
}


def test_build_dataset_output_is_unchanged_by_this_run():
    """완료 기준 13: 운영 경로 build_dataset의 출력이 이 Run 전과 같다(열 이름·순서, 열마다 값 수와 합, 한 행의 값)."""
    data = build_dataset(make_sources())
    assert len(data) == 632
    assert list(data.select_dtypes("number").columns) == list(BUILD_DATASET_SUMS)
    for column, (count, total) in BUILD_DATASET_SUMS.items():
        assert data[column].notna().sum() == count, column
        assert np.isclose(data[column].sum(), total, rtol=1e-9, atol=1e-9), column
    row = data.loc["2016-06-30"]
    assert np.isclose(row["close"], 77.28357550640101, rtol=1e-12)
    assert np.isclose(row["ret_20"], -0.053886029148646486, rtol=1e-9)
    assert np.isclose(row["vol_60"], 0.021200339985163682, rtol=1e-9)
    assert np.isclose(row["brl_chg_20"], 0.0019798601866476417, rtol=1e-9)
    assert np.isclose(row["br_rain90_z"], -0.41547044944969286, rtol=1e-9)
    assert np.isclose(row["y_20"], 0.030829283054584683, rtol=1e-9)


PRICE_COLUMNS = ["ret_1", "ret_5", "ret_20", "ret_60", "vol_5", "log_vol_5", "vol_20", "log_vol_20", "vol_60",
                 "log_vol_60", "ma_gap_60", "vol_ratio_5_60", "vol_ratio_20_60"]


def _net(row) -> float:
    return (row["noncomm_long"] - row["noncomm_short"]) / row["open_interest"]


def _cot_row(cot: pd.DataFrame, day: str) -> pd.Series:
    return cot.set_index("date").loc[pd.Timestamp(day)]


# ---------- features._price_features ----------

def test_price_features_without_min_obs_match_the_operational_path(sources):
    """min_obs=None이면 운영 경로 price_features와 같은 값을 낸다(완료 기준 13)."""
    from coffee.features import _price_features

    prices = sources["prices"]
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    level = prices.set_index("date")["close"].reindex(sessions).ffill()
    daily = np.log(level).diff()
    expected = price_features(prices, sessions).drop(columns="close")
    pd.testing.assert_frame_equal(_price_features(level, daily)[expected.columns], expected)


def test_research_min_obs_lets_volatility_skip_a_missing_return(sources):
    """창 안에 결측 수익률(교체일)이 하나 있으면 운영 설정은 변동성이 결측이고, 연구 설정은 나머지로 계산한다."""
    from coffee.features import RESEARCH_MIN_OBS, _price_features

    assert RESEARCH_MIN_OBS == {5: 4, 20: 19, 60: 58}
    prices = sources["prices"]
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    level = prices.set_index("date")["close"].reindex(sessions)
    daily = np.log(level).diff()
    gap = 100
    daily.iloc[gap] = np.nan
    strict = _price_features(level, daily)
    research = _price_features(level, daily, RESEARCH_MIN_OBS)
    for days in (5, 20, 60):
        assert strict[f"vol_{days}"].iloc[gap:gap + days].isna().all()
        assert research[f"vol_{days}"].iloc[gap:gap + days].notna().all()
    window = daily.iloc[gap - 3:gap + 2].dropna()  # gap+1일의 5거래일 창에서 결측을 뺀 4개
    assert np.isclose(research["vol_5"].iloc[gap + 1], window.std(ddof=1))


# ---------- features.candidate_features: 시점 규칙 ----------

def test_cot_is_used_from_seven_days_after_the_report_date(sources):
    """평소 COT는 집계일 + 7일부터 붙는다. + 6일에는 직전 주의 값이다."""
    from coffee.features import candidate_features

    cot = sources["candidate_cot"]
    sessions = trading_sessions("2014-07-01", "2016-12-31")
    features = candidate_features(sources, sessions)["cot_net_oi"]
    this_week, last_week = _cot_row(cot, "2015-03-03"), _cot_row(cot, "2015-02-24")
    assert np.isclose(features["2015-03-09"], _net(last_week))  # 집계일 + 6일(월)
    assert np.isclose(features["2015-03-10"], _net(this_week))  # 집계일 + 7일(화)


def test_cot_report_delayed_by_shutdown_waits_for_its_release_day():
    """delayed 표의 집계분(2018-12-24 → 2019-02-01)은 그 날짜 전에는 붙지 않는다."""
    from coffee.config import SETTINGS
    from coffee.features import candidate_features

    assert {"from": "2018-12-24", "to": "2018-12-24", "available": "2019-02-01"} in SETTINGS["candidates"]["cot"]["delayed"]
    sources = make_sources("2018-06-01", "2019-06-28")
    cot = sources["candidate_cot"]
    # 실제 일정처럼 크리스마스 주의 집계일을 월요일(12-24)로 옮긴다
    cot.loc[cot["date"] == "2018-12-25", "date"] = pd.Timestamp("2018-12-24")
    sessions = trading_sessions("2018-06-01", "2019-06-28")
    features = candidate_features(sources, sessions)["cot_net_oi"]
    expected = _net(_cot_row(cot, "2018-12-24"))
    assert not features["2018-12-31":"2019-01-31"].eq(expected).any()  # 평소 규칙(+ 7일)이면 12-31부터 붙었을 값
    assert np.isclose(features["2019-02-01"], expected)


def test_revised_cot_report_waits_for_the_revision_notice():
    """정정된 집계분(2019-03-26 → 2019-04-03)은 평소 공개일(04-02)이 아니라 정정 공지일부터 붙는다."""
    from coffee.features import candidate_features

    sources = make_sources("2018-06-01", "2019-06-28")
    cot = sources["candidate_cot"]
    sessions = trading_sessions("2018-06-01", "2019-06-28")
    features = candidate_features(sources, sessions)["cot_net_oi"]
    assert np.isclose(features["2019-04-02"], _net(_cot_row(cot, "2019-03-19")))
    assert np.isclose(features["2019-04-03"], _net(_cot_row(cot, "2019-03-26")))


def test_cot_value_expires_fourteen_days_after_it_becomes_available():
    """쓸 수 있게 된 날부터 14일이 지난 COT 값은 결측이다."""
    from coffee.features import candidate_features

    sources = make_sources("2014-07-01", "2015-12-31")
    cot = sources["candidate_cot"]
    sources["candidate_cot"] = cot[(cot["date"] < "2015-03-04") | (cot["date"] > "2015-04-30")]  # 03-03 다음 집계분을 뺀다
    sessions = trading_sessions("2014-07-01", "2015-12-31")
    features = candidate_features(sources, sessions)["cot_net_oi"]
    assert np.isclose(features["2015-03-24"], _net(_cot_row(cot, "2015-03-03")))  # 공개 + 14일
    assert np.isnan(features["2015-03-25"])  # 공개 + 15일


def test_cot_change_is_the_twenty_session_difference(sources):
    from coffee.features import candidate_features

    sessions = trading_sessions("2014-07-01", "2016-12-31")
    features = candidate_features(sources, sessions)
    pd.testing.assert_series_equal(features["cot_net_oi_chg_4w"], features["cot_net_oi"].diff(20),
                                   check_names=False)


def test_dollar_close_is_used_from_the_next_day(sources):
    """달러 인덱스 종가는 관측 다음 날부터 붙는다. 관측일 당일의 피처는 그 값을 모른다."""
    from coffee.features import candidate_features

    sessions = trading_sessions("2014-07-01", "2016-12-31")
    before = candidate_features(sources, sessions)
    changed = dict(sources)
    dollar = sources["candidate_dollar"].copy()
    dollar.loc[dollar["date"] == "2015-06-09", "close"] *= 1.5
    changed["candidate_dollar"] = dollar
    after = candidate_features(changed, sessions)
    for column in ("dollar_chg_20", "dollar_chg_60"):
        assert np.isclose(after.loc["2015-06-09", column], before.loc["2015-06-09", column])
        assert np.isclose(after.loc["2015-06-10", column] - before.loc["2015-06-10", column], np.log(1.5))


def test_vix_is_used_from_the_day_after_release(sources):
    """VIX는 공개일 다음 날부터 붙는다(기존 거시 지표와 같은 규칙)."""
    from coffee.features import candidate_features

    sessions = trading_sessions("2014-07-01", "2016-12-31")
    vix = sources["candidate_vix"].copy()
    row = vix["date"] == "2015-06-09"
    release = vix.loc[row, "release_date"].iloc[0]  # 2015-06-10
    vix.loc[row, "value"] = 99.0
    changed = dict(sources, candidate_vix=vix)
    before = candidate_features(sources, sessions)
    after = candidate_features(changed, sessions)
    assert np.isclose(after.loc[release, "log_vix"], before.loc[release, "log_vix"])
    assert np.isclose(after.loc[release + pd.Timedelta(days=1), "log_vix"], np.log(99.0))
    pd.testing.assert_series_equal(after["vix_chg_20"], after["log_vix"].diff(20), check_names=False)


# ---------- coffee.dataset.build ----------

def test_build_has_every_contract_column(sources):
    from coffee.dataset import build
    from coffee.features import CANDIDATE_FEATURES

    assert CANDIDATE_FEATURES == ["cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60",
                                  "log_vix", "vix_chg_20"]
    data = build(sources)
    targets = [f"{kind}_{h}" for h in HORIZONS for kind in ("y", "z", "target_date")]
    expected = (["close", "log_price", "ret", "roll_day", "delivery_window"] + PRICE_COLUMNS + ALL_FEATURES
                + EXTRA_FEATURES + CANDIDATE_FEATURES + targets + ["sigma", "m_1", "target_date_m"])
    assert set(expected) <= set(data.columns), sorted(set(expected) - set(data.columns))
    assert "news_score" not in data.columns  # 뉴스는 이 표에 넣지 않는다(Run 5)
    pd.testing.assert_series_equal(data["close"], build_dataset(sources)["close"])


def test_build_never_uses_data_after_the_origin(sources):
    """기준일 이후의 모든 원자료(운영·후보)를 바꿔도 기준일까지의 피처·log_price·sigma가 같다(완료 기준 12)."""
    from coffee.dataset import build
    from coffee.features import CANDIDATE_FEATURES

    cutoff = pd.Timestamp("2016-06-30")
    before = build(sources)
    changed = {name: frame.copy() for name, frame in sources.items()}
    for frame in changed.values():
        later = frame["date"] > cutoff
        numeric = frame.select_dtypes("number").columns
        frame.loc[later, numeric] = frame.loc[later, numeric] * 1.7 + 3
    after = build(changed)
    columns = PRICE_COLUMNS + ALL_FEATURES + EXTRA_FEATURES + CANDIDATE_FEATURES + ["log_price", "sigma"]
    pd.testing.assert_frame_equal(before.loc[:cutoff, columns], after.loc[:cutoff, columns])
    assert before.loc[:cutoff, CANDIDATE_FEATURES].notna().any().all()  # 비교한 후보 피처에 값이 있다


def test_build_price_features_skip_the_roll_day_jump(sources):
    """가격 피처는 보정 가격으로 계산한다. 교체일부터 종가를 1.5배로 올려도 ret_*·vol_*가 그대로다."""
    from coffee.dataset import build

    data = build(sources)
    roll_days = data.index[data["roll_day"]]
    roll = roll_days[roll_days > data.index[80]][0]
    jumped = dict(sources)
    prices = sources["prices"].copy()
    later = prices["date"] >= roll
    prices.loc[later, ["open", "high", "low", "close"]] *= 1.5
    jumped["prices"] = prices
    after = build(jumped)
    assert np.isclose(after.loc[roll, "close"] / data.loc[roll, "close"], 1.5)
    pd.testing.assert_frame_equal(after[PRICE_COLUMNS], data[PRICE_COLUMNS])


def test_build_volatility_has_values_in_windows_with_a_roll_day(sources):
    """교체일이 든 창에서도 vol_5·vol_20·vol_60에 값이 있다(교체일의 수익률만 빼고 계산)."""
    from coffee.dataset import build

    data = build(sources)
    roll_days = data.index[data["roll_day"]]
    assert len(roll_days) >= 5 and data.loc[roll_days, "ret"].isna().all()
    for days in (5, 20, 60):
        assert data[f"vol_{days}"].iloc[days + 1:].notna().all(), days
    roll = roll_days[roll_days > data.index[80]][0]
    position = data.index.get_loc(roll)
    window = data["ret"].iloc[position - 3:position + 2].dropna()  # 교체일 다음 날의 5거래일 창
    assert len(window) == 4
    assert np.isclose(data["vol_5"].iloc[position + 1], window.std(ddof=1))


def test_build_leaves_the_raw_price_file_unchanged(tmp_path):
    """명세 2(d): 원자료 파일을 읽어 연구용 데이터셋을 만든 뒤에도 prices.parquet의 내용(SHA-256)이 같다."""
    import hashlib

    from coffee.dataset import build
    from coffee.sources import candidate_jobs, load_sources, source_jobs

    for name, frame in make_sources().items():
        frame.to_parquet(tmp_path / f"{name}.parquet", index=False)
    price_file = tmp_path / "prices.parquet"
    before = hashlib.sha256(price_file.read_bytes()).hexdigest()
    data = build(load_sources(tmp_path, jobs=list(source_jobs()) + list(candidate_jobs())))
    assert data["log_price"].notna().any()
    assert hashlib.sha256(price_file.read_bytes()).hexdigest() == before


# 이 Run 전의 코드(커밋 0f51bfb)로 coffee.dataset.build(make_sources())를 계산한 값
BUILD_COLUMNS = [
    "close", "log_price", "ret", "roll_day", "delivery_window", "ret_1",
    "ret_5", "ret_20", "ret_60", "vol_5", "log_vol_5", "vol_20",
    "log_vol_20", "vol_60", "log_vol_60", "ma_gap_60", "vol_ratio_5_60", "vol_ratio_20_60",
    "brl_chg_20", "cop_chg_20", "rate_chg_20", "oil_chg_20", "freight_chg_60", "brl_chg_60",
    "brl_chg_120", "cop_chg_60", "rate_chg_60", "oil_chg_60", "freight_chg_120", "br_sul_minas_rain_anom",
    "br_sul_minas_spi90", "br_sul_minas_temp_anom", "br_sul_minas_heat_anom", "br_sul_minas_cold_anom", "br_cerrado_rain_anom", "br_cerrado_spi90",
    "br_cerrado_temp_anom", "br_cerrado_heat_anom", "br_cerrado_cold_anom", "br_alta_mogiana_rain_anom", "br_alta_mogiana_spi90", "br_alta_mogiana_temp_anom",
    "br_alta_mogiana_heat_anom", "br_alta_mogiana_cold_anom", "co_huila_rain_anom", "co_huila_spi90", "co_huila_temp_anom", "co_huila_heat_anom",
    "co_caldas_rain_anom", "co_caldas_spi90", "co_caldas_temp_anom", "co_caldas_heat_anom", "co_antioquia_rain_anom", "co_antioquia_spi90",
    "co_antioquia_temp_anom", "co_antioquia_heat_anom", "enso", "enso_chg_3m", "br_rain90_z", "br_temp30_z",
    "br_heat30_z", "br_tmin7_z", "co_rain90_z", "co_temp30_z", "br_drought_days90", "co_wet_days90",
    "br_cold_days30", "br_tmin7_z_frost", "br_rain30_z_flowering", "enso_state", "month_sin", "month_cos",
    "biennial_sin", "biennial_cos", "cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60",
    "log_vix", "vix_chg_20", "y_20", "z_20", "target_date_20",
    "y_60", "z_60", "target_date_60", "y_120", "z_120", "target_date_120", "sigma",
    "m_1", "target_date_m",
]
# 숫자 열 → (값이 있는 행 수, 합)
BUILD_SUMS = {
    "close": (632, 58434.041684030926),
    "log_price": (632, 2859.1462750844644),
    "ret": (618, -0.3984151410390524),
    "ret_1": (631, -0.3984151410390524),
    "ret_5": (627, -1.9487208450224607),
    "ret_20": (612, -6.888915849006822),
    "ret_60": (572, -16.680572841405358),
    "vol_5": (628, 11.9562481924573),
    "log_vol_5": (628, -2532.684729233235),
    "vol_20": (612, 12.205880115551313),
    "log_vol_20": (612, -2402.826440140526),
    "vol_60": (572, 11.518775307922937),
    "log_vol_60": (572, -2235.6737502924716),
    "ma_gap_60": (573, -11.200473539759408),
    "vol_ratio_5_60": (572, 548.7494882500762),
    "vol_ratio_20_60": (572, 571.9459619235754),
    "brl_chg_20": (610, -0.42623477941462284),
    "cop_chg_20": (611, -6.028701907915505),
    "rate_chg_20": (610, -7.100343638187311),
    "oil_chg_20": (610, 8.283600378594606),
    "freight_chg_60": (572, -4.0647908543571925),
    "brl_chg_60": (570, -1.875870481043632),
    "brl_chg_120": (510, -5.40386532820724),
    "cop_chg_60": (571, -18.084478619963768),
    "rate_chg_60": (570, -22.481377875667015),
    "oil_chg_60": (570, 23.623975438920983),
    "freight_chg_120": (512, -8.564526178149336),
    "br_sul_minas_rain_anom": (632, 3396.2254659936716),
    "br_sul_minas_spi90": (632, 438.34733529342344),
    "br_sul_minas_temp_anom": (632, 81.13220444634489),
    "br_sul_minas_heat_anom": (632, 408.667046188887),
    "br_sul_minas_cold_anom": (632, 91.4308716300462),
    "br_cerrado_rain_anom": (632, 526.6433769926756),
    "br_cerrado_spi90": (632, 63.40853308979737),
    "br_cerrado_temp_anom": (632, 38.08958865475914),
    "br_cerrado_heat_anom": (632, -525.6482861910059),
    "br_cerrado_cold_anom": (632, -59.08539150126978),
    "br_alta_mogiana_rain_anom": (632, -378.37981016802587),
    "br_alta_mogiana_spi90": (632, 51.80045051022708),
    "br_alta_mogiana_temp_anom": (632, 34.11416046857743),
    "br_alta_mogiana_heat_anom": (632, 47.12890672175453),
    "br_alta_mogiana_cold_anom": (632, 57.48479250915088),
    "co_huila_rain_anom": (632, -753.0765772425718),
    "co_huila_spi90": (632, -46.32629479567568),
    "co_huila_temp_anom": (632, -30.22410300897034),
    "co_huila_heat_anom": (632, -424.32031595953185),
    "co_caldas_rain_anom": (632, -1202.8951899172803),
    "co_caldas_spi90": (632, -139.53493716173188),
    "co_caldas_temp_anom": (632, -23.568925453041334),
    "co_caldas_heat_anom": (632, -382.0724948355314),
    "co_antioquia_rain_anom": (632, -542.74592916719),
    "co_antioquia_spi90": (632, 1.1349321677382278),
    "co_antioquia_temp_anom": (632, 9.092479891708265),
    "co_antioquia_heat_anom": (632, 283.6452036654483),
    "enso": (632, 6.124606236384352),
    "enso_chg_3m": (569, 100.00432929327846),
    "br_rain90_z": (632, 184.14921065417133),
    "br_temp30_z": (632, 143.12436845024928),
    "br_heat30_z": (632, 5.104619372078247),
    "br_tmin7_z": (632, -528.1735329524446),
    "co_rain90_z": (632, -60.697902164713106),
    "co_temp30_z": (632, -47.01600838354649),
    "br_drought_days90": (632, 0.0),
    "co_wet_days90": (632, 0.0),
    "br_cold_days30": (632, 2063.0),
    "br_tmin7_z_frost": (632, -180.55046082055068),
    "br_rain30_z_flowering": (632, 59.91658393885318),
    "enso_state": (632, 41.0),
    "month_sin": (632, -84.30127018922194),
    "month_cos": (632, 14.803847577293332),
    "biennial_sin": (632, 69.14821182493193),
    "biennial_cos": (632, 92.51922106626625),
    "cot_net_oi": (628, 0.05062502747715758),
    "cot_net_oi_chg_4w": (608, 0.7667552256029189),
    "dollar_chg_20": (611, 3.715439986504074),
    "dollar_chg_60": (571, 10.936281552408637),
    "log_vix": (630, 1462.3193456050894),
    "vix_chg_20": (610, -17.274714753382558),
    "y_20": (612, -6.888915849006822),
    "z_20": (591, -282.2624309077195),
    "y_60": (572, -16.68057284140536),
    "z_60": (551, -844.8092211149574),
    "y_120": (512, -39.50736366336426),
    "z_120": (491, -1957.868961123431),
    "sigma": (611, 12.194740538623378),
    "m_1": (29, -0.13946874493607098),
}
# target_date_* 열 → (값이 있는 행 수, 마지막 유효 날짜)
BUILD_TARGET_DATES = {
    "target_date_20": (612, "2016-12-30"),
    "target_date_60": (572, "2016-12-30"),
    "target_date_120": (512, "2016-12-30"),
    "target_date_m": (29, "2016-12-30"),
}


def test_build_output_without_horizons_is_unchanged_by_this_run():
    """완료 기준 1: horizons를 주지 않은 build의 출력이 이 Run 전과 같다(열 이름·순서, 열마다 값 수와 합, 목표일)."""
    from coffee.dataset import build

    data = build(make_sources())
    assert len(data) == 632
    assert list(data.columns) == BUILD_COLUMNS
    assert list(data.select_dtypes("number").columns) == list(BUILD_SUMS)
    for column, (count, total) in BUILD_SUMS.items():
        assert data[column].notna().sum() == count, column
        assert np.isclose(data[column].sum(), total, rtol=1e-9, atol=1e-9), column
    for column, (count, last) in BUILD_TARGET_DATES.items():
        assert data[column].notna().sum() == count, column
        assert data[column].dropna().iloc[-1] == pd.Timestamp(last), column


def test_build_without_horizons_equals_build_with_default_horizons(sources):
    from coffee.dataset import build

    pd.testing.assert_frame_equal(build(sources), build(sources, horizons=HORIZONS))


def test_build_has_target_columns_for_each_given_horizon(sources):
    """주기 10·40을 주면 그 주기마다 y·z·target_date 열이 있고 z는 y / sigma다. 가격 피처의 창은 그대로다."""
    from coffee.dataset import build

    data = build(sources, horizons=(10, 40))
    for h in (10, 40):
        assert {f"y_{h}", f"z_{h}", f"target_date_{h}"} <= set(data.columns), h
        assert data[f"y_{h}"].notna().any() and data[f"z_{h}"].notna().any(), h
        pd.testing.assert_series_equal(data[f"z_{h}"], data[f"y_{h}"] / data["sigma"], check_names=False)
    assert set(PRICE_COLUMNS) <= set(data.columns)


def test_build_serving_dataset_works_with_and_without_candidates(sources):
    """운영 소스만으로 20·60·120일 서빙·압축 피처를 만들고, 후보 소스가 있으면 build + engineered + compressed와 같다."""
    from coffee.dataset import build, build_serving_dataset
    from coffee.features import (BASE_CLIMATE_FEATURES, CLIMATE_CYCLE_FEATURES, COMPRESSED_SERVING_FEATURES,
                                 compressed_features, engineered_features)

    full_ref = build(sources)
    full_ref = full_ref.join(engineered_features(full_ref, sources)).join(compressed_features(full_ref))
    with_cand = build_serving_dataset(sources)
    pd.testing.assert_frame_equal(with_cand, full_ref)

    ops_only = {k: v for k, v in sources.items() if not k.startswith("candidate_")}
    no_cand = build_serving_dataset(ops_only)
    needed = (
        set(BASE_CLIMATE_FEATURES)
        | set(CLIMATE_CYCLE_FEATURES)
        | set(COMPRESSED_SERVING_FEATURES)
        | {"sigma", "y_20", "y_60", "y_120"}
    )
    assert needed <= set(no_cand.columns)
    pd.testing.assert_frame_equal(no_cand[list(BASE_CLIMATE_FEATURES)], with_cand[list(BASE_CLIMATE_FEATURES)])
    pd.testing.assert_frame_equal(no_cand[list(COMPRESSED_SERVING_FEATURES)], with_cand[list(COMPRESSED_SERVING_FEATURES)])
