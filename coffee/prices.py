"""거래일 달력, 월물 교체 보정, 예측할 값(타깃).

커피 선물 시세는 가장 가까운 월물을 이어 붙인 것이다. 월물이 바뀌는 날에는 두 월물의 가격 차이가 하루 수익률에
섞인다. 무료 자료에는 월물별 가격이 없어 교체일을 달력으로 추정하고, 그날의 수익률만 뺀 '보정 가격'을 만든다.
"""
import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

from .config import HORIZONS, SETTINGS

DELIVERY_MONTHS = (3, 5, 7, 9, 12)  # ICE 커피(KC)의 인도월
LAST_TRADE_FROM_END = 9             # 마지막 거래일은 인도월 끝에서 9번째 거래일


def trading_sessions(start, end) -> pd.DatetimeIndex:
    """뉴욕증권거래소 영업일에 커피 선물만 거래한 날을 더한 거래일."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    days = mcal.get_calendar("NYSE").valid_days(start, end).tz_localize(None).normalize()
    extra = pd.to_datetime(SETTINGS["market"]["extra_sessions"])
    days = days.union(extra[(extra >= start) & (extra <= end)])
    return pd.DatetimeIndex(days, name="date").as_unit("ns")


def roll_days(close: pd.Series) -> pd.Series:
    """월물 교체일(True). 마지막 거래일 다음에 처음으로 종가가 있는 거래일이다."""
    index = close.index
    calendar = trading_sessions(index[0] - pd.offsets.MonthBegin(2), index[-1] + pd.offsets.MonthEnd(2))
    months = calendar.to_period("M")
    priced = index[close.notna()]
    result = pd.Series(False, index=index)
    for month in months.unique():
        days = calendar[months == month]
        if month.month not in DELIVERY_MONTHS or len(days) < LAST_TRADE_FROM_END:
            continue
        later = priced[priced > days[-LAST_TRADE_FROM_END]]
        if days[-LAST_TRADE_FROM_END] >= index[0] and len(later):
            result[later[0]] = True
    return result


def adjusted_prices(close: pd.Series) -> pd.DataFrame:
    """보정 가격(log_price)과 하루 로그수익률(ret). 교체일과 종가가 없는 날의 수익률은 비워 둔다."""
    rolled = roll_days(close)
    ret = np.log(close.ffill()).diff().where(close.notna() & ~rolled)
    first = close.first_valid_index()
    log_price = (np.log(close[first]) + ret.fillna(0.0).cumsum()).where(close.index >= first)
    return pd.DataFrame({"log_price": log_price, "ret": ret, "roll_day": rolled})


def targets(adjusted: pd.DataFrame, close: pd.Series, horizons=HORIZONS) -> pd.DataFrame:
    """y_h: h거래일 뒤까지의 로그수익률. target_date_h: 그 날짜. 두 날 가운데 하나라도 종가가 없으면 비워 둔다."""
    out, priced = pd.DataFrame(index=close.index), close.notna()
    dates, log_price = pd.Series(close.index, index=close.index), adjusted["log_price"]
    for h in horizons:
        out[f"y_{h}"] = (log_price.shift(-h) - log_price).where(priced & priced.shift(-h, fill_value=False))
        out[f"target_date_{h}"] = dates.shift(-h)
    return out
