import re
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from coffee import db, news, pipeline
from coffee.config import HORIZONS
from coffee.evaluate import GRID
from coffee.features import DRIVERS
from coffee.pipeline import EXIT_OK, EXIT_WARNING, closed_prices, make_forecasts, update_news


def test_forecast_rows_come_from_one_distribution(trained):
    data, models = trained
    origins = np.arange(len(data) - 3, len(data))  # 마지막 기준일의 목표일은 아직 오지 않은 거래일이다
    rows = pd.DataFrame(make_forecasts(data, origins, models, "test", "live"))
    assert len(rows) == len(origins) * len(HORIZONS) and (rows["target_date"] > rows["origin_date"]).all()
    q = np.array(rows["quantiles"].tolist())
    assert q.shape[1] == len(GRID) and (np.diff(q, axis=1) >= 0).all()
    for column, level in (("price_low", 0.1), ("predicted_price", 0.5), ("price_high", 0.9)):
        assert np.allclose(rows[column], q[:, list(GRID).index(level)], atol=0.01)
    assert ((rows["prob_up"] > 0.5) == (rows["predicted_price"] > rows["origin_close"]))[(rows["prob_up"] - 0.5).abs() > 0.01].all()


def test_drivers_explain_the_whole_move_of_the_center(trained):
    data, models = trained
    for row in make_forecasts(data, [len(data) - 1], models, "test", "live"):
        assert list(row["drivers"]) == list(DRIVERS)
        move = 100 * models[row["horizon"]].center_.predict(data, [len(data) - 1])[0]
        assert sum(row["drivers"].values()) == pytest.approx(move, abs=0.6)  # 반올림과 트리의 기준값만큼만 다르다


def test_target_dates_match_the_dataset(trained):
    data, models = trained
    origins = np.arange(len(data) - 200, len(data) - 130)
    for row in make_forecasts(data, origins, models, "test", "backfill"):
        assert row["target_date"] == data.loc[pd.Timestamp(row["origin_date"]), f"target_date_{row['horizon']}"].date()


def test_unfinished_bar_is_dropped_until_the_close():
    prices = pd.DataFrame({"date": pd.to_datetime(["2026-10-01", "2026-10-02"]), "close": [1.0, 2.0]})
    assert closed_prices(prices, datetime(2026, 10, 2, 15, 0, tzinfo=timezone.utc))["close"].tolist() == [1.0]
    assert closed_prices(prices, datetime(2026, 10, 2, 23, 30, tzinfo=timezone.utc))["close"].tolist() == [1.0, 2.0]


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


def test_update_news_asks_only_about_new_coffee_titles(monkeypatch):
    now = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)
    titles = ["Frost hits Brazil coffee", "Drought cuts coffee crop", "Coffee exports fall", "Corn harvest begins"]
    found = [{"title_hash": news.title_hash(t), "title": t, "url": "https://x", "source": "x",
              "published_at": pd.Timestamp(f"2026-10-0{i + 1}", tz="UTC")} for i, t in enumerate(titles[:2] + titles[3:])]
    found.append({**found[0], "title": titles[2], "title_hash": news.title_hash(titles[2])})
    asked, stored = [], []
    monkeypatch.setattr(news, "fetch_google_news", lambda query, start, end: found)
    monkeypatch.setattr(news, "classify", lambda articles: asked.extend(articles) or [
        {**article, "important": True, "cost_usd": 0.00001} for article in articles[:1]])
    monkeypatch.setattr(db, "known_news", lambda conn, since: {news.title_hash(titles[2])})
    monkeypatch.setattr(db, "insert_news", lambda conn, rows: stored.extend(rows))
    step = update_news(FakeConn(), now)
    assert [article["title"] for article in asked] == [titles[1], titles[0]]  # 최신부터, 이미 분류한 제목과 커피가 아닌 제목은 빼고
    assert (step["new"], step["classified"], len(stored)) == (2, 1, 1)

    asked.clear()
    monkeypatch.setitem(pipeline.SETTINGS["news"], "max_articles_per_run", 1)
    update_news(FakeConn(), now)
    assert [article["title"] for article in asked] == [titles[1]]  # 한 번에 분류하는 수를 넘기지 않는다


@pytest.fixture
def daily_stubs(monkeypatch, tmp_path, sources, trained):
    """daily를 외부 수집·DB 없이 돌린다. 저장하려던 예측 행을 돌려준다."""
    saved = []
    monkeypatch.setattr(pipeline, "update_all", lambda end: [{"source": "prices", "status": "ok"}])
    monkeypatch.setattr(pipeline, "load_sources", lambda: {name: frame.copy() for name, frame in sources.items()})
    monkeypatch.setattr(pipeline, "load_models", lambda directory: (trained[1], {"train_end": "2015-12-31", "files": {}}))
    monkeypatch.setattr(db, "upsert_prices", lambda conn, prices: len(prices))
    monkeypatch.setattr(db, "upsert_weather", lambda conn, region, frame: len(frame))
    monkeypatch.setattr(db, "activate_model", lambda *args: None)
    monkeypatch.setattr(db, "read_quality", lambda conn: [{"name": "price_value", "rule": "종가 이상", "problems": 0, "last_date": None}])
    monkeypatch.setattr(db, "insert_forecasts", lambda conn, rows, replace=False: saved.extend(rows) or len(rows))
    monkeypatch.setattr(pipeline, "update_news", lambda conn, now: {"step": "news", "new": 0, "classified": 0})
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    return saved


def test_collection_never_asks_for_a_day_that_has_not_closed(monkeypatch, daily_stubs):
    # 06:17 UTC는 미국에서 아직 전날이다. 그날 날짜로 물으면 FRED가 "미래 날짜"라며 거절한다.
    asked = []
    monkeypatch.setattr(pipeline, "update_all", lambda end: asked.append(end) or [])
    pipeline.daily(FakeConn(), datetime(2016, 12, 31, 6, 17, tzinfo=timezone.utc), scheduled=True)
    assert [day.isoformat() for day in asked] == ["2016-12-30"]


def test_daily_does_not_store_a_late_forecast_as_live(daily_stubs):
    # 합성 자료의 마지막 종가는 2016-12-30. 3주 뒤에 실행하면 가격이 늦은 것이고, 지난 기준일 예측을 live로 남기지 않는다.
    code, steps = pipeline.daily(FakeConn(), datetime(2017, 1, 20, 12, 0, tzinfo=timezone.utc))
    assert code == EXIT_WARNING and daily_stubs == []
    assert any("저장하지 않음" in text for step in steps if step["step"] == "warnings" for text in step["messages"])


@pytest.mark.parametrize("last_date, stored", [(date(2016, 12, 30), False), (date(2014, 2, 19), True)])
def test_daily_stores_no_forecast_when_the_close_of_the_day_is_odd(monkeypatch, daily_stubs, last_date, stored):
    # 지난 날의 이상은 알리기만 하고, 기준일의 종가가 이상하면 예산 상한도 틀리므로 저장하지 않는다.
    monkeypatch.setattr(db, "read_quality", lambda conn: [{"name": "price_value", "rule": "종가 이상", "problems": 1, "last_date": last_date}])
    code, steps = pipeline.daily(FakeConn(), datetime(2016, 12, 31, 12, 0, tzinfo=timezone.utc))
    assert code == EXIT_WARNING and bool(daily_stubs) == stored
    assert {"step": "quality", "failed": ["price_value"]} in steps and "품질 검사: 종가 이상 1건" in steps[-1]["messages"]


def test_manual_daily_before_the_scheduled_time_collects_but_stores_no_forecast(monkeypatch, daily_stubs):
    # 합성 자료의 마지막 종가는 2016-12-30(금). 예약 배치가 이 기준일을 처리하는 시각은 12-31 06:17 UTC다.
    collected = []
    monkeypatch.setattr(pipeline, "update_all", lambda end: collected.append(end) or [])
    for early in (datetime(2016, 12, 30, 23, 30, tzinfo=timezone.utc),   # 마감 직후
                  datetime(2016, 12, 31, 5, 38, tzinfo=timezone.utc)):   # 다음 날 예약 시각 전
        code, steps = pipeline.daily(FakeConn(), early)
        assert code == EXIT_WARNING and "예약 시각(12-31 06:17 UTC) 전" in steps[-1]["messages"][0]
        assert "news" in [step["step"] for step in steps]
    assert len(collected) == 2 and daily_stubs == []   # 처음 받은 사람도 이 시간에 자료를 모으고 backfill로 넘어갈 수 있다

    # 같은 시각이라도 예약 실행은 예측을 저장한다. 수동 실행은 예약 시각이 지나면 저장한다.
    pipeline.daily(FakeConn(), datetime(2016, 12, 31, 5, 38, tzinfo=timezone.utc), scheduled=True)
    pipeline.daily(FakeConn(), datetime(2016, 12, 31, 6, 17, tzinfo=timezone.utc))
    assert len(daily_stubs) == 2 * len(HORIZONS)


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

    def update(conn, now):
        if news_fails:
            raise RuntimeError("뉴스 서버 장애")
        return {"step": "news", "new": 0, "classified": 0}
    monkeypatch.setattr(pipeline, "update_news", update)
    conn = FakeConn()
    code, steps = pipeline.daily(conn, datetime(2016, 12, 31, 12, 0, tzinfo=timezone.utc))  # 합성 자료 마지막 마감과 예약 시각 뒤
    assert code == expected
    assert [row["horizon"] for row in saved] == list(HORIZONS) and {row["kind"] for row in saved} == {"live"}
    assert conn.rollbacks == int(news_fails)


def test_daily_warns_about_articles_left_unclassified(monkeypatch, daily_stubs):
    monkeypatch.setattr(pipeline, "update_news", lambda conn, now: {"step": "news", "new": 3, "classified": 1})
    code, steps = pipeline.daily(FakeConn(), datetime(2016, 12, 31, 12, 0, tzinfo=timezone.utc))
    assert code == EXIT_WARNING and "뉴스 2건" in steps[-1]["messages"][0]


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


def test_backfill_fills_only_the_period_the_model_never_saw(monkeypatch, daily_stubs):
    code, steps = pipeline.backfill(FakeConn(), datetime(2017, 1, 5, tzinfo=timezone.utc))
    assert code == EXIT_OK and {row["kind"] for row in daily_stubs} == {"backfill"}
    assert min(row["origin_date"] for row in daily_stubs).isoformat() == "2016-01-04"


def test_backfill_leaves_the_latest_session_to_daily(daily_stubs):
    # 합성 자료의 마지막 종가는 2016-12-30. 예약 시각 전이든 뒤든 그날은 daily가 live로 남길 몫이다.
    for now in (datetime(2016, 12, 31, 2, 0, tzinfo=timezone.utc), datetime(2016, 12, 31, 12, 0, tzinfo=timezone.utc)):
        daily_stubs.clear()
        pipeline.backfill(FakeConn(), now)
        assert max(row["origin_date"] for row in daily_stubs).isoformat() == "2016-12-29"


def test_stored_prices_mark_the_days_the_contract_changed(monkeypatch, daily_stubs):
    stored = []
    monkeypatch.setattr(db, "upsert_prices", lambda conn, prices: stored.append(prices) or len(prices))
    pipeline.backfill(FakeConn(), datetime(2017, 1, 5, tzinfo=timezone.utc))
    prices = stored[0].set_index("date")
    assert prices.loc["2015", "roll_day"].sum() == 5  # 3·5·7·9·12월물. 날짜 규칙은 test_prices.py가 확인한다


def test_backfill_loads_only_market_news_from_the_archive(monkeypatch, daily_stubs):
    stored = []
    monkeypatch.setattr(db, "insert_news", lambda conn, rows: stored.extend(rows) or len(rows))
    (pipeline.DATA_DIR / "news").mkdir()
    pd.DataFrame({"title": ["Frost hits coffee", "Best coffee shops"], "p_market": [0.9, 0.1]}).to_parquet(
        pipeline.DATA_DIR / "news" / "headlines.parquet")
    pipeline.backfill(FakeConn(), datetime(2017, 1, 5, tzinfo=timezone.utc))
    assert [row["title"] for row in stored] == ["Frost hits coffee"]
