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
        conn.execute("DROP TABLE IF EXISTS forecasts, models, prices, weather, news_articles, pipeline_runs CASCADE")
        conn.commit()
        db.migrate(conn)
        db.migrate(conn)  # 두 번 적용해도 같다
        yield conn


def forecast(origin, horizon, kind="backfill", version="v1", prob=0.6, ranged=True):
    return {"model_version": version, "origin_date": origin, "horizon": horizon,
            "target_date": origin + timedelta(days=1), "origin_close": 300.0,
            "predicted_return": np.float64(0.01) if ranged else np.nan,
            "predicted_price": 303.0 if ranged else np.nan,
            "prob_up": np.float64(prob), "signal": "buy", "price_low": 280.0 if ranged else np.nan,
            "price_high": 320.0 if ranged else np.nan, "predicted_vol": 0.3 if ranged else np.nan,
            "vol_percentile": 0.5 if ranged else np.nan, "kind": kind}


def news(title, when, cost=0.0):
    at = pd.Timestamp(when, tz="UTC")
    return {"content_hash": title, "url": f"https://x/{title}", "title": title, "source": "google_news_rss",
            "event_at": at, "analyzed_at": at, "available_at": at, "label": "bullish", "p_bullish": 0.7,
            "p_bearish": 0.1, "p_neutral": 0.1, "p_uncertain": 0.1, "relevance": 0.8, "confidence": 0.9,
            "model": "typesafe-ai/jev", "prompt_version": "arabica-kc-futures-v2", "cost_usd": cost}


def test_prices_upsert_replaces_values_and_stores_nan_as_null(conn):
    prices = pd.DataFrame({"date": pd.to_datetime(["2026-09-30", "2026-10-01"]), "open": [1.0, 2.0],
                           "high": [1.0, 2.0], "low": [1.0, 2.0], "close": [300.0, 301.0], "volume": [10, 20]})
    assert db.upsert_prices(conn, prices) == 2
    db.upsert_prices(conn, prices.assign(open=[np.nan, 2.0], close=[299.0, 301.0]))
    row = conn.execute("SELECT open, close FROM prices WHERE date = '2026-09-30'").fetchone()
    assert row == {"open": None, "close": 299.0}


def test_registering_the_same_version_again_corrects_its_metadata(conn):
    db.activate_model(conn, "v1", "2025-12-31", {"distribution": {"dev": {"base_brier": 0.24}}})
    db.activate_model(conn, "v1", "2025-12-31", {"distribution": {"dev": {"base_brier": 0.25}}})
    assert db.read_model_metadata(conn, "v1") == {"distribution": {"dev": {"base_brier": 0.25}}}
    assert db.read_model_metadata(conn, "없는 버전") is None


def test_only_one_model_is_active_and_forecasts_are_never_overwritten(conn):
    db.activate_model(conn, "v1", "2025-12-31", {"note": "first"})
    db.activate_model(conn, "v2", "2025-12-31", {"note": "second"})
    assert [r["model_version"] for r in conn.execute("SELECT model_version FROM models WHERE is_active")] == ["v2"]
    db.activate_model(conn, "v1", "2025-12-31", {})
    assert db.read_active_model(conn)["model_version"] == "v1"

    rows = [forecast(date(2026, 9, 30), h, ranged=(h != 20)) for h in (20, 60, 120)]
    assert db.insert_forecasts(conn, rows) == 3
    assert db.insert_forecasts(conn, [forecast(date(2026, 9, 30), 60, kind="live", prob=0.1)]) == 0  # backfill이 이미 있음
    stored = conn.execute("SELECT * FROM forecasts WHERE horizon = 20").fetchone()
    assert stored["price_low"] is None and stored["kind"] == "backfill"
    assert conn.execute("SELECT prob_up FROM forecasts WHERE horizon = 60").fetchone()["prob_up"] == 0.6


def test_scheduled_run_replaces_a_live_forecast_but_not_a_backfill(conn):
    db.activate_model(conn, "v1", "2025-12-31", {})
    db.insert_forecasts(conn, [forecast(date(2026, 9, 29), 20, kind="backfill"), forecast(date(2026, 9, 30), 20, kind="live")])
    again = [forecast(date(2026, 9, 29), 20, kind="live", prob=0.1), forecast(date(2026, 9, 30), 20, kind="live", prob=0.1)]
    assert db.insert_forecasts(conn, again) == 0                 # 수동 실행은 있는 예측을 바꾸지 않는다
    assert db.insert_forecasts(conn, again, replace=True) == 1   # 예약 실행은 live 행만 바꾼다
    stored = {row["origin_date"]: (row["kind"], row["prob_up"])
              for row in conn.execute("SELECT origin_date, kind, prob_up FROM forecasts")}
    assert stored == {date(2026, 9, 29): ("backfill", 0.6), date(2026, 9, 30): ("live", 0.1)}


def test_backfill_replace_updates_backfill_without_overwriting_live(conn):
    db.activate_model(conn, "v1", "2025-12-31", {})
    db.insert_forecasts(conn, [forecast(date(2026, 9, 29), 20, kind="backfill", prob=0.6),
                               forecast(date(2026, 9, 30), 20, kind="live", prob=0.6)])
    again = [forecast(date(2026, 9, 29), 20, kind="backfill", prob=0.2),
             forecast(date(2026, 9, 30), 20, kind="backfill", prob=0.2)]
    assert db.insert_forecasts(conn, again, replace=True) == 1
    stored = {row["origin_date"]: (row["kind"], row["prob_up"])
              for row in conn.execute("SELECT origin_date, kind, prob_up FROM forecasts")}
    assert stored == {date(2026, 9, 29): ("backfill", 0.2), date(2026, 9, 30): ("live", 0.6)}


def test_model_version_transition_activates_new_bundle_and_preserves_prior_forecasts(conn, monkeypatch):
    from fastapi.testclient import TestClient

    from coffee import pipeline
    from coffee.api import HORIZONS, app

    # 1. 기존 main 번들(2026-12-08, train_end=2025-12-31, threshold=None)이 이미 등록·예측한 DB 상태 재현
    old_models = pipeline.load_models("2026-12-08")
    assert old_models["distribution_meta"]["train_end"] == "2025-12-31"
    assert all(old_models["distribution_meta"]["horizons"][str(h)]["threshold"] is None for h in HORIZONS)
    pipeline._activate(conn, old_models)

    prior_rows = [
        {**forecast(origin, h, kind=kind, version="2026-12-08", prob=0.41), "signal": "hold"}
        for origin, kind in ((date(2026, 12, 1), "backfill"), (date(2026, 12, 2), "live"))
        for h in HORIZONS
    ]
    assert db.insert_forecasts(conn, prior_rows) == 6

    # 2. 새 번들(2026-12-08b, train_end=2021-12-31, threshold=0.5) 로드 + 같은 버전 키 재사용은 거부
    new_models = pipeline.load_models()
    assert new_models["version"] == "2026-12-08b"
    assert new_models["distribution_meta"]["train_end"] == "2021-12-31"
    assert all(new_models["distribution_meta"]["horizons"][str(h)]["threshold"] == 0.5 for h in HORIZONS)
    with pytest.raises(RuntimeError, match="새 버전"):
        pipeline._activate(conn, {**new_models, "version": "2026-12-08"})

    # 3. 고유 버전 2026-12-08b 활성화(두 번 호출해도 멱등) 후 models 테이블 상태 확인
    pipeline._activate(conn, new_models)
    pipeline._activate(conn, new_models)
    registered = {
        row["model_version"]: (row["is_active"], row["train_end"])
        for row in conn.execute("SELECT model_version, is_active, train_end FROM models")
    }
    assert registered == {
        "2026-12-08": (False, date(2025, 12, 31)),
        "2026-12-08b": (True, date(2021, 12, 31)),
    }

    # 4. 같은 기준일·지평에 새 버전 backfill/live를 기록해도 이전 버전 예측은 보존된다
    for origin, kind in ((date(2026, 12, 1), "backfill"), (date(2026, 12, 2), "live")):
        batch = [{**forecast(origin, h, kind=kind, version="2026-12-08b", prob=0.62), "signal": "buy"} for h in HORIZONS]
        assert db.insert_forecasts(conn, batch, replace=True) == 3

    kept_prior = conn.execute(
        "SELECT origin_date, horizon, kind, prob_up, signal FROM forecasts WHERE model_version = '2026-12-08'"
    ).fetchall()
    assert len(kept_prior) == 6
    assert {(r["origin_date"], r["kind"], r["prob_up"], r["signal"]) for r in kept_prior} == {
        (date(2026, 12, 1), "backfill", 0.41, "hold"),
        (date(2026, 12, 2), "live", 0.41, "hold"),
    }
    kept_new = conn.execute(
        "SELECT origin_date, horizon, kind, prob_up, signal FROM forecasts WHERE model_version = '2026-12-08b'"
    ).fetchall()
    assert len(kept_new) == 6
    assert {(r["origin_date"], r["kind"], r["prob_up"], r["signal"]) for r in kept_new} == {
        (date(2026, 12, 1), "backfill", 0.62, "buy"),
        (date(2026, 12, 2), "live", 0.62, "buy"),
    }
    conn.commit()

    # 5. API와 read_latest_forecasts는 활성 모델(2026-12-08b) 행만 반환한다
    latest_db = db.read_latest_forecasts(conn, HORIZONS)
    assert [r["model_version"] for r in latest_db] == ["2026-12-08b"] * 3

    monkeypatch.setenv("DATABASE_URL", URL)
    client = TestClient(app)
    assert client.get("/api/models").json()["model_version"] == "2026-12-08b"
    assert client.get("/api/models").json()["train_end"] == "2021-12-31"
    latest = client.get("/api/forecasts/latest").json()
    assert [(r["horizon"], r["origin_date"], r["prob_up"], r["signal"]) for r in latest] == [
        (h, "2026-12-02", 0.62, "buy") for h in HORIZONS
    ]
    history = client.get("/api/forecasts/history", params={"horizon": 20, "days": 3650}).json()
    assert [(r["origin_date"], r["prob_up"], r["signal"]) for r in history] == [
        ("2026-12-01", 0.62, "buy"),
        ("2026-12-02", 0.62, "buy"),
    ]


def test_news_state_reports_known_articles_covered_days_and_spending(conn):
    db.insert_news(conn, [news("a", "2026-09-29 15:00", 0.0003), news("b", "2026-09-29 16:00"),
                          news("c", "2026-09-30 15:00")])
    assert db.insert_news(conn, [news("a", "2026-09-29 15:00")]) == 0
    hashes, counts, spent = db.news_state(conn, date(2026, 9, 28))
    assert hashes == {"a", "b", "c"} and spent == pytest.approx(0.0003)
    assert counts == {date(2026, 9, 29): 2, date(2026, 9, 30): 1}


def test_api_reads_active_model_rows(conn, monkeypatch):
    from fastapi.testclient import TestClient

    from coffee.api import app

    db.activate_model(conn, "v1", "2025-12-31", {"direction": {}})
    today = date.today()
    db.insert_forecasts(conn, [forecast(date(2026, 9, 29), h) for h in (20, 60, 120)]
                        + [forecast(date(2026, 9, 30), h) for h in (20, 60, 120)])
    prices = pd.DataFrame({"date": pd.to_datetime([today]), "open": [1.0], "high": [1.0], "low": [1.0],
                           "close": [300.0], "volume": [1]})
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
    assert client.get("/api/forecasts/history", params={"horizon": 5}).status_code == 422
    assert client.get("/api/forecasts/history", params={"horizon": 7}).status_code == 422
    assert client.get("/api/prices", params={"days": 5}).json()[-1]["close"] == 300.0
    # start를 주면 days와 관계없이 그날부터 읽는다(전체 보기가 시간이 지나도 2005년부터 시작하도록)
    assert [row["close"] for row in client.get("/api/prices", params={"days": 1, "start": "2026-09-01"}).json()] == [310.0, 300.0]
    assert client.get("/api/news").json()["daily"][0]["articles"] == 1
    assert client.get("/api/models").json()["model_version"] == "v1"
    assert client.get("/api/status").json()["runs"][0]["status"] == "success"


def test_cutover_latest_and_history_align_serving_horizons_while_preserving_legacy_5d(conn, monkeypatch):
    from fastapi.testclient import TestClient

    from coffee.api import HORIZONS, app

    # 전환 중 레거시 2026-10-06 모델(5·20·60)이 활성이어도 latest와 history의 서빙 지평(20·60·120)은 같아야 한다.
    db.activate_model(conn, "2026-10-06", "2025-12-31", {"distribution": {"horizons": {}}})
    rows = [forecast(date(2026, 12, 7), h, version="2026-10-06", kind="live") for h in (5, 20, 60)]
    # 5일 레거시 행만 더 최신 날짜에 있는 경계 상황에서도 20·60의 최신 기준일(12-07)을 잃지 않는다.
    rows.append(forecast(date(2026, 12, 8), 5, version="2026-10-06", kind="live"))
    db.insert_forecasts(conn, rows)
    conn.commit()
    assert conn.execute("SELECT count(*) AS n FROM forecasts WHERE horizon = 5").fetchone()["n"] == 2

    monkeypatch.setenv("DATABASE_URL", URL)
    client = TestClient(app)

    latest = client.get("/api/forecasts/latest").json()
    assert [row["horizon"] for row in latest] == [20, 60]
    assert {row["origin_date"] for row in latest} == {"2026-12-07"}
    assert all(row["horizon"] in HORIZONS for row in latest)

    for item in latest:
        history_res = client.get("/api/forecasts/history", params={"horizon": item["horizon"], "days": 3650})
        assert history_res.status_code == 200
        assert [row["origin_date"] for row in history_res.json()] == ["2026-12-07"]

    assert client.get("/api/forecasts/history", params={"horizon": 5}).status_code == 422
    res_120 = client.get("/api/forecasts/history", params={"horizon": 120, "days": 3650})
    assert res_120.status_code == 200 and res_120.json() == []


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


def test_weather_dates_use_utc_before_grouping_years(conn):
    frame = weather_frame(pd.DatetimeIndex(["2026-01-01 00:30:00+09:00"]))
    db.upsert_weather(conn, "br_sul_minas", frame)
    conn.execute("SET TIME ZONE 'Pacific/Auckland'")
    data = db.read_weather(conn, "br_sul_minas", date(2005, 1, 1))
    assert data["years"] == [2025]
    assert data["days"][0][51] == 1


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


@pytest.mark.parametrize("broken_weather, error_type", [("missing", "FileNotFoundError"), ("duplicate", "ValueError")])
def test_weather_command_needs_only_weather_files_and_preserves_prices(
        conn, monkeypatch, tmp_path, sources, broken_weather, error_type):
    from coffee import pipeline

    for name, frame in sources.items():
        if name.startswith("weather_"):
            frame = weather_frame(["2026-10-02", "2004-12-31", "2005-01-01"])
            frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")  # 문자열 날짜도 기존 loader처럼 변환
            frame.to_parquet(tmp_path / f"{name}.parquet", index=False)
    assert len(list(tmp_path.glob("*.parquet"))) == 6
    assert not (tmp_path / "prices.parquet").exists()
    db.upsert_prices(conn, sources["prices"].tail(1))
    conn.commit()
    prices_before = conn.execute("SELECT * FROM prices").fetchall()
    conn.commit()
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setattr(pipeline, "load_dotenv", lambda *args: None)
    monkeypatch.setattr(pipeline, "SOURCES_DIR", tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("기상 단독 명령이 수집·모델·가격·뉴스 작업을 실행함")

    for name in ("load_sources", "update_all", "load_models", "build_serving_dataset", "update_news", "load_jev_archive"):
        monkeypatch.setattr(pipeline, name, forbidden)
    monkeypatch.setattr(db, "upsert_prices", forbidden)
    assert pipeline.main(["weather"]) == 0
    assert conn.execute("SELECT * FROM prices").fetchall() == prices_before
    rows = conn.execute("SELECT region, min(date) AS first, count(*) AS n FROM weather GROUP BY region").fetchall()
    assert len(rows) == 6 and all(row["first"] == date(2005, 1, 1) and row["n"] == 2 for row in rows)
    run = conn.execute("SELECT command, status, steps FROM pipeline_runs").fetchone()
    assert run == {"command": "weather", "status": "success", "steps": [{"step": "weather", "upserted": 12}]}
    conn.commit()
    broken_path = tmp_path / "weather_co_huila.parquet"
    if broken_weather == "missing":
        broken_path.unlink()
    else:
        weather_frame(["2026-10-02", "2026-10-02"]).to_parquet(broken_path, index=False)
    assert pipeline.main(["weather"]) == 1
    failed = conn.execute("SELECT status, message FROM pipeline_runs ORDER BY run_id DESC LIMIT 1").fetchone()
    assert failed["status"] == "failed"
    assert error_type in failed["message"] and "weather_co_huila" in failed["message"]


@pytest.mark.parametrize("command, expected_count, first", [
    ("daily", 3, date(2026, 9, 5)), ("backfill", 5, date(2005, 1, 1)),
])
def test_pipeline_weather_window_and_collection_warning(conn, monkeypatch, sources, command, expected_count, first):
    from coffee import pipeline

    frame = weather_frame(["2004-12-31", "2005-01-01", "2026-09-04", "2026-09-05", "2026-10-02", "2026-10-04"])
    for name in sources:
        if name.startswith("weather_"):
            sources[name] = frame
    # 외부 수집은 fixture로, 예측 계산은 기존 테스트에서 별도로 검증한다.
    monkeypatch.setattr(pipeline, "load_sources", lambda: sources)
    monkeypatch.setattr(pipeline, "update_all", lambda end: [{"source": "weather_co_huila", "status": "failed"}])
    monkeypatch.setattr(pipeline, "build_serving_dataset", lambda src: pd.DataFrame({"close": [300.]}, index=pd.to_datetime(["2026-10-02"])))
    monkeypatch.setattr(pipeline, "load_models", lambda: {})
    monkeypatch.setattr(pipeline, "_activate", lambda *args: None)
    monkeypatch.setattr(pipeline, "_model_features", lambda models: [])
    monkeypatch.setattr(pipeline, "make_forecasts", lambda *args: [])
    monkeypatch.setattr(pipeline, "update_news", lambda *args: {"step": "news", "selected": 0})
    monkeypatch.setattr(pipeline, "load_jev_archive", lambda: pd.DataFrame())
    now = datetime(2026, 10, 4, 1, 0, tzinfo=timezone.utc)
    code, steps = getattr(pipeline, command)(conn, now)
    assert code == (pipeline.EXIT_WARNING if command == "daily" else pipeline.EXIT_OK)
    rows = conn.execute("SELECT region, min(date) AS first, count(*) AS n FROM weather GROUP BY region").fetchall()
    assert len(rows) == 6 and all(row["first"] == first and row["n"] == expected_count for row in rows)
    assert {"step": "weather", "upserted": expected_count * 6} in steps
    if command == "daily":
        assert steps[0]["failed"] == ["weather_co_huila"]  # 수집 실패해도 보관한 값을 적재
