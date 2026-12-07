"""Run 5 사전 계산. 규칙은 00-precheck-rule.md(먼저 커밋함). 저장소 루트에서 실행한다.

타깃 열과 모델 예측을 읽지 않는다. 수익률은 2011-12-31까지만 쓴다(거래량은 전 기간).
"""
import json
from datetime import date
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from coffee.features import trading_sessions
from coffee.sources import fetch_yahoo

CACHE = Path("data/softs")
RET_END = pd.Timestamp("2011-12-31")  # 수익률은 이 날까지만
# 자산: (인도월, LTD를 정하는 달의 이동(0 = 인도월, -1 = 전달), 그달 끝에서 몇 번째 거래일)
ASSETS = {
    "KC=F": ((3, 5, 7, 9, 12), 0, 9),
    "SB=F": ((3, 5, 7, 10), -1, 1),
    "CC=F": ((3, 5, 7, 9, 12), 0, 12),
    "CT=F": ((3, 5, 7, 10, 12), 0, 17),
    "OJ=F": ((1, 3, 5, 7, 9, 11), 0, 15),
}


def load(symbol: str) -> pd.DataFrame:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{symbol.replace('=', '_')}.parquet"
    if not path.exists():
        fetch_yahoo(symbol, date(2005, 1, 3), date(2019, 12, 31)).to_parquet(path)
    return pd.read_parquet(path).set_index("date")


def ltd_candidates(sessions: pd.DatetimeIndex, months, shift: int, nth_from_end: int) -> pd.DatetimeIndex:
    period = sessions.to_period("M")
    out = []
    for month in period.unique():
        if (month - shift).month in months:  # month가 LTD를 정하는 달, month - shift가 인도월
            days = sessions[period == month]
            if len(days) >= nth_from_end:
                out.append(days[-nth_from_end])
    return pd.DatetimeIndex(out)


def min_auc() -> dict:
    widths, rows = {5: [], 20: []}, {5: [], 20: []}
    for name, prefix in (("direction_by_horizon", ""), ("tail_event_features", "A_")):
        for c in json.load(open(f"notebooks/results/{name}.json"))["후보"]:
            if c["주기"] in widths:
                widths[c["주기"]].append(c[prefix + "auc"] - c[prefix + "auc_q05"])
                rows[c["주기"]].append(c["평가 행 수"])
    out = {}
    for h, w in widths.items():
        n = float(np.median(rows[h]))
        out[h] = {"후보 수": len(w), "w": float(np.median(w)), "w 최소": min(w), "w 최대": max(w),
                  "최소 AUC(주)": 0.5 + float(np.median(w)),
                  "평가 행 수 중앙값": n, "참고: 0.5+1.645·SE(n/h)": 0.5 + 1.645 * (1 / (3 * n / h)) ** 0.5}
    return out


def cross_corr(frames: dict, h: int) -> float:
    close = pd.DataFrame({s: f["close"] for s, f in frames.items()}).dropna()
    log = np.log(close[close.index <= RET_END])  # 목표일도 RET_END 이하가 되게 가격부터 자른다(계획 리뷰가 찾은 결점)
    up = ((log.shift(-h) - log).dropna() > 0).astype(float)
    corr = up.corr()
    return float(np.mean([corr.loc[a, b] for a, b in combinations(corr.columns, 2)]))


def roll_report(symbol: str, frame: pd.DataFrame) -> dict:
    months, shift, nth = ASSETS[symbol]
    sessions = trading_sessions("2004-11-01", "2020-02-29")
    ltds = ltd_candidates(sessions, months, shift, nth)
    ltds = ltds[(ltds >= frame.index[0]) & (ltds <= frame.index[-1])]
    axis = sessions[(sessions >= frame.index[0]) & (sessions <= frame.index[-1])]
    close = frame["close"].reindex(axis)
    volume = frame["volume"].reindex(axis).where(lambda v: v > 0)
    ratio = (volume / volume.shift(1)).to_numpy()

    offsets = []
    for ltd in ltds:
        pos = axis.get_loc(ltd)
        lo, hi = max(pos - 15, 0), min(pos + 16, len(axis))
        window = ratio[lo:hi]
        if np.isfinite(window).any():
            offsets.append(int(np.nanargmax(window)) + lo - pos)
    offsets = pd.Series(offsets)
    mode = int(offsets.mode().iloc[0])

    ret = np.log(close.ffill()).diff().where(close.notna())
    ret = ret[ret.index <= RET_END]
    priced = close.dropna().index

    def roll_stats(move: int) -> dict:
        days = []
        for ltd in ltds:
            pos = axis.get_loc(ltd) + move
            if 0 <= pos < len(axis):
                later = priced[priced > axis[pos]]
                if len(later):
                    days.append(later[0])
        on = ret.reindex(pd.DatetimeIndex(days)).dropna()
        off = ret.drop(on.index).dropna()
        return {"교체일 수": len(on), "교체일 평균%": 100 * on.mean(), "교체일 절댓값 평균%": 100 * on.abs().mean(),
                "그 밖 평균%": 100 * off.mean(), "그 밖 절댓값 평균%": 100 * off.abs().mean()}

    report = {
        "첫 날짜": str(frame.index[0].date()), "LTD 후보 수": len(ltds),
        "어긋남 0 비율": float((offsets == 0).mean()), "어긋남 ±1 안 비율": float((offsets.abs() <= 1).mean()),
        "어긋남 최빈값": mode, "어긋남 분포(상위 5)": offsets.value_counts().head(5).to_dict(),
        "교체일 수익률(달력 후보, 2005–2011)": roll_stats(0),
        "종가 없는 거래일 수": int(close.isna().sum()),
        "거래량 0 또는 없음 비율": float(volume.isna().mean()),
    }
    if mode != 0:
        report[f"교체일 수익률(어긋남 {mode}만큼 옮김)"] = roll_stats(mode)
    return report


if __name__ == "__main__":
    frames = {symbol: load(symbol) for symbol in ASSETS}
    result = {"최소 AUC": min_auc()}
    for h in (5, 20):
        rho = max(cross_corr(frames, h), 0.0)
        entry = result["최소 AUC"][h]
        entry["rho"] = rho
        entry["최소 AUC(보조)"] = 0.5 + entry["w"] * ((1 + 4 * rho) / 5) ** 0.5
    result["교체일"] = {symbol: roll_report(symbol, frame) for symbol, frame in frames.items()}
    print(json.dumps(result, ensure_ascii=False, indent=1, default=float))
