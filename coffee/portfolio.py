"""포트폴리오 화면에 쓰는 연구 자료를 만든다.

API로 바로 읽을 수 없는 것(노트북 05의 뉴스 시차 상관, 원자료 요약, 피처 묶음, 평가 구간,
노트북 18–22 결과, 환율 오류 시세)을 담는다. 예측 방법(피처, 평가 구간, 동결 모델)을 바꾸면
노트북을 다시 실행한 뒤 이것도 다시 실행하고 frontend/src/research.js의 문장도 함께 고친다.

    python -m coffee.portfolio   # → frontend/src/research-data.json
"""
import json

import numpy as np
import pandas as pd

from coffee.config import DEV_YEARS, FORWARD_START, HOLDOUT_YEARS, HORIZONS, ROOT, SETTINGS, TRAIN_START
from coffee.dataset import build_serving_dataset
from coffee.features import COMPRESSED_SERVING_GROUPS, add_news, clean_sources
from coffee.news import daily_news, load_jev_archive
from coffee.sources import load_sources

OUTPUT = ROOT / "frontend" / "src" / "research-data.json"
RESULTS = ROOT / "notebooks" / "results"
BRAZIL = ("br_sul_minas", "br_cerrado", "br_alta_mogiana")
FX_WINDOW = ("2013-01-01", "2016-03-31")  # 페소 환율 오류 시세 17개 가운데 11개가 이 기간에 있다
EXPLORE_END = pd.Timestamp(f"{DEV_YEARS[-1]}-12-31")  # 타깃 통계는 탐색 마감 이하 행으로만 계산한다


def news_lag(close: pd.Series, score: pd.Series, max_lag: int = 10) -> dict:
    """거래일 t의 뉴스 점수와 t+k일 일간 로그수익률의 상관. k < 0은 점수보다 앞선 수익률이다(노트북 05와 같은 계산)."""
    daily_return = np.log(close).diff()
    scored = score.notna()
    lags = list(range(-max_lag, max_lag + 1))
    corr = [score[scored].corr(daily_return.shift(-k)[scored]) for k in lags]
    return {"k": lags, "r": [round(float(c), 3) for c in corr], "band": round(float(2 / np.sqrt(scored.sum())), 3)}


def _values(series: pd.Series, digits: int) -> list:
    return [None if pd.isna(v) else round(float(v), digits) for v in series]


def horizon_moves(data: pd.DataFrame, end: pd.Timestamp = EXPLORE_END) -> dict:
    """h거래일 뒤 가격 변화(%)의 10·50·90% 분위와 10% 넘게 움직인 비율.

    기준일과 목표일이 모두 탐색 마감(기본 2019-12-31) 이하인 행만 쓰고,
    어느 쪽 종가라도 없는 쌍은 계산하지 않는다(결측을 채우거나 건너뛰어 간격을 늘리지 않는다).
    """
    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError("horizon_moves는 DatetimeIndex가 있는 DataFrame이 필요하다")
    cutoff = pd.Timestamp(end)
    out = {}
    for h in HORIZONS:
        tcol = f"target_date_{h}"
        if tcol not in data.columns:
            raise ValueError(f"{tcol} 열이 필요하다")
        tdate = pd.to_datetime(data[tcol])
        mask = (data.index <= cutoff) & tdate.notna() & (tdate <= cutoff) & data[f"y_{h}"].notna()
        move = np.expm1(data.loc[mask, f"y_{h}"]) * 100
        if len(move) == 0:
            raise ValueError(f"h={h} 탐색 구간({cutoff:%Y-%m-%d} 이하)에 유효한 행이 없다")
        q10, q50, q90 = np.percentile(move, [10, 50, 90])
        out[str(h)] = {"q10": round(float(q10), 2), "q50": round(float(q50), 2), "q90": round(float(q90), 2),
                       "big": round(float((move.abs() > 10).mean()), 3), "rows": int(len(move))}
    return out


def notebook_results() -> dict:
    """Why 섹션 그림에 쓰는 20·60·120일 연구·검증 결과. 결과 파일에서 직접 읽는다."""
    h18 = json.loads((RESULTS / "horizon_fe_trees.json").read_text(encoding="utf-8"))
    r21 = json.loads((RESULTS / "rehearsal_20_60_120.json").read_text(encoding="utf-8"))
    f22 = json.loads((RESULTS / "freeze_20_60_120.json").read_text(encoding="utf-8"))
    dist = json.loads((RESULTS / "distribution_model.json").read_text(encoding="utf-8"))
    news = pd.DataFrame(dist["leave_one_out"]).query("`뺀 묶음` == '뉴스'").set_index("지평")
    r = lambda v: round(float(v), 2)

    exp_reg = {item["지평"]: item for item in r21["탐색_동치_요약"] if item["kind"] == "reg"}
    reh_reg = {item["지평"]: item for item in r21["리허설_회귀_결과"]}
    h18_reg = h18["회귀_결과"]

    base_best = {h: min(x["rmse_diff_pct"] for x in h18_reg if x["지평"] == h and x["피처묶음"] == "1_기본45") for h in HORIZONS}
    fe_best = {h: min(x["rmse_diff_pct"] for x in h18_reg if x["지평"] == h and x["피처묶음"] != "1_기본45") for h in HORIZONS}

    ablation_steps = ["1_기본45", "2_FE+트리", "3_통계방법론(탐색)", "4_리허설(2022–2026)"]
    ablation = {
        "steps": ablation_steps,
        **{
            str(h): [
                r(base_best[h]),
                r(fe_best[h]),
                r(exp_reg[h]["rmse_diff_pct"]),
                r(reh_reg[h]["rmse_diff_pct"]),
            ]
            for h in HORIZONS
        },
    }
    purchase = [
        {
            "horizon": h,
            "explore": r(exp_reg[h]["backtest_thr0"]["mean_savings_pct"]),
            "rehearsal": r(reh_reg[h]["백테스트"]["신호전부(thr=0)"]["mean_savings_pct"]),
        }
        for h in HORIZONS
    ]
    volatility = [
        {"horizon": int(item["horizon"]), "dev": r(item["dev"]), "holdout": r(item["holdout"])}
        for item in f22["har_volatility"]
    ]
    return {
        "ablation": ablation,
        "news_ablation": {
            str(h): {"holdout": r(news.loc[h, "재사용 확인 CRPS 변화 %"]), "forward": r(news.loc[h, "2026년 CRPS 변화 %"])}
            for h in HORIZONS if h in news.index
        },
        "purchase": purchase,
        "volatility": volatility,
    }


def fx_spikes(sources: dict) -> dict:
    """페소 환율 원자료와 이상치 규칙(features.clean_sources)이 바꾼 날. 시행착오 그림에 쓴다."""
    raw = sources["fx_cop"].set_index("date")["close"][FX_WINDOW[0]:FX_WINDOW[1]]
    used = clean_sources(sources)["fx_cop"].set_index("date")["close"][raw.index]
    changed = np.flatnonzero(raw.to_numpy() != used.to_numpy())
    return {"dates": [d.strftime("%Y-%m-%d") for d in raw.index], "raw": _values(raw, 2),
            "replaced": [{"i": int(i), "used": round(float(used.iloc[i]), 2)} for i in changed]}


def build() -> dict:
    sources = load_sources()
    data = add_news(build_serving_dataset(sources, horizons=HORIZONS), load_jev_archive(), mode="research")
    news = daily_news(load_jev_archive(), data.index, mode="research")

    def observed(name: str, column: str = "value") -> pd.Series:
        return sources[name].set_index("date")[column]

    # 스파크라인은 모양만 보여 주므로 4주마다 한 점, 강수는 월 합계로 줄인다
    weekly = lambda s: s.resample("W-FRI").last().dropna()[str(TRAIN_START.year - 1):]
    rain = pd.concat([observed(f"weather_{r}", "PRECTOTCORR") for r in BRAZIL], axis=1).mean(axis=1)
    return {
        "model_version": SETTINGS["model_version"],
        "periods": {
            "train_start": TRAIN_START.strftime("%Y-%m-%d"),
            "development": [DEV_YEARS[0], DEV_YEARS[-1]],
            "holdout": [HOLDOUT_YEARS[0], HOLDOUT_YEARS[-1]],
            "forward_start": FORWARD_START.strftime("%Y-%m-%d"),
        },
        "feature_groups": COMPRESSED_SERVING_GROUPS,
        "news_lag": news_lag(data["close"], news["news_score"]),
        "sparks": {
            "price": _values(weekly(observed("prices", "close")).iloc[::4], 1),
            "brl": _values(weekly(observed("macro_brl")).iloc[::4], 3),
            "rate": _values(weekly(observed("macro_rate")).iloc[::4], 2),
            "rain": _values(rain["2005":].resample("MS").sum(min_count=1), 0),
            "news": _values(news["news_score"]["2022":].resample("W-FRI").mean(), 2),
        },
        "moves": horizon_moves(data),
        "results": notebook_results(),
        "fx_cop": fx_spikes(sources),
    }


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{OUTPUT.relative_to(ROOT)} 저장")
