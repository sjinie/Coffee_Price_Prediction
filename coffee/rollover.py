"""월물 교체일 보정 가격.

종가 시계열은 근월물을 이어 붙인 것이라, 근월물이 바뀌는 날 두 월물의 가격 차이가 하루 수익률에
섞인다. 개별 월물 가격은 무료로 구할 수 없으므로 교체일을 달력으로 추정하고, 그날의 하루 수익률을
누적에서 뺀다(교체일 추정 방식).

달력: ICE 커피(KC) 인도월은 3·5·7·9·12월이다. 마지막 거래일(LTD)은 인도월 끝에서 9번째 거래일,
첫 통지일(FND)은 인도월 첫 거래일의 7거래일 전으로 둔다. 교체일은 LTD 다음에 처음으로 종가가
있는 거래일이다. 달력은 trading_sessions로 계산하므로 아직 오지 않은 달의 LTD도 미리 안다.
"""
import numpy as np
import pandas as pd

from coffee.features import trading_sessions

DELIVERY_MONTHS = (3, 5, 7, 9, 12)


def _delivery_months(sessions: pd.DatetimeIndex) -> list[pd.DatetimeIndex]:
    """sessions를 달마다 나눠 인도월의 거래일만 돌려준다."""
    months = sessions.to_period("M")
    return [sessions[months == month] for month in months.unique() if month.month in DELIVERY_MONTHS]


def last_trading_days(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """인도월마다 그달의 끝에서 9번째 거래일(LTD). sessions에 그달의 거래일이 모두 있어야 한다."""
    return pd.DatetimeIndex([days[-9] for days in _delivery_months(sessions) if len(days) >= 9], name="date")


def first_notice_days(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """인도월 첫 거래일의 7거래일 전(FND)."""
    positions = [sessions.get_loc(days[0]) - 7 for days in _delivery_months(sessions)]
    return pd.DatetimeIndex([sessions[pos] for pos in positions if pos >= 0], name="date")


def _calendar(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """축이 달 도중에 시작하거나 끝나도 LTD·FND를 알 수 있게 앞뒤 두 달까지 늘린 거래일 달력."""
    return trading_sessions(index[0] - pd.offsets.MonthBegin(2), index[-1] + pd.offsets.MonthEnd(2))


def roll_adjusted(close: pd.Series, months=DELIVERY_MONTHS, month_shift: int = 0, from_end: int = 9) -> pd.DataFrame:
    """close: 거래일 축 위의 종가(가격이 없는 날은 NaN). 돌려주는 열은 adjusted_prices의 log_price, ret, roll_day.

    LTD = 인도월(months)에서 month_shift만큼 옮긴 달의, 끝에서 from_end번째 거래일
    (0이면 인도월, -1이면 인도월의 전달). 그달의 거래일이 from_end개보다 적으면 그 LTD는 없다.
    교체일 = LTD 다음에 처음으로 종가가 있는 거래일.
    """
    index = close.index
    calendar = _calendar(index)
    periods = calendar.to_period("M")
    ltds = []
    for period in periods.unique():
        days = calendar[periods == period]
        if (period - month_shift).month in months and len(days) >= from_end:
            ltds.append(days[-from_end])

    priced = close.notna()
    priced_days = index[priced.to_numpy()]
    roll_day = pd.Series(False, index=index)
    for ltd in ltds:
        if ltd < index[0]:  # 축 시작 전의 교체는 이미 끝났다
            continue
        later = priced_days[priced_days > ltd]
        if len(later):
            roll_day[later[0]] = True

    # 직전에 알려진 종가 대비 수익률(price_features와 같다). 교체일과 종가가 없는 날은 뺀다.
    raw_ret = np.log(close.ffill()).diff()
    ret = raw_ret.where(priced & ~roll_day)
    first = close.first_valid_index()
    log_price = (np.log(close[first]) + ret.fillna(0.0).cumsum()).where(index >= first)
    return pd.DataFrame({"log_price": log_price, "ret": ret, "roll_day": roll_day}, index=index)


def adjusted_prices(close: pd.Series) -> pd.DataFrame:
    """close: 거래일 축 위의 종가(가격이 없는 날은 NaN). 돌려주는 열:
    - log_price: 보정 가격 L. 보정 일간 로그수익률의 누적합(첫 종가가 있는 날의 값은 그날 로그 종가).
    - ret: 보정 일간 로그수익률. 교체일과 종가가 없는 날은 NaN.
    - roll_day: 교체일(bool). LTD 다음에 처음으로 종가가 있는 거래일.
    - delivery_window: 인도 구간(bool). FND부터 LTD까지.
    """
    index = close.index
    calendar = _calendar(index)
    ltds = last_trading_days(calendar)
    fnds = first_notice_days(calendar)

    delivery_window = pd.Series(False, index=index)
    ltd_by_month = {ltd.to_period("M"): ltd for ltd in ltds}
    for fnd in fnds:
        ltd = ltd_by_month.get((fnd + pd.offsets.MonthBegin(1)).to_period("M"))
        if ltd is not None:
            delivery_window[(index >= fnd) & (index <= ltd)] = True

    return roll_adjusted(close).assign(delivery_window=delivery_window)
