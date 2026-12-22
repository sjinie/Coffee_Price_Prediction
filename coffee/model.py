"""h거래일 뒤 가격의 분포 = 가운데 + 폭 × 모양.

- 가운데: 지금 가격에서 어느 쪽으로 얼마나 움직일까. 20·120일은 LinearCenter, 60일은 TreeCenter(CatBoost)다.
- 폭: 얼마나 출렁일까. 최근 1주·1개월·3개월의 출렁임으로 정한다(Width).
- 모양: 과거에 해마다 미리 예측해 보고 실제로 틀린 정도를 모은 것. 급등 꼬리와 좌우 비대칭이 여기에 담긴다.

    model = PriceRangeModel(20, LinearCenter()).fit(data, "2021-12-31")
    model.quantiles(data, rows)       # 80% 범위의 아래 끝·가운데·위 끝(로그수익률)
    model.prob_above(data, rows, 0)   # 지금보다 오를 확률
"""
import copy
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .config import TRAIN_START
from .evaluate import crps_normal
from .features import CLIMATE, MACRO, PRICE, SIGNS, VOLATILITY

LEVELS = (0.1, 0.5, 0.9)  # 80% 범위의 아래 끝, 가운데, 위 끝


def _year_end(year: int) -> pd.Timestamp:
    return pd.Timestamp(f"{year}-12-31")


def _scale(raw, mean, spread):
    """표준화하고 ±5에서 자른다. 공개가 늦어 빠진 값은 평균(0)으로 본다."""
    return np.nan_to_num(np.clip((raw - mean) / np.where(spread > 0, spread, 1.0), -5, 5))


def past_years(year, target_date):
    """(배울 행, 미리 예측해 볼 행)을 해마다 돌려준다. 앞의 1/3(최소 3년, 자료가 4년 이하면 2년)은 배우는 데만 쓴다.

    그해를 예측할 때는 전년 말까지 결과가 나온 행만 배운다.
    """
    years = np.unique(year)
    for test_year in years[max(3 if len(years) > 4 else 2, len(years) // 3):]:
        yield target_date <= _year_end(test_year - 1), year == test_year


def shrink_weight(y, pred) -> float:
    """예측을 0(현재가 그대로) 쪽으로 줄이는 비율. 과거의 예측이 맞지 않았으면 0에 가깝다."""
    total = float(np.sum(pred ** 2))
    return float(np.clip(np.sum(pred * y) / total, 0, 1)) if total else 0.0


class LinearCenter:
    """피처마다 직선 하나씩 맞춘 뒤 평균 낸 로그수익률 예측.

    피처를 한꺼번에 넣은 회귀는 과적합했다(노트북 04). 그래서 피처 하나짜리 회귀를 따로 맞추고 두 번 거른다.
    1. 기울기의 방향이 경제 지식(SIGNS)과 반대면 버린다. 예: 브라질에 비가 늘면 가격이 오른다는 직선.
    2. 과거에 해마다 미리 예측해 봤을 때 "가격 그대로"보다 못했던 피처를 버린다.
    """
    features = CLIMATE
    penalty = 100.0

    def _fit_lines(self, raw, y):
        mean, spread = raw.mean(axis=0), raw.std(axis=0)
        x = _scale(raw, mean, spread)
        slopes = x.T @ y / (np.sum(x ** 2, axis=0) + self.penalty)
        expected = np.array([SIGNS.get(name, 0) for name in self.features])
        return mean, spread, np.where(slopes * expected < 0, 0.0, slopes)

    def fit(self, data, rows, y, target_date):
        raw = data[self.features].to_numpy(float)[rows]
        past, actual = [], []
        for train, test in past_years(data.index[rows].year, target_date):
            mean, spread, slopes = self._fit_lines(raw[train], y[train])
            past.append(_scale(raw[test], mean, spread) * slopes)
            actual.append(y[test])
        past, actual = np.vstack(past), np.concatenate(actual)
        self.used_ = np.mean((actual[:, None] - past) ** 2, axis=0) < np.mean(actual ** 2)
        self.shrink_ = shrink_weight(actual, past[:, self.used_].mean(axis=1)) if self.used_.any() else 0.0
        self.mean_, self.spread_, self.slopes_ = self._fit_lines(raw, y)
        return self

    def contributions(self, data, rows) -> np.ndarray:
        """피처마다 예측에 보탠 몫(로그수익률). 가로로 더하면 predict와 같다."""
        lines = _scale(data[self.features].to_numpy(float)[rows], self.mean_, self.spread_) * self.slopes_
        return self.shrink_ * lines * self.used_ / max(1, self.used_.sum())

    def predict(self, data, rows) -> np.ndarray:
        return self.contributions(data, rows).sum(axis=1)


class TreeCenter:
    """얕은 CatBoost 트리가 배운 로그수익률 예측.

    - 수익률을 그날의 변동성(sigma)으로 나눠 배운다. 출렁이던 몇 해가 학습을 지배하지 않는다.
    - 학습 구간의 평균은 뺀다. 2006–2011년 강세장의 추세를 그 뒤로 옮기지 않기 위해서다.
    - 과거에 해마다 미리 예측해 본 성적만큼만 믿는다(shrink_weight).
    """
    features = [*PRICE, *MACRO, *CLIMATE]

    def _fit_tree(self, x, z):
        from catboost import CatBoostRegressor

        z = np.clip(z, *np.quantile(z, [0.02, 0.98]))
        return CatBoostRegressor(iterations=120, learning_rate=0.03, depth=3, l2_leaf_reg=30.0, random_seed=42,
                                 thread_count=1, verbose=0, allow_writing_files=False).fit(x, z - z.mean())

    def fit(self, data, rows, y, target_date):
        x, sigma = data[self.features].to_numpy(float)[rows], data["sigma"].to_numpy(float)[rows]
        past, actual = [], []
        for train, test in past_years(data.index[rows].year, target_date):
            past.append(self._fit_tree(x[train], y[train] / sigma[train]).predict(x[test]) * sigma[test])
            actual.append(y[test])
        self.shrink_ = shrink_weight(np.concatenate(actual), np.concatenate(past))
        self.tree_ = self._fit_tree(x, y / sigma)
        return self

    def contributions(self, data, rows) -> np.ndarray:
        """피처마다 예측에 보탠 몫(SHAP 값). 가로로 더하면 predict와 거의 같다(트리의 기준값만 빠진다)."""
        from catboost import Pool

        shap = self.tree_.get_feature_importance(Pool(data[self.features].to_numpy(float)[rows]), type="ShapValues")
        return self.shrink_ * shap[:, :-1] * data["sigma"].to_numpy(float)[rows][:, None]

    def predict(self, data, rows) -> np.ndarray:
        return (self.shrink_ * self.tree_.predict(data[self.features].to_numpy(float)[rows])
                * data["sigma"].to_numpy(float)[rows])


class NoChange:
    """기준선: 가격이 그대로라고 본다. 모든 후보는 이 가운데에 같은 폭을 붙인 분포를 이겨야 한다."""
    features = []

    def fit(self, data, rows, y, target_date):
        return self

    def predict(self, data, rows) -> np.ndarray:
        return np.zeros(len(rows))


class Width:
    """폭 log σ = b + u·[최근 1주·1개월·3개월의 출렁임]. 출렁임은 몰려다녀서 최근 값이 앞으로를 알려 준다(HAR 모형).

    수익률이 N(0, σ²)일 때의 CRPS(예측 분포와 실제 값의 거리)가 가장 작은 계수를 찾는다.
    """

    def fit(self, data, rows, y):
        from scipy.optimize import minimize

        raw = data[VOLATILITY].to_numpy(float)[rows]
        self.mean_, self.spread_, self.unit_ = raw.mean(axis=0), raw.std(axis=0), float(np.std(y))
        x, target = _scale(raw, self.mean_, self.spread_), y / self.unit_

        def loss(theta):
            sigma = np.exp(theta[0] + x @ theta[1:])
            z = target / sigma
            pdf = np.exp(-z ** 2 / 2) / np.sqrt(2 * np.pi)
            slope = sigma * (2 * pdf - 1 / np.sqrt(np.pi))  # CRPS를 log σ로 미분한 값
            return crps_normal(target, 0.0, sigma).sum(), np.concatenate([[slope.sum()], x.T @ slope])

        result = minimize(loss, np.zeros(1 + len(VOLATILITY)), jac=True, method="L-BFGS-B", options={"maxiter": 5000})
        if not result.success:
            raise RuntimeError(f"폭 모델 학습이 수렴하지 않음: {result.message}")
        self.theta_ = result.x
        return self

    def predict(self, data, rows) -> np.ndarray:
        x = _scale(data[VOLATILITY].to_numpy(float)[rows], self.mean_, self.spread_)
        return self.unit_ * np.exp(self.theta_[0] + x @ self.theta_[1:])


class PriceRangeModel:
    """서비스가 쓰는 모델. 범위, 가운데 가격, 확률이 모두 이 분포 하나에서 나온다."""

    def __init__(self, horizon: int, center, first_shape_year: int = 2012):
        self.horizon, self.center, self.first_shape_year = horizon, center, first_shape_year
        self.features = list(dict.fromkeys([*center.features, "sigma", *VOLATILITY]))

    def rows(self, data, start=TRAIN_START, target_end=None) -> np.ndarray:
        """입력과 결과가 모두 있는 행. target_end를 주면 결과가 그날까지 나온 행만 고른다."""
        usable = data[[*self.features, f"y_{self.horizon}"]].notna().all(axis=1) & (data.index >= start)
        if target_end is not None:
            usable &= data[f"target_date_{self.horizon}"] <= target_end
        return np.flatnonzero(usable)

    def _fit_parts(self, data, rows):
        y = data[f"y_{self.horizon}"].to_numpy(float)[rows]
        target_date = data[f"target_date_{self.horizon}"].to_numpy()[rows]
        return (copy.deepcopy(self.center).fit(data, rows, y, target_date), Width().fit(data, rows, y))

    def fit(self, data, train_end):
        train_end = pd.Timestamp(train_end)
        rows = self.rows(data, target_end=train_end)
        y, year = data[f"y_{self.horizon}"].to_numpy(float), data.index[rows].year
        errors = []
        for test_year in range(self.first_shape_year, train_end.year + 1):
            test = rows[year == test_year]
            center, width = self._fit_parts(data, self.rows(data, target_end=_year_end(test_year - 1)))
            errors.append((y[test] - center.predict(data, test)) / width.predict(data, test))
        errors = np.concatenate(errors)
        self.shape_ = np.sort(errors - np.median(errors))
        self.center_, self.width_ = self._fit_parts(data, rows)
        self.train_rows_ = len(rows)
        return self

    def distribution(self, data, rows) -> tuple[np.ndarray, np.ndarray]:
        """기준일마다 가운데와 폭(로그수익률)."""
        return self.center_.predict(data, rows), self.width_.predict(data, rows)

    def quantiles(self, data, rows, levels=LEVELS) -> np.ndarray:
        center, width = self.distribution(data, rows)
        return center[:, None] + width[:, None] * np.quantile(self.shape_, levels)

    def prob_above(self, data, rows, log_return) -> np.ndarray:
        """h거래일 뒤 로그수익률이 log_return보다 클 확률."""
        center, width = self.distribution(data, rows)
        return 1 - np.searchsorted(self.shape_, (log_return - center) / width, side="right") / len(self.shape_)

    def spread(self, data, rows) -> np.ndarray:
        """분포의 표준편차(로그수익률)."""
        return self.width_.predict(data, rows) * float(np.std(self.shape_))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_models(directory: Path, models: dict, metadata: dict) -> None:
    """지평별 모델과 metadata.json을 저장한다. 파일 해시도 적어 둔다."""
    directory.mkdir(parents=True, exist_ok=True)
    files = {}
    for horizon, model in models.items():
        path = directory / f"h{horizon}.joblib"
        joblib.dump(model, path)
        files[path.name] = _sha256(path)
    text = json.dumps({**metadata, "files": files}, indent=2, ensure_ascii=False, allow_nan=False)
    (directory / "metadata.json").write_text(text + "\n", encoding="utf-8")


def load_models(directory: Path) -> tuple[dict, dict]:
    """(지평별 모델, metadata). 파일이 저장할 때와 다르면 읽지 않는다."""
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    models = {}
    for name, digest in metadata["files"].items():
        if _sha256(directory / name) != digest:
            raise ValueError(f"모델 파일이 metadata의 해시와 다릅니다: {name}")
        models[int(name.removeprefix("h").removesuffix(".joblib"))] = joblib.load(directory / name)
    return models, metadata
