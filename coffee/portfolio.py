"""화면이 API로 읽을 수 없는 연구 자료를 한 파일로 만든다. 모델이나 노트북 결과가 바뀌면 다시 실행한다.

    python -m coffee.portfolio   # → frontend/src/research-data.json
"""
import json

import numpy as np
import pandas as pd

from .config import DATA_DIR, HORIZONS, ROOT, SETTINGS
from .evaluate import OPENINGS
from .features import clean_sources
from .sources import load_sources

OUTPUT = ROOT / "frontend" / "src" / "research-data.json"
FX_WINDOW = ("2013-01-01", "2016-03-31")  # 페소 환율의 오류 시세 17개 가운데 11개가 이 기간에 있다
NEWS_RUN, BUDGET_RUN = "32-news-description", "35-budget-cap-constant-width"


def _opened(run: str) -> dict:
    """확인 구간을 열 때 남긴 결과. 화면의 연구 숫자는 다시 계산하지 않고 이 기록에서 읽는다."""
    entries = [json.loads(line) for line in OPENINGS.read_text(encoding="utf-8").splitlines() if line.strip()]
    return next(entry["result"] for entry in entries if entry["run"] == run)


def _spark(series: pd.Series, points: int = 160) -> list:
    """작은 선 그림에 쓸 만큼만 고르게 뽑는다."""
    values = series.dropna()
    return [round(float(v), 4) for v in values.iloc[np.linspace(0, len(values) - 1, min(points, len(values))).astype(int)]]


def sparks(sources: dict, headlines: pd.DataFrame) -> dict:
    series = lambda name, column="value": sources[name].set_index("date")[column].sort_index()
    news = headlines.set_index("published_at").sort_index()
    return {"price": _spark(series("prices", "close")), "brl": _spark(series("macro_brl")), "enso": _spark(series("enso")),
            "rain": _spark(series("weather_br_sul_minas", "PRECTOTCORR").rolling(30).sum()),
            "news": _spark(news["important"].resample("MS").sum().astype(float))}


def fx_spikes(sources: dict) -> dict:
    """오류 시세를 고치기 전과 후의 페소 환율."""
    raw = sources["fx_cop"].set_index("date")["close"].sort_index().loc[slice(*FX_WINDOW)].dropna()
    used = clean_sources(sources)["fx_cop"].set_index("date")["close"].reindex(raw.index)
    return {"dates": [f"{day:%Y-%m-%d}" for day in raw.index], "raw": [round(float(v), 2) for v in raw],
            "replaced": [{"i": i, "used": round(float(u), 2)} for i, (r, u) in enumerate(zip(raw, used)) if r != u]}


def build() -> dict:
    sources, headlines = load_sources(), pd.read_parquet(DATA_DIR / "news" / "headlines.parquet")
    news, budget = _opened(NEWS_RUN), _opened(BUDGET_RUN)
    lag = {int(k): v for k, v in news["앞뒤"].items()}
    return {
        "model_version": SETTINGS["model_version"],
        "sparks": sparks(sources, headlines),
        "fx_cop": fx_spikes(sources),
        "news": {"headlines": len(headlines), "important": int(headlines["important"].sum()),
                 "lag": {"k": sorted(lag), "r": [round(lag[k], 3) for k in sorted(lag)],
                         "band": round(2 / news["상관"]["중요 뉴스"]["거래일"] ** 0.5, 3)}},
        # 예산을 현재가의 +0·5·10·15·20%로 잡았을 때 [모델이 말한 초과 확률, 실제로 넘은 비율]
        "calibration": {str(h): [[round(v, 3) for v in pair] for pair in budget[f"{h}|확률"].values()] for h in HORIZONS},
    }


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{OUTPUT.relative_to(ROOT)} {OUTPUT.stat().st_size / 1024:.0f}KB")
