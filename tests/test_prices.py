import numpy as np
import pandas as pd

from coffee.prices import adjusted_prices, roll_days, targets, trading_sessions


def test_sessions_include_the_coffee_only_day_and_skip_weekends():
    sessions = trading_sessions("2018-12-01", "2018-12-10")
    assert pd.Timestamp("2018-12-05") in sessions  # 뉴욕증권거래소는 쉬었지만 커피 선물은 거래했다
    assert not any(day.weekday() >= 5 for day in sessions)


def test_roll_day_is_the_first_priced_day_after_the_last_trading_day():
    sessions = trading_sessions("2024-03-01", "2024-05-31")
    close = pd.Series(100.0, index=sessions)
    march = sessions[sessions.month == 3]
    assert march[-9] == pd.Timestamp("2024-03-18")
    assert roll_days(close)[lambda flag: flag].index[0] == pd.Timestamp("2024-03-19")
    close["2024-03-19"] = np.nan  # 그날 종가가 없으면 다음에 종가가 있는 날로 미뤄진다
    assert roll_days(close)[lambda flag: flag].index[0] == pd.Timestamp("2024-03-20")


def test_only_the_roll_jump_is_removed_from_the_adjusted_price():
    sessions = trading_sessions("2024-03-01", "2024-03-28")
    close = pd.Series(100.0, index=sessions)
    close["2024-03-12":] *= 1.02  # 진짜 상승
    close["2024-03-19":] *= 1.10  # 월물 교체일의 점프
    adjusted = adjusted_prices(close)
    assert np.isclose(adjusted["log_price"].iloc[-1] - adjusted["log_price"].iloc[0], np.log(1.02))
    assert np.isnan(adjusted.loc["2024-03-19", "ret"])


def test_target_needs_both_closes_and_keeps_the_session_gap():
    sessions = trading_sessions("2024-01-02", "2024-02-29")
    close = pd.Series(np.linspace(100, 120, len(sessions)), index=sessions)
    close.iloc[5] = np.nan
    table = targets(adjusted_prices(close), close, horizons=(3,))
    assert np.isnan(table["y_3"].iloc[5]) and np.isnan(table["y_3"].iloc[2])  # 기준일이나 목표일에 종가가 없다
    assert table["target_date_3"].iloc[2] == sessions[5]                        # 빠진 날도 한 거래일로 센다
    assert np.isclose(table["y_3"].iloc[0], np.log(close.iloc[3] / close.iloc[0]))
    assert table["y_3"].iloc[-3:].isna().all()
