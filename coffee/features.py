"""거래일 축, 시점 결합, 피처와 타깃.

노트북의 학습과 일일 파이프라인의 예측이 모두 build_dataset()을 거친다. 학습 때와 서빙 때
피처 계산이 달라지는 일을 막기 위해서다.

시점 규칙: 각 거래일 t에는 t일 마감(23:00 UTC)까지 알려진 값만 붙인다.
- ALFRED 거시: 공개일 다음 날부터 (공개 기록이 없는 과거는 공개 지연을 가정)
- 콜롬비아 페소(Yahoo): 다음 날부터
- ENSO: 3개월 평균의 마지막 달 + 10일부터
- NASA 기상: 관측일 + 4일부터 (편차의 기준은 직전 10년 같은 달 평균)
- 뉴스: 분석이 끝난 뒤 첫 거래일 마감부터. 소급 분류한 보관 기사는 발행 + 1일(연구용, news.daily_news)

이상치: 피처를 만드는 원자료 가운데 환율·WTI·운임·ENSO·기온은 하루 변화가 그 전까지의 변화로 만든
IQR 울타리 20배 밖이면 직전 값으로 바꾼다(clean_sources). 커피 가격(예측 대상), 금리(계단형),
강수(원래 튀는 자료)는 그대로 두고, 강수는 음수만 직전 값으로 바꾼다.
"""
import bisect

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

from .config import HORIZONS, REGIONS, SETTINGS
from .news import daily_news

WEATHER_LAG = pd.Timedelta(days=SETTINGS["weather"]["availability_lag_days"])
HEAT_C = SETTINGS["weather"]["heat_threshold_c"]
CLIMATOLOGY_YEARS = SETTINGS["weather"]["climatology_years"]
CLIMATE_HALF_WINDOW = 15  # 날짜 단위 평년값: 같은 날짜 앞뒤 15일
# z를 만들 때 표준편차의 하한. 7월처럼 고온일이 한 번도 없던 시기에 0으로 나누지 않게 한다.
Z_FLOOR = {"rain30": 1.0, "rain90": 1.0, "temp30": 0.1, "heat30": 1.0, "tmin7": 0.1}
# 브라질 서리철(6–8월)과 아라비카 개화기(9–10월). 출처는 노트북 03b 사전 등록.
SEASON_MONTHS = {"frost": (6, 7, 8), "flowering": (9, 10)}
# 이보다 오래된 값은 결측으로 둔다. 월별 지표는 공개 주기가 길어 여유를 더 둔다.
MAX_AGE = {"daily": pd.Timedelta(days=14), "monthly": pd.Timedelta(days=80), "weather": pd.Timedelta(days=4)}
# 이상치 울타리: 하루 변화가 [Q1 − 20·IQR, Q3 + 20·IQR] 밖. 1.5배면 페소 7.9%, 강수 31%가 걸려 실제
# 움직임까지 지운다. 20배에서 걸리는 것은 페소의 잘못된 시세(2013-07-12 종가 3.67 등)와 WTI 2020-04-20이다.
SPIKE_FENCE = 20
# 원자료 이름 → (열, 로그 변화로 볼지, 울타리를 쓰기 전에 쌓을 변화 수)
SPIKE_SERIES = {"fx_cop": ("close", True, 250), "macro_brl": ("value", True, 250), "macro_oil": ("value", False, 250),
                "macro_freight": ("value", True, 36), "enso": ("value", False, 36)}
WEATHER_SPIKES = ["T2M", "T2M_MIN", "T2M_MAX"]


def _weather_names(region: dict) -> list[str]:
    names = ["rain_anom", "spi90", "temp_anom", "heat_anom"]
    if region["country"] == "Brazil":  # 한파·서리 피해는 브라질 고원 산지에서만 의미가 있다
        names.append("cold_anom")
    return [f"{region['id']}_{name}" for name in names]


FEATURE_GROUPS = {
    "price": ["ret_1", "ret_5", "ret_20", "ret_60", "vol_5", "vol_20", "vol_60", "ma_gap_60"],
    "macro": ["brl_chg_20", "cop_chg_20", "rate_chg_20", "oil_chg_20", "freight_chg_60"],
    "climate": [name for region in REGIONS for name in _weather_names(region)] + ["enso", "enso_chg_3m"],
    "cycle": ["month_sin", "month_cos", "biennial_sin", "biennial_cos"],
}
ALL_FEATURES = [name for group in FEATURE_GROUPS.values() for name in group]

# 수익률 모델 재설계(노트북 03b)에서 더한 묶음. 위의 묶음과 ALL_FEATURES는 바꾸지 않는다(방향 모델 입력 유지).
EXTRA_GROUPS = {
    "short": ["vol_ratio_5_60", "vol_ratio_20_60"],
    "climate_summary": ["br_rain90_z", "br_temp30_z", "br_heat30_z", "br_tmin7_z", "co_rain90_z", "co_temp30_z",
                        "br_drought_days90", "co_wet_days90", "br_cold_days30", "enso_state",
                        "br_tmin7_z_frost", "br_rain30_z_flowering"],
    "macro_long": ["brl_chg_60", "brl_chg_120", "cop_chg_60", "rate_chg_60", "oil_chg_60", "freight_chg_120"],
}
EXTRA_FEATURES = [name for group in EXTRA_GROUPS.values() for name in group]
# 통합 분포 모델(노트북 07)의 희소 신호. 기사가 없는 날과 수집 전 기간은 0(중립)이다.
NEWS_FEATURES = ["news_score"]
# 연구용 후보 소스 피처(Run 1). 예측에 쓸지는 Run 2에서 정한다.
CANDIDATE_FEATURES = ["cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60", "log_vix", "vix_chg_20"]

# Run 2–4에서 사용한 기본 정상 피처 45개(노트북 12 기준 유지·그대로 둠, 후보 소스 제외)
STATIONARY_BASE_45 = [
    "ret_1", "ret_5", "ret_20", "ret_60", "vol_5", "vol_20", "vol_60", "ma_gap_60",
    "log_vol_5", "log_vol_20", "log_vol_60", "vol_ratio_5_60", "vol_ratio_20_60",
    "brl_chg_20", "cop_chg_20", "oil_chg_20", "freight_chg_60", "brl_chg_60", "oil_chg_60", "freight_chg_120",
    "br_sul_minas_rain_anom", "br_sul_minas_spi90", "br_sul_minas_heat_anom",
    "br_cerrado_rain_anom", "br_cerrado_spi90", "br_cerrado_heat_anom",
    "br_alta_mogiana_rain_anom", "br_alta_mogiana_spi90", "br_alta_mogiana_heat_anom",
    "co_huila_rain_anom", "co_huila_spi90", "co_huila_heat_anom",
    "enso_chg_3m", "br_rain90_z", "br_heat30_z", "br_drought_days90", "co_wet_days90",
    "br_cold_days30", "enso_state", "br_tmin7_z_frost", "br_rain30_z_flowering",
    "month_sin", "month_cos", "biennial_sin", "biennial_cos",
]

# Run 1에서 비정상으로 분류됐으나 20일 차분 시 정상화되는 18개 피처(log_vix는 vix_chg_20으로 이미 포함)
DIFF_20_SOURCES = [
    "br_sul_minas_temp_anom", "br_sul_minas_cold_anom",
    "br_cerrado_temp_anom", "br_cerrado_cold_anom",
    "br_alta_mogiana_temp_anom", "br_alta_mogiana_cold_anom",
    "co_huila_temp_anom",
    "co_caldas_rain_anom", "co_caldas_spi90", "co_caldas_temp_anom",
    "co_antioquia_rain_anom", "co_antioquia_spi90", "co_antioquia_temp_anom",
    "enso", "br_temp30_z", "br_tmin7_z", "co_rain90_z", "co_temp30_z",
]

ENGINEERED_GROUPS = {
    "stationary_diff": [f"{col}_diff_20" for col in DIFF_20_SOURCES],
    "long_price": [
        "ret_120", "ret_250", "ma_gap_120", "ma_gap_250", "zscore_120", "zscore_250",
        "runup_250", "drawdown_250", "big_move_n20", "vol_120", "vol_ratio_20_120", "vol_ratio_60_120", "ret_skew_60",
    ],
    "producer_fx": [
        "kc_brl_chg_20", "kc_brl_chg_60", "kc_brl_chg_120", "kc_cop_chg_20", "kc_cop_chg_60",
        "kc_dollar_chg_60", "kc_oil_spread_60", "brl_accel_20_60", "dollar_accel_20_60",
    ],
    "climate_agro": [
        "supply_stress_idx", "br_rain90_z_ma60", "co_huila_spi90_ma60", "co_huila_heat_ma60",
        "br_rain90_z_chg_20", "co_huila_spi90_chg_20", "supply_stress_chg_20",
        "enso_x_biennial_sin", "enso_x_biennial_cos", "enso_x_month_sin", "enso_x_month_cos",
        "enso_x_br_rain90", "enso_x_co_spi90",
        "br_cold_excess_21", "br_cold_since", "br_drought_excess_63", "br_drought_since",
    ],
    "positioning_risk": [
        "cot_net_oi_chg_60", "cot_z_250", "cot_net_pct_3y", "cot_x_ret60", "vix_z_250",
    ],
}
ENGINEERED_FEATURES = [name for group in ENGINEERED_GROUPS.values() for name in group]


def trading_sessions(start, end) -> pd.DatetimeIndex:
    """NYSE 영업일에 커피 선물만 거래한 날을 더한 거래일 축."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    days = mcal.get_calendar("NYSE").valid_days(start, end).tz_localize(None).normalize()
    extra = pd.to_datetime(SETTINGS["market"]["extra_sessions"])
    days = days.union(extra[(extra >= start) & (extra <= end)])
    return pd.DatetimeIndex(days, name="date").as_unit("ns")


def future_session(origin, horizon: int) -> pd.Timestamp:
    """origin 다음 horizon번째 거래일 (아직 오지 않은 목표일 계산용)."""
    origin = pd.Timestamp(origin)
    sessions = trading_sessions(origin + pd.Timedelta(days=1), origin + pd.Timedelta(days=horizon * 2 + 20))
    return sessions[horizon - 1]


def asof(values: pd.DataFrame, sessions: pd.DatetimeIndex, max_age: pd.Timedelta) -> pd.DataFrame:
    """각 거래일에, 그날까지 이용 가능해진 가장 최근 관측을 붙인다.

    values는 observed_at(관측일), available_at(이용 가능 시점)과 값 열을 가진다.
    같은 날 여러 관측이 공개되면 가장 최근 관측일을 쓴다. 미래 값은 붙지 않는다.
    """
    right = values.sort_values(["available_at", "observed_at"])
    right = right[right["observed_at"] == right["observed_at"].cummax()]  # 오래된 관측으로 되돌아가지 않게
    joined = pd.merge_asof(pd.DataFrame({"date": sessions}), right, left_on="date", right_on="available_at",
                           direction="backward", tolerance=max_age)
    return joined.set_index("date")


RESEARCH_MIN_OBS = {5: 4, 20: 19, 60: 58}  # 연구 경로: 교체일·종가 없는 날의 결측을 건너뛰고 계산한다


def _price_features(level: pd.Series, daily: pd.Series, min_obs: dict[int, int] | None = None) -> pd.DataFrame:
    """가격 수준(결측 없이 이어진 값)과 일간 로그수익률에서 ret_*, vol_*, log_vol_*, ma_gap_60, vol_ratio_*를 만든다.

    min_obs는 변동성 창(5·20·60거래일)마다 필요한 최소 관측 수다. None이면 창 길이와 같다(지금의 운영 동작).
    """
    log_price = np.log(level)
    features = pd.DataFrame(index=level.index)
    for days in (1, 5, 20, 60):
        features[f"ret_{days}"] = log_price - log_price.shift(days)
    for days in (5, 20, 60):
        required = days if min_obs is None else min_obs[days]
        features[f"vol_{days}"] = daily.rolling(days, min_periods=required).std()
        features[f"log_vol_{days}"] = np.log(features[f"vol_{days}"])  # 변동성 모델(HAR)용
    features["ma_gap_60"] = log_price - np.log(level.rolling(60, min_periods=60).mean())
    # 단기 위험: 최근 변동성이 평소(60일)보다 얼마나 큰가
    features["vol_ratio_5_60"] = features["vol_5"] / features["vol_60"]
    features["vol_ratio_20_60"] = features["vol_20"] / features["vol_60"]
    return features


def price_features(prices: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """가격 피처.

    가격이 빠진 거래일도 축에 남겨 둔다(행을 지우면 'h거래일 뒤'의 간격이 틀어진다).
    피처는 그 시점까지 알려진 마지막 종가로 계산한다. 거시 지표를 as-of로 붙이는 것과 같은
    원칙이다. close 열과 타깃은 실제 종가만 쓰므로, 가격이 없는 날은 학습·평가에서 빠진다.
    """
    close = prices.set_index("date")["close"].reindex(sessions)
    known = close.ffill()
    daily = np.log(known).diff()
    return pd.DataFrame({"close": close}, index=sessions).join(_price_features(known, daily))


def _quantile(ordered: list, p: float) -> float:
    """정렬된 목록의 분위수(numpy 기본과 같은 선형 보간)."""
    position = (len(ordered) - 1) * p
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (position - low) * (ordered[high] - ordered[low])


def replace_spikes(values: pd.Series, log: bool = False, fence: float = SPIKE_FENCE, history: int = 250) -> pd.Series:
    """하루 변화가 그 전까지 받아들인 변화의 IQR 울타리(fence배) 밖이면 그 값을 직전 값으로 바꾼다.

    앞에서부터 차례로 판단하므로 그날까지의 값만 쓴다. 바꾼 다음 날은 직전 값과 비교하므로 하루짜리
    오류 시세는 그날만 바뀌고 되돌아온 날은 남는다. 울타리는 변화가 history개 쌓인 뒤부터 쓴다.
    ponytail: 화폐 개혁 같은 영구적인 단위 변경은 계속 걸러진다. 그런 일이 생기면 원자료를 나눠 다룬다.
    """
    raw = values.to_numpy(float)
    x = np.log(np.where(raw > 0, raw, np.nan)) if log else raw
    out, accepted, last = raw.copy(), [], None  # accepted: 받아들인 하루 변화(정렬 유지), last: 마지막으로 받아들인 위치
    for i, value in enumerate(x):
        if np.isnan(value):
            if log and raw[i] <= 0 and last is not None:  # 0 이하 환율·운임은 있을 수 없는 값
                out[i] = raw[last]
            continue
        if last is not None:
            change = value - x[last]
            if len(accepted) >= history:
                q1, q3 = _quantile(accepted, 0.25), _quantile(accepted, 0.75)
                if q3 > q1 and not q1 - fence * (q3 - q1) <= change <= q3 + fence * (q3 - q1):
                    out[i] = raw[last]
                    continue
            bisect.insort(accepted, change)
        last = i
    return pd.Series(out, index=values.index)  # 바꾸지 않은 값은 원래 값 그대로(비트 단위)


def clean_sources(sources: dict) -> dict:
    """피처를 만들기 전에 원자료의 이상치를 직전 값으로 바꾼 사본(모듈 docstring의 '이상치')."""
    cleaned = dict(sources)
    for name, (column, log, history) in SPIKE_SERIES.items():
        # 공개일이 있는 자료는 공개된 순서로 판단한다. 관측일 순서로 보면 나중에 공개될 과거 관측이
        # 먼저 공개된 값의 울타리와 직전 값에 끼어든다(지금 자료는 두 순서가 같다).
        order = ["release_date", "date"] if "release_date" in sources[name] else ["date"]
        frame = sources[name].sort_values(order, kind="stable")
        cleaned[name] = frame.assign(**{column: replace_spikes(frame[column], log=log, history=history)})
    for region in REGIONS:
        name = f"weather_{region['id']}"
        frame = sources[name].sort_values("date")
        columns = {column: replace_spikes(frame[column], history=365) for column in WEATHER_SPIKES}
        rain = frame["PRECTOTCORR"]
        negative = rain < 0  # 음수 강수는 있을 수 없는 값
        columns["PRECTOTCORR"] = rain.where(~negative, rain.mask(negative).ffill())
        cleaned[name] = frame.assign(**columns)
    return cleaned


def _series(sources: dict, name: str, sessions, lag_days: int, max_age: str, column: str = "value",
            release: str | None = "release_date") -> pd.Series:
    raw = sources[name].dropna(subset=[column])
    available = (raw[release] if release else raw["date"]) + pd.Timedelta(days=lag_days)
    values = pd.DataFrame({"observed_at": raw["date"], "available_at": available, "value": raw[column]})
    return asof(values, sessions, MAX_AGE[max_age])["value"]


def macro_features(sources: dict, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """환율·유가·운임은 비율 변화(로그 차분), 금리는 수준 차이. WTI는 음수인 날이 있어 차이로 본다."""
    brl = _series(sources, "macro_brl", sessions, 1, "daily")
    cop = _series(sources, "fx_cop", sessions, 1, "daily", column="close", release=None)
    rate = _series(sources, "macro_rate", sessions, 1, "daily")
    oil = _series(sources, "macro_oil", sessions, 1, "daily")
    freight = _series(sources, "macro_freight", sessions, 1, "monthly")
    return pd.DataFrame({
        "brl_chg_20": np.log(brl).diff(20),
        "cop_chg_20": np.log(cop).diff(20),
        "rate_chg_20": rate.diff(20),
        "oil_chg_20": oil.diff(20),
        "freight_chg_60": np.log(freight).diff(60),
        # 거시 장기(03b): 긴 지평은 느린 변화에 반응한다는 가설
        "brl_chg_60": np.log(brl).diff(60),
        "brl_chg_120": np.log(brl).diff(120),
        "cop_chg_60": np.log(cop).diff(60),
        "rate_chg_60": rate.diff(60),
        "oil_chg_60": oil.diff(60),
        "freight_chg_120": np.log(freight).diff(120),
    }, index=sessions)


def weather_rolling(daily: pd.DataFrame) -> pd.DataFrame:
    """일별 기상 → 30일 강수 합, 30일 평균기온, 90일 강수 합, 7일 최저기온의 최솟값, 30일 고온일 수.

    NASA POWER는 약 50km 격자의 평균이라, 2021년 7월 서리 때도 최저기온이 3℃ 아래로
    내려가지 않았다. 그래서 '0℃ 미만' 같은 서리 기준 대신 평년보다 얼마나 추운지를 본다.
    창 안에 결측이 있으면 결과도 결측이다. 평균이나 이전 값으로 채우지 않는다.
    """
    daily = daily.asfreq("D")
    hot = (daily["T2M_MAX"] > HEAT_C).astype(float).where(daily["T2M_MAX"].notna())
    return pd.DataFrame({
        "rain30": daily["PRECTOTCORR"].rolling(30, min_periods=30).sum(),
        "temp30": daily["T2M"].rolling(30, min_periods=30).mean(),
        "rain90": daily["PRECTOTCORR"].rolling(90, min_periods=90).sum(),
        "tmin7": daily["T2M_MIN"].rolling(7, min_periods=7).min(),
        "heat30": hot.rolling(30, min_periods=30).sum(),
    })


def trailing_climatology(rolled: pd.DataFrame, years: int = CLIMATOLOGY_YEARS) -> pd.DataFrame:
    """각 날짜에 '직전 10년 같은 달'의 평균(과 90일 강수의 표준편차)을 붙인다.

    1981–2004 같은 고정 평년값을 쓰면 2006년 이후 거의 모든 해가 가뭄으로 나왔다(기후 변화
    또는 위성 자료의 수준 변화). 그래서 기준을 10년씩 옮긴다. 그해 자료는 쓰지 않으므로
    미래 정보가 섞이지 않는다.
    """
    by = [rolled.index.year.rename("year"), rolled.index.month.rename("month")]
    monthly = rolled.groupby(by).mean()
    monthly["rain90_sq"] = (rolled["rain90"] ** 2).groupby(by).mean()
    normal = (monthly.unstack("month")                       # 행: 연도, 열: (지표, 월)
                     .rolling(years, min_periods=years - 2).mean()
                     .shift(1)                                # 그해 자료는 쓰지 않는다
                     .stack("month", future_stack=True))
    normal["rain90_std"] = np.sqrt(normal["rain90_sq"] - normal["rain90"] ** 2)
    key = pd.MultiIndex.from_arrays(by)
    return normal.reindex(key).set_axis(rolled.index)


def climate_features(sources: dict, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """직전 10년 같은 달 대비 편차와 ENSO."""
    features = pd.DataFrame(index=sessions)
    for region in REGIONS:
        rid = region["id"]
        rolled = weather_rolling(sources[f"weather_{rid}"].set_index("date"))
        normal = trailing_climatology(rolled)
        n = {column: normal[column].to_numpy() for column in normal.columns}
        derived = pd.DataFrame({
            f"{rid}_rain_anom": rolled["rain30"].to_numpy() - n["rain30"],
            f"{rid}_spi90": (rolled["rain90"].to_numpy() - n["rain90"]) / n["rain90_std"],  # 음수면 가뭄
            f"{rid}_temp_anom": rolled["temp30"].to_numpy() - n["temp30"],
            f"{rid}_heat_anom": rolled["heat30"].to_numpy() - n["heat30"],
            f"{rid}_cold_anom": rolled["tmin7"].to_numpy() - n["tmin7"],  # 음수일수록 평년보다 추움
        }, index=rolled.index)[_weather_names(region)]
        derived["observed_at"] = derived.index
        derived["available_at"] = derived.index + WEATHER_LAG
        aligned = asof(derived, sessions, MAX_AGE["weather"])
        features[_weather_names(region)] = aligned[_weather_names(region)]
    enso = _series(sources, "enso", sessions, 0, "monthly")
    features["enso"] = enso
    features["enso_chg_3m"] = enso.diff(63)
    return features


def daily_climatology(rolled: pd.DataFrame, years: int = CLIMATOLOGY_YEARS,
                      half_window: int = CLIMATE_HALF_WINDOW) -> tuple[pd.DataFrame, pd.DataFrame]:
    """각 날짜에 '직전 10년의 같은 날짜 ±15일' 평균과 표준편차를 붙인다. 그해 자료는 쓰지 않는다.

    같은 달 평균(trailing_climatology)은 달이 바뀌는 날 기준이 한 번에 뛰어서, 날씨가 그대로여도 편차가
    바뀐다(2021-08-01 남미나스 한파 편차 −5.94 → −6.66). 날짜 단위로 앞뒤 15일을 묶으면 기준이 매일
    조금씩만 움직인다. 날짜 축은 원형으로 잇고(12월 말과 1월 초가 이웃), 2월 29일은 2월 28일로 본다.
    """
    index = rolled.index
    doy = np.asarray(index.dayofyear - (index.is_leap_year & (index.dayofyear >= 60)))  # 1–365
    year = np.asarray(index.year)
    all_years = np.arange(year.min(), year.max() + 1)
    width = 2 * half_window + 1

    def window_sum(a):  # 날짜 축의 원형 이동합(앞뒤 half_window일)
        padded = np.concatenate([a[:, -half_window:], a, a[:, :half_window]], axis=1)
        cumsum = np.concatenate([np.zeros((len(a), 1)), np.cumsum(padded, axis=1)], axis=1)
        return cumsum[:, width:] - cumsum[:, :-width]

    def previous_years(a):  # 직전 years년의 합. 그해는 뺀다
        return pd.DataFrame(a).rolling(years, min_periods=1).sum().shift(1).to_numpy()

    means, stds = {}, {}
    for column in rolled.columns:
        table = (rolled[column].groupby([year, doy]).mean().unstack()
                 .reindex(index=all_years, columns=range(1, 366)).to_numpy())
        present = ~np.isnan(table)
        filled = np.where(present, table, 0.0)
        days = window_sum(present.astype(float))
        count = previous_years(days)
        with np.errstate(invalid="ignore", divide="ignore"):  # 자료가 없는 칸은 아래에서 결측으로 둔다
            mean = previous_years(window_sum(filled)) / count
            variance = previous_years(window_sum(filled ** 2)) / count - mean ** 2
        enough = previous_years((days > 0).astype(float)) >= years - 2  # 자료 있는 해가 8년 이상
        mean, std = np.where(enough, mean, np.nan), np.where(enough, np.sqrt(np.clip(variance, 0, None)), np.nan)
        position = (year - all_years[0], doy - 1)
        means[column], stds[column] = mean[position], std[position]
    return pd.DataFrame(means, index=index), pd.DataFrame(stds, index=index)


def _region_anomalies(sources: dict, region_id: str, normal: str, standardize: bool) -> pd.DataFrame:
    rolled = weather_rolling(sources[f"weather_{region_id}"].set_index("date"))
    if normal == "monthly":  # 기존 피처와 같은 '같은 달' 평년값(03b 비교용)
        return rolled - trailing_climatology(rolled)[rolled.columns]
    mean, std = daily_climatology(rolled)
    anomaly = rolled - mean
    return anomaly / std.clip(lower=pd.Series(Z_FLOOR), axis=1) if standardize else anomaly


def _days(condition: pd.Series, known: pd.Series, window: int) -> pd.Series:
    """최근 window일 가운데 condition이 참인 날 수. 그 사이 값이 하나라도 없으면 결측이다."""
    return condition.astype(float).where(known.notna()).rolling(window, min_periods=window).sum()


def climate_summary(sources: dict, sessions: pd.DatetimeIndex, normal: str = "daily", standardize: bool = True,
                    events: bool = True, season: bool = True) -> pd.DataFrame:
    """수익률 모델용 기후 요약(노트북 03b). 산지별 이상 정도를 나라별로 묶는다.

    - normal: 'daily'는 직전 10년 같은 날짜 ±15일, 'monthly'는 기존 피처와 같은 직전 10년 같은 달
    - standardize: 그 시기의 표준편차로 나눈 z. 산지·계절이 달라도 '얼마나 드문가'를 같은 눈금으로 본다
    - events: 표준 기준을 넘은 날 수(SPI ±1.5, 기온 z −2)와 ENSO 상태(ONI ±0.5)
    - season: 브라질 서리철에만 켜지는 한파 z, 개화기에만 켜지는 30일 강수 z
    브라질 3곳은 평균(한파는 가장 추운 곳), 콜롬비아 3곳은 평균이다. 한 산지라도 없으면 결측이다.
    관측일 + 4일에 쓸 수 있다고 보는 것은 기존 기후 피처와 같다.
    """
    if (events or season) and not standardize:
        raise ValueError("사건·생육기 피처는 z(standardize=True)로만 만든다")
    anomalies = {r["id"]: _region_anomalies(sources, r["id"], normal, standardize) for r in REGIONS}

    def country(name, column, how="mean"):
        frame = pd.concat([anomalies[r["id"]][column] for r in REGIONS if r["country"] == name], axis=1)
        return frame.min(axis=1, skipna=False) if how == "min" else frame.mean(axis=1, skipna=False)

    daily = pd.DataFrame({
        "br_rain90_z": country("Brazil", "rain90"), "br_temp30_z": country("Brazil", "temp30"),
        "br_heat30_z": country("Brazil", "heat30"), "br_tmin7_z": country("Brazil", "tmin7", "min"),
        "co_rain90_z": country("Colombia", "rain90"), "co_temp30_z": country("Colombia", "temp30"),
    })
    if events:
        daily["br_drought_days90"] = _days(daily["br_rain90_z"] <= -1.5, daily["br_rain90_z"], 90)
        daily["co_wet_days90"] = _days(daily["co_rain90_z"] >= 1.5, daily["co_rain90_z"], 90)
        daily["br_cold_days30"] = _days(daily["br_tmin7_z"] <= -2, daily["br_tmin7_z"], 30)
    if season:
        month = daily.index.month
        daily["br_tmin7_z_frost"] = daily["br_tmin7_z"].where(month.isin(SEASON_MONTHS["frost"]), 0.0)
        daily["br_rain30_z_flowering"] = country("Brazil", "rain30").where(month.isin(SEASON_MONTHS["flowering"]), 0.0)
    columns = list(daily.columns)
    daily["observed_at"], daily["available_at"] = daily.index, daily.index + WEATHER_LAG
    features = asof(daily, sessions, MAX_AGE["weather"])[columns]
    if events:
        enso = _series(sources, "enso", sessions, 0, "monthly")
        features["enso_state"] = np.sign(enso).where(enso.abs() >= 0.5, 0.0).where(enso.notna())
    return features


def cycle_features(sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """계절(12개월)과 해거리(24개월) 주기.

    아라비카는 많이 열린 해 다음 해에 덜 여는 격년 주기가 있다. 브라질 작물년도가 7월에
    시작하므로 2000년 7월을 기준으로 24개월 주기의 위치를 sin·cos로 나타낸다.
    주기의 방향(어느 해가 풍작인지)은 모델이 학습한다.
    """
    months = (sessions.year - 2000) * 12 + (sessions.month - 7)
    return pd.DataFrame({
        "month_sin": np.sin(2 * np.pi * sessions.month / 12),
        "month_cos": np.cos(2 * np.pi * sessions.month / 12),
        "biennial_sin": np.sin(2 * np.pi * months / 24),
        "biennial_cos": np.cos(2 * np.pi * months / 24),
    }, index=sessions)


def candidate_features(sources: dict, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """후보 소스 피처.

    - cot_net_oi: (noncomm_long − noncomm_short) / open_interest. 쓸 수 있는 날은 집계일 + 7일과
      설정의 delayed 표가 정한 날 가운데 늦은 쪽이다. 쓸 수 있게 된 날부터 14일이 지난 값은 결측이다.
    - cot_net_oi_chg_4w: cot_net_oi의 20거래일 변화.
    - dollar_chg_20, dollar_chg_60: 달러 인덱스 종가의 로그 변화. 관측 다음 날부터 쓴다(페소 환율과 같은 규칙).
    - log_vix, vix_chg_20: VIX의 로그와 그 20거래일 변화. 공개일 다음 날부터 쓴다(기존 거시 지표와 같은 규칙).
    """
    cot_spec = SETTINGS["candidates"]["cot"]
    raw_cot = sources["candidate_cot"].dropna(subset=["noncomm_long", "noncomm_short", "open_interest"])
    raw_cot = raw_cot[raw_cot["open_interest"] > 0]
    available = raw_cot["date"] + pd.Timedelta(days=cot_spec["availability_lag_days"])
    for delay in cot_spec["delayed"]:
        in_range = raw_cot["date"].between(pd.Timestamp(delay["from"]), pd.Timestamp(delay["to"]))
        available = available.where(~in_range, available.clip(lower=pd.Timestamp(delay["available"])))
    cot_values = pd.DataFrame({
        "observed_at": raw_cot["date"],
        "available_at": available,
        "value": (raw_cot["noncomm_long"] - raw_cot["noncomm_short"]) / raw_cot["open_interest"],
    })
    cot = asof(cot_values, sessions, MAX_AGE["daily"])["value"]
    dollar = _series(sources, "candidate_dollar", sessions, 1, "daily", column="close", release=None)
    vix = _series(sources, "candidate_vix", sessions, 1, "daily")
    log_vix = np.log(vix)
    return pd.DataFrame({
        "cot_net_oi": cot,
        "cot_net_oi_chg_4w": cot.diff(20),
        "dollar_chg_20": np.log(dollar).diff(20),
        "dollar_chg_60": np.log(dollar).diff(60),
        "log_vix": log_vix,
        "vix_chg_20": log_vix.diff(20),
    }, index=sessions)


def targets(close: pd.Series) -> pd.DataFrame:
    """y_h = ln(P[t+h] / P[t]), v_h = ln(t+1~t+h 일간 수익률의 표준편차). 가격이 없으면 결측이다."""
    sessions = pd.Series(close.index, index=close.index)
    daily = np.log(close).diff()
    frame = pd.DataFrame(index=close.index)
    for h in HORIZONS:
        frame[f"y_{h}"] = np.log(close.shift(-h) / close)
        frame[f"target_date_{h}"] = sessions.shift(-h)
        frame[f"v_{h}"] = np.log(daily.rolling(h, min_periods=h - 2).std().shift(-h))
    return frame


def build_dataset(sources: dict) -> pd.DataFrame:
    """거래일 하나가 한 행인 표: 종가, 모든 피처, 지평별 타깃과 목표일."""
    sources = clean_sources(sources)
    prices = sources["prices"].dropna(subset=["close"])
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    data = price_features(prices, sessions)
    data = data.join(macro_features(sources, sessions)).join(climate_features(sources, sessions))
    data = data.join(climate_summary(sources, sessions)).join(cycle_features(sessions))
    return data.join(targets(data["close"]))


def add_news(data: pd.DataFrame, articles: pd.DataFrame | None, mode: str) -> pd.DataFrame:
    """뉴스 점수(news.daily_news)를 news_score 열로 붙인다. 기사가 없는 날은 0(중립)이다.

    mode는 daily_news와 같다. 서비스의 실시간 예측은 live, 소급 분류한 보관 기사로 학습·평가할 때는 research.
    """
    if articles is None or articles.empty:
        return data.assign(news_score=0.0)
    return data.assign(news_score=daily_news(articles, data.index, mode)["news_score"].fillna(0.0))


# 극단치 피처(Run 4). 기준값은 바꿔 보지 않는 실험이라 인자로 열지 않고 여기 한 곳에 둔다.
TAIL_FEATURES = ["big_move_n20", "drawdown_250", "cot_net_pct_3y", "br_cold_excess_21", "br_cold_since",
                 "br_drought_excess_63", "br_drought_since"]
BIG_MOVE_SIGMA = 2        # |ret_t| > 2·sigma_{t−1}이면 큰 움직임
BIG_MOVE_WINDOW = 20
DRAWDOWN_WINDOW = 250
COT_PCT_WINDOW = 756      # 직전 약 3년
COT_PCT_MIN_OBS = 504     # 직전 창에서 결측이 아닌 값이 이보다 적으면 결측
COLD_Z = -2
COLD_WINDOW = 21
DROUGHT_Z = -1.5
DROUGHT_WINDOW = 63
SINCE_CAP = 250


def _cot_percentile(cot: pd.Series) -> pd.Series:
    """직전 COT_PCT_WINDOW행(오늘 제외)의 결측 아닌 값 가운데 오늘 값보다 작은 값의 비율."""
    values = cot.to_numpy(float)
    out = np.full(len(values), np.nan)
    for t in range(len(values)):
        past = values[max(0, t - COT_PCT_WINDOW):t]
        past = past[~np.isnan(past)]
        if not np.isnan(values[t]) and len(past) >= COT_PCT_MIN_OBS:
            out[t] = np.mean(past < values[t])
    return pd.Series(out, index=cot.index)


def _rows_since(z: pd.Series, threshold: float) -> pd.Series:
    """z ≤ threshold였던 가장 최근 행부터 지난 행 수(SINCE_CAP에서 자름). 첫 유효값 앞은 결측."""
    position = np.arange(len(z))
    last_hit = pd.Series(np.where(z <= threshold, position, np.nan), index=z.index).ffill()
    since = (position - last_hit).clip(upper=SINCE_CAP).fillna(SINCE_CAP)
    return since.where(z.notna().cummax())


def tail_features(frame: pd.DataFrame) -> pd.DataFrame:
    """극단치 피처 7개(TAIL_FEATURES의 순서와 이름). frame은 거래일이 한 행인 표이고
    열 ret, log_price, sigma, cot_net_oi, br_tmin7_z_frost, br_rain90_z를 가진다(dataset.build의 결과).
    돌려주는 표의 인덱스는 frame과 같다. 모든 값은 그 행과 그 앞 행의 입력만으로 계산한다."""
    prev_sigma = frame["sigma"].shift(1)
    # 수익률 결측은 0(비교가 False), 전날 sigma 결측은 결측
    big = (frame["ret"].abs() > BIG_MOVE_SIGMA * prev_sigma).astype(float).where(prev_sigma.notna())
    log_price = frame["log_price"]
    frost, rain = frame["br_tmin7_z_frost"], frame["br_rain90_z"]
    cot_pct = _cot_percentile(frame["cot_net_oi"]) if "cot_net_oi" in frame.columns else pd.Series(np.nan, index=frame.index)
    return pd.DataFrame({
        "big_move_n20": big.rolling(BIG_MOVE_WINDOW, min_periods=BIG_MOVE_WINDOW).sum(),
        "drawdown_250": log_price - log_price.rolling(DRAWDOWN_WINDOW, min_periods=DRAWDOWN_WINDOW).max(),
        "cot_net_pct_3y": cot_pct,
        "br_cold_excess_21": (COLD_Z - frost).clip(lower=0).rolling(COLD_WINDOW, min_periods=COLD_WINDOW).sum(),
        "br_cold_since": _rows_since(frost, COLD_Z),
        "br_drought_excess_63": (DROUGHT_Z - rain).clip(lower=0).rolling(DROUGHT_WINDOW, min_periods=DROUGHT_WINDOW).sum(),
        "br_drought_since": _rows_since(rain, DROUGHT_Z),
    }, index=frame.index)


def _rolling_z(series: pd.Series, window: int = 250, min_periods: int = 120) -> pd.Series:
    """과거 창(오늘 포함)만의 평균·표준편차로 계산한 인과적 z-score."""
    mean = series.rolling(window, min_periods=min_periods).mean()
    std = series.rolling(window, min_periods=min_periods).std()
    return ((series - mean) / std.where(std > 0)).where(series.notna())


def engineered_features(frame: pd.DataFrame, sources: dict | None = None) -> pd.DataFrame:
    """20·60·120거래일 재편용 도메인 엔지니어링 피처.

    frame은 coffee.dataset.build의 결과(보정 가격·거시·기후·후보 피처 포함)이며,
    모든 계산은 각 행 t 이하의 과거 값만 사용한다. 반환 열 순서는 ENGINEERED_FEATURES와 같다.
    """
    _ = sources  # 호출 인터페이스를 dataset.build 입력과 맞추되 실제 계산은 frame의 as-of 열만 쓴다
    log_p = frame["log_price"]
    level = np.exp(log_p)
    ret = frame["ret"]
    tail = tail_features(frame)

    out = {}
    for col in DIFF_20_SOURCES:
        out[f"{col}_diff_20"] = frame[col].diff(20)

    ret_120 = log_p - log_p.shift(120)
    vol_120 = ret.rolling(120, min_periods=114).std()
    out.update({
        "ret_120": ret_120,
        "ret_250": log_p - log_p.shift(250),
        "ma_gap_120": log_p - np.log(level.rolling(120, min_periods=120).mean()),
        "ma_gap_250": log_p - np.log(level.rolling(250, min_periods=250).mean()),
        "zscore_120": _rolling_z(log_p, 120, 120),
        "zscore_250": _rolling_z(log_p, 250, 250),
        "runup_250": log_p - log_p.rolling(250, min_periods=250).min(),
        "drawdown_250": tail["drawdown_250"],
        "big_move_n20": tail["big_move_n20"],
        "vol_120": vol_120,
        "vol_ratio_20_120": frame["vol_20"] / vol_120,
        "vol_ratio_60_120": frame["vol_60"] / vol_120,
        "ret_skew_60": ret.rolling(60, min_periods=55).skew(),
    })

    nan_series = pd.Series(np.nan, index=frame.index)
    kc_dollar_chg_60 = frame["ret_60"] + frame["dollar_chg_60"] if "dollar_chg_60" in frame.columns else nan_series
    dollar_accel_20_60 = (
        frame["dollar_chg_20"] - frame["dollar_chg_60"] / 3.0
        if {"dollar_chg_20", "dollar_chg_60"} <= set(frame.columns)
        else nan_series
    )
    out.update({
        "kc_brl_chg_20": frame["ret_20"] + frame["brl_chg_20"],
        "kc_brl_chg_60": frame["ret_60"] + frame["brl_chg_60"],
        "kc_brl_chg_120": ret_120 + frame["brl_chg_120"],
        "kc_cop_chg_20": frame["ret_20"] + frame["cop_chg_20"],
        "kc_cop_chg_60": frame["ret_60"] + frame["cop_chg_60"],
        "kc_dollar_chg_60": kc_dollar_chg_60,
        "kc_oil_spread_60": _rolling_z(frame["ret_60"], 250, 120) - _rolling_z(frame["oil_chg_60"], 250, 120),
        "brl_accel_20_60": frame["brl_chg_20"] - frame["brl_chg_60"] / 3.0,
        "dollar_accel_20_60": dollar_accel_20_60,
    })

    supply_stress = (-frame["br_rain90_z"] + frame["br_heat30_z"] + frame["co_rain90_z"] + frame["co_temp30_z"]) / 4.0
    out.update({
        "supply_stress_idx": supply_stress,
        "br_rain90_z_ma60": frame["br_rain90_z"].rolling(60, min_periods=50).mean(),
        "co_huila_spi90_ma60": frame["co_huila_spi90"].rolling(60, min_periods=50).mean(),
        "co_huila_heat_ma60": frame["co_huila_heat_anom"].rolling(60, min_periods=50).mean(),
        "br_rain90_z_chg_20": frame["br_rain90_z"].diff(20),
        "co_huila_spi90_chg_20": frame["co_huila_spi90"].diff(20),
        "supply_stress_chg_20": supply_stress.diff(20),
        "enso_x_biennial_sin": frame["enso_state"] * frame["biennial_sin"],
        "enso_x_biennial_cos": frame["enso_state"] * frame["biennial_cos"],
        "enso_x_month_sin": frame["enso_state"] * frame["month_sin"],
        "enso_x_month_cos": frame["enso_state"] * frame["month_cos"],
        "enso_x_br_rain90": frame["enso_state"] * frame["br_rain90_z"],
        "enso_x_co_spi90": frame["enso_state"] * frame["co_huila_spi90"],
        "br_cold_excess_21": tail["br_cold_excess_21"],
        "br_cold_since": tail["br_cold_since"],
        "br_drought_excess_63": tail["br_drought_excess_63"],
        "br_drought_since": tail["br_drought_since"],
    })

    cot_chg_60 = frame["cot_net_oi"].diff(60) if "cot_net_oi" in frame.columns else nan_series
    cot_z_250 = _rolling_z(frame["cot_net_oi"], 250, 120) if "cot_net_oi" in frame.columns else nan_series
    cot_x_ret60 = frame["cot_net_oi"] * frame["ret_60"] if "cot_net_oi" in frame.columns else nan_series
    vix_z_250 = _rolling_z(frame["log_vix"], 250, 120) if "log_vix" in frame.columns else nan_series
    out.update({
        "cot_net_oi_chg_60": cot_chg_60,
        "cot_z_250": cot_z_250,
        "cot_net_pct_3y": tail["cot_net_pct_3y"],
        "cot_x_ret60": cot_x_ret60,
        "vix_z_250": vix_z_250,
    })

    return pd.DataFrame(out, index=frame.index)[ENGINEERED_FEATURES]


COMPRESSED_FEATURES = ["br_rain30_anom", "vol_spread_20_60", "vol_spread_5_20"]


def compressed_features(frame: pd.DataFrame) -> pd.DataFrame:
    """상관이 높아 다중공선성을 유발하는 피처 군집을 인과적 합성·직교 변수 3개로 압축한다."""
    return pd.DataFrame({
        "br_rain30_anom": frame[
            ["br_sul_minas_rain_anom", "br_cerrado_rain_anom", "br_alta_mogiana_rain_anom"]
        ].mean(axis=1, skipna=False),
        "vol_spread_20_60": frame["log_vol_20"] - frame["log_vol_60"],
        "vol_spread_5_20": frame["log_vol_5"] - frame["log_vol_20"],
    }, index=frame.index)[COMPRESSED_FEATURES]


ALL_107_FEATURES = STATIONARY_BASE_45 + ENGINEERED_FEATURES
BASE_CLIMATE_FEATURES = STATIONARY_BASE_45 + ENGINEERED_GROUPS["climate_agro"]
CLIMATE_CYCLE_FEATURES = sorted(
    set(FEATURE_GROUPS["climate"] + FEATURE_GROUPS["cycle"] + ENGINEERED_GROUPS["climate_agro"])
    & set(ALL_107_FEATURES)
)
SERVING_FEATURE_GROUPS = {
    "price": STATIONARY_BASE_45[:13],
    "macro": STATIONARY_BASE_45[13:17],
    "climate": STATIONARY_BASE_45[20:33],
    "cycle": STATIONARY_BASE_45[41:45],
    "climate_summary": STATIONARY_BASE_45[33:41],
    "macro_long": STATIONARY_BASE_45[17:20],
    "climate_agro": list(ENGINEERED_GROUPS["climate_agro"]),
}

COMPRESSED_SERVING_GROUPS = {
    "price": ["ret_5", "ret_20", "ret_60", "log_vol_60", "vol_spread_20_60", "vol_spread_5_20"],
    "macro": ["brl_chg_60", "cop_chg_20", "oil_chg_60", "freight_chg_60"],
    "brazil_climate": [
        "br_rain30_anom", "br_rain90_z", "br_rain90_z_ma60", "br_heat30_z",
        "br_drought_excess_63", "br_drought_since",
        "br_tmin7_z_frost", "br_cold_excess_21", "br_cold_since", "br_rain30_z_flowering",
    ],
    "colombia_climate": [
        "co_huila_spi90_ma60", "co_huila_spi90_chg_20", "co_huila_heat_anom", "co_huila_heat_ma60",
    ],
    "cycle_enso": [
        "enso_state", "enso_chg_3m", "month_sin", "month_cos", "biennial_sin", "biennial_cos",
        "enso_x_biennial_sin", "enso_x_biennial_cos", "enso_x_month_sin", "enso_x_month_cos",
        "enso_x_br_rain90", "enso_x_co_spi90",
    ],
}
COMPRESSED_SERVING_FEATURES = [name for group in COMPRESSED_SERVING_GROUPS.values() for name in group]
COMPRESSED_CLIMATE_CYCLE_FEATURES = (
    COMPRESSED_SERVING_GROUPS["brazil_climate"]
    + COMPRESSED_SERVING_GROUPS["colombia_climate"]
    + COMPRESSED_SERVING_GROUPS["cycle_enso"]
)

# 데이터를 보지 않고 사전 고정한 경제 이론 부호 (+1 상승 압력, -1 하락 압력)
ECONOMIC_SIGN_PRIORS = {
    "br_rain90_z": -1, "br_rain90_z_ma60": -1, "br_rain90_z_chg_20": -1, "br_rain30_anom": -1,
    "br_sul_minas_rain_anom": -1, "br_sul_minas_spi90": -1,
    "br_cerrado_rain_anom": -1, "br_cerrado_spi90": -1,
    "br_alta_mogiana_rain_anom": -1, "br_alta_mogiana_spi90": -1,
    "br_drought_days90": 1, "br_drought_excess_63": 1, "br_drought_since": -1,
    "br_heat30_z": 1, "br_sul_minas_heat_anom": 1, "br_cerrado_heat_anom": 1, "br_alta_mogiana_heat_anom": 1,
    "br_tmin7_z_frost": -1, "br_cold_days30": 1, "br_cold_excess_21": 1, "br_cold_since": -1,
    "co_rain90_z": 1, "co_huila_rain_anom": 1, "co_huila_spi90": 1, "co_huila_spi90_ma60": 1, "co_wet_days90": 1,
    "co_huila_heat_anom": 1, "co_huila_heat_ma60": 1,
    "supply_stress_idx": 1, "supply_stress_chg_20": 1, "enso_state": 1,
    "brl_chg_20": -1, "brl_chg_60": -1, "brl_chg_120": -1, "brl_accel_20_60": -1,
    "cop_chg_20": -1, "cop_chg_60": -1,
    "dollar_chg_20": -1, "dollar_chg_60": -1, "dollar_accel_20_60": -1,
    "freight_chg_60": 1, "freight_chg_120": 1,
    "cot_net_oi": -1, "cot_net_oi_chg_4w": -1, "cot_net_oi_chg_60": -1, "cot_z_250": -1, "cot_net_pct_3y": -1,
    "ma_gap_120": -1, "ma_gap_250": -1, "zscore_120": -1, "zscore_250": -1,
    "ret_250": -1, "runup_250": -1, "drawdown_250": -1,
}


def collinearity_report(frame: pd.DataFrame, columns: list[str], corr_threshold: float = 0.7) -> dict:
    """피처 집합의 쌍별 상관계수, 조건수(condition number), VIF(분산팽창지수) 요약을 반환한다."""
    cols = list(columns)
    clean = frame[cols].dropna() if cols else pd.DataFrame(index=frame.index)
    if not cols or len(clean) < 2:
        return {
            "n_rows": int(len(clean)),
            "n_features": int(len(cols)),
            "max_abs_corr": 0.0,
            "top_corr_pair": None,
            "high_corr_pairs": [],
            "condition_number": 1.0,
            "max_vif": 1.0 if cols else 0.0,
            "max_vif_feature": cols[0] if cols else None,
            "vif_gt_5": 0,
            "vif_gt_10": 0,
            "vifs": {col: 1.0 for col in cols},
        }

    corr_df = clean.corr().fillna(0.0)
    corr_mat = corr_df.to_numpy(float, copy=True)
    np.fill_diagonal(corr_mat, 1.0)

    rows_i, cols_j = np.triu_indices(len(cols), k=1)
    if len(rows_i) > 0:
        abs_vals = np.abs(corr_mat[rows_i, cols_j])
        best_idx = int(np.argmax(abs_vals))
        max_abs_corr = float(abs_vals[best_idx])
        top_corr_pair = [cols[rows_i[best_idx]], cols[cols_j[best_idx]]]
        high_corr_pairs = sorted(
            [
                {"a": cols[i], "b": cols[j], "corr": float(corr_mat[i, j])}
                for i, j in zip(rows_i, cols_j)
                if abs(corr_mat[i, j]) >= corr_threshold
            ],
            key=lambda item: abs(item["corr"]),
            reverse=True,
        )
    else:
        max_abs_corr = 0.0
        top_corr_pair = None
        high_corr_pairs = []

    eig = np.linalg.eigvalsh(corr_mat)
    condition_number = float(np.sqrt(max(float(eig.max()), 0.0) / max(float(eig.min()), 1e-12)))
    vif_vals = np.diag(np.linalg.pinv(corr_mat))
    vifs = {col: float(v) for col, v in zip(cols, vif_vals)}
    max_vif_feature = max(vifs, key=vifs.get)
    return {
        "n_rows": int(len(clean)),
        "n_features": int(len(cols)),
        "max_abs_corr": max_abs_corr,
        "top_corr_pair": top_corr_pair,
        "high_corr_pairs": high_corr_pairs,
        "condition_number": condition_number,
        "max_vif": float(vifs[max_vif_feature]),
        "max_vif_feature": max_vif_feature,
        "vif_gt_5": int(sum(1 for v in vif_vals if v > 5.0)),
        "vif_gt_10": int(sum(1 for v in vif_vals if v > 10.0)),
        "vifs": vifs,
    }
