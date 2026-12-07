"""연구용 거래일 데이터셋.

운영 경로(features.build_dataset)와 별개로, 월물 교체일 보정 가격·보정 변동성·후보 소스 피처·기본 타깃을
한 표로 묶는다. 오류 시세 정리(clean_sources)는 운영 경로와 같이 먼저 적용하고, 후보 소스는 정리하지 않는다.
뉴스 점수는 넣지 않는다(Run 5).
"""
import numpy as np
import pandas as pd

from .config import HORIZONS
from .features import (RESEARCH_MIN_OBS, _price_features, candidate_features, clean_sources, climate_features,
                       climate_summary, compressed_features, cycle_features, engineered_features, macro_features,
                       trading_sessions)
from .rollover import adjusted_prices
from .targets import base_targets


def build(sources: dict, horizons=HORIZONS) -> pd.DataFrame:
    """거래일 하나가 한 행인 연구용 표. sources는 운영 소스와 후보 소스를 모두 담는다.

    열: close(원자료 종가), log_price, ret, roll_day, delivery_window(rollover.adjusted_prices),
    보정 가격으로 계산한 가격 피처(_price_features(exp(log_price), ret, RESEARCH_MIN_OBS)),
    기존 거시·기후·기후 요약·주기 피처, CANDIDATE_FEATURES,
    horizons의 값마다 y_{h}, z_{h}, target_date_{h} 열이 있는 base_targets(adjusted, close, horizons).
    """
    sources = clean_sources(sources)
    prices = sources["prices"].dropna(subset=["close"])
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    close = prices.set_index("date")["close"].reindex(sessions)
    adjusted = adjusted_prices(close)
    price = _price_features(np.exp(adjusted["log_price"]), adjusted["ret"], RESEARCH_MIN_OBS)
    return pd.concat([
        pd.DataFrame({"close": close}, index=sessions),
        adjusted,
        price,
        macro_features(sources, sessions),
        climate_features(sources, sessions),
        climate_summary(sources, sessions),
        cycle_features(sessions),
        candidate_features(sources, sessions),
        base_targets(adjusted, close, horizons),
    ], axis=1)


def build_serving_dataset(sources: dict, horizons=HORIZONS) -> pd.DataFrame:
    """운영 파이프라인·20·60·120일 서빙 모델용 거래일 표.

    보정 가격 기반 기본 피처·타깃과 도메인 피처(`engineered_features`)를 함께 만든다.
    일일 배치(`source_jobs`)처럼 후보 소스(`candidate_*`)가 없으면 후보 열은 빼고 나머지를 만든다.
    """
    clean = clean_sources(sources)
    prices = clean["prices"].dropna(subset=["close"])
    sessions = trading_sessions(prices["date"].min(), prices["date"].max())
    close = prices.set_index("date")["close"].reindex(sessions)
    adjusted = adjusted_prices(close)
    price = _price_features(np.exp(adjusted["log_price"]), adjusted["ret"], RESEARCH_MIN_OBS)
    parts = [
        pd.DataFrame({"close": close}, index=sessions),
        adjusted,
        price,
        macro_features(clean, sessions),
        climate_features(clean, sessions),
        climate_summary(clean, sessions),
        cycle_features(sessions),
    ]
    if {"candidate_cot", "candidate_dollar", "candidate_vix"} <= set(clean):
        parts.append(candidate_features(clean, sessions))
    parts.append(base_targets(adjusted, close, horizons))
    base = pd.concat(parts, axis=1)
    return base.join(engineered_features(base, clean)).join(compressed_features(base))
