"""PostgreSQL 계약 테스트. COFFEE_TEST_DATABASE_URL이 있을 때만 실행한다(테이블을 지우고 다시 만든다)."""
import os
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from coffee import db

URL = os.getenv("COFFEE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="COFFEE_TEST_DATABASE_URL이 없음")


@pytest.fixture
def conn():
    with db.connect(URL) as conn:
        if "test" not in conn.info.dbname:
            pytest.fail("이 테스트는 표를 지운다. 이름에 test가 든 DB에서만 돌린다")
        conn.execute("DROP TABLE IF EXISTS forecasts, models, prices, weather, news, pipeline_runs CASCADE")
        conn.commit()
        db.migrate(conn)
        db.migrate(conn)  # 두 번 적용해도 같다
        yield conn


MODEL = {"files": {"h20.joblib": "a"}}


def forecast(origin, horizon, kind="backfill", version="v1", prob=0.6, low=280.0, high=320.0, target=None):
    return {"model_version": version, "origin_date": origin, "horizon": horizon,
            "target_date": target or origin + timedelta(days=1), "origin_close": 300.0, "predicted_price": np.float64(303.0),
            "price_low": low, "price_high": high, "quantiles": [280.0, 303.0, 320.0], "prob_up": np.float64(prob),
            "drivers": {"엘니뇨": -1.2}, "kind": kind}


def news(title, when, pressure="up", important=True, market=0.9):
    at = pd.Timestamp(when, tz="UTC")
    p = {"p_up": 0.1, "p_down": 0.1, "p_none": 0.1, f"p_{pressure}": 0.8}
    return {"title_hash": title, "title": title, "url": f"https://x/{title}", "source": "x", "published_at": at, "analyzed_at": at,
            "pressure": pressure, **p, "p_market": market, "p_new_fact": 0.9, "impact": 1.5, "important": np.bool_(important),
            "model": "m", "prompt_version": "v", "cost_usd": 0.00001}


def test_prices_upsert_replaces_values_and_stores_nan_as_null(conn):
    prices = pd.DataFrame({"date": pd.to_datetime(["2026-09-30", "2026-10-01"]), "open": [1.0, 2.0],
                           "high": [1.0, 2.0], "low": [1.0, 2.0], "close": [300.0, 301.0], "volume": [10, 20], "roll_day": False})
    assert db.upsert_prices(conn, prices) == 2
    db.upsert_prices(conn, prices.assign(open=[np.nan, 2.0], close=[299.0, 301.0]))
    row = conn.execute("SELECT open, close FROM prices WHERE date = '2026-09-30'").fetchone()
    assert row == {"open": None, "close": 299.0}


def test_same_version_can_fix_its_notes_but_not_its_model_files(conn):
    db.activate_model(conn, "v1", "2021-12-31", {**MODEL, "note": "처음"})
    db.activate_model(conn, "v1", "2021-12-31", {**MODEL, "note": "고침"})
    assert db.read_active_model(conn)["metadata"]["note"] == "고침"
    with pytest.raises(RuntimeError, match="새 버전"):
        db.activate_model(conn, "v1", "2021-12-31", {"files": {"h20.joblib": "b"}})


def test_only_one_model_is_active_and_a_forecast_is_written_once(conn):
    for version in ("v1", "v2", "v1"):
        db.activate_model(conn, version, "2021-12-31", MODEL)
    assert [r["model_version"] for r in conn.execute("SELECT model_version FROM models WHERE is_active")] == ["v1"]
    assert db.insert_forecasts(conn, [forecast(date(2026, 9, 30), h) for h in (20, 60, 120)]) == 3
    assert db.insert_forecasts(conn, [forecast(date(2026, 9, 30), 60, kind="live", prob=0.1)]) == 0
    stored = conn.execute("SELECT * FROM forecasts WHERE horizon = 60").fetchone()
    assert stored["prob_up"] == 0.6
    assert stored["quantiles"] == [280.0, 303.0, 320.0] and stored["drivers"] == {"엘니뇨": -1.2}


def test_scores_count_only_finished_forecasts_of_the_active_model(conn):
    db.activate_model(conn, "old", "2021-12-31", MODEL)
    db.activate_model(conn, "v1", "2021-12-31", MODEL)
    days = [date(2024, 1, 2), date(2024, 1, 3), date(2025, 1, 2), date(2025, 1, 3)]
    closes = [310.0, 330.0, 270.0, 300.5]  # 범위 안, 상한 초과, 아래로 벗어남, 범위 안
    db.insert_forecasts(conn, [forecast(day, 20, target=day + timedelta(days=30)) for day in days]
                        + [forecast(date(2025, 2, 3), 20, target=date(2027, 1, 1)),          # 아직 결과가 없다
                           forecast(days[0], 20, version="old", target=days[0] + timedelta(days=30))])
    prices = pd.DataFrame({"date": pd.to_datetime([day + timedelta(days=30) for day in days]), "close": closes})
    db.upsert_prices(conn, prices.assign(open=closes, high=closes, low=closes, volume=1, roll_day=False))
    total, first, second = db.read_scores(conn)
    assert (total["year"], total["n"], total["in_range"], total["over_cap"]) == (None, 4, 0.5, 0.25)
    assert total["direction_hit"] == 0.75  # 모두 오른다고 봤고 세 번 올랐다
    assert (first["year"], first["in_range"], first["over_cap"]) == (2024, 0.5, 0.5)
    assert (second["year"], second["in_range"], second["over_cap"]) == (2025, 0.5, 0.0)


def test_previous_schema_is_upgraded_in_place(conn):
    """운영 중인 이전 구조(구매 신호가 있는 테이블)에 그대로 적용해도 예측이 남아 있어야 한다."""
    conn.execute("DROP VIEW forecast_outcomes")
    conn.execute("ALTER TABLE prices DROP COLUMN roll_day")
    conn.execute("ALTER TABLE forecasts DROP COLUMN quantiles, DROP COLUMN drivers, ADD COLUMN predicted_return float8, "
                 "ADD COLUMN predicted_vol float8, ADD COLUMN vol_percentile float8, ADD COLUMN signal text NOT NULL")
    db.activate_model(conn, "v0", "2021-12-31", MODEL)
    conn.execute("INSERT INTO forecasts (model_version, origin_date, horizon, target_date, origin_close, price_low, price_high, "
                 "prob_up, signal, kind) VALUES ('v0', '2026-01-02', 20, '2026-02-02', 300, 280, 320, 0.4, 'wait', 'live')")
    conn.commit()
    db.migrate(conn)
    db.activate_model(conn, "v1", "2021-12-31", MODEL)
    assert db.insert_forecasts(conn, [forecast(date(2026, 1, 2), 20)]) == 1
    old, new = conn.execute("SELECT * FROM forecasts ORDER BY model_version").fetchall()
    assert (old["model_version"], old["prob_up"], old["quantiles"]) == ("v0", 0.4, None)
    assert not {"signal", "predicted_return", "predicted_vol", "vol_percentile"} & set(new)


def test_scheduled_run_replaces_a_live_forecast_but_not_a_backfill(conn):
    db.activate_model(conn, "v1", "2021-12-31", MODEL)
    db.insert_forecasts(conn, [forecast(date(2026, 9, 29), 20, kind="backfill"), forecast(date(2026, 9, 30), 20, kind="live")])
    again = [forecast(date(2026, 9, 29), 20, kind="live", prob=0.1), forecast(date(2026, 9, 30), 20, kind="live", prob=0.1)]
    assert db.insert_forecasts(conn, again) == 0                 # 수동 실행은 있는 예측을 바꾸지 않는다
    assert db.insert_forecasts(conn, again, replace=True) == 1   # 예약 실행은 live 행만 바꾼다
    stored = {row["origin_date"]: (row["kind"], row["prob_up"])
              for row in conn.execute("SELECT origin_date, kind, prob_up FROM forecasts")}
    assert stored == {date(2026, 9, 29): ("backfill", 0.6), date(2026, 9, 30): ("live", 0.1)}


def test_backfill_replace_updates_backfill_without_overwriting_live(conn):
    db.activate_model(conn, "v1", "2021-12-31", MODEL)
    db.insert_forecasts(conn, [forecast(date(2026, 9, 29), 20, kind="backfill", prob=0.6),
                               forecast(date(2026, 9, 30), 20, kind="live", prob=0.6)])
    again = [forecast(date(2026, 9, 29), 20, kind="backfill", prob=0.2),
             forecast(date(2026, 9, 30), 20, kind="backfill", prob=0.2)]
    assert db.insert_forecasts(conn, again, replace=True) == 1
    stored = {row["origin_date"]: (row["kind"], row["prob_up"])
              for row in conn.execute("SELECT origin_date, kind, prob_up FROM forecasts")}
    assert stored == {date(2026, 9, 29): ("backfill", 0.2), date(2026, 9, 30): ("live", 0.6)}


@pytest.mark.parametrize("session_zone", ["UTC", "Asia/Seoul"])
def test_daily_pressure_averages_only_important_news_by_new_york_day(conn, session_zone):
    conn.execute(f"SET TIME ZONE '{session_zone}'")
    rows = [news("a", "2026-09-29 15:00"), news("b", "2026-09-30 02:00", "down"),   # 뉴욕은 아직 9/29
            news("c", "2026-09-29 16:00", "down", important=False), news("d", "2026-09-29 17:00", market=0.1, important=False),
            news("e", "2026-09-30 15:00", "none", important=False)]
    assert db.insert_news(conn, rows) == 5
    assert db.insert_news(conn, rows[:1]) == 0  # 같은 제목은 한 번만
    assert db.known_news(conn, date(2026, 9, 30)) == {"b", "e"}
    assert {row["title"] for row in db.read_news(conn, date(2026, 9, 30))["articles"]} == {"b", "e"}
    stored = db.read_news(conn, date(2026, 9, 1))
    assert {row["title"] for row in stored["articles"]} == {"a", "b", "c", "e"}  # 원자재 시장 기사가 아닌 d는 화면에 보내지 않는다
    first, second = stored["daily"]
    assert (first["day"], first["market_articles"], first["important_articles"]) == (date(2026, 9, 29), 3, 2)
    assert first["pressure"] == pytest.approx(0) and second["pressure"] is None


def test_api_reads_active_model_rows(conn, monkeypatch):
    from fastapi.testclient import TestClient

    from coffee.api import app

    db.activate_model(conn, "v1", "2021-12-31", MODEL)
    today = date.today()
    db.insert_forecasts(conn, [forecast(date(2026, 9, 29), h) for h in (20, 60, 120)]
                        + [forecast(date(2026, 9, 30), h) for h in (20, 60, 120)])
    prices = pd.DataFrame({"date": pd.to_datetime([today]), "open": [1.0], "high": [1.0], "low": [1.0],
                           "close": [300.0], "volume": [1], "roll_day": [True]})
    db.upsert_prices(conn, prices)
    db.upsert_prices(conn, prices.assign(date=pd.to_datetime(["2026-09-30"]), close=[310.0]))
    db.insert_news(conn, [news("a", datetime.now(timezone.utc).replace(tzinfo=None))])
    db.finish_run(conn, db.start_run(conn, "daily"), "success", [{"step": "forecast"}])
    conn.commit()
    monkeypatch.setenv("DATABASE_URL", URL)
    client = TestClient(app)

    assert client.get("/health").json() == {"status": "ok"}
    latest = client.get("/api/forecasts/latest").json()
    assert [row["horizon"] for row in latest] == [20, 60, 120] and {row["origin_date"] for row in latest} == {"2026-09-30"}
    history = client.get("/api/forecasts/history", params={"horizon": 20, "days": 3650}).json()
    assert [row["actual_close"] for row in history] == [310.0, None]  # 9/29 예측의 목표일 9/30은 실제 가격이 있다
    assert client.get("/api/scores").json()[0]["n"] == 1
    assert client.get("/api/forecasts/history", params={"horizon": 7}).status_code == 422
    assert client.get("/api/prices", params={"days": 5}).json()[-1] == {"date": today.isoformat(), "close": 300.0, "roll_day": True}
    # start를 주면 days와 관계없이 그날부터 읽는다(전체 보기가 시간이 지나도 2005년부터 시작하도록)
    assert [row["close"] for row in client.get("/api/prices", params={"days": 1, "start": "2026-09-01"}).json()] == [310.0, 300.0]
    assert client.get("/api/news").json()["daily"][0]["important_articles"] == 1
    assert client.get("/api/models").json()["model_version"] == "v1"
    assert client.get("/api/status").json()["runs"][0]["status"] == "success"


WEATHER_FIELDS = ("precip", "t_mean", "t_min", "t_max")


def weather_frame(dates, precip=1.0, mean=20.0, minimum=10.0, maximum=30.0):
    return pd.DataFrame({"date": pd.to_datetime(dates), "PRECTOTCORR": precip,
                         "T2M": mean, "T2M_MIN": minimum, "T2M_MAX": maximum})


def test_weather_upsert_replaces_all_values_and_preserves_region_and_nulls(conn):
    frame = weather_frame(["2026-01-01", "2026-01-02"])
    assert db.upsert_weather(conn, "br_sul_minas", frame) == 2
    assert db.upsert_weather(conn, "co_huila", frame.iloc[:1]) == 1
    revised = weather_frame(["2026-01-01", "2026-01-02"], precip=[2.5, np.nan],
                            mean=[np.nan, 22.0], minimum=[-1.0, np.nan], maximum=[31.0, np.nan])
    assert db.upsert_weather(conn, "br_sul_minas", revised) == 2  # 수정한 행도 합계에 포함
    rows = conn.execute("SELECT region, precip, t_mean, t_min, t_max FROM weather ORDER BY region, date").fetchall()
    assert rows == [
        {"region": "br_sul_minas", "precip": 2.5, "t_mean": None, "t_min": -1.0, "t_max": 31.0},
        {"region": "br_sul_minas", "precip": None, "t_mean": 22.0, "t_min": None, "t_max": None},
        {"region": "co_huila", "precip": 1.0, "t_mean": 20.0, "t_min": 10.0, "t_max": 30.0},
    ]
    assert db.upsert_weather(conn, "br_sul_minas", frame.iloc[:0]) == 0


@pytest.mark.parametrize("year, last_week_days", [(2023, 8), (2024, 9)])
def test_weather_weeks_start_january_first_and_keep_year_end_days(conn, year, last_week_days):
    db.upsert_weather(conn, "br_sul_minas", weather_frame(pd.date_range(f"{year}-01-01", f"{year}-12-31")))
    data = db.read_weather(conn, "br_sul_minas", date(2005, 1, 1))
    assert data["years"] == [year]
    assert data["days"] == [[7] * 51 + [last_week_days]]
    assert data["precip"] == [[7.0] * 51 + [float(last_week_days)]]
    # 1/7은 0주, 1/8은 1주, 12/31은 51주다(ISO 주가 아님).
    db.upsert_weather(conn, "br_sul_minas", weather_frame([f"{year}-01-07", f"{year}-01-08", f"{year}-12-31"],
                                                          precip=[2.0, 3.0, 4.0]))
    revised = db.read_weather(conn, "br_sul_minas", date(2005, 1, 1))
    assert [revised["precip"][0][w] for w in (0, 1, 51)] == [8.0, 9.0, last_week_days + 3.0]


def test_weather_aggregates_each_metric_skips_nulls_and_fills_missing_weeks(conn):
    # 연도가 섞여 들어와도 오름차순, 시작일 이전/다른 산지 값은 집계에서 제외한다.
    frame = weather_frame(["2026-01-01", "2004-12-31", "2005-01-01", "2005-01-07", "2005-01-08"],
                          precip=[np.nan, 999, 1.24, 2.24, np.nan], mean=[np.nan, 99, 20.24, 22.44, np.nan],
                          minimum=[np.nan, -99, 10.24, 8.26, np.nan], maximum=[np.nan, 99, 28.24, 31.26, np.nan])
    db.upsert_weather(conn, "br_sul_minas", frame)
    db.upsert_weather(conn, "co_huila", weather_frame(["2005-01-01"], precip=99))
    data = db.read_weather(conn, "br_sul_minas", date(2005, 1, 1))
    assert data["years"] == [2005, 2026]
    assert data["days"][0][:3] == [2, 1, 0]  # 전부 NULL인 관측 행도 days에는 포함
    assert data["days"][1][:2] == [1, 0]
    assert [data[key][0][0] for key in WEATHER_FIELDS] == [3.5, 21.3, 8.3, 31.3]
    for key in WEATHER_FIELDS:
        assert data[key][0][1:] == [None] * 51
        assert data[key][1] == [None] * 52
    assert data["days"][0][2:] == [0] * 50


def test_weather_week_with_some_missing_values_is_null_for_that_metric(conn):
    # 7일 중 하루만 강수가 비면 그 주 강수는 NULL(온전한 주처럼 7일로 환산되지 않게), 기온은 그대로
    days = pd.date_range("2010-01-01", "2010-01-07")
    db.upsert_weather(conn, "br_sul_minas", weather_frame(days, precip=[1, 1, 1, np.nan, 1, 1, 1]))
    data = db.read_weather(conn, "br_sul_minas", date(2005, 1, 1))
    assert data["days"][0][0] == 7 and data["precip"][0][0] is None and data["t_mean"][0][0] == 20.0


def test_weather_api_default_compact_shape_validation_start_and_empty_region(conn, monkeypatch):
    from fastapi.testclient import TestClient
    from coffee.api import app

    db.upsert_weather(conn, "br_sul_minas", weather_frame(["2004-12-31", "2005-01-01", "2026-01-08"]))
    conn.commit()
    monkeypatch.setenv("DATABASE_URL", URL)
    client = TestClient(app)
    response = client.get("/api/weather")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"region", "years", "days", *WEATHER_FIELDS}
    assert data["region"] == "br_sul_minas" and data["years"] == [2005, 2026]
    for key in ("days", *WEATHER_FIELDS):
        assert len(data[key]) == 2 and all(len(row) == 52 for row in data[key])
    assert data["days"][1][:3] == [0, 1, 0]
    assert data["precip"][1][:3] == [None, 1.0, None]  # 진행 중인 주도 원래 합계를 보낸다
    for region in ("br_cerrado", "br_alta_mogiana", "co_huila", "co_caldas", "co_antioquia"):
        response = client.get("/api/weather", params={"region": region})
        assert response.status_code == 200
        assert response.json() == {"region": region, "years": [], "days": [], **{key: [] for key in WEATHER_FIELDS}}
    for invalid in ("unknown", "", "BR_SUL_MINAS", "br_sul_minas' OR 1=1 --"):
        assert client.get("/api/weather", params={"region": invalid}).status_code == 422


def test_quality_checks_find_each_kind_of_damage_and_stay_silent_otherwise(conn):
    today = conn.execute("SELECT current_date AS day").fetchone()["day"]
    days = pd.date_range(end=pd.Timestamp(today), periods=30, freq="D")
    close = np.linspace(300, 310, len(days))
    db.upsert_prices(conn, pd.DataFrame({"date": days, "open": close, "high": close, "low": close, "close": close,
                                         "volume": 1, "roll_day": False}))
    db.upsert_weather(conn, "co_huila", weather_frame([f"{day:%Y-%m-%d}" for day in days], precip=1.0))
    db.activate_model(conn, "v1", "2021-12-31", MODEL)
    db.insert_forecasts(conn, [{**forecast(today, 20), "origin_close": 310.0}])

    def failed():
        return {row["name"]: (row["problems"], row["last_date"]) for row in db.read_quality(conn) if row["problems"]}

    assert len(db.read_quality(conn)) == 5 and failed() == {}
    day = lambda back: today - timedelta(days=back)
    conn.execute("UPDATE prices SET close = 3.1 WHERE date = %s", (today,))            # 단위가 100배 틀린 종가
    assert failed() == {"price_value": (1, today), "forecast_price": (1, today)}
    conn.execute("UPDATE prices SET close = 310 WHERE date = %s", (today,))
    conn.execute("DELETE FROM prices WHERE date BETWEEN %s AND %s", (day(15), day(10)))
    conn.execute("UPDATE weather SET precip = NULL WHERE date = %s", (day(20),))       # 행은 있고 값만 빈 날도 빠진 날이다
    assert failed() == {"price_gap": (1, day(9)), "weather_gap": (1, day(19))}
    conn.execute("DELETE FROM weather WHERE date > %s", (day(9),))
    assert failed()["freshness"] == (1, day(9))
    old = [day(130), day(129), day(128)]
    conn.execute("INSERT INTO prices (date, close) VALUES (%s, 300), (%s, 3), (%s, 300)", old)   # 오래된 이상은 세지 않는다
    assert "price_value" not in failed()
