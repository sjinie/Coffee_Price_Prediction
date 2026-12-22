"""평가: 과거를 한 해씩 미리 예측해 보기, 점수, 확인 구간을 연 기록."""
import fcntl
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.special import ndtr

from .config import CHECK_YEARS, EXPLORE_YEARS, ROOT

GRID = np.round(np.arange(0.05, 0.951, 0.05), 2)  # 점수를 내는 분위 19개
OPENINGS = ROOT / "notebooks" / "period_openings.jsonl"


def walk_forward(data: pd.DataFrame, make_model, years=EXPLORE_YEARS) -> pd.DataFrame:
    """years의 해마다 전년 말까지 결과가 나온 자료로만 배워 그해를 예측한다(기준일마다 한 행).

    목표일이 years의 마지막 해를 넘는 행은 뺀다. 탐색 구간의 평가에 확인 구간의 가격이 섞이지 않게 한다.
    """
    parts = []
    for year in years:
        model = make_model().fit(data, f"{year - 1}-12-31")
        rows = model.rows(data, start=pd.Timestamp(f"{year}-01-01"), target_end=pd.Timestamp(f"{years[-1]}-12-31"))
        parts.append(forecast_table(model, data, rows[data.index[rows].year == year]))
    return pd.concat(parts)


def forecast_table(model, data, rows) -> pd.DataFrame:
    """실제 결과(y), 분위 19개, 오를 확률, 점수(crps)를 한 표로."""
    y = data[f"y_{model.horizon}"].to_numpy(float)[rows]
    table = pd.DataFrame(model.quantiles(data, rows, GRID), index=data.index[rows], columns=[f"q{level:.2f}" for level in GRID])
    return table.assign(y=y, prob_up=model.prob_above(data, rows, 0.0), crps=quantile_loss(y, table.to_numpy()))


def quantile_loss(y, quantiles) -> np.ndarray:
    """분위수 손실의 평균 × 2. 예측 분포 전체와 실제 값의 거리(CRPS)의 근삿값이고 낮을수록 좋다."""
    gap = np.asarray(y, float)[:, None] - quantiles
    return 2 * np.mean(np.maximum(GRID * gap, (GRID - 1) * gap), axis=1)


def crps_normal(y, mu, sigma) -> np.ndarray:
    """정규분포 예측의 CRPS(Gneiting·Raftery 2007의 닫힌 식)."""
    z = (np.asarray(y, float) - mu) / sigma
    return sigma * (z * (2 * ndtr(z) - 1) + 2 * np.exp(-z ** 2 / 2) / np.sqrt(2 * np.pi) - 1 / np.sqrt(np.pi))


def block_bootstrap(values, block: int, statistic=np.mean, n_boot: int = 1000, seed: int = 42) -> tuple[float, float]:
    """통계량의 95% 구간. h일 수익률은 날짜가 겹쳐 서로 닮았으므로 하루가 아니라 이어진 block일을 묶어 뽑는다."""
    values, rng = np.asarray(values, float), np.random.default_rng(seed)
    n, draws = len(values), []
    for _ in range(n_boot):
        starts = rng.integers(0, n, int(np.ceil(n / block)))
        draws.append(statistic(values[((starts[:, None] + np.arange(block)) % n).ravel()[:n]]))
    low, high = np.percentile(draws, [2.5, 97.5])
    return float(low), float(high)


def compare(table: pd.DataFrame, reference: pd.DataFrame, block: int) -> dict:
    """reference보다 점수가 몇 % 낮은가(음수가 좋다)와 95% 구간, 80% 범위 적중률, 예산 상한을 넘은 비율."""
    if not table.index.equals(reference.index):
        raise ValueError("두 모델의 평가 날짜가 다르다")
    base = reference["crps"].mean()
    low, high = block_bootstrap(table["crps"] - reference["crps"], block)
    return {"n": len(table), "crps": float(table["crps"].mean()),
            "vs_reference_pct": float(100 * (table["crps"].mean() / base - 1)),
            "low_pct": 100 * low / base, "high_pct": 100 * high / base,
            "coverage80": float(table["y"].between(table["q0.10"], table["q0.90"]).mean()),
            "over_cap": float((table["y"] > table["q0.90"]).mean())}


def open_check_period(run: str, candidate: str, reason: str, compute) -> dict:
    """확인 구간(2022–2026)을 열고 결과를 기록한다. 같은 run은 두 번 열 수 없고, 도중에 실패해도 기록이 남는다."""
    with OPENINGS.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.seek(0)
        if any(json.loads(line)["run"] == run for line in handle if line.strip()):
            raise RuntimeError(f"{run}은 이미 열었다")
        entry = {"opened_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "period": "rehearsal",
                 "run": run, "candidate": candidate, "reason": reason, "result": None, "error": None}
        try:
            entry["result"] = compute(CHECK_YEARS)
            return entry["result"]
        except BaseException as exc:
            entry["error"] = type(exc).__name__
            raise
        finally:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
