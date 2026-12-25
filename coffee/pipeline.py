"""수집 → 예측 → DB 적재.

    python -m coffee.pipeline migrate     테이블을 만들거나 새 구조로 올린다
    python -m coffee.pipeline backfill    가격·기상·과거 기사를 적재하고, 모델이 배우지 않은 기간(2022년~)의 예측을 채운다
    python -m coffee.pipeline daily       자료를 새로 받아 최신 기준일을 예측하고 뉴스를 분류한다
    python -m coffee.pipeline daily --scheduled   매일 도는 예약 배치(GitHub Actions)

종료 코드: 0 성공, 3 경고(일부 소스 실패·뉴스 실패·품질 검사 불합격이면 예측은 저장한다. 가격이 늦거나 이상하거나,
예약 시각 전에 손으로 돌리면 예측을 저장하지 않는다), 1 실패.
"""
import argparse
import sys
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from dotenv import load_dotenv

from . import db, news
from .config import ARTIFACTS_DIR, DATA_DIR, HORIZONS, REGION_IDS, ROOT, SETTINGS
from .evaluate import GRID
from .features import DRIVERS, build_dataset
from .model import load_models
from .prices import trading_sessions
from .sources import latest_closed_day, load_sources, update_all

NEWS_LOOKBACK_DAYS = 7       # 매일 다시 훑는 뉴스 기간. 하루 이틀 실패해도 메운다
EXIT_OK, EXIT_WARNING, EXIT_FAILED = 0, 3, 1
SCHEDULE_UTC = time.fromisoformat(SETTINGS["daily_schedule_utc"])  # daily.yml의 cron과 같다


def closed_prices(prices: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """마감된 거래일의 가격만 남긴다. 장중에 돌면 Yahoo가 아직 끝나지 않은 오늘 값을 준다."""
    return prices[prices["date"].dt.date <= latest_closed_day(now)]


def scheduled_time(now: datetime) -> tuple[pd.Timestamp, datetime]:
    """(마감된 최신 거래일, 예약 배치가 그 거래일을 처리하는 시각)."""
    last = latest_closed_day(now)
    session = trading_sessions(last - timedelta(days=10), last)[-1]
    return session, datetime.combine(session.date() + timedelta(days=1), SCHEDULE_UTC, tzinfo=timezone.utc)


def drivers(model, data: pd.DataFrame, origins) -> list[dict]:
    """요인 묶음마다 예측 가격을 몇 % 올리거나 내렸나(반올림 0.01%p)."""
    parts = pd.DataFrame(model.center_.contributions(data, origins), columns=model.center_.features)
    grouped = {name: 100 * parts[[c for c in columns if c in parts]].sum(axis=1) for name, columns in DRIVERS.items()}
    return pd.DataFrame(grouped).round(2).to_dict("records")


def make_forecasts(data: pd.DataFrame, origins, models: dict, version: str, kind: str) -> list[dict]:
    """기준일(행 번호)마다 지평별 예측 한 행. 모든 값이 같은 분포에서 나온다."""
    origins = np.asarray(origins)
    axis = data.index.append(trading_sessions(data.index[-1] + pd.Timedelta(days=1),
                                              data.index[-1] + pd.Timedelta(days=260)))
    close = data["close"].to_numpy(float)[origins]
    rows = []
    for h in HORIZONS:
        model = models[h]
        prices = close[:, None] * np.exp(model.quantiles(data, origins, GRID))
        low, mid, high = (prices[:, list(GRID).index(level)] for level in (0.1, 0.5, 0.9))
        prob_up = model.prob_above(data, origins, 0.0)
        reasons = drivers(model, data, origins)
        for i, origin in enumerate(origins):
            rows.append({"model_version": version, "origin_date": data.index[origin].date(), "horizon": h,
                         "target_date": axis[origin + h].date(), "origin_close": close[i], "predicted_price": mid[i],
                         "price_low": low[i], "price_high": high[i], "quantiles": [round(float(p), 2) for p in prices[i]],
                         "prob_up": float(prob_up[i]), "drivers": reasons[i], "kind": kind})
    return rows


def _load_and_activate(conn) -> tuple[dict, str, str]:
    version = SETTINGS["model_version"]
    models, metadata = load_models(ARTIFACTS_DIR / version)
    db.activate_model(conn, version, metadata["train_end"], metadata)
    return models, version, metadata["train_end"]


def update_news(conn, now: datetime) -> dict:
    """최근 며칠의 커피 기사 가운데 새 제목만 분류한다."""
    today = now.astimezone(ZoneInfo("America/New_York")).date()
    since = today - timedelta(days=NEWS_LOOKBACK_DAYS)
    found = {article["title_hash"]: article for query in SETTINGS["news"]["queries"]
             for article in news.fetch_google_news(query, since, today + timedelta(days=1)) if news.is_coffee(article["title"])}
    known = db.known_news(conn, since - timedelta(days=1))
    new = sorted((article for key, article in found.items() if key not in known),
                 key=lambda article: article["published_at"], reverse=True)[: SETTINGS["news"]["max_articles_per_run"]]
    labelled = news.classify(new)
    db.insert_news(conn, labelled)
    conn.commit()
    return {"step": "news", "found": len(found), "new": len(new), "classified": len(labelled),
            "important": sum(row["important"] for row in labelled), "cost_usd": round(sum(row["cost_usd"] for row in labelled), 6)}


def store_prices(conn, prices: pd.DataFrame, data: pd.DataFrame) -> int:
    return db.upsert_prices(conn, prices.assign(roll_day=prices["date"].map(data["roll_day"]).eq(True)))


def store_weather(conn, sources: dict, since) -> dict:
    """산지 기상을 since부터 적재한다. NASA가 최근 값을 고칠 수 있어 같은 날짜는 새 값으로 바꾼다."""
    upserted = 0
    for region in REGION_IDS:
        frame = sources[f"weather_{region}"]
        upserted += db.upsert_weather(conn, region, frame[frame["date"] >= pd.Timestamp(since)])
    return {"step": "weather", "upserted": upserted}


def daily(conn, now: datetime | None = None, scheduled: bool = False) -> tuple[int, list]:
    """자료 갱신 → 최신 기준일 예측 → 뉴스 분류. scheduled는 예약 배치일 때만 True다."""
    now = now or datetime.now(timezone.utc)
    steps, warnings = [], []
    results = update_all(latest_closed_day(now))
    failed = [item["source"] for item in results if item["status"] != "ok"]
    steps.append({"step": "sources", "failed": failed, "results": results})
    if failed:
        warnings.append(f"수집 실패: {', '.join(failed)}")

    sources = load_sources()
    sources["prices"] = closed_prices(sources["prices"], now)
    data = build_dataset(sources)
    store_prices(conn, sources["prices"].tail(30), data)
    steps.append(store_weather(conn, sources, since=now.date() - timedelta(days=30)))
    models, version, _ = _load_and_activate(conn)
    problems = {row["name"]: row for row in db.read_quality(conn) if row["problems"]}
    steps.append({"step": "quality", "failed": list(problems)})
    warnings += [f"품질 검사: {row['rule']} {row['problems']}건" for row in problems.values()]

    origin = len(data) - 1
    expected = trading_sessions(now.date() - timedelta(days=10), now.date() - timedelta(days=1))[-1]
    # 가격이 늦으면 저장하지 않는다. 지난 기준일의 예측을 나중에 live로 남기면 '다음 종가를 보기 전에 낸 예측'이 아니게 된다.
    stale = data.index[origin] < expected
    if stale:
        warnings.append(f"최신 가격 {data.index[origin]:%Y-%m-%d}이 기대한 {expected:%Y-%m-%d}보다 늦어 예측을 저장하지 않음")
    # 손으로 일찍 돌리면 그날 공개될 자료가 빠진 예측이 live로 남는다(2026-11-11에 실제로 있었다). 자료와 뉴스만 받는다.
    session, due = scheduled_time(now)
    early = not scheduled and now < due
    if early:
        warnings.append(f"기준일 {session:%Y-%m-%d}의 예약 시각({due:%m-%d %H:%M} UTC) 전 수동 실행이라 예측을 저장하지 않음")
    # 종가는 고치지 않는다. 기준일의 종가가 이상하면 예산 상한도 그만큼 틀리므로 저장하지 않는다.
    odd = "price_value" in problems and problems["price_value"]["last_date"] == data.index[origin].date()
    if odd:
        warnings.append(f"기준일 {data.index[origin]:%Y-%m-%d}의 종가 {data['close'].iloc[origin]:.2f}이 이상해 예측을 저장하지 않음")
    missing = sorted({name for model in models.values() for name in model.features if pd.isna(data[name].iloc[origin])})
    if missing:
        warnings.append(f"기준일 피처 결측 {len(missing)}개")
    # 예약 실행은 같은 기준일의 live 예측을 새 값으로 바꾼다. 기준일은 늘 최신 종가라 다음 종가를 본 뒤 고쳐지는 일은 없다.
    written = 0 if stale or early or odd else db.insert_forecasts(conn, make_forecasts(data, [origin], models, version, "live"),
                                                  replace=scheduled)
    conn.commit()
    steps.append({"step": "forecast", "origin": f"{data.index[origin]:%Y-%m-%d}", "written": written,
                  "missing_features": missing})

    try:
        news_step = update_news(conn, now)
        if news_step["classified"] < news_step["new"]:
            warnings.append(f"뉴스 {news_step['new'] - news_step['classified']}건은 분류하지 못해 다음 실행에서 다시 시도")
    except Exception as exc:  # 뉴스는 예측에 쓰지 않으므로 실패해도 예측은 남긴다
        conn.rollback()
        news_step = {"step": "news", "error": f"{type(exc).__name__}: {exc}"}
        warnings.append("뉴스 수집·분류 실패")
    steps.append(news_step)
    if warnings:
        steps.append({"step": "warnings", "messages": warnings})
    return (EXIT_WARNING if warnings else EXIT_OK), steps


def backfill(conn, now: datetime | None = None) -> tuple[int, list]:
    """가격·기상·과거 기사와, 모델이 배우지 않은 기간의 예측을 채운다.

    가장 최근 거래일은 비워 둔다. 여기서 backfill로 적으면 daily가 그날의 예측을 live로 남기지 못한다.
    """
    now = now or datetime.now(timezone.utc)
    sources = load_sources()
    sources["prices"] = closed_prices(sources["prices"], now)
    data = build_dataset(sources)
    models, version, train_end = _load_and_activate(conn)
    steps = [{"step": "prices", "upserted": store_prices(conn, sources["prices"], data)},
             store_weather(conn, sources, since=SETTINGS["collect_start"])]
    latest, _ = scheduled_time(now)
    origins = np.flatnonzero((data.index > train_end) & (data.index < latest) & data["close"].notna().to_numpy())
    inserted = db.insert_forecasts(conn, make_forecasts(data, origins, models, version, "backfill"), replace=True)
    steps.append({"step": "forecast", "origins": len(origins), "inserted": inserted})
    archive = DATA_DIR / "news" / "headlines.parquet"  # 노트북 03이 쓰는 과거 기사. 없으면 뉴스는 매일 쌓이는 것부터 보인다
    if archive.exists():
        rows = pd.read_parquet(archive).query("p_market >= 0.5").to_dict("records")
        steps.append({"step": "news_archive", "articles": len(rows), "inserted": db.insert_news(conn, rows)})
    conn.commit()
    return EXIT_OK, steps


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="커피 예측 파이프라인")
    parser.add_argument("command", choices=["migrate", "daily", "backfill"])
    parser.add_argument("--scheduled", action="store_true", help="daily를 예약 배치로 실행한다(기준일의 live 예측을 새 값으로 바꾼다)")
    args = parser.parse_args(argv)
    command = args.command
    load_dotenv(ROOT / ".env")
    try:
        conn = db.connect()
    except Exception as exc:
        print(f"DB 연결 실패: {type(exc).__name__}", file=sys.stderr)  # 접속 문자열은 출력하지 않는다
        return EXIT_FAILED
    with conn:
        if command == "migrate":
            db.migrate(conn)
            print("스키마 적용 완료")
            return EXIT_OK
        run_id = db.start_run(conn, command)
        try:
            if command == "daily":
                code, steps = daily(conn, scheduled=args.scheduled)
            else:
                code, steps = backfill(conn)
        except Exception as exc:
            conn.rollback()
            # 실행 기록은 공개 API로 보이므로 첫 줄만 짧게 남기고, 전체 메시지는 실행 로그에만 출력한다.
            detail = (str(exc).splitlines() or [""])[0][:200]
            db.finish_run(conn, run_id, "failed", [], f"{type(exc).__name__}: {detail}")
            print(f"실패: {type(exc).__name__}: {exc}", file=sys.stderr)
            return EXIT_FAILED
        status = "warning" if code == EXIT_WARNING else "success"
        # 경고 이유는 공개 상태 API가 보여 주는 message에도 짧게 남긴다(steps는 API로 나가지 않는다)
        warned = [text for step in steps if step.get("step") == "warnings" for text in step["messages"]]
        db.finish_run(conn, run_id, status, steps, "; ".join(warned)[:200] or None)
        for step in steps:
            print({key: value for key, value in step.items() if key != "results"})
        print(f"{command}: {status}")
        return code


if __name__ == "__main__":
    sys.exit(main())
