"""탐색·리허설·봉인 구간의 분할, 개봉 기록, 고정 설정 walk-forward, 2분류 판정."""
import copy

import numpy as np
import pandas as pd

from .config import ROOT, TRAIN_START

PERIODS = {"explore": (2012, 2019), "rehearsal": (2020, 2021), "sealed": (2022, 2026)}
OPENINGS = ROOT / "notebooks" / "period_openings.jsonl"  # 개봉 기록(JSON Lines). 처음 열 때 생긴다.
N_RESAMPLE = 1000  # 블록 bootstrap 횟수이자 무작위 기준선의 시행 횟수. 인자로 바꿀 수 없다.
SEED = 42


def _period_folds(period: str, data: pd.DataFrame, features: list[str], target: str,
                  target_date: str) -> list[tuple[int, np.ndarray, np.ndarray]]:
    """지정한 구간의 연도별 (평가 연도, 학습 행 번호, 평가 행 번호) 목록.

    - 학습 행: 기준일이 TRAIN_START 이후이고 목표일이 평가 전년 말 이하.
    - 평가 행: 기준일이 평가 연도이고 목표일이 그 구간 마지막 해 말 이하.
    - 두 쪽 모두 features와 target에 결측이 없는 행만 쓴다.
    """
    first_year, last_year = PERIODS[period]
    origin = data.index
    tdate = pd.to_datetime(data[target_date])
    valid = data[features].notna().all(axis=1) & data[target].notna()
    period_end = pd.Timestamp(f"{last_year}-12-31")

    folds = []
    for year in range(first_year, last_year + 1):
        train_end = pd.Timestamp(f"{year - 1}-12-31")
        train_mask = valid & (origin >= TRAIN_START) & (origin <= train_end) & (tdate <= train_end)
        test_mask = valid & (origin.year == year) & (tdate <= period_end)
        train = np.flatnonzero(train_mask.to_numpy())
        test = np.flatnonzero(test_mask.to_numpy())
        if len(train) and len(test):
            folds.append((year, train, test))
    return folds


def explore_folds(data, features: list[str], target: str,
                  target_date: str) -> list[tuple[int, np.ndarray, np.ndarray]]:
    """탐색 구간의 (평가 연도, 학습 행 번호, 평가 행 번호) 목록. 구간을 고르는 인자가 없다."""
    return _period_folds("explore", data, features, target, target_date)


def walk_forward(data, folds, model_class, config: dict, target: str) -> pd.DataFrame:
    """fold마다 model_class(**config)로 새 모델을 만들어 학습 행으로 fit하고 평가 행을 예측한다.

    모델을 만드는 것은 이 함수이고 config는 모든 fold에 같은 값이 넘어간다(fold마다 깊은 복사본).
    모델은 기존 모델들과 같은 fit(data, rows, y) / predict(data, rows)를 가진다.
    돌려주는 표(평가 행마다 한 줄, 인덱스는 기준일): y(타깃의 실제 값), pred(예측),
    year(평가 연도), train_up_rate(그 fold 학습 행에서 타깃이 0보다 큰 비율).
    """
    y = data[target].to_numpy()
    parts = []
    for year, train, test in folds:
        model = model_class(**copy.deepcopy(config))
        model.fit(data, train, y[train])
        pred = np.asarray(model.predict(data, test), dtype=float)
        train_up_rate = float(np.mean(y[train] > 0))
        parts.append(pd.DataFrame(
            {"y": y[test], "pred": pred, "year": year, "train_up_rate": train_up_rate},
            index=data.index[test],
        ))
    if not parts:
        return pd.DataFrame(columns=["y", "pred", "year", "train_up_rate"], index=data.index[:0])
    return pd.concat(parts)
