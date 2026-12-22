"""뉴스: 커피 기사 제목을 모아 가격 압력을 분류하고, 중요한 것만 거른다.

- 수집: Google News RSS. 제목, 발행 시각, 링크만 받고 본문은 받지 않는다.
- 분류: Decision 모델(정해진 선택지 안에서 확률로 답하는 모델)에 제목마다 네 가지를 한 번에 묻는다.
- 거르기: 시장 기사이고, 새 사실이 있고, 방향이 있고, 영향이 '작음' 이상이면 중요 뉴스다.

예측 모델의 입력으로는 쓰지 않는다. 이후 가격을 알려 주는지 시험했지만 통과하지 못했다(노트북 03).
"""
import hashlib
import os
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from email.utils import parsedate_to_datetime

import pandas as pd
import requests

from .config import SETTINGS
from .sources import _get

DECISIONS_URL = "https://ai-gateway.vercel.sh/v1/decisions"
MODEL, PROMPT_VERSION = SETTINGS["news"]["model"], SETTINGS["news"]["prompt_version"]
PRESSURES = ("up", "down", "none")

QUESTIONS = [
    {"type": "choice", "name": "pressure",
     "instructions": "Which way do the facts in this headline push the world price of arabica coffee? Judge only the supply, "
                     "demand, trade, stock, weather or currency facts that are stated. If it only says that prices rose or "
                     "fell, or gives no such fact, answer none.",
     "choices": [
         {"value": "up", "description": "The stated facts mean less supply or more demand, so higher prices."},
         {"value": "down", "description": "The stated facts mean more supply or less demand, so lower prices."},
         {"value": "none", "description": "No supply or demand fact, or the direction is unclear."}]},
    {"type": "predicate", "name": "market",
     "instructions": "Is this headline about coffee as a commodity: its crops, weather in growing regions, trade, stocks or "
                     "market price? Cafes, brands, recipes, health and company shares are not."},
    {"type": "predicate", "name": "new_fact",
     "instructions": "Does this headline report a new fact about coffee supply, demand, trade, weather or policy, rather than "
                     "only describing a past price move, giving general advice or promoting a product?"},
    {"type": "score", "name": "impact",
     "instructions": "How much could the stated facts change world arabica supply, demand or trade?",
     "levels": [{"label": "none", "description": "No effect, or not about the market."},
                {"label": "small", "description": "Local or minor effect."},
                {"label": "large", "description": "Affects a major producer, exporter or importer."}]},
]


class NewsError(RuntimeError):
    """분류 실패. 메시지에 키나 요청 내용을 넣지 않는다."""


def title_hash(title: str) -> str:
    return hashlib.sha256(title.casefold().encode("utf-8")).hexdigest()


def is_coffee(title: str) -> bool:
    return bool(re.search(r"coffee|arabica|robusta", title, re.IGNORECASE))


def fetch_google_news(query: str, start: date, end: date) -> list[dict]:
    """[start, end)에 나온 기사. 제목 끝의 ' - 언론사'는 떼어 낸다."""
    params = {"q": f"{query} after:{start:%Y-%m-%d} before:{end:%Y-%m-%d}", "hl": "en-US", "gl": "US", "ceid": "US:en"}
    root = ET.fromstring(_get("https://news.google.com/rss/search", params=params, timeout=30).content)
    articles = []
    for item in root.iter("item"):
        title, publisher = " ".join(item.findtext("title", "").split()), item.findtext("source", "")
        if publisher and title.endswith(" - " + publisher):
            title = title[: -len(publisher) - 3]
        articles.append({"title_hash": title_hash(title), "title": title, "url": item.findtext("link"),
                         "source": publisher or "Google News",
                         "published_at": pd.Timestamp(parsedate_to_datetime(item.findtext("pubDate"))).tz_convert("UTC")})
    return articles


def ask(title: str, model: str = MODEL, retries: int = 3) -> dict | None:
    """제목 하나의 답(확률)과 비용. 답을 받지 못하면 None을 돌려주고, 다음 실행이 다시 묻는다."""
    headers = {"Authorization": f"Bearer {os.environ['AI_GATEWAY_API_KEY']}"}
    for attempt in range(retries):
        try:
            response = requests.post(DECISIONS_URL, headers=headers, timeout=30,
                                     json={"model": model, "input": title, "questions": QUESTIONS})
            if response.status_code in (401, 402, 403):
                raise NewsError(f"HTTP {response.status_code}")  # 키나 잔액 문제라 나머지 기사도 마찬가지다
            if response.status_code == 200:
                return _parse(response.json())
        except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
            pass  # 연결이 끊겼거나 알아볼 수 없는 답이다
        time.sleep(2 * (attempt + 1))
    return None


def _parse(body: dict) -> dict:
    answers = {answer["name"]: answer for answer in body["answers"]}
    pressure = {p["value"]: float(p["probability"]) for p in answers["pressure"]["probabilities"]}
    levels = [float(level["probability"]) for level in answers["impact"]["probabilities"]]
    return {"pressure": max(PRESSURES, key=pressure.get), **{f"p_{name}": pressure[name] for name in PRESSURES},
            "p_market": float(answers["market"]["probability"]), "p_new_fact": float(answers["new_fact"]["probability"]),
            "impact": sum(size * p for size, p in enumerate(levels)),  # 0 없음, 1 작음, 2 큼의 기댓값
            "cost_usd": float(body["provider_metadata"]["gateway"].get("cost") or 0)}


def is_important(row: dict) -> bool:
    return bool(row["p_market"] >= 0.5 and row["p_new_fact"] >= 0.5 and row["pressure"] != "none" and row["impact"] >= 1)


def classify(articles: list[dict]) -> list[dict]:
    """기사마다 분류 결과를 붙인다. 답을 받지 못한 기사는 뺀다."""
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda article: ask(article["title"]), articles))
    if articles and not any(answers):
        raise NewsError("한 건도 분류하지 못함")
    now = pd.Timestamp.now(tz="UTC")
    return [{**article, **answer, "important": is_important(answer), "analyzed_at": now, "model": MODEL,
             "prompt_version": PROMPT_VERSION} for article, answer in zip(articles, answers) if answer]
