"""묶음 학습(Run 5)용 표: 소프트 원자재 다섯의 공통 피처와 타깃. (날짜, 자산)이 한 행이다.

가격 피처는 자산마다 자기 교체일 규칙(설정의 softs)으로 보정한 가격에서, COT 피처는 자기 시장의 COT에서
만든다. 달러 지수는 모든 자산이 같이 쓴다. 자산마다 수준이 다르므로 STANDARDIZED 열은 그 자산의
그 행까지의 값으로만 표준화한다(뒤 행의 값을 쓰지 않는다).
"""
import numpy as np
import pandas as pd

from .config import SETTINGS
from .features import RESEARCH_MIN_OBS, _price_features, candidate_features, cycle_features, trading_sessions
from .rollover import roll_adjusted
from .targets import base_targets

ASSETS = list(SETTINGS["softs"])
STANDARDIZED = ["ret_1", "ret_5", "ret_20", "ret_60", "ret_250", "ma_gap_60",
                "vol_5", "vol_20", "vol_60", "vol_ratio_5_60", "vol_ratio_20_60", "volume_chg",
                "cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60"]
COMMON_FEATURES = STANDARDIZED + ["month_sin", "month_cos", "dow_1", "dow_2", "dow_3", "dow_4"]
STANDARDIZE_MIN = 250


def _standardize(x: pd.Series) -> pd.Series:
    """첫 행부터 그 행까지(그 행 포함) 결측이 아닌 값의 평균·표본 표준편차로 표준화한다."""
    mean = x.expanding(min_periods=STANDARDIZE_MIN).mean()
    std = x.expanding(min_periods=STANDARDIZE_MIN).std(ddof=1)
    return ((x - mean) / std.where(std > 0)).where(x.notna())


def _asset_table(sources: dict, asset: str, horizons) -> pd.DataFrame:
    spec = SETTINGS["softs"][asset]
    prices_key, cot_key = ("prices", "candidate_cot") if asset == "KC" else (
        f"soft_{asset.lower()}_prices", f"soft_{asset.lower()}_cot")
    prices = sources[prices_key].dropna(subset=["close"])
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    indexed = prices.set_index("date")
    close = indexed["close"].reindex(sessions)
    adjusted = roll_adjusted(close, spec["delivery_months"], spec["ltd_month_shift"], spec["ltd_from_end"])

    features = _price_features(np.exp(adjusted["log_price"]), adjusted["ret"], RESEARCH_MIN_OBS)
    features["ret_250"] = adjusted["log_price"] - adjusted["log_price"].shift(250)
    volume = sources[prices_key].set_index("date")["volume"].reindex(sessions).astype(float)  # 종가가 없는 날의 거래량도 쓴다
    volume = volume.where(volume > 0)  # 0 이하는 값이 없는 날로 본다
    features["volume_chg"] = np.log(volume.rolling(5, min_periods=3).mean() / volume.rolling(60, min_periods=40).mean())

    cot = sources[cot_key]
    cot = cot[~cot["date"].isin(pd.to_datetime(spec["cot_skip"]))]
    candidates = candidate_features({**sources, "candidate_cot": cot}, sessions)
    for name in ("cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60"):
        features[name] = candidates[name]

    table = pd.DataFrame({"asset": asset, "close": close}, index=sessions).join(adjusted)
    for name in STANDARDIZED:
        table[name] = _standardize(features[name])
    table[["month_sin", "month_cos"]] = cycle_features(sessions)[["month_sin", "month_cos"]]
    for day in (1, 2, 3, 4):  # 화·수·목·금. 월요일은 넷 다 0
        table[f"dow_{day}"] = (sessions.dayofweek == day).astype(float)

    targets = base_targets(adjusted, close, horizons)
    target_columns = [f"{kind}_{h}" for h in horizons for kind in ("y", "z", "target_date")] + ["sigma"]
    return table.join(targets[target_columns])


def build_pooled(sources: dict, horizons=(5, 20)) -> pd.DataFrame:
    """다섯 자산의 공통 피처와 타깃. 인덱스는 날짜("date", 같은 날짜가 자산 수만큼 겹친다).

    날짜 오름차순, 같은 날짜 안에서는 ASSETS의 순서. 열: asset, close, log_price, ret, roll_day,
    COMMON_FEATURES(STANDARDIZED는 표준화된 값), horizons마다 y_h, z_h, target_date_h, 그리고 sigma.
    sources에서 "prices", "candidate_cot", "candidate_dollar", "candidate_vix"와 다른 자산의
    "soft_<소문자>_prices", "soft_<소문자>_cot"를 읽는다. 없으면 KeyError.
    """
    pooled = pd.concat([_asset_table(sources, asset, horizons) for asset in ASSETS])
    return pooled.sort_index(kind="stable").rename_axis("date")
