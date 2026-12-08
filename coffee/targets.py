"""기본 타깃: 보정 가격 위의 로그수익률, 변동성 정규화 수익률, 월평균 변화.

모두 coffee.rollover.adjusted_prices의 보정 가격 L로 계산한다. 기준일이나 목표일에 실제 종가가
없으면 결측으로 두고, 가격을 채워 타깃을 만들지 않는다.
"""
import numpy as np
import pandas as pd

from coffee.config import HORIZONS
from coffee.features import trading_sessions

SIGMA_SPAN = 20   # EWMA span(거래일)
SIGMA_MIN = 20    # σ_t를 내는 데 필요한 최소 관측 수
FLAT_K = 0.5      # 보합 경계: |z_h| ≤ FLAT_K·√h


def realized_sigma(ret: pd.Series) -> pd.Series:
    """σ_t = t까지의 보정 일간 수익률의 EWMA 표준편차(span 20, 관측 20개 이상). NaN(교체일, 종가 없는 날)은 건너뛴다."""
    sigma = ret.dropna().ewm(span=SIGMA_SPAN, min_periods=SIGMA_MIN).std()
    return sigma.reindex(ret.index).ffill()  # 수익률이 없는 날은 직전 σ를 그대로 쓴다


def base_targets(adjusted: pd.DataFrame, close: pd.Series, horizons=HORIZONS) -> pd.DataFrame:
    """돌려주는 열 (h는 horizons의 값마다):
    - y_{h}: L[t+h] − L[t]. 기준일이나 목표일에 종가가 없으면 NaN.
    - z_{h}: y_{h} / σ_t. σ_t가 0이거나 NaN이면 NaN(무한대를 내지 않는다).
    - target_date_{h}: h번째 다음 거래일. 축을 넘으면 NaT.
    - sigma: σ_t.
    - m_1: ln(mean_{s ∈ 다음 달} exp(L_s)) − L_t. 기준일 t가 그달의 마지막 거래일일 때만 값이 있다.
      다음 달의 거래일이 축에 모두 있어야 하고, 평균은 종가가 있는 날의 L로 낸다. 기준일에 종가가 없으면 NaN.
    - target_date_m: 다음 달의 마지막 거래일(m_1이 NaN이면 NaT).
    """
    index = adjusted.index
    log_price = adjusted["log_price"]
    priced = close.notna()
    sigma = realized_sigma(adjusted["ret"])
    dates = pd.Series(index, index=index)

    out = pd.DataFrame(index=index)
    for h in horizons:
        valid = priced & priced.shift(-h, fill_value=False)
        out[f"y_{h}"] = (log_price.shift(-h) - log_price).where(valid)
        out[f"z_{h}"] = out[f"y_{h}"] / sigma.where(sigma > 0)
        out[f"target_date_{h}"] = dates.shift(-h)
    out["sigma"] = sigma

    # 월평균 변화: 다음 달 마지막 거래일은 달력으로 구해, 축이 그날까지 있을 때만 쓴다
    months = index.to_period("M")
    calendar = trading_sessions(index[0], index[-1] + pd.offsets.MonthEnd(2))
    month_last_day = pd.Series(calendar, index=calendar).groupby(calendar.to_period("M")).max()
    monthly_mean = np.exp(log_price[priced]).groupby(months[priced.to_numpy()]).mean()

    m_1 = pd.Series(np.nan, index=index)
    target_date_m = pd.Series(pd.NaT, index=index, dtype="datetime64[ns]")
    is_month_end = months != pd.Series(months).shift(-1).to_numpy()
    for origin in index[is_month_end & priced.to_numpy()]:
        next_month = origin.to_period("M") + 1
        last_day = month_last_day.get(next_month)
        if last_day is None or index[-1] < last_day or next_month not in monthly_mean.index:
            continue
        m_1[origin] = np.log(monthly_mean[next_month]) - log_price[origin]
        target_date_m[origin] = last_day
    out["m_1"] = m_1
    out["target_date_m"] = target_date_m
    return out


def three_class(z, horizon: int) -> np.ndarray:
    """z_h의 3분류 라벨. 1(상승: z > 0.5·√h), −1(하락: z < −0.5·√h), 0(보합: 그 사이, 경계값 포함). NaN은 NaN."""
    z = np.asarray(z, dtype=float)
    edge = FLAT_K * np.sqrt(horizon)
    return np.where(np.isnan(z), np.nan, np.where(z > edge, 1.0, np.where(z < -edge, -1.0, 0.0)))
