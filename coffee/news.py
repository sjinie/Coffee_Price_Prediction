"""뉴스: 선정 기사의 Jev 분석을 거래일별 뉴스 점수로 만든다.

기사 수집(Google News RSS)과 Jev 분류는 coffee/jev.py가 맡는다.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA_DIR, SETTINGS

CUTOFF = pd.Timedelta(hours=23)  # 거래일 마감 23:00 UTC
COLUMNS = ["content_hash", "title", "url", "source", "event_at", "analyzed_at", "available_at",
           "label", "p_bullish", "p_bearish", "p_neutral", "p_uncertain", "relevance", "confidence"]

NEWS_SINGLE_FEATURE = ["news_score"]
NEWS_EXTENDED_FEATURES = [
    "news_score",
    "news_ma5",
    "news_ma20",
    "news_ma60",
    "news_momentum_5_20",
    "news_vol_20",
    "news_bull_ratio_20",
    "news_certainty_20",
]
NEWS_SIGN_PRIORS = {
    "news_score": 1,
    "news_ma5": 1,
    "news_ma20": 1,
    "news_ma60": 1,
    "news_momentum_5_20": 1,
    "news_bull_ratio_20": 1,
}


def _empty_archive() -> pd.DataFrame:
    empty = pd.DataFrame(columns=COLUMNS)
    for column in ("event_at", "analyzed_at", "available_at"):
        empty[column] = pd.to_datetime(empty[column], utc=True)
    return empty


def load_jev_file(path: Path) -> pd.DataFrame:
    """지정한 Jev 응답 JSON에서 현재 모델·프롬프트의 최초 분석 결과만 기사마다 한 건씩 읽는다."""
    analyses = json.loads(Path(path).read_text(encoding="utf-8")).get("analyses", [])
    if not analyses:
        return _empty_archive()
    frame = pd.DataFrame(analyses)
    frame = frame[(frame["model"] == SETTINGS["jev"]["model"])
                  & (frame["prompt_version"] == SETTINGS["jev"]["prompt_version"])].copy()
    if frame.empty:
        return _empty_archive()
    for column in ("event_at", "analyzed_at", "available_at"):
        frame[column] = pd.to_datetime(frame[column], utc=True, format="ISO8601")
    frame = frame.sort_values("analyzed_at").drop_duplicates("content_hash", keep="first")
    return frame[COLUMNS].sort_values("event_at").reset_index(drop=True)


def load_jev_archive(directory: Path = DATA_DIR / "jev") -> pd.DataFrame:
    """기존 Jev 보관 파일(responses.json)에서 기사마다 처음 분석한 결과 한 건씩 읽는다.

    처음 분석한 결과를 쓰는 이유: 나중에 다시 분석한 결과는 그 시점에 알 수 없었던 값이다.
    """
    return load_jev_file(Path(directory) / "responses.json")


def _session_positions(articles: pd.DataFrame, sessions: pd.DatetimeIndex, mode: str,
                       research_lag: pd.Timedelta) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if mode not in ("live", "research"):
        raise ValueError("mode는 live 또는 research")
    when = articles["available_at"] if mode == "live" else articles["event_at"] + research_lag
    keep = when.notna()
    closes = pd.DatetimeIndex(sessions).tz_localize("UTC") + CUTOFF
    position = closes.searchsorted(pd.DatetimeIndex(when[keep]))  # 그 시각 이후 처음 맞는 마감
    inside = position < len(sessions)
    return keep.to_numpy(), position, inside


def daily_news(articles: pd.DataFrame, sessions: pd.DatetimeIndex, mode: str = "live",
               research_lag: pd.Timedelta = pd.Timedelta(days=1)) -> pd.DataFrame:
    """거래일별 뉴스 점수 = tanh(Σ (P상승 − P하락) × 관련성). 기사가 없는 날은 결측이다.

    - live: 분석이 끝나 실제로 쓸 수 있게 된 시각(available_at) 이후 첫 거래일 마감에 넣는다.
      서비스는 이 방식만 쓴다.
    - research: 과거 기사는 2026년에 소급 분류해 실제 이용 시각이 없다. 발행 + 1일에 알았다고
      가정한 연구용 시각이다. 분류는 별개의 결정 모델(Jev)에 기사만 평가하게 한다. 점수와 이후
      수익률 사이에 선형 관계는 보이지 않았지만(노트북 05), Jev의 학습 자료 기간은 확인하지 못해
      이후 가격을 알고 판단했을 가능성을 배제하지는 못한다.
    """
    keep, position, inside = _session_positions(articles, sessions, mode, research_lag)
    pressure = ((articles["p_bullish"] - articles["p_bearish"]) * articles["relevance"]).to_numpy()[keep]
    total = np.bincount(position[inside], weights=pressure[inside], minlength=len(sessions))
    count = np.bincount(position[inside], minlength=len(sessions))
    return pd.DataFrame({"news_score": np.where(count > 0, np.tanh(total), np.nan), "news_count": count},
                        index=sessions)


def news_features(articles: pd.DataFrame | None, sessions: pd.DatetimeIndex, mode: str = "live",
                  research_lag: pd.Timedelta = pd.Timedelta(days=1)) -> pd.DataFrame:
    """거래일별 인과적(과거 방향 전용) 뉴스 피처 8종을 계산한다.

    모든 열은 결측 없이 0.0(기사 없음/중립)으로 채운다.
    """
    if mode not in ("live", "research"):
        raise ValueError("mode는 live 또는 research")
    if articles is None or articles.empty or len(sessions) == 0:
        return pd.DataFrame(0.0, index=sessions, columns=NEWS_EXTENDED_FEATURES)

    keep, position, inside = _session_positions(articles, sessions, mode, research_lag)
    n_sessions = len(sessions)
    pos_in = position[inside]

    p_bull = articles["p_bullish"].to_numpy(float)[keep][inside]
    p_bear = articles["p_bearish"].to_numpy(float)[keep][inside]
    p_unc = articles["p_uncertain"].to_numpy(float)[keep][inside]
    rel = articles["relevance"].to_numpy(float)[keep][inside]
    conf = articles["confidence"].to_numpy(float)[keep][inside]

    count = np.bincount(pos_in, minlength=n_sessions).astype(float)
    pressure_sum = np.bincount(pos_in, weights=(p_bull - p_bear) * rel, minlength=n_sessions)
    bull_sum = np.bincount(pos_in, weights=p_bull * rel, minlength=n_sessions)
    bear_sum = np.bincount(pos_in, weights=p_bear * rel, minlength=n_sessions)
    rel_sum = np.bincount(pos_in, weights=rel, minlength=n_sessions)
    cert_sum = np.bincount(pos_in, weights=(1.0 - p_unc) * conf * rel, minlength=n_sessions)

    s_pressure = pd.Series(pressure_sum, index=sessions)
    s_count = pd.Series(count, index=sessions)
    s_bull = pd.Series(bull_sum, index=sessions)
    s_bear = pd.Series(bear_sum, index=sessions)
    s_rel = pd.Series(rel_sum, index=sessions)
    s_cert = pd.Series(cert_sum, index=sessions)

    news_score = np.where(count > 0, np.tanh(pressure_sum), 0.0)
    news_ma5 = np.tanh(s_pressure.rolling(5, min_periods=1).mean().to_numpy(float))
    news_ma20 = np.tanh(s_pressure.rolling(20, min_periods=1).mean().to_numpy(float))
    news_ma60 = np.tanh(s_pressure.rolling(60, min_periods=1).mean().to_numpy(float))
    news_momentum_5_20 = news_ma5 - news_ma20
    news_vol_20 = np.log1p(s_count.rolling(20, min_periods=1).sum().to_numpy(float))

    roll_bull20 = s_bull.rolling(20, min_periods=1).sum().to_numpy(float)
    roll_bear20 = s_bear.rolling(20, min_periods=1).sum().to_numpy(float)
    news_bull_ratio_20 = (roll_bull20 + 0.25) / (roll_bull20 + roll_bear20 + 0.5) - 0.5

    roll_cert20 = s_cert.rolling(20, min_periods=1).sum().to_numpy(float)
    roll_rel20 = s_rel.rolling(20, min_periods=1).sum().to_numpy(float)
    news_certainty_20 = np.where(roll_rel20 > 0, roll_cert20 / np.maximum(roll_rel20, 1e-9), 0.0)

    return pd.DataFrame({
        "news_score": news_score,
        "news_ma5": news_ma5,
        "news_ma20": news_ma20,
        "news_ma60": news_ma60,
        "news_momentum_5_20": news_momentum_5_20,
        "news_vol_20": news_vol_20,
        "news_bull_ratio_20": news_bull_ratio_20,
        "news_certainty_20": news_certainty_20,
    }, index=sessions)[NEWS_EXTENDED_FEATURES]
