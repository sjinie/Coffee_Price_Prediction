"""PostgreSQL 읽기·쓰기. SQL은 이 파일과 schema.sql에만 둔다.

API 이미지에는 pandas·numpy가 없으므로 이 파일은 둘을 import하지 않는다.
"""
import os
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = Path(__file__).with_name("schema.sql")
FORECAST_COLUMNS = ["model_version", "origin_date", "horizon", "target_date", "origin_close", "predicted_return",
                    "predicted_price", "prob_up", "signal", "price_low", "price_high", "predicted_vol",
                    "vol_percentile", "kind"]
NEWS_COLUMNS = ["content_hash", "url", "title", "source", "event_at", "analyzed_at", "available_at", "label",
                "p_bullish", "p_bearish", "p_neutral", "p_uncertain", "relevance", "confidence", "model",
                "prompt_version", "cost_usd"]
WEATHER_COLUMNS = ["region", "date", "precip", "t_mean", "t_min", "t_max"]
PRICE_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


def connect(url: str | None = None) -> psycopg.Connection:
    url = url or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL이 없습니다")
    return psycopg.connect(url, row_factory=dict_row)


def migrate(conn) -> None:
    conn.execute(SCHEMA.read_text(encoding="utf-8"))
    conn.commit()


def _clean(value):
    """NaN·NaT는 NULL로, numpy 값은 Python 값으로 바꾼다(NaN이 그대로 저장되지 않게)."""
    if type(value).__module__ == "numpy":
        value = value.item()
    if value is None or value != value:  # NaN·NaT만 자기 자신과 같지 않다
        return None
    return value


def _insert(conn, table: str, columns: list[str], rows: list[dict], on_conflict: str = "DO NOTHING") -> int:
    """행을 넣고 실제로 들어간 행 수를 돌려준다. table·columns는 이 파일의 상수만 받는다."""
    sql = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))}) "
           f"ON CONFLICT {on_conflict}")
    inserted = 0
    with conn.cursor() as cursor:
        for row in rows:
            cursor.execute(sql, [_clean(row.get(column)) for column in columns])
            inserted += cursor.rowcount
    return inserted


def upsert_prices(conn, prices) -> int:
    """가격은 Yahoo가 최근 값을 고칠 수 있어 같은 날짜면 새 값으로 바꾼다."""
    rows = prices.dropna(subset=["close"]).assign(date=lambda frame: frame["date"].dt.date).to_dict("records")
    update = ", ".join(f"{column} = EXCLUDED.{column}" for column in PRICE_COLUMNS[1:])
    return _insert(conn, "prices", PRICE_COLUMNS, rows, f"(date) DO UPDATE SET {update}")


def upsert_weather(conn, region: str, frame) -> int:
    """NASA의 수정 관측값도 반영한다. NaN은 NULL로 두고 executemany로 왕복을 줄인다."""
    dates = frame["date"]
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert("UTC")
    rows = frame.rename(columns={"PRECTOTCORR": "precip", "T2M": "t_mean", "T2M_MIN": "t_min", "T2M_MAX": "t_max"})
    rows = rows.assign(region=region, date=dates.dt.date)[WEATHER_COLUMNS].itertuples(index=False, name=None)
    update = ", ".join(f"{column} = EXCLUDED.{column}" for column in WEATHER_COLUMNS[2:])
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO weather (region, date, precip, t_mean, t_min, t_max) VALUES (%s, %s, %s, %s, %s, %s) "
            f"ON CONFLICT (region, date) DO UPDATE SET {update}",
            (tuple(_clean(value) for value in row) for row in rows))
        return cursor.rowcount  # psycopg 3.3.6: returning=False이면 영향받은 행 수의 합계


def read_model_metadata(conn, version: str) -> dict | None:
    row = conn.execute("SELECT metadata FROM models WHERE model_version = %s", (version,)).fetchone()
    return row["metadata"] if row else None


def activate_model(conn, version: str, train_end: str, metadata: dict) -> None:
    """버전을 등록하고 활성으로 둔다. 이미 있는 버전은 metadata를 새 값으로 바꾼다.

    같은 버전에서 바꿔도 되는 것은 검증 성적뿐이다. 그 검사는 pipeline._activate가 먼저 한다.
    """
    conn.execute("INSERT INTO models (model_version, train_end, metadata) VALUES (%s, %s, %s) "
                 "ON CONFLICT (model_version) DO UPDATE SET metadata = EXCLUDED.metadata",
                 (version, train_end, Jsonb(metadata)))
    conn.execute("UPDATE models SET is_active = false WHERE is_active AND model_version <> %s", (version,))
    conn.execute("UPDATE models SET is_active = true WHERE model_version = %s", (version,))


def insert_forecasts(conn, rows: list[dict], replace: bool = False) -> int:
    """예측은 한 번만 쓴다. replace=True면 같은 kind 행만 새 값으로 바꾼다.

    예약 실행의 live는 backfill을, backfill은 live를 덮어쓰지 않는다. 돌려주는 값은 새로 쓰거나 바꾼 행 수다.
    """
    if not replace:
        return _insert(conn, "forecasts", FORECAST_COLUMNS, rows)
    key = FORECAST_COLUMNS[:3]  # model_version, origin_date, horizon
    updates = ", ".join(f"{column} = EXCLUDED.{column}" for column in FORECAST_COLUMNS[3:])
    return _insert(conn, "forecasts", FORECAST_COLUMNS, rows,
                   f"({', '.join(key)}) DO UPDATE SET {updates}, created_at = now() "
                   f"WHERE forecasts.kind = EXCLUDED.kind")


def insert_news(conn, rows: list[dict]) -> int:
    return _insert(conn, "news_articles", NEWS_COLUMNS, rows)


def news_state(conn, since: date) -> tuple[set, dict, float]:
    """(분석한 기사 해시, since 이후 뉴욕 날짜별 분석한 기사 수, 누적 비용)."""
    hashes = {row["content_hash"] for row in conn.execute("SELECT content_hash FROM news_articles")}
    counts = {row["day"]: row["n"] for row in conn.execute(
        "SELECT (event_at AT TIME ZONE 'America/New_York')::date AS day, count(*) AS n FROM news_articles "
        "WHERE event_at >= %s GROUP BY day", (since,))}
    spent = conn.execute("SELECT coalesce(sum(cost_usd), 0) AS spent FROM news_articles").fetchone()["spent"]
    return hashes, counts, float(spent)


def start_run(conn, command: str) -> int:
    run_id = conn.execute("INSERT INTO pipeline_runs (command, status) VALUES (%s, 'running') RETURNING run_id",
                          (command,)).fetchone()["run_id"]
    conn.commit()
    return run_id


def finish_run(conn, run_id: int, status: str, steps: list, message: str | None = None) -> None:
    conn.execute("UPDATE pipeline_runs SET finished_at = now(), status = %s, steps = %s, message = %s "
                 "WHERE run_id = %s", (status, Jsonb(steps), message, run_id))
    conn.commit()


# ---- API 조회 ----

def read_prices(conn, start: date) -> list[dict]:
    return conn.execute("SELECT date, close FROM prices WHERE date >= %s ORDER BY date", (start,)).fetchall()


def read_weather(conn, region: str, start: date) -> dict:
    """UTC 관측일을 1월 1일 기준 52주로 집계한다. days는 NULL 여부와 무관한 관측 행 수다.

    지표는 그 주의 모든 관측 행에 값이 있을 때만 집계한다. 일부만 있는 주를 그대로 합치면
    days로 7일 환산할 때 빠진 날이 있는 주가 온전한 주처럼 보인다.
    """
    rows = conn.execute(
        "SELECT extract(year FROM date)::int AS year, "
        "least((extract(doy FROM date)::int - 1) / 7, 51) AS week, count(*) AS days, "
        "CASE WHEN count(precip) = count(*) THEN sum(precip) END AS precip, "
        "CASE WHEN count(t_mean) = count(*) THEN avg(t_mean) END AS t_mean, "
        "CASE WHEN count(t_min) = count(*) THEN min(t_min) END AS t_min, "
        "CASE WHEN count(t_max) = count(*) THEN max(t_max) END AS t_max "
        "FROM weather WHERE region = %s AND date >= %s GROUP BY year, week ORDER BY year, week",
        (region, start)).fetchall()
    years = sorted({row["year"] for row in rows})
    metrics = WEATHER_COLUMNS[2:]
    result = {"region": region, "years": years, "days": [[0] * 52 for _ in years],
              **{key: [[None] * 52 for _ in years] for key in metrics}}
    year_index = {year: index for index, year in enumerate(years)}
    for row in rows:
        index, week = year_index[row["year"]], row["week"]
        result["days"][index][week] = row["days"]
        for key in metrics:
            result[key][index][week] = round(row[key], 1) if row[key] is not None else None
    return result


def read_latest_forecasts(conn, horizons: tuple[int, ...] | list[int] | None = None) -> list[dict]:
    """활성 모델의 최신 기준일 예측을 지평 오름차순으로 읽는다. horizons를 주면 해당 지평만 조회한다."""
    if horizons is None:
        return conn.execute(
            "SELECT f.* FROM forecasts f JOIN models m ON m.model_version = f.model_version AND m.is_active "
            "WHERE f.origin_date = (SELECT max(origin_date) FROM forecasts WHERE model_version = m.model_version) "
            "ORDER BY f.horizon").fetchall()
    allowed = list(horizons)
    if not allowed:
        return []
    return conn.execute(
        "SELECT f.* FROM forecasts f JOIN models m ON m.model_version = f.model_version AND m.is_active "
        "WHERE f.horizon = ANY(%s) AND f.origin_date = ("
        "SELECT max(origin_date) FROM forecasts WHERE model_version = m.model_version AND horizon = ANY(%s)"
        ") ORDER BY f.horizon",
        (allowed, allowed)).fetchall()


def read_forecast_history(conn, horizon: int, start: date) -> list[dict]:
    """과거 예측과, 목표일이 지났으면 그날의 실제 종가."""
    return conn.execute(
        "SELECT f.*, p.close AS actual_close FROM forecasts f "
        "JOIN models m ON m.model_version = f.model_version AND m.is_active "
        "LEFT JOIN prices p ON p.date = f.target_date "
        "WHERE f.horizon = %s AND f.origin_date >= %s ORDER BY f.origin_date", (horizon, start)).fetchall()


def read_news(conn, since: date) -> dict:
    # 화면은 기사가 나온 뉴욕 날짜로 묶는다(참고 정보). 모델 입력 시점 규칙(available_at)은 news.daily_news가 따른다.
    articles = conn.execute(
        "SELECT title, url, source, event_at, (event_at AT TIME ZONE 'America/New_York')::date AS day, label, "
        "p_bullish, p_bearish, relevance FROM news_articles WHERE event_at >= %s ORDER BY event_at DESC",
        (since,)).fetchall()
    daily = conn.execute(
        "SELECT (event_at AT TIME ZONE 'America/New_York')::date AS day, "
        "tanh(sum((p_bullish - p_bearish) * relevance)) AS score, count(*) AS articles "
        "FROM news_articles WHERE event_at >= %s GROUP BY day ORDER BY day", (since,)).fetchall()
    return {"articles": articles, "daily": daily}


def read_news_inputs(conn, since: date) -> list[dict]:
    """분포 모델의 뉴스 입력. 분석이 끝난 시각(available_at)을 함께 읽어 news.daily_news(mode="live")가 쓴다."""
    return conn.execute(
        "SELECT event_at, available_at, p_bullish, p_bearish, relevance FROM news_articles WHERE available_at >= %s",
        (since,)).fetchall()


def read_active_model(conn) -> dict | None:
    return conn.execute("SELECT model_version, train_end, metadata, created_at FROM models WHERE is_active").fetchone()


def read_status(conn, limit: int = 10) -> dict:
    runs = conn.execute("SELECT run_id, command, started_at, finished_at, status, message FROM pipeline_runs "
                        "ORDER BY run_id DESC LIMIT %s", (limit,)).fetchall()
    latest = conn.execute("SELECT max(date) AS price_date FROM prices").fetchone()["price_date"]
    return {"latest_price_date": latest, "runs": runs}
