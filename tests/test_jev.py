from datetime import date

import pandas as pd
import pytest

from coffee import jev

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Coffee Prices Rise on Brazil Weather Risks - TradingView</title><link>https://news.google.com/a</link>
<pubDate>Wed, 30 Sep 2026 18:21:47 GMT</pubDate><source url="https://tradingview.com">TradingView</source></item>
</channel></rss>"""


def article(title, when, url=None):
    return {"title": title, "summary": "", "url": url or f"https://x/{title}", "source": "google_news_rss",
            "event_at": pd.Timestamp(when, tz="UTC"), "content_hash": jev.content_hash(title)}


def test_google_news_strips_publisher_and_keeps_archive_hash(monkeypatch):
    monkeypatch.setattr(jev, "_get", lambda *args, **kwargs: type("R", (), {"content": RSS})())
    [item] = jev.fetch_google_news("coffee", date(2026, 9, 28), date(2026, 10, 2))
    assert item["title"] == "Coffee Prices Rise on Brazil Weather Risks"
    assert item["event_at"] == pd.Timestamp("2026-09-30 18:21:47", tz="UTC")
    assert item["content_hash"] == jev.content_hash("Coffee Prices Rise on Brazil Weather Risks", "")


def test_select_daily_keeps_best_new_articles_of_finished_new_york_days():
    articles = [
        article("Coffee futures jump as Brazil frost hits harvest", "2026-09-29 15:00"),
        article("Coffee prices rise", "2026-09-29 16:00"),
        article("Arabica supply tight", "2026-09-29 17:00"),
        article("Starbucks shares fall on coffee prices", "2026-09-29 18:00"),  # 주식 기사
        article("Coffee exports climb", "2026-09-30 03:00"),  # 뉴욕 9/29 23:00 → 9/29
        article("Coffee crop outlook", "2026-09-30 15:00"),  # 이미 채운 날짜
        article("Coffee harvest delayed", "2026-10-02 15:00"),  # 오늘(뉴욕) → 아직 끝나지 않음
        article("Already analyzed coffee price", "2026-09-28 15:00"),
    ]
    known = {jev.content_hash("Already analyzed coffee price")}
    chosen = jev.select_daily(articles, today=date(2026, 10, 2), per_day=2, known_hashes=known,
                              existing={date(2026, 9, 30): 2})
    assert [item["title"] for item in chosen] == ["Coffee futures jump as Brazil frost hits harvest",
                                                  "Coffee prices rise"]
    # 이미 1건을 분석한 날은 남은 1건만 고른다(다시 실행해도 하루 2건을 넘지 않는다)
    again = jev.select_daily(articles, today=date(2026, 10, 2), per_day=2, known_hashes=known,
                             existing={date(2026, 9, 29): 1, date(2026, 9, 30): 2})
    assert [item["title"] for item in again] == ["Coffee futures jump as Brazil frost hits harvest"]


class FakeSession:
    def __init__(self, status, payload):
        self.status, self.payload, self.sent = status, payload, None

    def post(self, url, headers, json, timeout):
        self.sent = json
        return type("R", (), {"status_code": self.status, "json": lambda _: self.payload})()


def answer(choice="bullish", bull=0.7, relevance=0.8):
    return {"choice": choice, "confidence": 0.9,
            "probabilities": {"bullish": bull, "bearish": 0.1, "neutral": 0.1, "uncertain": 0.9 - bull - 0.1}}, {"noul": relevance}


def test_classify_parses_batch_and_puts_cost_on_first_row():
    (p0, r0), (p1, r1) = answer(), answer("uncertain", bull=0.1)
    payload = {"answers": {"article_0_price_pressure": p0, "article_0_relevance": r0,
                           "article_1_price_pressure": p1, "article_1_relevance": r1},
               "provider_metadata": {"gateway": {"cost": "0.0003"}}}
    session = FakeSession(200, payload)
    items = [article("Coffee prices rise", "2026-09-29"), article("Coffee crop", "2026-09-29")]
    results = jev.classify(items, api_key="test-key", session=session)
    assert len(session.sent["questions"]) == 4 and session.sent["model"] == "typesafe-ai/jev"
    assert [r["label"] for r in results] == ["bullish", "uncertain"]
    assert [r["cost"] for r in results] == [0.0003, 0.0]
    assert results[0]["prompt_version"] == "arabica-kc-futures-v2" and results[0]["available_at"] == results[0]["analyzed_at"]


@pytest.mark.parametrize("status, payload, message", [
    (429, {}, "HTTP 429"),
    (200, {"answers": {}}, "형식"),
    (200, {"answers": {"article_0_price_pressure": answer(bull=0.95)[0], "article_0_relevance": {"noul": 0.5}}}, "형식"),
])
def test_classify_rejects_failures_without_leaking_the_key(status, payload, message):
    with pytest.raises(jev.JevError, match=message) as error:
        jev.classify([article("Coffee prices rise", "2026-09-29")], api_key="secret-key", session=FakeSession(status, payload))
    assert "secret-key" not in str(error.value)


def test_date_chunks_splits_monthly_and_half_monthly():
    chunks = jev.date_chunks(date(2010, 11, 1), date(2011, 2, 1), split_half_from_year=2011)
    assert chunks == [
        (date(2010, 11, 1), date(2010, 12, 1)),
        (date(2010, 12, 1), date(2011, 1, 1)),
        (date(2011, 1, 1), date(2011, 1, 16)),
        (date(2011, 1, 16), date(2011, 2, 1)),
    ]
    assert jev.date_chunks(date(2020, 1, 1), date(2020, 1, 1)) == []


def test_collect_historical_rss_resumes_and_enforces_end_cutoff(tmp_path):
    cache = tmp_path / "rss_cache.json"
    calls = []

    def fake_fetcher(query, start, end):
        calls.append((query, start, end))
        if start == date(2010, 12, 1):
            return [
                article("Coffee price jumps on frost", "2010-12-10 15:00", url="https://x/1"),
                article("Coffee crop report before start", "2010-11-30 23:59", url="https://x/early"),
                article("Coffee crop report leaks past cutoff", "2011-01-20 00:00", url="https://x/leak"),
            ]
        return [article("Brazil coffee export rises", "2011-01-05 15:00", url="https://x/2")]

    # 1차 실행: 중단 없이 수집 (12월은 1청크, 2011-01은 1~16일, 16~20일 2청크 -> 총 3청크 * 1쿼리 = 3회)
    selected = jev.collect_historical_rss(
        date(2010, 12, 1),
        date(2011, 1, 20),
        cache,
        queries=["coffee"],
        per_day=2,
        pause_seconds=0.0,
        fetcher=fake_fetcher,
        sleeper=lambda _: None,
    )
    assert len(calls) == 3
    titles = [item["title"] for item in selected]
    assert "Coffee price jumps on frost" in titles
    assert "Brazil coffee export rises" in titles
    assert "Coffee crop report before start" not in titles
    assert "Coffee crop report leaks past cutoff" not in titles
    assert all(item["event_at"] < pd.Timestamp("2011-01-20", tz="UTC") for item in selected)

    # 2차 실행: 캐시가 있으므로 fetcher를 다시 부르지 않는다
    calls.clear()
    resumed = jev.collect_historical_rss(
        date(2010, 12, 1),
        date(2011, 1, 20),
        cache,
        queries=["coffee"],
        per_day=2,
        pause_seconds=0.0,
        fetcher=fake_fetcher,
        sleeper=lambda _: None,
    )
    assert calls == []
    assert [item["content_hash"] for item in resumed] == [item["content_hash"] for item in selected]


def test_classify_historical_batches_resumes_handles_429_and_respects_budget(tmp_path):
    out_path = tmp_path / "resp.json"
    items = [article(f"Coffee harvest news {i}", f"2015-03-{i + 1:02d} 15:00") for i in range(5)]

    # 1차: 기존에 1건 이미 분류돼 있고, 첫 배치에서 429 한 번 후 성공
    existing = [{
        **items[0],
        "event_at": items[0]["event_at"].isoformat(),
        "analyzed_at": "2026-12-08T00:00:00+00:00",
        "available_at": "2026-12-08T00:00:00+00:00",
        "model": jev.JEV["model"],
        "prompt_version": jev.JEV["prompt_version"],
        "label": "bullish",
        "p_bullish": 0.7, "p_bearish": 0.1, "p_neutral": 0.1, "p_uncertain": 0.1,
        "relevance": 0.9, "confidence": 0.8, "cost": 0.05,
    }]
    out_path.write_text(
        '{"schema_version": 1, "analyses": ' + pd.Series(existing).to_json(orient="records") + "}",
        encoding="utf-8",
    )

    state = {"calls": 0}
    slept = []

    def fake_classifier(batch, timeout=(10, 90)):
        state["calls"] += 1
        if state["calls"] == 1:
            raise jev.JevError("Jev HTTP 429")
        out = []
        for idx, it in enumerate(batch):
            out.append({
                **it,
                "analyzed_at": pd.Timestamp("2026-12-08T00:05:00Z"),
                "available_at": pd.Timestamp("2026-12-08T00:05:00Z"),
                "model": jev.JEV["model"],
                "prompt_version": jev.JEV["prompt_version"],
                "label": "neutral",
                "p_bullish": 0.1, "p_bearish": 0.1, "p_neutral": 0.7, "p_uncertain": 0.1,
                "relevance": 0.5, "confidence": 0.6,
                "cost": 0.06 if idx == 0 else 0.0,
            })
        return out

    # 기존 0.05 + 새 배치(items[1:3]) 0.06 = 0.11 >= max_budget 0.10 -> 다음 배치는 예산 초과로 멈춘다
    summary = jev.classify_historical_batches(
        items,
        out_path,
        batch_size=2,
        max_budget_usd=0.10,
        initial_interval_s=0.0,
        classifier=fake_classifier,
        sleeper=lambda s: slept.append(s),
    )
    assert summary["stopped_reason"] == "budget_reached"
    assert summary["classified_total"] == 3
    assert summary["newly_classified"] == 2
    assert slept[0] == 60.0  # 429 백오프

    # 예산을 올리고 재실행하면 남은 2건(items[3:5])만 마저 분류한다
    summary2 = jev.classify_historical_batches(
        items,
        out_path,
        batch_size=2,
        max_budget_usd=0.50,
        initial_interval_s=0.0,
        classifier=fake_classifier,
        sleeper=lambda s: slept.append(s),
    )
    assert summary2["stopped_reason"] == "completed"
    assert summary2["classified_total"] == 5
    assert summary2["newly_classified"] == 2
