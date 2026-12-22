import pandas as pd
import pytest

from coffee import news


class Fake:
    def __init__(self, status_code=200, body=None, content=b""):
        self.status_code, self.body, self.content = status_code, body, content

    def json(self):
        return self.body


def body(up=0.8, down=0.1, none=0.1, market=0.9, new_fact=0.9, impact=(0.1, 0.2, 0.7)):
    return {"answers": [
        {"name": "pressure", "probabilities": [{"value": "up", "probability": up}, {"value": "down", "probability": down},
                                               {"value": "none", "probability": none}]},
        {"name": "market", "probability": market}, {"name": "new_fact", "probability": new_fact},
        {"name": "impact", "probabilities": [{"probability": p} for p in impact]}],
        "provider_metadata": {"gateway": {"cost": "0.0000075"}}}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "secret-key")
    monkeypatch.setattr(news.time, "sleep", lambda seconds: None)


def test_rss_title_loses_the_publisher_and_keeps_utc_time(monkeypatch):
    rss = b"""<rss><channel><item><title>Frost hits Brazil coffee - Reuters</title><link>https://x</link>
              <pubDate>Mon, 21 Dec 2026 07:00:00 GMT</pubDate><source>Reuters</source></item></channel></rss>"""
    monkeypatch.setattr(news, "_get", lambda *args, **kwargs: Fake(content=rss))
    article, = news.fetch_google_news("coffee", pd.Timestamp("2026-12-20"), pd.Timestamp("2026-12-22"))
    assert article["title"] == "Frost hits Brazil coffee" and article["source"] == "Reuters"
    assert article["published_at"] == pd.Timestamp("2026-12-21 07:00", tz="UTC")
    assert article["title_hash"] == news.title_hash("FROST hits Brazil coffee")  # 대소문자만 다른 제목은 같은 기사다


def test_answer_becomes_probabilities_and_expected_impact(monkeypatch):
    monkeypatch.setattr(news.requests, "post", lambda *args, **kwargs: Fake(body=body()))
    answer = news.ask("Frost hits Brazil coffee")
    assert answer["pressure"] == "up" and answer["impact"] == pytest.approx(1.6) and answer["cost_usd"] == 0.0000075


@pytest.mark.parametrize("change", [{"market": 0.4}, {"new_fact": 0.4}, {"up": 0.1, "none": 0.8}, {"impact": (0.5, 0.5, 0.0)}])
def test_important_news_must_pass_all_four_filters(change):
    assert news.is_important(news._parse(body()))
    assert not news.is_important(news._parse(body(**change)))


def disconnect():
    raise news.requests.ConnectionError("끊김")


@pytest.mark.parametrize("reply", [lambda: Fake(503), lambda: Fake(400), lambda: Fake(body={"answers": []}), lambda: Fake(body={"answers": None}),
                                   lambda: Fake(body=[]), lambda: Fake(body=body(market=None)), disconnect])
def test_one_article_without_an_answer_does_not_lose_the_others(monkeypatch, reply):
    monkeypatch.setattr(news.requests, "post", lambda *args, json, **kwargs: reply() if "Frost" in json["input"] else Fake(body=body()))
    rows = news.classify([{"title": "Frost hits coffee"}, {"title": "Coffee exports fall"}])
    assert [row["title"] for row in rows] == ["Coffee exports fall"]
    with pytest.raises(news.NewsError, match="한 건도"):
        news.classify([{"title": "Frost hits coffee"}])


def test_a_short_outage_is_retried(monkeypatch):
    replies = iter([disconnect, lambda: Fake(503), lambda: Fake(body=body())])
    monkeypatch.setattr(news.requests, "post", lambda *args, **kwargs: next(replies)())
    assert news.ask("Frost hits coffee")["pressure"] == "up"


def test_a_bad_key_stops_without_showing_the_key(monkeypatch):
    monkeypatch.setattr(news.requests, "post", lambda *args, **kwargs: Fake(401))
    with pytest.raises(news.NewsError, match="HTTP 401") as error:
        news.classify([{"title": "Coffee exports fall"}])
    assert "secret-key" not in str(error.value)


def test_no_new_article_needs_no_request():
    assert news.classify([]) == []
