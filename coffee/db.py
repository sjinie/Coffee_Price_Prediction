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
FORECAST_COLUMNS = ["model_version", "origin_date", "horizon", "target_date", "origin_close", "predicted_price",
                    "price_low", "price_high", "quantiles", "prob_up", "drivers", "kind"]
NEWS_COLUMNS = ["title_hash", "title", "url", "source", "published_at", "analyzed_at", "pressure", "p_up", "p_down", "p_none",
                "p_market", "p_new_fact", "impact", "important", "model", "prompt_version", "cost_usd"]
WEATHER_COLUMNS = ["region", "date", "precip", "t_mean", "t_min", "t_max"]
PRICE_COLUMNS = ["date", "open", "high", "low", "close", "volume", "roll_day"]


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
    if isinstance(value, dict):
        return Jsonb(value)
    if value is None or value != value:  # NaN·NaT만 자기 자신과 같지 않다
        return None
    return value


def _insert(conn, table: str, columns: list[str], rows: list[dict], on_conflict: str = "DO NOTHING") -> int:
    """행을 넣고 실제로 들어간 행 수를 돌려준다. table·columns는 이 파일의 상수만 받는다.

    Actions에서 서버까지 한 번 오가는 데 0.2초쯤 걸리므로, 행마다 보내지 않고 executemany로 묶어 보낸다.
    """
    sql = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))}) "
           f"ON CONFLICT {on_conflict}")
    with conn.cursor() as cursor:
        cursor.executemany(sql, ([_clean(row.get(column)) for column in columns] for row in rows))
        return cursor.rowcount  # 영향받은 행 수의 합계


def upsert_prices(conn, prices) -> int:
    """가격은 Yahoo가 최근 값을 고칠 수 있어 같은 날짜면 새 값으로 바꾼다."""
    rows = prices.dropna(subset=["close"]).assign(date=lambda frame: frame["date"].dt.date).to_dict("records")
    update = ", ".join(f"{column} = EXCLUDED.{column}" for column in PRICE_COLUMNS[1:])
    return _insert(conn, "prices", PRICE_COLUMNS, rows, f"(date) DO UPDATE SET {update}")


def upsert_weather(conn, region: str, frame) -> int:
    """NASA의 수정 관측값도 반영한다. NaN은 NULL로 둔다."""
    rows = frame.rename(columns={"PRECTOTCORR": "precip", "T2M": "t_mean", "T2M_MIN": "t_min", "T2M_MAX": "t_max"})
    rows = rows.assign(region=region, date=frame["date"].dt.date)[WEATHER_COLUMNS].to_dict("records")
    update = ", ".join(f"{column} = EXCLUDED.{column}" for column in WEATHER_COLUMNS[2:])
    return _insert(conn, "weather", WEATHER_COLUMNS, rows, f"(region, date) DO UPDATE SET {update}")


def activate_model(conn, version: str, train_end: str, metadata: dict) -> None:
    """버전을 등록하고 활성으로 둔다. 이미 있는 버전인데 모델 파일이 다르면 멈춘다.

    한 버전의 예측이 서로 다른 모델에서 나오면 성적을 믿을 수 없다. 성적 설명만 고치는 것은 된다.
    """
    row = conn.execute("SELECT metadata FROM models WHERE model_version = %s", (version,)).fetchone()
    if row and row["metadata"]["files"] != metadata["files"]:
        raise RuntimeError(f"모델 {version}의 파일이 등록된 것과 다르다. 새 버전으로 저장해야 한다")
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
    """제목마다 한 번만 쓴다. 모델이나 질문이 바뀌었을 때만 새 분류로 바꾼다(한 화면에 두 모델의 답이 섞이지 않게)."""
    updates = ", ".join(f"{column} = EXCLUDED.{column}" for column in NEWS_COLUMNS[1:])
    return _insert(conn, "news", NEWS_COLUMNS, rows,
                   f"(title_hash) DO UPDATE SET {updates} "
                   f"WHERE (news.model, news.prompt_version) <> (EXCLUDED.model, EXCLUDED.prompt_version)")


def known_news(conn, since: date, model: str, prompt_version: str) -> set[str]:
    """since 이후에 나온 기사 가운데 이 모델과 질문으로 이미 분류한 제목의 해시."""
    return {row["title_hash"] for row in conn.execute(
        "SELECT title_hash FROM news WHERE published_at >= %s AND model = %s AND prompt_version = %s",
        (since, model, prompt_version))}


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
    return conn.execute("SELECT date, close, roll_day FROM prices WHERE date >= %s ORDER BY date", (start,)).fetchall()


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


def read_latest_forecasts(conn) -> list[dict]:
    """서비스 중인 모델의 최신 기준일 예측."""
    return conn.execute(
        "SELECT f.* FROM forecasts f JOIN models m ON m.model_version = f.model_version AND m.is_active "
        "WHERE f.origin_date = (SELECT max(origin_date) FROM forecasts WHERE model_version = m.model_version) "
        "ORDER BY f.horizon").fetchall()


def read_forecast_history(conn, horizon: int, start: date) -> list[dict]:
    """과거 예측과 실제 종가. 목표일이 아직 오지 않았으면 실제 종가는 비어 있다."""
    return conn.execute(
        "SELECT f.origin_date, f.target_date, f.origin_close, f.predicted_price, f.price_low, f.price_high, "
        "f.prob_up, f.kind, p.close AS actual_close FROM forecasts f "
        "JOIN models m ON m.model_version = f.model_version AND m.is_active "
        "LEFT JOIN prices p ON p.date = f.target_date "
        "WHERE f.horizon = %s AND f.origin_date >= %s ORDER BY f.origin_date", (horizon, start)).fetchall()


def read_scores(conn) -> list[dict]:
    """서비스 중인 모델의 성적을 기간별로 채점한다. year가 비어 있는 행은 전체 기간이다."""
    return conn.execute(
        "SELECT o.kind, o.horizon, extract(year FROM o.origin_date)::int AS year, count(*) AS n, "
        "avg(o.in_range::int)::float AS in_range, avg(o.over_cap::int)::float AS over_cap, "
        "avg(o.direction_hit::int)::float AS direction_hit "
        "FROM forecast_outcomes o JOIN models m ON m.model_version = o.model_version AND m.is_active "
        "GROUP BY GROUPING SETS ((o.kind, o.horizon), (o.kind, o.horizon, extract(year FROM o.origin_date))) "
        "ORDER BY o.kind, o.horizon, year NULLS FIRST").fetchall()


def read_news(conn, since: date) -> dict:
    """최근의 시장 기사와, 전체 기간의 하루 압력."""
    articles = conn.execute(
        "SELECT title, url, source, published_at, (published_at AT TIME ZONE 'America/New_York')::date AS day, pressure, "
        "p_up, p_down, impact, important FROM news WHERE published_at >= %s AND p_market >= 0.5 ORDER BY published_at DESC",
        (since,)).fetchall()
    daily = conn.execute("SELECT * FROM news_daily WHERE day >= %s AND market_articles > 0 ORDER BY day", (since,)).fetchall()
    return {"articles": articles, "daily": daily}


def read_active_model(conn) -> dict | None:
    return conn.execute("SELECT model_version, train_end, metadata, created_at FROM models WHERE is_active").fetchone()


def read_status(conn, limit: int = 10) -> dict:
    runs = conn.execute("SELECT run_id, command, started_at, finished_at, status, message FROM pipeline_runs "
                        "ORDER BY run_id DESC LIMIT %s", (limit,)).fetchall()
    latest = conn.execute("SELECT max(date) AS price_date FROM prices").fetchone()["price_date"]
    return {"latest_price_date": latest, "runs": runs}
