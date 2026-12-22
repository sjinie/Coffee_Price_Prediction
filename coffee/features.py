"""거래일마다 그날까지 알려진 자료만으로 피처를 만든다.

학습(노트북)과 매일의 예측(pipeline)이 모두 build_dataset() 하나를 쓴다. 두 곳의 계산이 달라지는 일을 막는다.

언제부터 쓰나 (available_at)
- 거시 지표(FRED): 공개일 다음 날. 공개 기록이 없는 과거는 지표마다 공개 지연을 가정한다.
- 콜롬비아 페소(Yahoo): 다음 날. 엘니뇨 지수(NOAA): 3개월 평균의 마지막 달이 끝나고 10일 뒤.
- 기상(NASA): 관측일 + 4일.
"""
import bisect

import numpy as np
import pandas as pd

from .config import HORIZONS, REGIONS, SETTINGS
from .prices import adjusted_prices, targets, trading_sessions

# ---- 모델 입력 ----

PRICE = ["ret_5", "ret_20", "ret_60", "log_vol_60", "vol_spread_20_60", "vol_spread_5_20"]
MACRO = ["brl_chg_60", "cop_chg_20", "oil_chg_60", "freight_chg_60"]
CLIMATE = [
    "br_rain30_anom", "br_rain90_z", "br_rain90_z_ma60", "br_heat30_z", "br_drought_excess_63", "br_drought_since",
    "br_tmin7_z_frost", "br_cold_excess_21", "br_cold_since", "br_rain30_z_flowering",
    "co_huila_spi90_ma60", "co_huila_spi90_chg_20", "co_huila_heat_anom", "co_huila_heat_ma60",
    "enso_state", "enso_chg_3m", "month_sin", "month_cos", "biennial_sin", "biennial_cos",
    "enso_x_biennial_sin", "enso_x_biennial_cos", "enso_x_month_sin", "enso_x_month_cos",
    "enso_x_br_rain90", "enso_x_co_spi90",
]
VOLATILITY = ["log_vol_5", "log_vol_20", "log_vol_60"]  # 최근 1주·1개월·3개월의 출렁임. 범위의 폭을 정한다

# 피처가 커질 때 가격이 움직여야 하는 방향(+1 오름, −1 내림). 자료를 보기 전에 경제 지식으로 정했다.
SIGNS = {
    "br_rain30_anom": -1, "br_rain90_z": -1, "br_rain90_z_ma60": -1, "br_heat30_z": 1,
    "br_drought_excess_63": 1, "br_drought_since": -1,
    "br_tmin7_z_frost": -1, "br_cold_excess_21": 1, "br_cold_since": -1,
    "co_huila_spi90_ma60": 1, "co_huila_heat_anom": 1, "co_huila_heat_ma60": 1, "enso_state": 1,
}

# 화면에서 "무엇이 예측을 밀었나"를 보여 줄 때의 묶음
DRIVERS = {
    "브라질 비·가뭄": ["br_rain30_anom", "br_rain90_z", "br_rain90_z_ma60", "br_drought_excess_63",
                  "br_drought_since", "br_rain30_z_flowering"],
    "브라질 서리·고온": ["br_tmin7_z_frost", "br_cold_excess_21", "br_cold_since", "br_heat30_z"],
    "콜롬비아 날씨": ["co_huila_spi90_ma60", "co_huila_spi90_chg_20", "co_huila_heat_anom", "co_huila_heat_ma60"],
    "엘니뇨": [name for name in CLIMATE if name.startswith("enso")],
    "계절·해거리": ["month_sin", "month_cos", "biennial_sin", "biennial_cos"],
    "최근 가격": PRICE,
    "환율·유가·운임": MACRO,
}

# ---- 원자료의 오류 시세 ----

SPIKE_FENCE = 20  # 사분위 범위(IQR)의 20배. 1.5배면 페소 7.9%가 걸려 실제 움직임까지 지운다
SPIKE_SERIES = {"fx_cop": ("close", True, 250), "macro_brl": ("value", True, 250), "macro_oil": ("value", False, 250),
                "macro_freight": ("value", True, 36), "enso": ("value", False, 36)}  # 열, 로그 변화인지, 울타리를 쓰기 전 관측 수


def _quantile(ordered: list, p: float) -> float:
    position = (len(ordered) - 1) * p
    low = int(position)
    return ordered[low] + (position - low) * (ordered[min(low + 1, len(ordered) - 1)] - ordered[low])


def replace_spikes(values: pd.Series, log: bool = False, history: int = 250) -> pd.Series:
    """하루 변화가 그 전까지의 변화로 만든 울타리를 벗어나면 직전 값으로 바꾼다. 예: 페소 환율 2013-07-12의 3.67.

    앞에서부터 차례로 판단하므로 그날까지의 값만 쓴다.
    shortcut: 화폐 개혁처럼 단위가 영구히 바뀌면 계속 걸러진다. 그때는 원자료를 나눠 다룬다.
    """
    raw = values.to_numpy(float)
    x = np.log(np.where(raw > 0, raw, np.nan)) if log else raw
    out, changes, last = raw.copy(), [], None  # changes: 받아들인 하루 변화(정렬 유지), last: 마지막으로 받아들인 위치
    for i, value in enumerate(x):
        if np.isnan(value):
            if log and raw[i] <= 0 and last is not None:  # 0 이하인 환율·운임은 있을 수 없다
                out[i] = raw[last]
            continue
        if last is not None:
            change = value - x[last]
            if len(changes) >= history:
                q1, q3 = _quantile(changes, 0.25), _quantile(changes, 0.75)
                margin = SPIKE_FENCE * (q3 - q1)
                if margin > 0 and not q1 - margin <= change <= q3 + margin:
                    out[i] = raw[last]
                    continue
            bisect.insort(changes, change)
        last = i
    return pd.Series(out, index=values.index)


def clean_sources(sources: dict) -> dict:
    """환율·유가·운임·엘니뇨·기온의 오류 시세를 직전 값으로 바꾼 사본. 커피 가격은 바꾸지 않는다."""
    cleaned = dict(sources)
    for name, (column, log, history) in SPIKE_SERIES.items():
        order = ["release_date", "date"] if "release_date" in sources[name] else ["date"]  # 공개된 순서대로 판단한다
        frame = sources[name].sort_values(order, kind="stable")
        cleaned[name] = frame.assign(**{column: replace_spikes(frame[column], log, history)})
    for region in REGIONS:
        frame = sources[f"weather_{region['id']}"].sort_values("date")
        rain = frame["PRECTOTCORR"]
        cleaned[f"weather_{region['id']}"] = frame.assign(
            PRECTOTCORR=rain.where(~(rain < 0), rain.mask(rain < 0).ffill()),  # 강수는 원래 튀므로 음수만 고친다
            **{column: replace_spikes(frame[column], history=365) for column in ("T2M", "T2M_MIN", "T2M_MAX")})
    return cleaned


# ---- 시점 결합 ----

MAX_AGE = {"daily": pd.Timedelta(days=14), "monthly": pd.Timedelta(days=80), "weather": pd.Timedelta(days=4)}


def asof(values: pd.DataFrame, sessions: pd.DatetimeIndex, max_age: pd.Timedelta) -> pd.DataFrame:
    """거래일마다 그날까지 공개된(available_at) 가장 최근 관측(observed_at)을 붙인다. max_age보다 오래되면 비운다."""
    right = values.sort_values(["available_at", "observed_at"])
    right = right[right["observed_at"] == right["observed_at"].cummax()]  # 늦게 공개된 옛 관측으로 되돌아가지 않는다
    return pd.merge_asof(pd.DataFrame({"date": sessions}), right, left_on="date", right_on="available_at",
                         direction="backward", tolerance=max_age).set_index("date")


def _series(sources, name, sessions, lag_days, max_age, column="value") -> pd.Series:
    raw = sources[name].dropna(subset=[column])
    released = raw["release_date"] if "release_date" in raw else raw["date"]
    values = pd.DataFrame({"observed_at": raw["date"], "available_at": released + pd.Timedelta(days=lag_days),
                           "value": raw[column]})
    return asof(values, sessions, MAX_AGE[max_age])["value"]


# ---- 피처 ----

def price_features(adjusted: pd.DataFrame) -> pd.DataFrame:
    """최근 수익률과 출렁임. 교체일은 수익률이 없으므로 창마다 몇 개까지는 빠져도 계산한다."""
    log_price, ret = adjusted["log_price"], adjusted["ret"]
    out = pd.DataFrame({f"ret_{days}": log_price - log_price.shift(days) for days in (5, 20, 60)})
    for days, enough in ((5, 4), (20, 19), (60, 58)):
        out[f"log_vol_{days}"] = np.log(ret.rolling(days, min_periods=enough).std())
    out["vol_spread_20_60"] = out["log_vol_20"] - out["log_vol_60"]
    out["vol_spread_5_20"] = out["log_vol_5"] - out["log_vol_20"]
    out["sigma"] = ret.dropna().ewm(span=20, min_periods=20).std().reindex(ret.index).ffill()
    return out


def macro_features(sources: dict, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """산지 통화, 유가, 해상 운임의 변화. 유가는 음수였던 날(2020-04-20)이 있어 비율이 아니라 차이로 본다."""
    return pd.DataFrame({
        "brl_chg_60": np.log(_series(sources, "macro_brl", sessions, 1, "daily")).diff(60),
        "cop_chg_20": np.log(_series(sources, "fx_cop", sessions, 1, "daily", column="close")).diff(20),
        "oil_chg_60": _series(sources, "macro_oil", sessions, 1, "daily").diff(60),
        "freight_chg_60": np.log(_series(sources, "macro_freight", sessions, 1, "monthly")).diff(60),
    }, index=sessions)


def weather_rolling(daily: pd.DataFrame) -> pd.DataFrame:
    """일별 기상을 30일·90일 강수, 7일 최저기온, 30일 고온일 수로 묶는다. 하루라도 비면 그 창은 비운다.

    NASA 자료는 약 50km 격자의 평균이라 2021년 7월 서리 때도 3℃ 아래로 내려가지 않았다. 그래서 '0℃ 미만'이 아니라
    평년보다 얼마나 추운지를 본다.
    """
    daily = daily.asfreq("D")
    hot = (daily["T2M_MAX"] > SETTINGS["weather"]["heat_threshold_c"]).astype(float).where(daily["T2M_MAX"].notna())
    return pd.DataFrame({
        "rain30": daily["PRECTOTCORR"].rolling(30, min_periods=30).sum(),
        "rain90": daily["PRECTOTCORR"].rolling(90, min_periods=90).sum(),
        "tmin7": daily["T2M_MIN"].rolling(7, min_periods=7).min(),
        "heat30": hot.rolling(30, min_periods=30).sum(),
    })


NORMAL_YEARS = SETTINGS["weather"]["climatology_years"]


def monthly_normal(rolled: pd.DataFrame) -> pd.DataFrame:
    """날짜마다 직전 10년 같은 달의 평균(과 90일 강수의 표준편차). 그해 자료는 쓰지 않는다.

    1981–2004년으로 고정한 평년을 쓰면 2006년 이후 거의 모든 해가 가뭄으로 나와서 기준을 해마다 옮긴다.
    """
    by = [rolled.index.year.rename("year"), rolled.index.month.rename("month")]
    monthly = rolled.groupby(by).mean()
    monthly["rain90_sq"] = (rolled["rain90"] ** 2).groupby(by).mean()
    normal = (monthly.unstack("month").rolling(NORMAL_YEARS, min_periods=NORMAL_YEARS - 2).mean().shift(1)
                     .stack("month", future_stack=True))
    normal["rain90_std"] = np.sqrt(normal["rain90_sq"] - normal["rain90"] ** 2)
    return normal.reindex(pd.MultiIndex.from_arrays(by)).set_axis(rolled.index)


def daily_normal(rolled: pd.DataFrame, half_window: int = 15) -> tuple[pd.DataFrame, pd.DataFrame]:
    """날짜마다 직전 10년의 같은 날짜 ±15일 평균과 표준편차. 그해 자료는 쓰지 않는다.

    달 평균은 달이 바뀌는 날 기준이 한 번에 뛴다(2021-08-01 한파 편차 −5.94 → −6.66). 며칠 차이가 중요한 서리와
    개화기 비는 이 기준으로 본다.
    """
    index = rolled.index
    day = np.asarray(index.dayofyear - (index.is_leap_year & (index.dayofyear >= 60)))  # 1–365, 2월 29일은 28일로 본다
    year = np.asarray(index.year)
    years = np.arange(year.min(), year.max() + 1)

    def around(table):  # 앞뒤 15일의 합. 12월 말과 1월 초는 이웃이다
        padded = np.concatenate([table[:, -half_window:], table, table[:, :half_window]], axis=1)
        total = np.concatenate([np.zeros((len(table), 1)), np.cumsum(padded, axis=1)], axis=1)
        return total[:, 2 * half_window + 1:] - total[:, :-(2 * half_window + 1)]

    def before(table):  # 직전 10년의 합
        return pd.DataFrame(table).rolling(NORMAL_YEARS, min_periods=1).sum().shift(1).to_numpy()

    means, stds = {}, {}
    for column in rolled:
        table = (rolled[column].groupby([year, day]).mean().unstack()
                 .reindex(index=years, columns=range(1, 366)).to_numpy())
        known, filled = ~np.isnan(table), np.nan_to_num(table)
        days = around(known.astype(float))
        with np.errstate(invalid="ignore", divide="ignore"):
            count = before(days)
            mean = before(around(filled)) / count
            variance = before(around(filled ** 2)) / count - mean ** 2
        enough = before((days > 0).astype(float)) >= NORMAL_YEARS - 2
        at = (year - years[0], day - 1)
        means[column] = np.where(enough, mean, np.nan)[at]
        stds[column] = np.where(enough, np.sqrt(np.clip(variance, 0, None)), np.nan)[at]
    return pd.DataFrame(means, index=index), pd.DataFrame(stds, index=index)


# 표준편차의 하한. 고온일이 한 번도 없던 시기에 0으로 나누지 않게 한다.
STD_FLOOR = pd.Series({"rain30": 1.0, "rain90": 1.0, "tmin7": 0.1, "heat30": 1.0})
FROST_MONTHS, FLOWERING_MONTHS = (6, 7, 8), (9, 10)  # 브라질의 서리철과 아라비카 개화기
COLD_Z, DROUGHT_Z = -2.0, -1.5  # 드문 한파·가뭄으로 보는 기준(표준편차 단위)


def _rows_since(z: pd.Series, threshold: float, cap: int = 250) -> pd.Series:
    """z가 마지막으로 threshold 이하였던 날부터 지난 거래일 수. cap에서 자른다."""
    position = np.arange(len(z))
    last = pd.Series(np.where(z <= threshold, position, np.nan), index=z.index).ffill()
    return (position - last).clip(upper=cap).fillna(cap).where(z.notna().cummax())


def climate_features(sources: dict, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """산지 날씨가 평년에서 얼마나 벗어났나. 브라질 3곳은 평균(한파는 가장 추운 곳)으로 묶는다."""
    rolled = {r["id"]: weather_rolling(sources[f"weather_{r['id']}"].set_index("date")) for r in REGIONS
              if r["country"] == "Brazil" or r["id"] == "co_huila"}
    brazil = [r["id"] for r in REGIONS if r["country"] == "Brazil"]
    z = {}
    for region in brazil:
        mean, std = daily_normal(rolled[region])
        z[region] = (rolled[region] - mean) / std.clip(lower=STD_FLOOR, axis=1)

    def brazil_mean(frames, column):
        return pd.concat([frames[region][column] for region in brazil], axis=1).mean(axis=1, skipna=False)

    huila, normal = rolled["co_huila"], monthly_normal(rolled["co_huila"])
    month = huila.index.month
    coldest = pd.concat([z[region]["tmin7"] for region in brazil], axis=1).min(axis=1, skipna=False)
    daily = pd.DataFrame({
        "br_rain30_anom": brazil_mean({r: rolled[r] - monthly_normal(rolled[r])[rolled[r].columns] for r in brazil}, "rain30"),
        "br_rain90_z": brazil_mean(z, "rain90"),
        "br_heat30_z": brazil_mean(z, "heat30"),
        "br_tmin7_z_frost": coldest.where(month.isin(FROST_MONTHS), 0.0),
        "br_rain30_z_flowering": brazil_mean(z, "rain30").where(month.isin(FLOWERING_MONTHS), 0.0),
        "co_spi90": (huila["rain90"] - normal["rain90"]) / normal["rain90_std"],
        "co_huila_heat_anom": huila["heat30"] - normal["heat30"],
    })
    daily["observed_at"] = daily.index
    daily["available_at"] = daily.index + pd.Timedelta(days=SETTINGS["weather"]["availability_lag_days"])
    out = asof(daily, sessions, MAX_AGE["weather"]).drop(columns=["observed_at", "available_at"])

    rain, frost, wet = out["br_rain90_z"], out["br_tmin7_z_frost"], out.pop("co_spi90")
    out["br_rain90_z_ma60"] = rain.rolling(60, min_periods=50).mean()
    out["br_drought_excess_63"] = (DROUGHT_Z - rain).clip(lower=0).rolling(63).sum()
    out["br_drought_since"] = _rows_since(rain, DROUGHT_Z)
    out["br_cold_excess_21"] = (COLD_Z - frost).clip(lower=0).rolling(21).sum()
    out["br_cold_since"] = _rows_since(frost, COLD_Z)
    out["co_huila_spi90_ma60"] = wet.rolling(60, min_periods=50).mean()
    out["co_huila_spi90_chg_20"] = wet.diff(20)
    out["co_huila_heat_ma60"] = out["co_huila_heat_anom"].rolling(60, min_periods=50).mean()

    enso = _series(sources, "enso", sessions, 0, "monthly")
    state = np.sign(enso).where(enso.abs() >= 0.5, 0.0).where(enso.notna())  # 엘니뇨 +1, 라니냐 −1, 평년 0
    crop_month = (sessions.year - 2000) * 12 + (sessions.month - 7)  # 브라질 작물년도는 7월에 시작한다
    cycle = pd.DataFrame({
        "month_sin": np.sin(2 * np.pi * sessions.month / 12), "month_cos": np.cos(2 * np.pi * sessions.month / 12),
        # 해거리: 아라비카는 많이 열린 다음 해에 덜 열린다. 어느 해가 풍작인지는 모델이 배운다.
        "biennial_sin": np.sin(2 * np.pi * crop_month / 24), "biennial_cos": np.cos(2 * np.pi * crop_month / 24),
    }, index=sessions)
    return out.join(cycle).join(cycle.mul(state, axis=0).add_prefix("enso_x_")).assign(
        enso_state=state, enso_chg_3m=enso.diff(63), enso_x_br_rain90=state * rain, enso_x_co_spi90=state * wet)


def build_dataset(sources: dict, horizons=HORIZONS) -> pd.DataFrame:
    """거래일 하나가 한 행인 표: 종가, 보정 가격, 모든 피처, 예측할 값(y_h)과 그 날짜."""
    clean = clean_sources(sources)
    prices = clean["prices"].dropna(subset=["close"])
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    close = prices.set_index("date")["close"].reindex(sessions)  # 가격이 없는 거래일도 행을 남겨야 h거래일 간격이 맞는다
    adjusted = adjusted_prices(close)
    return pd.concat([close, adjusted, price_features(adjusted), macro_features(clean, sessions),
                      climate_features(clean, sessions), targets(adjusted, close, horizons)], axis=1)
