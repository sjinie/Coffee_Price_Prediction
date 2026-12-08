import json

import numpy as np
import pandas as pd

from coffee.config import SETTINGS
from coffee.news import NEWS_EXTENDED_FEATURES, daily_news, load_jev_file, news_features


def article(available, event, bull=0.8, bear=0.1, relevance=1.0, uncertain=0.05, confidence=0.9):
    return {"available_at": pd.Timestamp(available, tz="UTC"), "event_at": pd.Timestamp(event, tz="UTC"),
            "p_bullish": bull, "p_bearish": bear, "p_neutral": max(0.0, 1.0 - bull - bear - uncertain),
            "p_uncertain": uncertain, "relevance": relevance, "confidence": confidence}


def test_live_news_goes_to_first_close_after_it_became_available():
    sessions = pd.DatetimeIndex(["2026-09-28", "2026-09-29", "2026-09-30"])
    articles = pd.DataFrame([
        article("2026-09-28 22:59", "2026-09-28 10:00"),               # 마감 전 → 9/28
        article("2026-09-28 23:01", "2026-09-28 10:00", 0.1, 0.7),     # 마감 후 → 9/29
        article("2026-10-05 01:00", "2026-09-28 10:00"),               # 아직 오지 않은 마감 → 제외
    ])
    news = daily_news(articles, sessions)
    assert news["news_count"].tolist() == [1, 1, 0]
    assert np.isclose(news.loc["2026-09-28", "news_score"], np.tanh(0.7))
    assert np.isclose(news.loc["2026-09-29", "news_score"], np.tanh(-0.6))
    assert np.isnan(news.loc["2026-09-30", "news_score"])


def test_research_mode_uses_publication_plus_one_day():
    sessions = pd.DatetimeIndex(["2024-03-04", "2024-03-05"])
    articles = pd.DataFrame([article("2026-09-26 12:00", "2024-03-04 01:00")])  # 2026년에 소급 분류
    assert daily_news(articles, sessions)["news_count"].sum() == 0  # live로는 과거 날짜에 쓸 수 없다
    research = daily_news(articles, sessions, mode="research")
    assert research["news_count"].tolist() == [0, 1]  # 발행 + 1일 = 3/5 01:00 → 3/5 마감


def test_news_features_exact_values_and_single_matches_daily_news():
    sessions = pd.bdate_range("2026-01-01", periods=25)
    articles = pd.DataFrame([
        article(f"{sessions[0]:%Y-%m-%d} 12:00", f"{sessions[0]:%Y-%m-%d} 10:00", bull=0.8, bear=0.1,
                relevance=1.0, uncertain=0.05, confidence=0.9),
        article(f"{sessions[1]:%Y-%m-%d} 12:00", f"{sessions[1]:%Y-%m-%d} 10:00", bull=0.2, bear=0.7,
                relevance=0.5, uncertain=0.10, confidence=0.8),
    ])
    nf = news_features(articles, sessions, mode="live")
    dn = daily_news(articles, sessions, mode="live")["news_score"].fillna(0.0)
    assert list(nf.columns) == NEWS_EXTENDED_FEATURES
    assert np.allclose(nf["news_score"].to_numpy(), dn.to_numpy(), atol=1e-12)
    assert not nf.isna().any().any()

    # Day 0: pressure = 0.7, bull=0.8, bear=0.1, cert = 0.95*0.9*1.0 = 0.855, rel=1.0
    assert np.isclose(nf.iloc[0]["news_score"], np.tanh(0.7))
    assert np.isclose(nf.iloc[0]["news_ma5"], np.tanh(0.7))
    assert np.isclose(nf.iloc[0]["news_vol_20"], np.log1p(1.0))
    assert np.isclose(nf.iloc[0]["news_bull_ratio_20"], (0.8 + 0.25) / (0.8 + 0.1 + 0.5) - 0.5)
    assert np.isclose(nf.iloc[0]["news_certainty_20"], 0.855)

    # Day 1: pressure = -0.25, mean over 2 days = (0.7 - 0.25)/2 = 0.225
    assert np.isclose(nf.iloc[1]["news_ma5"], np.tanh(0.225))
    assert np.isclose(nf.iloc[1]["news_ma20"], np.tanh(0.225))
    assert np.isclose(nf.iloc[1]["news_vol_20"], np.log1p(2.0))
    expected_bull20 = (0.8 + 0.2 * 0.5 + 0.25) / (0.8 + 0.2 * 0.5 + 0.1 + 0.7 * 0.5 + 0.5) - 0.5
    assert np.isclose(nf.iloc[1]["news_bull_ratio_20"], expected_bull20)

    # Empty articles -> all zeros
    empty_nf = news_features(pd.DataFrame(), sessions, mode="research")
    assert (empty_nf.to_numpy() == 0.0).all()


def test_news_features_strictly_causal():
    sessions = pd.bdate_range("2026-01-01", periods=30)
    base_articles = pd.DataFrame([
        article(f"{sessions[2]:%Y-%m-%d} 12:00", f"{sessions[1]:%Y-%m-%d} 12:00", bull=0.7, bear=0.2),
        article(f"{sessions[5]:%Y-%m-%d} 12:00", f"{sessions[4]:%Y-%m-%d} 12:00", bull=0.1, bear=0.8),
    ])
    cut_pos = 10  # sessions[10] 까지의 피처는 sessions[11] 이후 기사에 영향받지 않아야 한다
    future_articles = pd.concat([
        base_articles,
        pd.DataFrame([
            article(f"{sessions[10]:%Y-%m-%d} 23:05", f"{sessions[10]:%Y-%m-%d} 12:00", bull=0.95, bear=0.0),
            article(f"{sessions[15]:%Y-%m-%d} 12:00", f"{sessions[14]:%Y-%m-%d} 12:00", bull=0.0, bear=0.95),
        ]),
    ], ignore_index=True)

    for mode in ("live", "research"):
        left = news_features(base_articles, sessions, mode=mode).iloc[: cut_pos + 1]
        right = news_features(future_articles, sessions, mode=mode).iloc[: cut_pos + 1]
        pd.testing.assert_frame_equal(left, right)


def test_load_jev_file_filters_and_deduplicates(tmp_path):
    path = tmp_path / "resp.json"
    model = SETTINGS["jev"]["model"]
    prompt = SETTINGS["jev"]["prompt_version"]
    analyses = [
        {"content_hash": "h1", "title": "Older correct", "url": "u1", "source": "s",
         "event_at": "2015-05-01T10:00:00Z", "analyzed_at": "2015-05-01T12:00:00Z", "available_at": "2015-05-01T12:00:00Z",
         "model": model, "prompt_version": prompt, "label": "bullish",
         "p_bullish": 0.7, "p_bearish": 0.1, "p_neutral": 0.1, "p_uncertain": 0.1, "relevance": 0.9, "confidence": 0.8},
        {"content_hash": "h1", "title": "Later duplicate", "url": "u1", "source": "s",
         "event_at": "2015-05-01T10:00:00Z", "analyzed_at": "2016-05-01T12:00:00Z", "available_at": "2016-05-01T12:00:00Z",
         "model": model, "prompt_version": prompt, "label": "bearish",
         "p_bullish": 0.1, "p_bearish": 0.7, "p_neutral": 0.1, "p_uncertain": 0.1, "relevance": 0.9, "confidence": 0.8},
        {"content_hash": "h2", "title": "Wrong prompt", "url": "u2", "source": "s",
         "event_at": "2015-05-02T10:00:00Z", "analyzed_at": "2015-05-02T12:00:00Z", "available_at": "2015-05-02T12:00:00Z",
         "model": model, "prompt_version": "other-v1", "label": "neutral",
         "p_bullish": 0.1, "p_bearish": 0.1, "p_neutral": 0.7, "p_uncertain": 0.1, "relevance": 0.5, "confidence": 0.5},
    ]
    path.write_text(json.dumps({"analyses": analyses}), encoding="utf-8")
    loaded = load_jev_file(path)
    assert len(loaded) == 1
    assert loaded.loc[0, "content_hash"] == "h1"
    assert loaded.loc[0, "title"] == "Older correct"
    assert loaded.loc[0, "label"] == "bullish"
