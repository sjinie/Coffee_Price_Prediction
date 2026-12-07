"""월물 교체일 보정 가격(coffee.rollover) 계약 테스트."""
import numpy as np
import pandas as pd

from coffee.config import HORIZONS
from coffee.features import trading_sessions
from coffee.rollover import DELIVERY_MONTHS, adjusted_prices, first_notice_days, last_trading_days


def _expected_ltds(sessions: pd.DatetimeIndex) -> list[pd.Timestamp]:
    """인도월마다 그달 끝에서 9번째 거래일을 구한다."""
    ltds = []
    for year in sorted(sessions.year.unique()):
        for month in DELIVERY_MONTHS:
            month_days = sessions[(sessions.year == year) & (sessions.month == month)]
            if len(month_days):
                ltds.append(month_days[-9])
    return ltds


def _synthetic_close(sessions: pd.DatetimeIndex, roll_jump: float = 0.10, seed: int = 0) -> tuple[pd.Series, list[pd.Timestamp]]:
    """교체일(LTD 다음 거래일)에만 큰 점프를 넣은 합성 종가와 그 교체일 목록."""
    rng = np.random.default_rng(seed)
    daily_log_ret = rng.normal(0.0, 0.005, len(sessions))
    daily_log_ret[0] = 0.0
    roll_days = []
    for ltd in _expected_ltds(sessions):
        pos = sessions.get_loc(ltd) + 1
        if pos < len(sessions):
            daily_log_ret[pos] = roll_jump
            roll_days.append(sessions[pos])
    close = pd.Series(100.0 * np.exp(np.cumsum(daily_log_ret)), index=sessions, name="close")
    return close, roll_days


def test_last_trading_days_are_ninth_from_end_of_each_delivery_month():
    assert DELIVERY_MONTHS == (3, 5, 7, 9, 12)
    sessions = trading_sessions("2020-01-01", "2021-12-31")
    ltds = last_trading_days(sessions)
    expected = _expected_ltds(sessions)
    assert isinstance(ltds, pd.DatetimeIndex)
    assert list(ltds) == expected
    assert set(ltds.month) == set(DELIVERY_MONTHS)


def test_first_notice_days_are_seven_sessions_before_delivery_month():
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    fnds = first_notice_days(sessions)
    expected = []
    for month in DELIVERY_MONTHS:
        first_day = sessions[sessions.month == month][0]
        expected.append(sessions[sessions.get_loc(first_day) - 7])
    assert isinstance(fnds, pd.DatetimeIndex)
    assert list(fnds) == expected


def test_delivery_window_spans_fnd_through_ltd_inclusive():
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    close, _ = _synthetic_close(sessions)
    adj = adjusted_prices(close)
    fnds = first_notice_days(sessions)
    ltds = last_trading_days(sessions)

    expected = pd.Series(False, index=sessions)
    for fnd, ltd in zip(fnds, ltds):
        expected.loc[fnd:ltd] = True
        assert bool(adj.loc[fnd, "delivery_window"]) is True
        assert bool(adj.loc[ltd, "delivery_window"]) is True
        assert bool(adj["delivery_window"].iloc[sessions.get_loc(fnd) - 1]) is False
        assert bool(adj["delivery_window"].iloc[sessions.get_loc(ltd) + 1]) is False

    assert adj["delivery_window"].dtype == bool
    assert (adj["delivery_window"] == expected).all()


def test_roll_day_jump_is_excluded_from_adjusted_return_and_log_price():
    """완료 기준 2(a): 교체일 추정 방식에서 교체일 하루 수익률은 누적에서 빠진다."""
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    roll_jump = 0.10
    close, roll_days = _synthetic_close(sessions, roll_jump=roll_jump)
    adj = adjusted_prices(close)

    assert set(adj.columns) == {"log_price", "ret", "roll_day", "delivery_window"}
    assert adj["roll_day"].dtype == bool
    assert list(adj.index[adj["roll_day"]]) == roll_days
    assert np.isclose(adj["log_price"].iloc[0], np.log(close.iloc[0]))
    assert np.isnan(adj["ret"].iloc[0])

    # 교체일마다 수익률은 NaN이고 보정 가격은 직전 날과 같다(점프가 누적에서 빠진다)
    for day in roll_days:
        pos = sessions.get_loc(day)
        assert np.isnan(adj.loc[day, "ret"])
        assert np.isclose(adj.loc[day, "log_price"], adj["log_price"].iloc[pos - 1])

    # 교체일이 아닌 거래일은 원자료 일간 로그수익률과 같다
    raw_ret = np.log(close).diff()
    normal = ~adj["roll_day"] & (np.arange(len(sessions)) > 0)
    assert np.allclose(adj.loc[normal, "ret"], raw_ret.loc[normal])

    # 전체 기간 누적 보정 변화는 원자료 변화에서 교체일 점프 합을 뺀 값과 같다
    raw_total = np.log(close.iloc[-1] / close.iloc[0])
    adj_total = adj["log_price"].iloc[-1] - adj["log_price"].iloc[0]
    assert np.isclose(adj_total, raw_total - len(roll_days) * roll_jump)


def test_missing_close_on_day_after_ltd_defers_roll_day_to_next_priced_session():
    """LTD 다음 거래일에 종가가 없으면 그 뒤 처음 종가가 있는 거래일이 교체일이 된다."""
    sessions = trading_sessions("2020-01-01", "2020-06-30")
    close, _ = _synthetic_close(sessions, roll_jump=0.0)
    ltds = _expected_ltds(sessions)

    # 3월: LTD+1 하루 결측 → LTD+2가 교체일
    mar_pos = sessions.get_loc(ltds[0])
    close.iloc[mar_pos + 1] = np.nan
    close.iloc[mar_pos + 2 :] *= np.exp(0.10)  # 새 월물 가격 수준으로 점프

    # 5월: LTD+1, LTD+2 이틀 결측 → LTD+3이 교체일
    may_pos = sessions.get_loc(ltds[1])
    close.iloc[may_pos + 1 : may_pos + 3] = np.nan
    close.iloc[may_pos + 3 :] *= np.exp(-0.08)

    adj = adjusted_prices(close)

    assert not adj["roll_day"].iloc[mar_pos + 1]
    assert adj["roll_day"].iloc[mar_pos + 2]
    assert np.isnan(adj["ret"].iloc[mar_pos + 1]) and np.isnan(adj["ret"].iloc[mar_pos + 2])
    assert np.isclose(adj["log_price"].iloc[mar_pos + 1], adj["log_price"].iloc[mar_pos])
    assert np.isclose(adj["log_price"].iloc[mar_pos + 2], adj["log_price"].iloc[mar_pos])
    # 교체일 다음 날부터는 새 월물 종가 대비 정상 수익률
    assert np.isclose(adj["ret"].iloc[mar_pos + 3], np.log(close.iloc[mar_pos + 3] / close.iloc[mar_pos + 2]))

    assert not adj["roll_day"].iloc[may_pos + 1] and not adj["roll_day"].iloc[may_pos + 2]
    assert adj["roll_day"].iloc[may_pos + 3]
    assert np.isclose(adj["log_price"].iloc[may_pos + 3], adj["log_price"].iloc[may_pos])
    assert list(adj.index[adj["roll_day"]]) == [sessions[mar_pos + 2], sessions[may_pos + 3]]


def test_missing_close_keeps_previous_log_price_and_uses_last_known_close():
    """교체일이 아닌 날의 종가 결측은 직전 보정 가격을 유지하고, 다음 날은 직전에 알려진 종가 대비로 계산한다."""
    sessions = trading_sessions("2020-01-01", "2020-04-30")
    close, _ = _synthetic_close(sessions, roll_jump=0.0)
    missing_day = pd.Timestamp("2020-02-10")
    pos = sessions.get_loc(missing_day)
    close.loc[missing_day] = np.nan

    adj = adjusted_prices(close)
    assert not adj.loc[missing_day, "roll_day"]
    assert np.isnan(adj.loc[missing_day, "ret"])
    assert np.isclose(adj["log_price"].iloc[pos], adj["log_price"].iloc[pos - 1])
    expected_next_ret = np.log(close.iloc[pos + 1] / close.iloc[pos - 1])
    assert np.isclose(adj["ret"].iloc[pos + 1], expected_next_ret)
    assert np.isclose(adj["log_price"].iloc[pos + 1], adj["log_price"].iloc[pos - 1] + expected_next_ret)


def test_roll_day_does_not_make_horizon_returns_missing():
    """완료 기준 2(b): 교체일 때문에 h거래일 보정 수익률이 결측이 되지 않는다."""
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    close, roll_days = _synthetic_close(sessions)
    adj = adjusted_prices(close)

    assert adj["log_price"].notna().all()
    for h in HORIZONS:
        horizon_ret = adj["log_price"].shift(-h) - adj["log_price"]
        # 자료 끝 h일을 제외한 모든 행(교체일을 사이에 두거나, 기준일·목표일이 교체일인 행 포함)에 결측이 없다
        assert horizon_ret.iloc[:-h].notna().all()
        roll_pos = sessions.get_loc(roll_days[1])  # 5월 교체일: 앞뒤로 60거래일 이상 여유가 있다
        assert np.isfinite(horizon_ret.iloc[roll_pos])          # 기준일이 교체일
        assert np.isfinite(horizon_ret.iloc[roll_pos - h])      # 목표일이 교체일
        assert np.isfinite(horizon_ret.iloc[roll_pos - h // 2]) # 구간 안에 교체일 포함


def test_future_close_changes_never_alter_past_adjusted_prices():
    """완료 기준 2(c): 기준일 t까지의 보정 가격·수익률은 t 이후 원자료를 바꾸거나 잘라도 같다."""
    sessions = trading_sessions("2020-01-01", "2020-12-31")
    close, roll_days = _synthetic_close(sessions)
    before = adjusted_prices(close)

    # 인도월(3월) 도중이자 교체일 당일(2020-03-20)에서 자른다
    cutoff = roll_days[0]
    changed = close.copy()
    later = changed.index > cutoff
    changed.loc[later] = changed.loc[later] * 2.5 + 30.0
    changed.iloc[sessions.get_loc(cutoff) + 2] = np.nan

    after = adjusted_prices(changed)
    cols = ["log_price", "ret", "roll_day"]
    pd.testing.assert_frame_equal(before.loc[:cutoff, cols], after.loc[:cutoff, cols])

    # 인도월 도중에 끝나는 축이라도 달력으로 LTD를 계산하므로 과거 결과와 일치한다
    truncated = adjusted_prices(close.loc[:cutoff])
    pd.testing.assert_frame_equal(before.loc[:cutoff, cols], truncated[cols])
    assert bool(truncated.loc[cutoff, "roll_day"]) is True


def test_adjusted_prices_does_not_mutate_input_close():
    """완료 기준 2(d): 입력 종가 시계열은 호출 뒤에도 바뀌지 않는다."""
    sessions = trading_sessions("2020-01-01", "2020-06-30")
    close, _ = _synthetic_close(sessions)
    close.iloc[10] = np.nan
    original = close.copy(deep=True)

    adjusted_prices(close)
    pd.testing.assert_series_equal(close, original)


def test_roll_adjusted_default_matches_adjusted_prices():
    """완료 기준 2(a): roll_adjusted의 기본 인자(KC 규칙)는 adjusted_prices의 log_price·ret·roll_day와 같다."""
    from coffee import rollover

    sessions = trading_sessions("2020-01-01", "2021-12-31")
    close, roll_days = _synthetic_close(sessions)
    # 교체일 이연과 일반 결측이 함께 있는 입력에서도 동일한지 확인한다
    close.loc[roll_days[0]] = np.nan
    close.loc[pd.Timestamp("2020-02-10")] = np.nan

    res = rollover.roll_adjusted(close)
    expected = adjusted_prices(close)[["log_price", "ret", "roll_day"]]

    assert list(res.columns) == ["log_price", "ret", "roll_day"]
    pd.testing.assert_frame_equal(res, expected)


def test_roll_adjusted_previous_month_last_session_defers_when_next_close_missing():
    """완료 기준 2(b): month_shift=-1, from_end=1이면 LTD는 인도월 전달의 마지막 거래일이고 교체일은 그 뒤 첫 종가일이다."""
    from coffee import rollover

    sessions = trading_sessions("2020-01-01", "2020-12-31")
    months = (3, 5, 7, 10)
    ltds = [sessions[sessions.month == m - 1][-1] for m in months]

    rng = np.random.default_rng(1)
    daily_ret = rng.normal(0.0, 0.005, len(sessions))
    daily_ret[0] = 0.0
    roll_jump = 0.10

    expected_roll_days = []
    for i, ltd in enumerate(ltds):
        pos = sessions.get_loc(ltd) + 1
        if i == 1:  # 5월물(LTD=4월 마지막 거래일): 다음 거래일 종가 결측 → 그다음 거래일이 교체일
            daily_ret[pos + 1] = roll_jump
            expected_roll_days.append(sessions[pos + 1])
        else:
            daily_ret[pos] = roll_jump
            expected_roll_days.append(sessions[pos])

    close = pd.Series(100.0 * np.exp(np.cumsum(daily_ret)), index=sessions, name="close")
    missing_after_apr_ltd = sessions[sessions.get_loc(ltds[1]) + 1]
    close.loc[missing_after_apr_ltd] = np.nan

    res = rollover.roll_adjusted(close, months=months, month_shift=-1, from_end=1)

    assert list(res.columns) == ["log_price", "ret", "roll_day"]
    assert not res.loc[missing_after_apr_ltd, "roll_day"]
    assert list(res.index[res["roll_day"]]) == expected_roll_days
    for day in expected_roll_days:
        pos = sessions.get_loc(day)
        assert np.isnan(res.loc[day, "ret"])
        assert np.isclose(res.loc[day, "log_price"], res["log_price"].iloc[pos - 1])


def test_roll_adjusted_from_end_17_uses_seventeenth_from_end():
    """완료 기준 2(c): from_end=17이면 LTD가 인도월 끝에서 17번째 거래일이다."""
    from coffee import rollover

    sessions = trading_sessions("2020-01-01", "2020-12-31")
    months = (3, 5, 7, 10, 12)
    ltds = [sessions[sessions.month == m][-17] for m in months]

    rng = np.random.default_rng(2)
    daily_ret = rng.normal(0.0, 0.005, len(sessions))
    daily_ret[0] = 0.0
    roll_jump = 0.10

    expected_roll_days = []
    for ltd in ltds:
        pos = sessions.get_loc(ltd) + 1
        daily_ret[pos] = roll_jump
        expected_roll_days.append(sessions[pos])

    close = pd.Series(100.0 * np.exp(np.cumsum(daily_ret)), index=sessions, name="close")
    res = rollover.roll_adjusted(close, months=months, month_shift=0, from_end=17)

    assert list(res.columns) == ["log_price", "ret", "roll_day"]
    assert list(res.index[res["roll_day"]]) == expected_roll_days
    for day in expected_roll_days:
        pos = sessions.get_loc(day)
        assert np.isnan(res.loc[day, "ret"])
        assert np.isclose(res.loc[day, "log_price"], res["log_price"].iloc[pos - 1])

    raw_total = np.log(close.iloc[-1] / close.iloc[0])
    adj_total = res["log_price"].iloc[-1] - res["log_price"].iloc[0]
    assert np.isclose(adj_total, raw_total - len(expected_roll_days) * roll_jump)
