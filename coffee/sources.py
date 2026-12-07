"""가격·거시·기후 원천 데이터를 받아 Parquet로 증분 저장한다.

    python -m coffee.sources                   # 마감된 거래일까지 운영·후보 소스 증분 수집
"""
from datetime import date, datetime, timedelta, timezone
from functools import partial
import io
import os
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

from .config import MACRO_SERIES, REGIONS, ROOT, SETTINGS, SOURCES_DIR
from .features import trading_sessions

FRED_URL = "https://api.stlouisfed.org/fred"
NASA_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
WEATHER_VARS = SETTINGS["weather"]["variables"]
OVERLAP_DAYS = 7  # 원천이 최근 값을 고쳐 보내는 경우가 있어 마지막 일주일은 다시 받는다
ENSO_SEASONS = ["DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"]


class SourceError(RuntimeError):
    """수집 실패. 메시지에 API 키나 요청 URL을 넣지 않는다."""


def _get(url: str, params: dict | None = None, timeout: int = 60, retries: int = 3) -> requests.Response:
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, timeout=(10, timeout))
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if attempt == retries - 1:
                status = getattr(exc.response, "status_code", None)
                raise SourceError(f"HTTP {status}" if status else "연결 실패") from None
            time.sleep(2 ** attempt)


def fetch_yahoo(symbol: str, start: date, end: date) -> pd.DataFrame:
    """Yahoo Finance 일봉. KC=F의 Close는 Yahoo 제공값이며 공식 정산가와 다를 수 있다."""
    import yfinance as yf

    raw = yf.Ticker(symbol).history(
        start=start.isoformat(), end=(end + timedelta(days=1)).isoformat(),  # Yahoo의 end는 포함되지 않는다
        interval="1d", auto_adjust=False, actions=False, repair=False, timeout=30)
    if raw.empty:
        raise SourceError(f"{symbol} 응답이 비어 있음")
    frame = raw[["Open", "High", "Low", "Close", "Volume"]].rename(columns=str.lower)
    frame.index = frame.index.tz_localize(None).normalize()
    return frame.rename_axis("date").reset_index()


def _fred_key() -> str:
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        raise SourceError("FRED_API_KEY 환경 변수가 없음")
    return key


def _observations(params: dict) -> pd.DataFrame:
    payload = _get(f"{FRED_URL}/series/observations", {"api_key": _fred_key(), "file_type": "json", **params}).json()
    return pd.DataFrame(payload["observations"], columns=["date", "realtime_start", "value"])


def fetch_macro(series_id: str, assumed_lag_days: int, start: date, end: date) -> pd.DataFrame:
    """FRED/ALFRED 거시 지표와 공개일.

    FRED의 현재값은 나중에 수정된 값일 수 있어, 가능한 구간은 ALFRED 최초 공개값
    (output_type=4)과 그 공개일을 쓴다. ALFRED 기록은 지표마다 시작 시점이 달라
    (예: 환율 2014년, 운임 2015년) 그 이전 관측은 FRED 현재값에 공개 지연을 가정하고
    release_assumed=True로 표시한다.
    """
    vintages = _get(f"{FRED_URL}/series/vintagedates",
                    {"api_key": _fred_key(), "file_type": "json", "series_id": series_id, "limit": 1}).json()
    first_vintage = date.fromisoformat(vintages["vintage_dates"][0])
    parts = []
    if start < first_vintage:
        early = _observations({"series_id": series_id, "observation_start": start.isoformat(),
                               "observation_end": min(end, first_vintage - timedelta(days=1)).isoformat()})
        early["realtime_start"] = (pd.to_datetime(early["date"]) + pd.Timedelta(days=assumed_lag_days)).dt.strftime("%Y-%m-%d")
        parts.append(early.assign(release_assumed=True))
    # 공개본이 많은 일별 금리는 한 번에 요청하면 API 제한(2,000개)을 넘으므로 연 단위로 나눈다
    for year in range(max(start, first_vintage).year, end.year + 1):
        first, last = max(start, first_vintage, date(year, 1, 1)), min(end, date(year, 12, 31))
        if first > last:
            continue
        late = _observations({"series_id": series_id, "output_type": 4,
                              "observation_start": first.isoformat(), "observation_end": last.isoformat(),
                              "realtime_start": first.isoformat(),
                              "realtime_end": min(end, date(year + 1, 6, 30)).isoformat()})
        parts.append(late.assign(release_assumed=False))
    frame = pd.concat(parts, ignore_index=True).rename(columns={"realtime_start": "release_date"})
    frame["date"] = pd.to_datetime(frame["date"])
    frame["release_date"] = pd.to_datetime(frame["release_date"])
    frame["value"] = pd.to_numeric(frame["value"].replace(".", np.nan))  # FRED는 결측을 "."로 보낸다
    return frame.drop_duplicates("date", keep="last")


def fetch_enso(start: date, end: date) -> pd.DataFrame:
    """NOAA CPC의 ONI(엘니뇨 3.4 해역 수온 편차의 3개월 이동평균).

    날짜는 3개월의 가운데 달 1일이다. 마지막 달이 끝나고 약 열흘 뒤 공개된다고 가정한다.
    ONI는 원자료 갱신으로 과거 값이 조금씩 바뀔 수 있다(최초 공개값 기록은 없다).
    """
    lines = _get(SETTINGS["enso"]["url"]).text.split("\n")[1:]
    rows = []
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        season, year, _, anomaly = parts
        center = pd.Timestamp(year=int(year), month=ENSO_SEASONS.index(season) + 1, day=1)
        released = center + pd.DateOffset(months=2) + pd.Timedelta(days=SETTINGS["enso"]["availability_lag_days"])
        rows.append({"date": center, "release_date": released, "value": float(anomaly)})
    frame = pd.DataFrame(rows)
    return frame[(frame["date"] >= pd.Timestamp(start)) & (frame["date"] <= pd.Timestamp(end))]


def fetch_weather(region: dict, start: date, end: date) -> pd.DataFrame:
    """NASA POWER 일별 기상(UTC). 응답의 fill value(-999)는 결측으로 바꾼다."""
    payload = _get(NASA_URL, {
        "parameters": ",".join(WEATHER_VARS), "community": "AG", "format": "JSON", "time-standard": "UTC",
        "latitude": region["lat"], "longitude": region["lon"],
        "start": start.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"),
    }, timeout=180).json()
    frame = pd.DataFrame(payload["properties"]["parameter"])[WEATHER_VARS]
    frame = frame.replace(payload["header"]["fill_value"], np.nan)
    frame.index = pd.to_datetime(frame.index, format="%Y%m%d")
    return frame.rename_axis("date").reset_index()


COT_COLUMNS = {  # CFTC API 열 이름 → 저장 열 이름
    "report_date_as_yyyy_mm_dd": "date",
    "noncomm_positions_long_all": "noncomm_long",
    "noncomm_positions_short_all": "noncomm_short",
    "comm_positions_long_all": "comm_long",
    "comm_positions_short_all": "comm_short",
    "open_interest_all": "open_interest",
}


def fetch_cot(start: date, end: date, market_code: str | None = None) -> pd.DataFrame:
    """CFTC COT Legacy(선물만)의 주간 포지션. date는 집계일(화요일)이다.
    market_code가 None이면 설정의 Coffee C 시장을 조회한다.

    공개 시점(집계일 + 7일, 지연·정정 집계분은 설정의 delayed 표)은 피처 단계가 적용한다.
    필요한 열이 없거나 숫자로 바꿀 수 없으면 SourceError.
    """
    spec = SETTINGS["candidates"]["cot"]
    if market_code is None:
        market_code = spec["market_code"]
    response = _get(spec["url"], {
        "$select": ",".join(COT_COLUMNS),
        "$where": (f"cftc_contract_market_code='{market_code}' AND report_date_as_yyyy_mm_dd "
                   f"between '{start.isoformat()}T00:00:00' and '{end.isoformat()}T00:00:00'"),
        "$order": "report_date_as_yyyy_mm_dd",
        "$limit": 50000,  # Socrata 기본 상한(1,000행)보다 2005년부터의 주간 행이 많다
    })
    if not response.text.strip():
        raise SourceError("COT 응답 본문이 비어 있음")
    frame = pd.read_csv(io.StringIO(response.text), dtype=str)
    missing = set(COT_COLUMNS) - set(frame.columns)
    if missing:
        raise SourceError(f"COT 응답에 필요한 열이 없음: {sorted(missing)}")
    frame = frame[list(COT_COLUMNS)].rename(columns=COT_COLUMNS)
    if frame.isna().any().any():  # 빈 셀이 NaN으로 저장된 행을 덮어쓰지 않게
        raise SourceError("COT 응답에 빈 값이 있음")
    try:
        frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
        if frame["date"].isna().any():  # "NaT" 같은 문자열은 빈 값 검사를 통과한 뒤 NaT가 된다
            raise ValueError
        for column in list(COT_COLUMNS.values())[1:]:
            frame[column] = pd.to_numeric(frame[column]).astype(float)
    except (ValueError, TypeError):
        raise SourceError("COT 응답의 값을 날짜·숫자로 바꿀 수 없음") from None
    return frame


def candidate_jobs():
    """source_jobs와 같은 형식의 후보 소스 목록. 일일 배치는 이 목록을 받지 않는다."""
    start = date.fromisoformat(SETTINGS["collect_start"])
    candidates = SETTINGS["candidates"]
    yield "candidate_dollar", partial(fetch_yahoo, candidates["dollar_symbol"]), ["close"], start
    vix = candidates["macro"]["vix"]
    yield "candidate_vix", partial(fetch_macro, vix["series"], vix["assumed_lag_days"]), ["value"], start
    yield "candidate_cot", fetch_cot, list(COT_COLUMNS.values())[1:], start


def softs_jobs():
    """묶음 학습용 네 자산(KC 제외)의 가격·COT 목록. 형식은 source_jobs와 같다. 일일 배치는 받지 않는다.
    KC는 기존 소스 "prices"와 "candidate_cot"를 쓴다."""
    start = date.fromisoformat(SETTINGS["collect_start"])
    for asset, spec in SETTINGS["softs"].items():
        if asset == "KC":
            continue
        name = asset.lower()
        yield f"soft_{name}_prices", partial(fetch_yahoo, spec["symbol"]), ["close"], start
        yield f"soft_{name}_cot", partial(fetch_cot, market_code=spec["cot_market_code"]), list(COT_COLUMNS.values())[1:], start


def source_jobs():
    """(파일 이름, 수집 함수, 값 열, 수집 시작일) 목록. 파일 이름이 곧 소스 이름이다."""
    start = date.fromisoformat(SETTINGS["collect_start"])
    weather_start = date.fromisoformat(SETTINGS["weather"]["start"])  # 직전 10년 평년값용
    yield "prices", partial(fetch_yahoo, SETTINGS["market"]["symbol"]), ["close"], start
    yield "fx_cop", partial(fetch_yahoo, SETTINGS["market"]["cop_symbol"]), ["close"], start
    for name, spec in MACRO_SERIES.items():
        yield f"macro_{name}", partial(fetch_macro, spec["series"], spec["assumed_lag_days"]), ["value"], start
    yield "enso", fetch_enso, ["value"], start
    for region in REGIONS:
        yield f"weather_{region['id']}", partial(fetch_weather, region), WEATHER_VARS, weather_start


def update_parquet(path: Path, fetch, start: date, end: date, value_columns: list[str]) -> pd.DataFrame:
    """값이 있는 마지막 날짜부터 다시 받아 기존 파일과 합친다. 같은 날짜는 새 값으로 바꾼다."""
    old = pd.read_parquet(path) if path.exists() else None
    fetch_start = start
    if old is not None:
        valid = old.dropna(subset=value_columns, how="all")
        if not valid.empty:
            fetch_start = max(start, valid["date"].max().date() - timedelta(days=OVERLAP_DAYS))
    if fetch_start > end:
        return old
    merged = pd.concat([old, fetch(fetch_start, end)]) if old is not None else fetch(fetch_start, end)
    merged["date"] = pd.to_datetime(merged["date"])
    merged = merged.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    merged.to_parquet(temporary, index=False)
    temporary.replace(path)  # 쓰는 도중 실패해도 기존 파일이 깨지지 않게
    return merged


def _last_valid_date(path: Path, columns: list[str]) -> str | None:
    """파일의 마지막 유효 날짜. 파일이 없거나 읽기·날짜 변환에 실패하면 None."""
    try:
        dates = pd.read_parquet(path).dropna(subset=columns, how="all")["date"]
        return None if dates.empty else pd.Timestamp(dates.max()).date().isoformat()
    except Exception:  # 손상된 파일 하나가 뒤의 소스 보고를 멈추지 않게
        return None


def update_all(end: date, directory: Path = SOURCES_DIR, jobs=None) -> list[dict]:
    """소스를 갱신하고 소스별 결과를 돌려준다. 한 소스가 실패해도 나머지는 계속한다.

    jobs를 넘기지 않으면 운영 목록(source_jobs)만 받는다. 출력과 결과 모양은 일일 배치의
    실행 기록에 그대로 남으므로 바꾸지 않는다.
    """
    results = []
    for name, fetch, columns, start in (source_jobs() if jobs is None else jobs):
        path = Path(directory) / f"{name}.parquet"
        try:
            frame = update_parquet(path, fetch, start, end, columns)
            last = frame.dropna(subset=columns, how="all")["date"].max().date()
            results.append({"source": name, "status": "ok", "last_date": last.isoformat()})
        except Exception as exc:  # 수집 실패는 기록만 하고, 예측 가능 여부는 피처 단계가 판단한다
            results.append({"source": name, "status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        print(f"  {name}: {results[-1]['status']}", flush=True)
    return results


def load_sources(directory: Path = SOURCES_DIR, jobs=None) -> dict[str, pd.DataFrame]:
    """소스 파일을 읽는다. jobs를 넘기지 않으면 운영 목록(source_jobs)만 읽는다."""
    sources = {}
    for name, *_ in (source_jobs() if jobs is None else jobs):
        path = Path(directory) / f"{name}.parquet"
        if not path.exists():
            raise FileNotFoundError(f"소스 파일이 없습니다: {path}")
        frame = pd.read_parquet(path)
        for column in ("date", "release_date"):
            if column in frame:
                frame[column] = pd.to_datetime(frame[column]).astype("datetime64[ns]")
        if frame["date"].duplicated().any():
            raise ValueError(f"{name}: 날짜가 중복됩니다")
        sources[name] = frame.sort_values("date").reset_index(drop=True)
    return sources


def latest_closed_day(now: datetime) -> date:
    """23:00 UTC 마감이 지난 가장 최근 날짜."""
    return (now.astimezone(timezone.utc) - timedelta(hours=23)).date()


def main(now: datetime | None = None) -> int:
    """운영·후보 소스를 마감된 날짜까지 받고, 가격이 마감된 최신 거래일과 같은지 대조한다.

    실패한 소스가 있거나 가격의 마지막 날짜가 마감된 최신 거래일과 다르면 1을 돌려준다.
    """
    end = latest_closed_day(now or datetime.now(timezone.utc))
    jobs = list(source_jobs()) + list(candidate_jobs())
    results = update_all(end, directory=SOURCES_DIR, jobs=jobs)
    columns = {name: cols for name, _, cols, _ in jobs}
    for row in results:
        if row["status"] != "ok":
            row["last_date"] = _last_valid_date(Path(SOURCES_DIR) / f"{row['source']}.parquet", columns[row["source"]])
        print(f"{row['source']}: {row['status']}, 마지막 날짜 {row['last_date']}")

    latest_session = trading_sessions(end - timedelta(days=14), end)[-1].date().isoformat()
    price_last = next(row["last_date"] for row in results if row["source"] == "prices")
    print(f"prices: 마지막 날짜 {price_last}, 마감된 최신 거래일 {latest_session}")
    if price_last is None or price_last < latest_session:
        print("가격이 늦다")
    elif price_last > latest_session:
        print("가격이 마감된 최신 거래일보다 늦은 날짜다(마감 전 봉이나 미래 날짜)")
    return 0 if price_last == latest_session and all(row["status"] == "ok" for row in results) else 1


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    sys.exit(main())
