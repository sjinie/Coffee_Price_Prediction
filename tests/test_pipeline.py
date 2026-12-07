import copy
import re
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from coffee import db, jev, pipeline
from coffee.config import HORIZONS
from coffee.dataset import build_serving_dataset
from coffee.evaluate import usable_rows
from coffee.features import (COMPRESSED_CLIMATE_CYCLE_FEATURES, COMPRESSED_SERVING_FEATURES,
                             ECONOMIC_SIGN_PRIORS, add_news)
from coffee.models import (
    CatBoostModel,
    ForecastCombinationModel,
    HorizonDistributionModel,
    TargetScaledModel,
)
from coffee.pipeline import (EXIT_OK, EXIT_WARNING, RISK_WINDOW, _rolling_percentile, closed_prices, make_forecasts,
                             update_news)


@pytest.fixture
def small_models(sources):
    data = add_news(build_serving_dataset(sources), None, "live")
    models = {}
    for h in HORIZONS:
        if h == 60:
            mean_model = TargetScaledModel(
                CatBoostModel(COMPRESSED_SERVING_FEATURES, iterations=20, depth=3, l2_leaf_reg=30.0),
                horizon=60, winsor_q=0.02, inner_shrink=False, center_target=True,
            )
        else:
            mean_model = ForecastCombinationModel(
                COMPRESSED_CLIMATE_CYCLE_FEATURES, horizon=h, method="mean",
                sign_priors=ECONOMIC_SIGN_PRIORS, inner_filter=False, inner_shrink=False, alpha=100.0,
            )
        dist = HorizonDistributionModel(mean_model, horizon=h)
        fit = usable_rows(data, dist.features, h, "2015-01-01", "2015-12-31", fit_end="2015-12-31")
        models[h] = dist.fit(data, fit, data[f"y_{h}"].to_numpy()[fit])
    thresholds = {20: 0.52, 60: None, 120: None}  # None: 근거 있는 기준이 없어 신호를 내지 않는다
    meta = {"train_end": "2015-12-31",
            "horizons": {str(h): {"features": models[h].features, "threshold": thresholds[h]} for h in HORIZONS}}
    return data, {"version": "test", "distribution": models, "distribution_meta": meta}


def test_forecast_rows_follow_the_serving_contract(small_models):
    data, models = small_models
    origins = np.arange(len(data) - 3, len(data))  # 마지막 기준일의 목표일은 자료 밖의 미래 거래일
    rows = pd.DataFrame(make_forecasts(data, origins, models, "live"))
    assert len(rows) == len(origins) * len(HORIZONS)
    assert rows["prob_up"].between(0, 1).all() and rows["signal"].isin(["buy", "wait", "hold"]).all()
    assert (rows["target_date"] > rows["origin_date"]).all()
    assert np.allclose(rows["predicted_price"], rows["origin_close"] * np.exp(rows["predicted_return"]))
    # 범위·가운데·상승 확률이 같은 분포에서 나온다: 가운데가 현재가보다 높으면 상승 확률이 50%를 넘는다
    assert ((rows["price_low"] < rows["predicted_price"]) & (rows["predicted_price"] < rows["price_high"])).all()
    decided = rows["prob_up"] != 0.5
    assert ((rows["prob_up"] > 0.5) == (rows["predicted_price"] > rows["origin_close"]))[decided].all()
    assert (rows.loc[rows["horizon"] != 20, "signal"] == "hold").all()  # 기준이 없는 지평은 늘 보류
    assert rows["vol_percentile"].between(0, 1).all() and (rows["predicted_vol"] > 0).all()
    last = rows[(rows["horizon"] == 120) & (rows["origin_date"] == data.index[-1].date())]
    assert last["target_date"].iloc[0] > data.index[-1].date()


def test_forecast_survives_a_feature_published_late(small_models):
    data, models = small_models
    late = data.copy()
    late.loc[late.index[-1], "ret_20"] = np.nan  # 기준일에 공개가 늦은 피처
    late.loc[late.index[-1], "br_rain90_z_ma60"] = np.nan
    origin = [len(data) - 1]
    rows = pd.DataFrame(make_forecasts(late, origin, models, "live"))
    assert rows[["predicted_price", "price_low", "price_high", "prob_up"]].notna().all().all()


def test_rolling_percentile_ranks_against_recent_three_years():
    rising = _rolling_percentile(pd.Series(np.arange(1000, dtype=float)))
    falling = _rolling_percentile(pd.Series(np.arange(1000, 0, -1, dtype=float)))
    assert np.isnan(rising.iloc[RISK_WINDOW // 3 - 2]) and rising.iloc[-1] == 1.0
    assert falling.iloc[-1] == pytest.approx(1 / RISK_WINDOW)


def test_target_dates_match_the_dataset_targets(small_models):
    data, models = small_models
    origins = np.arange(len(data) - 200, len(data) - 130)  # 120거래일 뒤 목표일까지 자료 안에 있는 기준일
    for row in make_forecasts(data, origins, models, "backfill"):
        expected = data.loc[pd.Timestamp(row["origin_date"]), f"target_date_{row['horizon']}"]
        assert row["target_date"] == expected.date()


def test_percentile_is_missing_when_todays_value_is_missing():
    values = pd.Series(np.r_[np.arange(400, dtype=float), np.nan])
    assert np.isnan(_rolling_percentile(values).iloc[-1])


def test_closed_prices_drops_todays_unfinished_bar():
    prices = pd.DataFrame({"date": pd.to_datetime(["2026-10-01", "2026-10-02"]), "close": [1.0, 2.0]})
    intraday = datetime(2026, 10, 2, 15, 0, tzinfo=timezone.utc)
    after_close = datetime(2026, 10, 2, 23, 30, tzinfo=timezone.utc)
    assert closed_prices(prices, intraday)["close"].tolist() == [1.0]
    assert closed_prices(prices, after_close)["close"].tolist() == [1.0, 2.0]


class FakeConn:
    def __init__(self):
        self.commits = self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def news_stubs(monkeypatch):
    now = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)
    articles = [{"title": f"Coffee prices rise on frost {i}", "summary": "", "url": f"https://x/{i}",
                 "source": "google_news_rss", "event_at": pd.Timestamp("2026-09-28 15:00", tz="UTC") + pd.Timedelta(days=i // 2),
                 "content_hash": jev.content_hash(f"Coffee prices rise on frost {i}")} for i in range(10)]
    calls = {"classified": []}
    monkeypatch.setattr(jev, "fetch_google_news", lambda query, start, end: articles)
    monkeypatch.setattr(jev, "classify", lambda chosen: calls["classified"].append(chosen) or
                        [{**item, "cost": 0.001} for item in chosen])
    monkeypatch.setattr(db, "insert_news", lambda conn, rows: len(rows))
    monkeypatch.setitem(pipeline.SETTINGS["jev"], "max_articles_per_run", 3)
    return now, calls


def test_update_news_caps_articles_per_run(monkeypatch, news_stubs):
    now, calls = news_stubs
    monkeypatch.setattr(db, "news_state", lambda conn, since: (set(), {}, 0.0))
    step = update_news(FakeConn(), now)
    assert step["selected"] == 3 and step["classified"] == 3 and len(calls["classified"][0]) == 3


@pytest.mark.parametrize("left", [0.0, 0.0001])  # 상한에 닿았을 때와, 상한 바로 아래(0.9999 USD)일 때
def test_update_news_reserves_the_cost_before_calling_jev(monkeypatch, news_stubs, left):
    now, calls = news_stubs
    budget = pipeline.SETTINGS["jev"]["budget_usd"]
    monkeypatch.setattr(db, "news_state", lambda conn, since: (set(), {}, budget - left))
    step = update_news(FakeConn(), now)
    assert "warning" in step and calls["classified"] == []


def test_update_news_warns_when_a_request_costs_more_than_the_reserve(monkeypatch, news_stubs):
    now, calls = news_stubs  # 기사당 0.001 USD, 한 번에 3건 → 0.003 USD
    monkeypatch.setattr(db, "news_state", lambda conn, since: (set(), {}, 0.0))
    monkeypatch.setitem(pipeline.SETTINGS["jev"], "reserve_usd", 0.002)
    step = update_news(FakeConn(), now)
    assert step["classified"] == 3 and "warning" in step


@pytest.fixture
def daily_stubs(monkeypatch, sources, small_models):
    """daily를 외부 수집·DB 없이 돌린다. 저장하려던 예측 행을 돌려준다."""
    _, models = small_models
    saved = []
    monkeypatch.setattr(pipeline, "update_all", lambda end: [{"source": "prices", "status": "ok"}])
    monkeypatch.setattr(pipeline, "load_sources", lambda: {name: frame.copy() for name, frame in sources.items()})
    monkeypatch.setattr(pipeline, "load_models", lambda: models)
    monkeypatch.setattr(db, "upsert_prices", lambda conn, prices: len(prices))
    monkeypatch.setattr(db, "upsert_weather", lambda conn, region, frame: len(frame))
    monkeypatch.setattr(db, "activate_model", lambda *args: None)
    monkeypatch.setattr(db, "read_model_metadata", lambda conn, version: None)
    monkeypatch.setattr(db, "read_news_inputs", lambda conn, since: [])
    monkeypatch.setattr(db, "insert_forecasts", lambda conn, rows, replace=False: saved.extend(rows) or len(rows))
    monkeypatch.setattr(pipeline, "update_news", lambda conn, now: {"step": "news", "selected": 0})
    return saved


def test_same_version_corrects_evaluation_but_refuses_a_changed_prediction_setting(monkeypatch, small_models):
    _, models = small_models
    registered = {"distribution": copy.deepcopy(models["distribution_meta"])}
    registered["distribution"]["horizons"]["20"]["dev"] = {"base_brier": 0.24}  # 등록된 쪽의 검증 성적만 다르다
    activated = []
    monkeypatch.setattr(db, "read_model_metadata", lambda conn, version: registered)
    monkeypatch.setattr(db, "activate_model", lambda *args: activated.append(args))
    pipeline._activate(FakeConn(), models)
    assert len(activated) == 1

    registered["distribution"]["horizons"]["20"]["threshold"] = 0.6  # 매수 기준이 다르면 같은 버전으로 둘 수 없다
    with pytest.raises(RuntimeError, match="새 버전"):
        pipeline._activate(FakeConn(), models)
    assert len(activated) == 1


def test_daily_does_not_store_a_late_forecast_as_live(daily_stubs):
    # 합성 자료의 마지막 종가는 2016-12-30. 3주 뒤에 실행하면 가격이 늦은 것이고, 지난 기준일 예측을 live로 남기지 않는다.
    code, steps = pipeline.daily(FakeConn(), datetime(2017, 1, 20, 12, 0, tzinfo=timezone.utc))
    assert code == EXIT_WARNING and daily_stubs == []
    assert any("저장하지 않음" in text for step in steps if step["step"] == "warnings" for text in step["messages"])


def test_manual_daily_before_the_scheduled_time_collects_and_stores_nothing(monkeypatch, daily_stubs):
    # 합성 자료의 마지막 종가는 2016-12-30(금). 예약 배치가 이 기준일을 처리하는 시각은 12-31 06:17 UTC다.
    collected = []
    monkeypatch.setattr(pipeline, "update_all", lambda end: collected.append(end) or [])
    for early in (datetime(2016, 12, 30, 23, 30, tzinfo=timezone.utc),   # 마감 직후
                  datetime(2016, 12, 31, 5, 38, tzinfo=timezone.utc)):   # 다음 날 예약 시각 전
        code, steps = pipeline.daily(FakeConn(), early)
        assert code == EXIT_WARNING and "예약 시각(12-31 06:17 UTC) 전" in steps[0]["messages"][0]
    assert collected == [] and daily_stubs == []

    # 같은 시각이라도 예약 실행은 진행한다. 수동 실행은 예약 시각이 지나면 진행한다.
    pipeline.daily(FakeConn(), datetime(2016, 12, 31, 5, 38, tzinfo=timezone.utc), scheduled=True)
    pipeline.daily(FakeConn(), datetime(2016, 12, 31, 6, 17, tzinfo=timezone.utc))
    assert len(collected) == 2 and len(daily_stubs) == 2 * len(HORIZONS)


def test_only_the_scheduled_run_replaces_the_forecast_of_its_origin(monkeypatch, daily_stubs):
    modes = []
    monkeypatch.setattr(db, "insert_forecasts", lambda conn, rows, replace=False: modes.append(replace) or len(rows))
    after = datetime(2016, 12, 31, 12, 0, tzinfo=timezone.utc)
    pipeline.daily(FakeConn(), after)
    pipeline.daily(FakeConn(), after, scheduled=True)
    assert modes == [False, True]


def test_schedule_setting_matches_the_workflow_cron_and_main_passes_the_flag(monkeypatch):
    cron = re.search(r'cron: "(\d+) (\d+) \* \* \*"', (pipeline.ROOT / ".github/workflows/daily.yml").read_text())
    assert (int(cron[2]), int(cron[1])) == (pipeline.SCHEDULE_UTC.hour, pipeline.SCHEDULE_UTC.minute)

    seen = []
    monkeypatch.setattr(pipeline, "load_dotenv", lambda *args: None)
    monkeypatch.setattr(db, "connect", lambda: FakeConn())
    monkeypatch.setattr(db, "start_run", lambda conn, command: 1)
    monkeypatch.setattr(db, "finish_run", lambda *args: None)
    monkeypatch.setattr(pipeline, "daily", lambda conn, scheduled=False: seen.append(scheduled) or (0, []))
    pipeline.main(["daily"])
    pipeline.main(["daily", "--scheduled"])
    assert seen == [False, True]


@pytest.mark.parametrize("news_fails, expected", [(False, EXIT_OK), (True, EXIT_WARNING)])
def test_daily_stores_the_forecast_even_when_news_fails(monkeypatch, daily_stubs, news_fails, expected):
    saved = daily_stubs

    def news(conn, now):
        if news_fails:
            raise RuntimeError("뉴스 서버 장애")
        return {"step": "news", "selected": 0}
    monkeypatch.setattr(pipeline, "update_news", news)
    conn = FakeConn()
    code, steps = pipeline.daily(conn, datetime(2016, 12, 31, 12, 0, tzinfo=timezone.utc))  # 합성 자료 마지막 마감과 예약 시각 뒤
    assert code == expected
    assert [row["horizon"] for row in saved] == list(HORIZONS) and {row["kind"] for row in saved} == {"live"}
    assert conn.rollbacks == int(news_fails)


def test_main_records_a_short_failure_message_and_exits_1(monkeypatch):
    finished = {}
    monkeypatch.setattr(pipeline, "load_dotenv", lambda *args: None)
    monkeypatch.setattr(db, "connect", lambda: FakeConn())
    monkeypatch.setattr(db, "start_run", lambda conn, command: 1)
    monkeypatch.setattr(db, "finish_run", lambda conn, run_id, status, steps, message=None:
                        finished.update(status=status, message=message))

    def broken(conn, scheduled=False):
        raise RuntimeError("첫 줄\n자세한 내부 정보")
    monkeypatch.setattr(pipeline, "daily", broken)
    assert pipeline.main(["daily"]) == 1
    assert finished == {"status": "failed", "message": "RuntimeError: 첫 줄"}

    # 경고로 끝나면 이유를 공개 상태 API가 보여 주는 message에 남긴다
    monkeypatch.setattr(pipeline, "daily", lambda conn, scheduled=False: (EXIT_WARNING, [{"step": "warnings", "messages": ["가", "나"]}]))
    assert pipeline.main(["daily"]) == EXIT_WARNING
    assert finished == {"status": "warning", "message": "가; 나"}


def test_backfill_stops_before_writing_without_news_archive(monkeypatch):
    # 예측 행은 덮어쓰지 않으므로 뉴스 점수 0으로 계산한 소급 예측을 남기면 고칠 수 없다
    def missing():
        raise FileNotFoundError("/Users/someone/data/jev/responses.json")

    monkeypatch.setattr(pipeline, "load_jev_archive", missing)
    monkeypatch.setattr(pipeline, "load_sources", lambda: pytest.fail("보관 뉴스를 확인하기 전에 자료를 읽음"))
    with pytest.raises(RuntimeError, match="보관 뉴스") as error:
        pipeline.backfill(conn=None)
    assert "/Users/" not in str(error.value)   # 실행 기록은 공개 API로 보이므로 로컬 절대 경로를 남기지 않는다
