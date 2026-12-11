"""동결 번들이 쓰지 않는 연구용 모델.

노트북과 테스트만 쓴다. 일일 배치 이미지에는 torch가 없으므로 `torch`·`chronos`는 함수 안에서
import한다.

창 입력 모델(DLinear)은 각 행 직전 LOOKBACK 거래일을 함께 본다. LSTM은 torch가 필요해
서비스 패키지에 넣지 않고 노트북(03)에서만 정의한다.
"""
import copy

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .evaluate import LOOKBACK
from .models import (CLIP, HAR_FEATURES, LEVELS, CatBoostModel, crps_from_shape, DistributionModel, ForecastCombinationModel,
                     HorizonDistributionModel, TargetScaledModel, _build_model_spec, _expanding_oos_splits,
                     _fit_scaler, _inner_year_folds, _transform_scaled)
from .targets import three_class


class Momentum:
    """지난 h일 수익률이 그대로 이어진다고 예측한다. 방향 지표의 기준선."""
    name = "Momentum"

    def __init__(self, horizon: int):
        self.horizon = horizon
        self.features = [f"ret_{horizon}"]

    def fit(self, data, rows, y):
        return self

    def predict(self, data, rows):
        return data[f"ret_{self.horizon}"].to_numpy(float)[rows]


class RidgeModel:
    """현재 행의 피처로 하는 선형 회귀. 피처는 학습 구간에서 표준화한다."""
    name = "Ridge"

    def __init__(self, features, alpha: float = 10.0):
        self.features, self.alpha = list(features), alpha

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        self.pipeline_ = make_pipeline(StandardScaler(), Ridge(alpha=self.alpha)).fit(self._x(data, rows), y)
        return self

    def predict(self, data, rows):
        return self.pipeline_.predict(self._x(data, rows))


class LightGBMModel:
    """그래디언트 부스팅 트리. 표본이 작아 얕은 트리·작은 학습률을 쓴다. early stopping은 쓰지 않는다."""
    name = "LightGBM"

    def __init__(self, features, n_estimators: int = 300, learning_rate: float = 0.03,
                 num_leaves: int = 15, min_child_samples: int = 50, seed: int = 42):
        self.features = list(features)
        self.params = dict(n_estimators=n_estimators, learning_rate=learning_rate, num_leaves=num_leaves,
                           min_child_samples=min_child_samples, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.8, random_state=seed, n_jobs=1, verbose=-1)

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from lightgbm import LGBMRegressor

        self.model_ = LGBMRegressor(**self.params).fit(self._x(data, rows), y)
        return self

    def predict(self, data, rows):
        return self.model_.predict(self._x(data, rows))


def _moving_average(windows: np.ndarray, kernel: int) -> np.ndarray:
    """(n, 시간, 피처) 창의 시간 축 이동평균. 양 끝은 첫·마지막 값을 반복해 길이를 유지한다."""
    left = kernel // 2
    padded = np.concatenate([np.repeat(windows[:, :1], left, axis=1), windows,
                             np.repeat(windows[:, -1:], kernel - 1 - left, axis=1)], axis=1)
    cumsum = np.concatenate([np.zeros_like(padded[:, :1]), np.cumsum(padded, axis=1)], axis=1)
    return (cumsum[:, kernel:] - cumsum[:, :-kernel]) / kernel


class DLinearModel:
    """DLinear(Zeng et al., 2023) 방식.

    과거 60거래일의 피처 창을 이동평균 추세와 나머지로 나누고, 두 부분을 이어 붙여 Ridge로
    회귀한다. 분해는 선형 변환이므로 결국 '입력 창 전체에 대한 선형 모델'이다. 원 논문의
    요점도 단순한 선형 모델이 복잡한 Transformer와 견줄 만하다는 것이었다.
    """
    name = "DLinear"

    def __init__(self, features, alpha: float = 100.0, kernel: int = 25):
        self.features, self.alpha, self.kernel = list(features), alpha, kernel

    def _x(self, data, rows):
        values = data[self.features].to_numpy(float)
        windows = np.stack([values[row - LOOKBACK + 1: row + 1] for row in rows])
        trend = _moving_average(windows, self.kernel)
        return np.concatenate([trend.reshape(len(rows), -1), (windows - trend).reshape(len(rows), -1)], axis=1)

    def fit(self, data, rows, y):
        self.pipeline_ = make_pipeline(StandardScaler(), Ridge(alpha=self.alpha)).fit(self._x(data, rows), y)
        return self

    def predict(self, data, rows):
        return self.pipeline_.predict(self._x(data, rows))


class ScaledReturn:
    """수익률을 변동성 척도로 나눠 학습하고, 예측은 다시 곱해 돌려준다.

    변동성이 두 배로 커진 국면(예: 2024–2025)에서도 '평소 변동 폭의 몇 배'라는 같은 척도로
    배우게 하려는 장치다. 척도 × √h에서 척도는 둘 중 하나다.
    - 'vol_60': 그날 알려진 60일 변동성
    - 'har': 학습 구간에서 다시 맞춘 HAR(5·20·60일 로그 변동성 → 앞으로 h일 로그 변동성)의 예측.
      04에서 HAR이 직전 변동성보다 앞으로의 변동성을 잘 맞혔다(03b 후보).
    """

    def __init__(self, model, horizon: int, scale: str = "vol_60"):
        self.model, self.horizon, self.scale = model, horizon, scale
        self.name = model.name
        self.features = list(dict.fromkeys(model.features + (HAR_FEATURES if scale == "har" else ["vol_60"])))

    def _scale(self, data, rows):
        if getattr(self, "scale", "vol_60") == "har":  # 03b 이전 artifact에는 scale 속성이 없다
            return np.exp(self.har_.predict(data, rows)) * np.sqrt(self.horizon)
        return data["vol_60"].to_numpy(float)[rows] * np.sqrt(self.horizon)

    def fit(self, data, rows, y):
        if self.scale == "har":  # 학습 행 가운데 앞으로의 변동성이 확인된 행으로만 맞춘다
            target = data[f"v_{self.horizon}"].to_numpy(float)
            known = np.asarray(rows)[~np.isnan(target[rows])]
            self.har_ = RidgeModel(HAR_FEATURES, alpha=1).fit(data, known, target[known])
        self.model.fit(data, rows, y / self._scale(data, rows))
        return self

    def predict(self, data, rows):
        return self.model.predict(data, rows) * self._scale(data, rows)


class ShrunkReturn:
    """예측 로그수익률에 weight(0–1)를 곱해 현재가 유지(0) 쪽으로 줄인다.

    신호가 약할 때 예측을 크게 내면 RMSE가 Naive보다 커진다(MSE(p) − MSE(0) = E[p²] − 2E[p·y]).
    weight는 03b의 안쪽 검증 예측으로 정한다(evaluate.shrink_weight). 0이면 Naive와 같다.
    """

    def __init__(self, model, weight: float):
        self.model, self.weight = model, weight
        self.name, self.features = model.name, model.features

    def fit(self, data, rows, y):
        self.model.fit(data, rows, y)
        return self

    def predict(self, data, rows):
        return self.weight * self.model.predict(data, rows)


RETURN_ALGORITHMS = {  # 대시보드에 보여 줄 이름
    "Ridge": "Ridge 회귀 (변동성 정규화)",
    "LightGBM": "LightGBM 회귀 (변동성 정규화)",
    "DLinear": "DLinear (변동성 정규화)",
}
RETURN_DEFAULTS = {  # 03에서 정한 설정. 03b는 후보마다 params로 바꿔 넘긴다
    "Ridge": {"alpha": 100},
    "LightGBM": {"n_estimators": 150, "num_leaves": 7, "min_child_samples": 100},
    "DLinear": {"alpha": 1000},
}


def return_model(name: str, features, horizon: int, params: dict | None = None,
                 scale: str = "vol_60") -> ScaledReturn:
    """수익률 회귀 모델. 03·03b·04·06·파이프라인이 같은 설정을 쓰도록 한곳에 둔다."""
    make = {"Ridge": RidgeModel, "LightGBM": LightGBMModel, "DLinear": DLinearModel}[name]
    return ScaledReturn(make(features, **{**RETURN_DEFAULTS[name], **(params or {})}), horizon, scale)


def describe_return(name: str, params: dict, scale: str, weight: float) -> str:
    """대시보드에 보여 줄 수익률 모델 이름. 예: 'Ridge 회귀 (alpha=1000, HAR 정규화, 0.31배로 축소)'."""
    settings = ", ".join(f"{key}={value}" for key, value in params.items())
    model = {"Ridge": "Ridge 회귀", "LightGBM": "LightGBM 회귀", "DLinear": "DLinear"}[name]
    return f"{model} ({settings}, {'HAR' if scale == 'har' else '60일 변동성'} 정규화, {weight:.2f}배로 축소)"


class LogisticModel:
    """상승 확률을 내는 로지스틱 회귀. predict()는 P(상승)을 돌려준다."""
    name = "Logistic"

    def __init__(self, features, C: float = 0.1):
        self.features, self.C = list(features), C

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from sklearn.linear_model import LogisticRegression

        self.pipeline_ = make_pipeline(StandardScaler(), LogisticRegression(C=self.C, max_iter=1000))
        self.pipeline_.fit(self._x(data, rows), (np.asarray(y) > 0).astype(int))
        return self

    def predict(self, data, rows):
        return self.pipeline_.predict_proba(self._x(data, rows))[:, 1]


class LightGBMClassifier:
    """상승 확률을 내는 LightGBM. predict()는 P(상승)을 돌려준다."""
    name = "LightGBM분류"

    def __init__(self, features, n_estimators: int = 200, learning_rate: float = 0.03,
                 num_leaves: int = 7, min_child_samples: int = 80, seed: int = 42):
        self.features = list(features)
        self.params = dict(n_estimators=n_estimators, learning_rate=learning_rate, num_leaves=num_leaves,
                           min_child_samples=min_child_samples, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.8, random_state=seed, n_jobs=1, verbose=-1)

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from lightgbm import LGBMClassifier

        self.model_ = LGBMClassifier(**self.params).fit(self._x(data, rows), (np.asarray(y) > 0).astype(int))
        return self

    def predict(self, data, rows):
        return self.model_.predict_proba(self._x(data, rows))[:, 1]


BASE_CLASSIFIERS = {"LogisticModel": LogisticModel, "LightGBMClassifier": LightGBMClassifier}


class ThreeClassModel:
    """상승 대 나머지, 하락 대 나머지 두 분류기로 세 클래스의 확률을 낸다."""

    def __init__(self, features, horizon: int, base: str, params: dict | None = None):
        self.features, self.horizon = list(features), horizon
        self.base, self.params = BASE_CLASSIFIERS[base], params or {}

    def fit(self, data, rows, y):
        label = three_class(y, self.horizon)
        # 기존 분류기는 y > 0을 배우므로 표시할 클래스를 1, 나머지를 −1로 넘긴다
        self.up_ = self.base(self.features, **self.params).fit(data, rows, np.where(label == 1, 1.0, -1.0))
        self.down_ = self.base(self.features, **self.params).fit(data, rows, np.where(label == -1, 1.0, -1.0))
        self.rates_ = [np.mean(label == -1), np.mean(label == 0), np.mean(label == 1)]
        return self

    def predict(self, data, rows) -> pd.DataFrame:
        p_up, p_down = self.up_.predict(data, rows), self.down_.predict(data, rows)
        probs = np.column_stack([p_down, np.maximum(0, 1 - p_up - p_down), p_up])
        probs /= probs.sum(axis=1, keepdims=True)
        return pd.DataFrame(np.hstack([probs, np.broadcast_to(self.rates_, probs.shape)]),
                            columns=["p_down", "p_flat", "p_up", "base_down", "base_flat", "base_up"])


class TrendOnlyModel:
    """보합 행을 학습에서 빼고 상승/하락만 배운다. predict()는 P(상승)을 돌려준다."""

    def __init__(self, features, horizon: int, base: str, params: dict | None = None):
        self.features, self.horizon = list(features), horizon
        self.base, self.params = BASE_CLASSIFIERS[base], params or {}

    def fit(self, data, rows, y):
        keep = three_class(y, self.horizon) != 0
        self.model_ = self.base(self.features, **self.params).fit(data, rows[keep], np.asarray(y)[keep])
        return self

    def predict(self, data, rows) -> np.ndarray:
        return self.model_.predict(data, rows)


class BundlePairModel:
    """같은 분류기를 features로 한 번, features + extra로 한 번 학습한다."""

    def __init__(self, features, extra, base: str, params: dict | None = None):
        self.features, self.extra = list(features), list(extra)
        self.base, self.params = BASE_CLASSIFIERS[base], params or {}

    def fit(self, data, rows, y):
        # y는 z_h이고 기존 분류기가 y > 0을 배운다
        self.base_ = self.base(self.features, **self.params).fit(data, rows, y)
        self.tail_ = self.base(self.features + self.extra, **self.params).fit(data, rows, y)
        return self

    def predict(self, data, rows) -> pd.DataFrame:
        return pd.DataFrame({"p_base": self.base_.predict(data, rows), "p_tail": self.tail_.predict(data, rows)})


class PooledPairModel:
    """같은 분류기를 single 자산의 학습 행만으로 한 번, 모든 학습 행으로 한 번 학습한다."""

    def __init__(self, features, base: str, params: dict | None = None, single: str = "KC"):
        self.features = list(features)
        self.base, self.params, self.single = BASE_CLASSIFIERS[base], params or {}, single

    def fit(self, data, rows, y):
        rows, y = np.asarray(rows), np.asarray(y)
        assets = data["asset"].to_numpy()[rows]
        keep = assets == self.single
        # y는 z_h이고 기존 분류기가 y > 0을 배운다
        self.single_ = self.base(self.features, **self.params).fit(data, rows[keep], y[keep])
        self.pooled_ = self.base(self.features, **self.params).fit(data, rows, y)
        self.rates_ = {asset: float(np.mean(y[assets == asset] > 0)) for asset in dict.fromkeys(assets)}
        return self

    def predict(self, data, rows) -> pd.DataFrame:
        assets = data["asset"].to_numpy()[rows]
        base = np.array([self.rates_[asset] for asset in assets], dtype=float)
        return pd.DataFrame({
            "asset": assets,
            "p_single": self.single_.predict(data, rows),
            "p_pooled": self.pooled_.predict(data, rows),
            "base": base,
        })


class ShrunkProbability:
    """분류기의 상승 확률을 학습 구간 상승 비율 쪽으로 당긴다.

    03에서 원래 확률은 너무 극단적이어서 Brier가 기본 비율보다 나빴다. weight=1이면 원래 확률,
    0이면 늘 기본 비율이다.
    """

    def __init__(self, model, weight: float):
        self.model, self.weight = model, weight
        self.name, self.features = model.name, model.features

    def fit(self, data, rows, y):
        self.base_ = float((np.asarray(y) > 0).mean())
        self.model.fit(data, rows, y)
        return self

    def predict(self, data, rows):
        return self.base_ + self.weight * (self.model.predict(data, rows) - self.base_)


def _make_windows(values: np.ndarray, rows: np.ndarray, lookback: int) -> np.ndarray:
    """(len(rows), lookback, n_features) 창 배열. 앞쪽 창이 짧으면 0으로 채운다."""
    n_feat = values.shape[1]
    windows = np.zeros((len(rows), lookback, n_feat), dtype=float)
    for i, row in enumerate(rows):
        start = max(0, int(row) - lookback + 1)
        chunk = values[start:int(row) + 1]
        windows[i, lookback - len(chunk):] = chunk
    return windows


class RandomForestModel:
    """랜덤 포레스트 회귀. 얕은 깊이와 큰 잎 최소 표본으로 중첩 타깃 과적합을 줄인다."""
    name = "RandomForest"

    def __init__(self, features, n_estimators: int = 300, max_depth: int | None = 4,
                 min_samples_leaf: int = 80, max_features: str | float = "sqrt", seed: int = 42):
        self.features = list(features)
        self.params = dict(n_estimators=n_estimators, max_depth=max_depth, min_samples_leaf=min_samples_leaf,
                           max_features=max_features, random_state=seed, n_jobs=1)

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from sklearn.ensemble import RandomForestRegressor

        self.model_ = RandomForestRegressor(**self.params).fit(self._x(data, rows), y)
        self.feature_importances_ = self.model_.feature_importances_
        return self

    def predict(self, data, rows):
        return self.model_.predict(self._x(data, rows))


class RandomForestClassifierModel:
    """랜덤 포레스트 2분류. predict()는 P(상승)을 돌려준다."""
    name = "RandomForest분류"

    def __init__(self, features, n_estimators: int = 300, max_depth: int | None = 4,
                 min_samples_leaf: int = 80, max_features: str | float = "sqrt", seed: int = 42):
        self.features = list(features)
        self.params = dict(n_estimators=n_estimators, max_depth=max_depth, min_samples_leaf=min_samples_leaf,
                           max_features=max_features, random_state=seed, n_jobs=1)

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from sklearn.ensemble import RandomForestClassifier

        y_bin = (np.asarray(y) > 0).astype(int)
        self.model_ = RandomForestClassifier(**self.params).fit(self._x(data, rows), y_bin)
        self.feature_importances_ = self.model_.feature_importances_
        return self

    def predict(self, data, rows):
        classes = list(self.model_.classes_)
        if len(classes) == 1:
            return np.full(len(rows), float(classes[0]))
        return self.model_.predict_proba(self._x(data, rows))[:, classes.index(1)]


class CatBoostClassifierModel:
    """CatBoost 2분류. catboost는 fit() 안에서만 지연 import한다."""
    name = "CatBoost분류"

    def __init__(self, features, iterations: int = 300, learning_rate: float = 0.03,
                 depth: int = 4, l2_leaf_reg: float = 25.0, seed: int = 42):
        self.features = list(features)
        self.params = dict(iterations=iterations, learning_rate=learning_rate, depth=depth,
                           l2_leaf_reg=l2_leaf_reg, random_seed=seed, thread_count=1,
                           verbose=0, allow_writing_files=False)

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from catboost import CatBoostClassifier

        y_bin = (np.asarray(y) > 0).astype(int)
        if len(np.unique(y_bin)) < 2:
            self.constant_prob_ = float(y_bin[0]) if len(y_bin) else 0.5
            self.model_ = None
            return self
        self.constant_prob_ = None
        self.model_ = CatBoostClassifier(**self.params).fit(self._x(data, rows), y_bin)
        self.feature_importances_ = np.asarray(self.model_.get_feature_importance(), dtype=float)
        return self

    def predict(self, data, rows):
        if self.model_ is None:
            return np.full(len(rows), self.constant_prob_)
        classes = list(self.model_.classes_)
        return np.asarray(self.model_.predict_proba(self._x(data, rows))[:, classes.index(1)], dtype=float)


class _ScaledLinearBase:
    """학습 행 표준화 + ±clip 후 회귀하는 선형 모델 공통 기반."""

    def __init__(self, features, clip: float = CLIP):
        self.features = list(features)
        self.clip = clip

    def _raw(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def _fit_x(self, data, rows):
        raw = self._raw(data, rows)
        self.center_, self.spread_ = _fit_scaler(raw, self.clip)
        return _transform_scaled(raw, self.center_, self.spread_, self.clip)

    def _test_x(self, data, rows):
        return _transform_scaled(self._raw(data, rows), self.center_, self.spread_, self.clip)

    def predict(self, data, rows):
        return self.model_.predict(self._test_x(data, rows))


class ZeroInterceptRidgeModel(_ScaledLinearBase):
    """절편 없는 L2 Ridge 회귀. 피처가 평균이면 예측 0(Naive)에서 출발해 과거 추세 편향을 막는다."""
    name = "ZeroInterceptRidge"

    def __init__(self, features, alpha: float = 1000.0, clip: float = CLIP):
        super().__init__(features, clip)
        self.alpha = alpha

    def fit(self, data, rows, y):
        x = self._fit_x(data, rows)
        self.model_ = Ridge(alpha=self.alpha, fit_intercept=False).fit(x, y)
        return self


class ElasticNetModel(_ScaledLinearBase):
    """L1+L2 ElasticNet 회귀. 많은 피처 중 기여가 작은 피처 계수를 0으로 민다."""
    name = "ElasticNet"

    def __init__(self, features, alpha: float = 0.01, l1_ratio: float = 0.5,
                 fit_intercept: bool = False, clip: float = CLIP, seed: int = 42):
        super().__init__(features, clip)
        self.alpha, self.l1_ratio, self.fit_intercept, self.seed = alpha, l1_ratio, fit_intercept, seed

    def fit(self, data, rows, y):
        from sklearn.linear_model import ElasticNet

        x = self._fit_x(data, rows)
        self.model_ = ElasticNet(alpha=self.alpha, l1_ratio=self.l1_ratio, fit_intercept=self.fit_intercept,
                                 max_iter=5000, random_state=self.seed).fit(x, y)
        return self


class HuberLinearModel(_ScaledLinearBase):
    """Huber 손실 기반 로버스트 선형 회귀. 2014년 가뭄 급등 같은 꼬리 이상치의 영향을 줄인다."""
    name = "HuberLinear"

    def __init__(self, features, alpha: float = 100.0, epsilon: float = 1.35,
                 fit_intercept: bool = False, clip: float = CLIP):
        super().__init__(features, clip)
        self.alpha, self.epsilon, self.fit_intercept = alpha, epsilon, fit_intercept

    def fit(self, data, rows, y):
        from sklearn.linear_model import HuberRegressor

        x = self._fit_x(data, rows)
        self.model_ = HuberRegressor(alpha=self.alpha, epsilon=self.epsilon,
                                     fit_intercept=self.fit_intercept, max_iter=2000).fit(x, y)
        return self


class CompactDLinearModel:
    """절편 제거·강한 L2·결측 안전 처리를 더한 선형 추세-잔차 분해 모델(DLinear)."""
    name = "CompactDLinear"

    def __init__(self, features, alpha: float = 5000.0, kernel: int = 25, lookback: int = LOOKBACK,
                 fit_intercept: bool = False, clip: float = CLIP):
        self.features = list(features)
        self.alpha, self.kernel, self.lookback = alpha, kernel, lookback
        self.fit_intercept, self.clip = fit_intercept, clip

    def _x(self, data, rows):
        values = _transform_scaled(data[self.features].to_numpy(float), self.center_, self.spread_, self.clip)
        windows = _make_windows(values, np.asarray(rows, dtype=int), self.lookback)
        trend = _moving_average(windows, self.kernel)
        return np.concatenate([trend.reshape(len(rows), -1), (windows - trend).reshape(len(rows), -1)], axis=1)

    def fit(self, data, rows, y):
        raw = data[self.features].to_numpy(float)[rows]
        self.center_, self.spread_ = _fit_scaler(raw, self.clip)
        self.model_ = Ridge(alpha=self.alpha, fit_intercept=self.fit_intercept).fit(self._x(data, rows), y)
        return self

    def predict(self, data, rows):
        return self.model_.predict(self._x(data, rows))


class PyTorchDLinearModel:
    """채널 공유 시간 가중치를 쓰는 PyTorch DLinear(Zeng et al., 2023).

    피처마다 따로 시간 계수를 두면 파라미터가 급증하므로, 모든 채널이 공유하는 추세·잔차 시간 필터와
    채널별 혼합 가중치로 파라미터 수를 크게 줄이고 내부 검증 early stopping으로 학습한다.
    """
    name = "PyTorchDLinear"

    def __init__(self, features, lookback: int = LOOKBACK, kernel: int = 25, lr: float = 1e-3,
                 weight_decay: float = 1e-2, epochs: int = 80, batch_size: int = 64,
                 loss: str = "huber", fit_intercept: bool = False, clip: float = CLIP, seed: int = 42,
                 horizon: int | None = None, target_date_col: str | None = None):
        self.features = list(features)
        self.lookback, self.kernel = lookback, kernel
        self.lr, self.weight_decay, self.epochs, self.batch_size = lr, weight_decay, epochs, batch_size
        self.loss, self.fit_intercept, self.clip, self.seed = loss, fit_intercept, clip, seed
        self.horizon = horizon
        self.target_date_col = target_date_col

    def _decompose(self, data, rows):
        values = _transform_scaled(data[self.features].to_numpy(float), self.center_, self.spread_, self.clip)
        windows = _make_windows(values, np.asarray(rows, dtype=int), self.lookback)
        trend = _moving_average(windows, self.kernel)
        return trend, windows - trend

    def _build_net(self):
        import torch
        import torch.nn as nn

        n_features = len(self.features)
        lookback = self.lookback
        fit_intercept = self.fit_intercept

        class _Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.temporal_trend = nn.Linear(lookback, 1, bias=False)
                self.temporal_seas = nn.Linear(lookback, 1, bias=False)
                self.channel_head = nn.Linear(2 * n_features, 1, bias=fit_intercept)

            def forward(self, trend, seas):
                t_out = self.temporal_trend(trend.transpose(1, 2)).squeeze(-1)
                s_out = self.temporal_seas(seas.transpose(1, 2)).squeeze(-1)
                return self.channel_head(torch.cat([t_out, s_out], dim=1)).squeeze(-1)

        return _Net()

    def fit(self, data, rows, y):
        import torch
        import torch.nn as nn

        torch.manual_seed(self.seed)
        tr_rows, tr_y, va_rows, va_y = _chronological_split(
            data, rows, y, self.lookback, horizon=self.horizon, target_date_col=self.target_date_col
        )

        self.center_, self.spread_ = _fit_scaler(data[self.features].to_numpy(float)[tr_rows], self.clip)
        y_std = float(np.std(tr_y))
        self.y_scale_ = y_std if y_std > 0 else 1.0

        tr_trend, tr_seas = self._decompose(data, tr_rows)
        tr_t = torch.tensor(tr_trend, dtype=torch.float32)
        tr_s = torch.tensor(tr_seas, dtype=torch.float32)
        tr_target = torch.tensor(tr_y / self.y_scale_, dtype=torch.float32)

        if va_rows is not None:
            va_trend, va_seas = self._decompose(data, va_rows)
            va_t = torch.tensor(va_trend, dtype=torch.float32)
            va_s = torch.tensor(va_seas, dtype=torch.float32)
            va_target = torch.tensor(va_y / self.y_scale_, dtype=torch.float32)

        net = self._build_net()
        criterion = nn.HuberLoss(delta=1.0) if self.loss == "huber" else nn.MSELoss()
        optimizer = torch.optim.AdamW(net.parameters(), lr=self.lr, weight_decay=self.weight_decay)
        gen = torch.Generator().manual_seed(self.seed)

        best_state = copy.deepcopy(net.state_dict())
        best_val = float("inf")
        wait = 0
        for _ in range(self.epochs):
            net.train()
            perm = torch.randperm(len(tr_t), generator=gen)
            for start in range(0, len(tr_t), self.batch_size):
                idx = perm[start:start + self.batch_size]
                optimizer.zero_grad()
                pred = net(tr_t[idx], tr_s[idx])
                loss_val = criterion(pred, tr_target[idx])
                loss_val.backward()
                optimizer.step()

            if va_rows is not None:
                net.eval()
                with torch.no_grad():
                    val_loss = float(criterion(net(va_t, va_s), va_target))
                if val_loss < best_val - 1e-6:
                    best_val = val_loss
                    best_state = copy.deepcopy(net.state_dict())
                    wait = 0
                else:
                    wait += 1
                    if wait >= 15:
                        break
            else:
                best_state = copy.deepcopy(net.state_dict())

        net.load_state_dict(best_state)
        net.eval()
        self.net_ = net
        return self

    def predict(self, data, rows):
        import torch

        trend, seas = self._decompose(data, rows)
        with torch.no_grad():
            pred = self.net_(torch.tensor(trend, dtype=torch.float32),
                             torch.tensor(seas, dtype=torch.float32)).numpy()
        return np.asarray(pred, dtype=float) * self.y_scale_


def _chronological_split(data: pd.DataFrame, rows: np.ndarray, y: np.ndarray, min_gap: int,
                         horizon: int | None = None, target_date_col: str | None = None):
    """시계열 순서대로 학습 행과 최근 20% 내부 검증 행(지평·target_date 기반 embargo 격리)을 나눈다."""
    rows = np.asarray(rows, dtype=int)
    y = np.asarray(y, dtype=float)
    order = np.argsort(rows)
    rows_s, y_s = rows[order], y[order]
    n = len(rows_s)
    if n < 40:
        return rows_s, y_s, None, None
    gap = max(int(min_gap), int(horizon) if horizon is not None else 0)
    val_len = max(8, n // 5)
    va_rows, va_y = rows_s[n - val_len:], y_s[n - val_len:]
    cand_rows, cand_y = rows_s[:n - val_len], y_s[:n - val_len]

    td_col = target_date_col or (f"target_date_{horizon}" if horizon is not None else None)
    if td_col is not None and td_col in data.columns and isinstance(data.index, pd.DatetimeIndex):
        val_origin = np.datetime64(pd.Timestamp(data.index[va_rows[0]]))
        cand_td = pd.to_datetime(data[td_col]).to_numpy()[cand_rows]
        keep = pd.notna(cand_td) & (cand_td < val_origin)
    else:
        keep = cand_rows <= (int(va_rows[0]) - gap)

    tr_rows, tr_y = cand_rows[keep], cand_y[keep]
    if len(tr_rows) < 16:
        return rows_s, y_s, None, None
    return tr_rows, tr_y, va_rows, va_y


def _train_torch_net(net, tr_tensors: tuple, tr_target, va_tensors: tuple | None, va_target,
                     loss_fn, lr: float, weight_decay: float, epochs: int, batch_size: int,
                     patience: int, seed: int):
    """소형 PyTorch 신경망을 CPU에서 AdamW + 시간순 early stopping으로 학습한다."""
    import torch

    torch.manual_seed(seed)
    optimizer = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=weight_decay)
    gen = torch.Generator().manual_seed(seed)
    best_state = copy.deepcopy(net.state_dict())
    best_val = float("inf")
    wait = 0

    for _ in range(epochs):
        net.train()
        perm = torch.randperm(len(tr_target), generator=gen)
        for start in range(0, len(tr_target), batch_size):
            idx = perm[start:start + batch_size]
            optimizer.zero_grad()
            pred = net(*(t[idx] for t in tr_tensors))
            loss_val = loss_fn(pred, tr_target[idx])
            loss_val.backward()
            optimizer.step()

        if va_tensors is not None:
            net.eval()
            with torch.no_grad():
                val_loss = float(loss_fn(net(*va_tensors), va_target))
            if val_loss < best_val - 1e-6:
                best_val = val_loss
                best_state = copy.deepcopy(net.state_dict())
                wait = 0
            else:
                wait += 1
                if wait >= patience:
                    break
        else:
            best_state = copy.deepcopy(net.state_dict())

    net.load_state_dict(best_state)
    net.eval()
    return net


class _PyTorchWindowBase:
    """과거 lookback 거래일 창 입력을 쓰는 경량 PyTorch 시계열 회귀 모델 공통 기반."""

    def __init__(self, features, lookback: int, lr: float, weight_decay: float,
                 epochs: int, batch_size: int, loss: str, fit_intercept: bool, clip: float, seed: int,
                 horizon: int | None = None, target_date_col: str | None = None):
        self.features = list(features)
        self.lookback = lookback
        self.lr, self.weight_decay, self.epochs, self.batch_size = lr, weight_decay, epochs, batch_size
        self.loss, self.fit_intercept, self.clip, self.seed = loss, fit_intercept, clip, seed
        self.horizon = horizon
        self.target_date_col = target_date_col

    def _windows(self, data, rows) -> np.ndarray:
        values = _transform_scaled(data[self.features].to_numpy(float), self.center_, self.spread_, self.clip)
        return _make_windows(values, np.asarray(rows, dtype=int), self.lookback)

    def fit(self, data, rows, y):
        import torch
        import torch.nn as nn

        torch.manual_seed(self.seed)
        tr_rows, tr_y, va_rows, va_y = _chronological_split(
            data, rows, y, self.lookback, horizon=self.horizon, target_date_col=self.target_date_col
        )
        self.center_, self.spread_ = _fit_scaler(data[self.features].to_numpy(float)[tr_rows], self.clip)
        y_std = float(np.std(tr_y))
        self.y_scale_ = y_std if y_std > 0 else 1.0

        tr_x = torch.tensor(self._windows(data, tr_rows), dtype=torch.float32)
        tr_target = torch.tensor(tr_y / self.y_scale_, dtype=torch.float32)
        if va_rows is not None:
            va_x = (torch.tensor(self._windows(data, va_rows), dtype=torch.float32),)
            va_target = torch.tensor(va_y / self.y_scale_, dtype=torch.float32)
        else:
            va_x, va_target = None, None

        criterion = nn.HuberLoss(delta=1.0) if self.loss == "huber" else nn.MSELoss()
        self.net_ = _train_torch_net(
            self._build_net(), (tr_x,), tr_target, va_x, va_target,
            criterion, self.lr, self.weight_decay, self.epochs, self.batch_size, patience=10, seed=self.seed,
        )
        return self

    def predict(self, data, rows):
        import torch

        x = torch.tensor(self._windows(data, rows), dtype=torch.float32)
        with torch.no_grad():
            pred = self.net_(x).numpy()
        return np.asarray(pred, dtype=float) * self.y_scale_


class PyTorchTemporalCNNModel(_PyTorchWindowBase):
    """인과 1D CNN + 평균·최종 시점 풀링으로 단기·중기 패턴을 요약하는 초경량 시계열 회귀 모델."""
    name = "PyTorchTemporalCNN"

    def __init__(self, features, lookback: int = 40, hidden: int = 16, kernel_size: int = 5,
                 dropout: float = 0.3, lr: float = 1e-2, weight_decay: float = 0.1,
                 epochs: int = 60, batch_size: int = 64, loss: str = "huber",
                 fit_intercept: bool = False, clip: float = CLIP, seed: int = 42,
                 horizon: int | None = None, target_date_col: str | None = None):
        super().__init__(features, lookback, lr, weight_decay, epochs, batch_size, loss, fit_intercept, clip, seed,
                         horizon=horizon, target_date_col=target_date_col)
        self.hidden, self.kernel_size, self.dropout = hidden, kernel_size, dropout

    def _build_net(self):
        import torch
        import torch.nn as nn

        n_features, hidden, k, dropout = len(self.features), self.hidden, self.kernel_size, self.dropout
        fit_intercept = self.fit_intercept

        class _TCNN(nn.Module):
            def __init__(self):
                super().__init__()
                self.conv = nn.Conv1d(n_features, hidden, kernel_size=k, padding=k // 2)
                self.act = nn.GELU()
                self.drop = nn.Dropout(dropout)
                self.head = nn.Linear(2 * hidden, 1, bias=fit_intercept)

            def forward(self, x):
                h = self.drop(self.act(self.conv(x.transpose(1, 2))))
                feat = torch.cat([h.mean(dim=-1), h[:, :, -1]], dim=1)
                return self.head(feat).squeeze(-1)

        return _TCNN()


class PyTorchITransformerModel(_PyTorchWindowBase):
    """변수별 시계열 토큰 간 어텐션을 적용하는 초경량 1-layer iTransformer 회귀 모델."""
    name = "PyTorchITransformer"

    def __init__(self, features, lookback: int = 40, d_model: int = 16, nhead: int = 2,
                 dim_feedforward: int = 32, dropout: float = 0.3, lr: float = 1e-2,
                 weight_decay: float = 0.1, epochs: int = 60, batch_size: int = 64,
                 loss: str = "huber", fit_intercept: bool = False, clip: float = CLIP, seed: int = 42,
                 horizon: int | None = None, target_date_col: str | None = None):
        super().__init__(features, lookback, lr, weight_decay, epochs, batch_size, loss, fit_intercept, clip, seed,
                         horizon=horizon, target_date_col=target_date_col)
        self.d_model, self.nhead, self.dim_feedforward, self.dropout = d_model, nhead, dim_feedforward, dropout

    def _build_net(self):
        import torch.nn as nn

        lookback, d_model, nhead = self.lookback, self.d_model, self.nhead
        dim_ff, dropout, fit_intercept = self.dim_feedforward, self.dropout, self.fit_intercept

        class _ITransformer(nn.Module):
            def __init__(self):
                super().__init__()
                self.embed = nn.Linear(lookback, d_model)
                self.norm = nn.LayerNorm(d_model)
                self.encoder = nn.TransformerEncoderLayer(
                    d_model=d_model, nhead=nhead, dim_feedforward=dim_ff,
                    dropout=dropout, activation="gelu", batch_first=True,
                )
                self.head = nn.Linear(d_model, 1, bias=fit_intercept)

            def forward(self, x):
                tokens = self.norm(self.embed(x.transpose(1, 2)))
                encoded = self.encoder(tokens)
                return self.head(encoded.mean(dim=1)).squeeze(-1)

        return _ITransformer()


class NeuralCRPSVolatilityModel:
    """선형 HAR 기반 위에 비선형 기상·거시 충격 보정을 얹어 정규 CRPS로 조건부 변동성 σ(x)를 학습한다."""
    name = "NeuralCRPSVolatility"

    def __init__(self, scale_features=(), har: bool = True, hidden: int = 16, dropout: float = 0.3,
                 lr: float = 1e-2, weight_decay: float = 0.1, epochs: int = 80, batch_size: int = 64,
                 horizon: int = 20, clip: float = CLIP, seed: int = 42, target_date_col: str | None = None):
        self.scale_features = list(scale_features)
        self.har = bool(har)
        self.har_features = list(HAR_FEATURES) if self.har else []
        self.features = list(dict.fromkeys(self.scale_features + self.har_features))
        self.hidden, self.dropout = hidden, dropout
        self.lr, self.weight_decay, self.epochs, self.batch_size = lr, weight_decay, epochs, batch_size
        self.horizon = int(horizon)
        self.target_date_col = target_date_col
        self.clip, self.seed = clip, seed

    def _split_inputs(self, data, rows):
        x = _transform_scaled(data[self.features].to_numpy(float)[rows], self.center_, self.spread_, self.clip)
        col_idx = {name: i for i, name in enumerate(self.features)}
        x_har = x[:, [col_idx[c] for c in self.har_features]] if self.har_features else np.zeros((len(rows), 0))
        x_scale = x[:, [col_idx[c] for c in self.scale_features]] if self.scale_features else np.zeros((len(rows), 0))
        return x_har, x_scale

    def _build_net(self):
        import torch
        import torch.nn as nn

        n_har, n_scale, hidden, dropout = len(self.har_features), len(self.scale_features), self.hidden, self.dropout

        class _CRPSNet(nn.Module):
            def __init__(self):
                super().__init__()
                self.har_head = nn.Linear(n_har, 1, bias=True) if n_har > 0 else None
                self.bias_only = nn.Parameter(torch.zeros(1)) if n_har == 0 else None
                if n_scale > 0:
                    last = nn.Linear(hidden, 1)
                    nn.init.normal_(last.weight, mean=0.0, std=0.02)
                    nn.init.zeros_(last.bias)
                    self.mlp = nn.Sequential(nn.Linear(n_scale, hidden), nn.GELU(), nn.Dropout(dropout), last)
                else:
                    self.mlp = None

            def forward(self, x_har, x_scale):
                eta = self.har_head(x_har).squeeze(-1) if self.har_head is not None else self.bias_only.expand(len(x_scale))
                if self.mlp is not None:
                    eta = eta + 0.5 * torch.tanh(self.mlp(x_scale).squeeze(-1))
                return torch.exp(torch.clamp(eta, -6.0, 4.0))

        return _CRPSNet()

    def fit(self, data, rows, y):
        import math
        import torch

        torch.manual_seed(self.seed)
        rows = np.asarray(rows, dtype=int)
        y_arr = np.asarray(y, dtype=float)
        tr_rows, tr_y, va_rows, va_y = _chronological_split(
            data, rows, y_arr, max(20, self.horizon), horizon=self.horizon, target_date_col=self.target_date_col
        )
        self.center_, self.spread_ = _fit_scaler(data[self.features].to_numpy(float)[tr_rows], self.clip)
        y_std = float(np.std(tr_y))
        self.y_scale_ = y_std if y_std > 0 else 1.0

        tr_har, tr_scale = self._split_inputs(data, tr_rows)
        tr_tensors = (torch.tensor(tr_har, dtype=torch.float32), torch.tensor(tr_scale, dtype=torch.float32))
        tr_target = torch.tensor(tr_y / self.y_scale_, dtype=torch.float32)
        if va_rows is not None:
            va_har, va_scale = self._split_inputs(data, va_rows)
            va_tensors = (torch.tensor(va_har, dtype=torch.float32), torch.tensor(va_scale, dtype=torch.float32))
            va_target = torch.tensor(va_y / self.y_scale_, dtype=torch.float32)
        else:
            va_tensors, va_target = None, None

        inv_sqrt_2 = 1.0 / math.sqrt(2.0)
        inv_sqrt_2pi = 1.0 / math.sqrt(2.0 * math.pi)
        inv_sqrt_pi = 1.0 / math.sqrt(math.pi)

        def crps_loss(sigma, target):
            z = target / sigma
            cdf = 0.5 * (1.0 + torch.erf(z * inv_sqrt_2))
            pdf = torch.exp(-0.5 * z * z) * inv_sqrt_2pi
            return (sigma * (z * (2.0 * cdf - 1.0) + 2.0 * pdf - inv_sqrt_pi)).mean()

        self.net_ = _train_torch_net(
            self._build_net(), tr_tensors, tr_target, va_tensors, va_target,
            crps_loss, self.lr, self.weight_decay, self.epochs, self.batch_size, patience=12, seed=self.seed,
        )
        return self.calibrate(self.residuals(data, rows, y_arr))

    def distribution(self, data, rows) -> tuple[np.ndarray, np.ndarray]:
        import torch

        x_har, x_scale = self._split_inputs(data, rows)
        with torch.no_grad():
            sigma = self.net_(
                torch.tensor(x_har, dtype=torch.float32),
                torch.tensor(x_scale, dtype=torch.float32),
            ).numpy()
        return np.zeros(len(rows), dtype=float), np.asarray(sigma, dtype=float) * self.y_scale_

    def residuals(self, data, rows, y) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        return (np.asarray(y, float) - mu) / sigma

    def calibrate(self, residuals):
        residuals = np.asarray(residuals, float)
        self.shape_ = np.sort(residuals - np.median(residuals))
        m = len(self.shape_)
        self.half_spread_ = float(np.sum((2 * np.arange(1, m + 1) - m - 1) * self.shape_) / m ** 2)
        return self

    def quantiles(self, data, rows, levels=LEVELS) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        return mu[:, None] + sigma[:, None] * np.quantile(self.shape_, levels)[None, :]

    def spread(self, data, rows) -> np.ndarray:
        return self.distribution(data, rows)[1] * float(np.std(self.shape_))

    def prob_up(self, data, rows) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        return 1 - np.searchsorted(self.shape_, -mu / sigma, side="right") / len(self.shape_)

    def predict(self, data, rows):
        return self.quantiles(data, rows, [0.5])[:, 0]

    def crps(self, data, rows, y) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        u = (np.asarray(y, float) - mu) / sigma
        m, cum = len(self.shape_), np.concatenate([[0.0], np.cumsum(self.shape_)])
        k = np.searchsorted(self.shape_, u, side="right")
        mean_abs = (k * u - cum[k] + (cum[-1] - cum[k]) - (m - k) * u) / m
        return sigma * (mean_abs - self.half_spread_)


class NeuralQuantileRangeModel:
    """교차 없는 Pinball 손실로 (10% · 50% · 90%) 가격 수익률 분위를 직접 학습하는 신경망."""
    name = "NeuralQuantileRange"

    def __init__(self, features=(), har: bool = True, hidden: int = 16, dropout: float = 0.3,
                 lr: float = 1e-2, weight_decay: float = 0.1, epochs: int = 80, batch_size: int = 64,
                 horizon: int = 20, levels=LEVELS, clip: float = CLIP, seed: int = 42,
                 target_date_col: str | None = None):
        self.har = bool(har)
        self.har_features = list(HAR_FEATURES) if self.har else []
        self.features = list(dict.fromkeys(list(features) + self.har_features))
        self.hidden, self.dropout = hidden, dropout
        self.lr, self.weight_decay, self.epochs, self.batch_size = lr, weight_decay, epochs, batch_size
        self.horizon = int(horizon)
        self.target_date_col = target_date_col
        self.levels = tuple(float(q) for q in levels)
        if len(self.levels) != 3 or not (0.0 < self.levels[0] < self.levels[1] < self.levels[2] < 1.0):
            raise ValueError(f"levels는 오름차순 3개 분위수여야 합니다: {self.levels}")
        self.clip, self.seed = clip, seed

    def _split_inputs(self, data, rows):
        x = _transform_scaled(data[self.features].to_numpy(float)[rows], self.center_, self.spread_, self.clip)
        col_idx = {name: i for i, name in enumerate(self.features)}
        x_har = x[:, [col_idx[c] for c in self.har_features]] if self.har_features else np.zeros((len(rows), 0))
        return x, x_har

    def _build_net(self):
        import torch
        import torch.nn as nn
        import torch.nn.functional as F

        n_all, n_har, hidden, dropout = len(self.features), len(self.har_features), self.hidden, self.dropout

        class _QuantileNet(nn.Module):
            def __init__(self):
                super().__init__()
                self.mlp = nn.Sequential(nn.Linear(n_all, hidden), nn.GELU(), nn.Dropout(dropout), nn.Linear(hidden, 3))
                self.har_spread = nn.Linear(n_har, 2, bias=True) if n_har > 0 else None

            def forward(self, x_all, x_har):
                raw = self.mlp(x_all)
                mid = raw[:, 1]
                lo_arg, hi_arg = raw[:, 0], raw[:, 2]
                if self.har_spread is not None:
                    hs = self.har_spread(x_har)
                    lo_arg = lo_arg + hs[:, 0]
                    hi_arg = hi_arg + hs[:, 1]
                low = mid - F.softplus(lo_arg) - 1e-6
                high = mid + F.softplus(hi_arg) + 1e-6
                return torch.stack([low, mid, high], dim=1)

        return _QuantileNet()

    def fit(self, data, rows, y):
        import torch

        torch.manual_seed(self.seed)
        tr_rows, tr_y, va_rows, va_y = _chronological_split(
            data, rows, y, max(20, self.horizon), horizon=self.horizon, target_date_col=self.target_date_col
        )
        self.center_, self.spread_ = _fit_scaler(data[self.features].to_numpy(float)[tr_rows], self.clip)
        y_std = float(np.std(tr_y))
        self.y_scale_ = y_std if y_std > 0 else 1.0

        tr_all, tr_har = self._split_inputs(data, tr_rows)
        tr_tensors = (torch.tensor(tr_all, dtype=torch.float32), torch.tensor(tr_har, dtype=torch.float32))
        tr_target = torch.tensor(tr_y / self.y_scale_, dtype=torch.float32)
        if va_rows is not None:
            va_all, va_har = self._split_inputs(data, va_rows)
            va_tensors = (torch.tensor(va_all, dtype=torch.float32), torch.tensor(va_har, dtype=torch.float32))
            va_target = torch.tensor(va_y / self.y_scale_, dtype=torch.float32)
        else:
            va_tensors, va_target = None, None

        taus = torch.tensor(self.levels, dtype=torch.float32)[None, :]

        def pinball_loss(preds, target):
            err = target[:, None] - preds
            return torch.maximum(taus * err, (taus - 1.0) * err).mean()

        self.net_ = _train_torch_net(
            self._build_net(), tr_tensors, tr_target, va_tensors, va_target,
            pinball_loss, self.lr, self.weight_decay, self.epochs, self.batch_size, patience=12, seed=self.seed,
        )
        return self

    def quantiles(self, data, rows, levels=None) -> np.ndarray:
        import torch

        if levels is not None and tuple(float(q) for q in levels) != self.levels:
            raise ValueError(f"지원하지 않는 분위 수준 {levels}; 모델 설정: {self.levels}")
        x_all, x_har = self._split_inputs(data, rows)
        with torch.no_grad():
            q = self.net_(
                torch.tensor(x_all, dtype=torch.float32),
                torch.tensor(x_har, dtype=torch.float32),
            ).numpy()
        return np.asarray(q, dtype=float) * self.y_scale_

    def predict(self, data, rows):
        return self.quantiles(data, rows)[:, 1]


class PLSModel(_ScaledLinearBase):
    """Partial Least Squares(Kelly & Pruitt, 2013) 감독 차원 축소 회귀."""
    name = "PLS"

    def __init__(self, features, n_components: int = 2, fit_intercept: bool = False, clip: float = CLIP):
        super().__init__(features, clip)
        self.n_components, self.fit_intercept = n_components, fit_intercept

    def fit(self, data, rows, y):
        from sklearn.cross_decomposition import PLSRegression

        x = self._fit_x(data, rows)
        y_arr = np.asarray(y, dtype=float)
        n_comp = min(self.n_components, x.shape[1], max(1, len(rows) - 1))
        pls = PLSRegression(n_components=n_comp, scale=False).fit(x, y_arr)
        self.coef_ = np.asarray(pls.coef_, dtype=float).ravel()
        self.intercept_ = float(np.mean(y_arr)) if self.fit_intercept else 0.0
        return self

    def predict(self, data, rows):
        return self._test_x(data, rows) @ self.coef_ + self.intercept_


class OverlapThinnedBaggingModel:
    """중첩 타깃의 자기상관을 줄이기 위해 step 간격으로 띄운 서브샘플 여러 벌을 학습해 평균낸다."""

    def __init__(self, base_model, step: int = 10, decay_half_life_years: float | None = None, seed: int = 42):
        self.base_model = base_model
        self.step = max(1, int(step))
        self.decay_half_life_years = decay_half_life_years
        self.seed = seed
        self.name = f"ThinnedBag({getattr(base_model, 'name', type(base_model).__name__)})"
        self.features = list(base_model.features)

    def fit(self, data, rows, y):
        rows = np.asarray(rows, dtype=int)
        y = np.asarray(y, dtype=float)
        order = np.argsort(rows)
        rows_s, y_s = rows[order], y[order]

        self.models_ = []
        for offset in range(self.step):
            sub_idx = np.arange(offset, len(rows_s), self.step)
            if len(sub_idx) < 10:
                continue
            if self.decay_half_life_years is not None:
                if isinstance(data.index, pd.DatetimeIndex):
                    age_years = np.asarray((data.index[rows_s[-1]] - data.index[rows_s[sub_idx]]).days, dtype=float) / 365.25
                else:
                    age_years = np.asarray(rows_s[-1] - rows_s[sub_idx], dtype=float) / 252.0
                weights = np.exp(-np.log(2.0) * np.maximum(0.0, age_years) / self.decay_half_life_years)
                probs = weights / weights.sum()
                rng = np.random.default_rng(self.seed + offset)
                pick = rng.choice(sub_idx, size=len(sub_idx), replace=True, p=probs)
                fit_rows, fit_y = rows_s[pick], y_s[pick]
            else:
                fit_rows, fit_y = rows_s[sub_idx], y_s[sub_idx]
            self.models_.append(copy.deepcopy(self.base_model).fit(data, fit_rows, fit_y))

        if not self.models_:
            self.models_.append(copy.deepcopy(self.base_model).fit(data, rows_s, y_s))
        return self

    def predict(self, data, rows):
        preds = np.stack([m.predict(data, rows) for m in self.models_], axis=0)
        return np.mean(preds, axis=0)


class RollingWindowModel:
    """레짐 변화에 대응하기 위해 최근 window_years년 학습 행만 쓰는 래퍼."""

    def __init__(self, base_model, window_years: int = 6, min_rows: int = 120):
        self.base_model = base_model
        self.window_years = window_years
        self.min_rows = min_rows
        self.name = f"Rolling({getattr(base_model, 'name', type(base_model).__name__)})"
        self.features = list(base_model.features)

    def fit(self, data, rows, y):
        rows = np.asarray(rows, dtype=int)
        y = np.asarray(y, dtype=float)
        if isinstance(data.index, pd.DatetimeIndex) and len(rows) > 0:
            end_date = data.index[rows].max()
            cutoff = end_date - pd.DateOffset(years=self.window_years)
            keep = data.index[rows] > cutoff
            if int(keep.sum()) >= min(self.min_rows, len(rows)):
                rows, y = rows[keep], y[keep]
        self.model_ = copy.deepcopy(self.base_model).fit(data, rows, y)
        return self

    def predict(self, data, rows):
        return self.model_.predict(data, rows)


class CausalFeatureSelectorModel:
    """학습 행 rows 내부에서만 피처 상위 top_k개를 선택해 기반 모델을 학습하는 누수 차단 래퍼."""

    def __init__(self, features, base_class, base_params: dict | None = None,
                 top_k: int = 10, method: str = "ic_stability", horizon: int = 20):
        self.features = list(features)
        self.base_class = RESEARCH_MODELS[base_class] if isinstance(base_class, str) else base_class
        self.base_params = dict(base_params) if base_params else {}
        self.top_k = top_k
        self.method = method
        self.horizon = horizon
        self.name = f"CausalTop{top_k}({getattr(self.base_class, 'name', self.base_class.__name__)})"

    def _score_features(self, data: pd.DataFrame, rows: np.ndarray, y: np.ndarray) -> np.ndarray:
        raw = data[self.features].to_numpy(float)[rows]
        n_feat = raw.shape[1]
        if self.method == "rf_importance":
            from sklearn.ensemble import RandomForestRegressor

            c, s = _fit_scaler(raw, CLIP)
            x = _transform_scaled(raw, c, s, CLIP)
            rf = RandomForestRegressor(n_estimators=100, max_depth=3, min_samples_leaf=50,
                                       random_state=42, n_jobs=1).fit(x, y)
            return np.asarray(rf.feature_importances_, dtype=float)

        if self.method == "l1":
            from sklearn.linear_model import ElasticNet

            c, s = _fit_scaler(raw, CLIP)
            x = _transform_scaled(raw, c, s, CLIP)
            y_scale = float(np.std(y))
            y_norm = y / (y_scale if y_scale > 0 else 1.0)
            model = ElasticNet(alpha=0.02, l1_ratio=0.7, fit_intercept=False,
                               max_iter=3000, random_state=42).fit(x, y_norm)
            return np.abs(model.coef_)

        # 기본: ic_stability — 학습 구간 내부 연도별 Spearman IC 강도와 부호 일관성
        chunks = []
        if isinstance(data.index, pd.DatetimeIndex):
            years = data.index[rows].year
            for yr in np.sort(years.unique()):
                idx = np.flatnonzero(years == yr)
                if len(idx) >= 20:
                    chunks.append(idx)
        if len(chunks) < 2:
            order = np.argsort(rows)
            chunks = [c for c in np.array_split(order, 3) if len(c) >= 15]

        scores = np.zeros(n_feat, dtype=float)
        for j in range(n_feat):
            col = raw[:, j]
            ics = []
            for ch in chunks:
                valid = np.isfinite(col[ch]) & np.isfinite(y[ch])
                if valid.sum() >= 15 and col[ch][valid].min() < col[ch][valid].max() and y[ch][valid].min() < y[ch][valid].max():
                    rx = pd.Series(col[ch][valid]).rank().to_numpy()
                    ry = pd.Series(y[ch][valid]).rank().to_numpy()
                    ics.append(float(np.corrcoef(rx, ry)[0, 1]))
            if len(ics) >= 2:
                arr = np.asarray(ics, dtype=float)
                consistency = abs(float(np.mean(np.sign(arr))))
                scores[j] = abs(float(np.mean(arr))) * consistency / (float(np.std(arr)) + 0.05)
            elif len(ics) == 1:
                scores[j] = abs(ics[0])
        return scores

    def fit(self, data, rows, y):
        rows = np.asarray(rows, dtype=int)
        y = np.asarray(y, dtype=float)
        scores = self._score_features(data, rows, y)
        k = min(self.top_k, len(self.features))
        top_idx = sorted(np.argsort(scores)[::-1][:k].tolist())
        self.selected_ = [self.features[i] for i in top_idx]
        self.feature_scores_ = dict(zip(self.features, scores.tolist()))
        self.model_ = self.base_class(self.selected_, **copy.deepcopy(self.base_params)).fit(data, rows, y)
        return self

    def predict(self, data, rows):
        return self.model_.predict(data, rows)


class CalibratedClassifierModel:
    """안쪽 embargo OOS 예측으로 확률을 수축·Platt 보정해 Brier 손실 폭증을 막는 분류기 래퍼."""

    def __init__(self, base_model, horizon: int = 20, method: str = "shrink",
                 is_regression: bool = False, target_date_col: str | None = None):
        base_model = _build_model_spec(base_model)
        self.base_model = base_model
        self.horizon = horizon
        self.method = method
        self.is_regression = is_regression
        self.target_date_col = target_date_col
        self.name = f"Calibrated({getattr(base_model, 'name', type(base_model).__name__)})"
        self.features = list(base_model.features)

    def fit(self, data, rows, y):
        from sklearn.linear_model import LogisticRegression

        rows = np.asarray(rows, dtype=int)
        y = np.asarray(y, dtype=float)
        self.base_rate_ = float((y > 0).mean())
        self.calibrator_ = None
        self.weight_ = 0.5
        self.reg_scale_ = 1.0

        folds = _inner_year_folds(data, rows, self.target_date_col, self.horizon)
        raw_vals, base_vals, up_vals = [], [], []
        for tr_pos, te_pos in folds:
            m = copy.deepcopy(self.base_model).fit(data, rows[tr_pos], y[tr_pos])
            raw_vals.append(np.asarray(m.predict(data, rows[te_pos]), dtype=float))
            base_vals.append(np.full(len(te_pos), float((y[tr_pos] > 0).mean())))
            up_vals.append((y[te_pos] > 0).astype(float))

        if raw_vals:
            raw_oos = np.concatenate(raw_vals)
            base_oos = np.concatenate(base_vals)
            up_oos = np.concatenate(up_vals)
            if self.is_regression:
                std = float(np.std(raw_oos))
                self.reg_scale_ = std if std > 1e-8 else 1.0
                if len(np.unique(up_oos)) >= 2:
                    self.calibrator_ = LogisticRegression(C=0.5, max_iter=1000).fit(
                        (raw_oos / self.reg_scale_)[:, None], up_oos.astype(int)
                    )
            elif self.method == "platt":
                if len(np.unique(up_oos)) >= 2:
                    clipped = np.clip(raw_oos, 1e-4, 1.0 - 1e-4)
                    logits = np.log(clipped / (1.0 - clipped))[:, None]
                    self.calibrator_ = LogisticRegression(C=1.0, max_iter=1000).fit(logits, up_oos.astype(int))
            else:
                diff = raw_oos - base_oos
                denom = float(np.sum(diff ** 2))
                self.weight_ = 0.0 if denom == 0.0 else float(np.clip(np.sum(diff * (up_oos - base_oos)) / denom, 0.0, 1.0))

        self.model_ = copy.deepcopy(self.base_model).fit(data, rows, y)
        return self

    def predict(self, data, rows):
        raw = np.asarray(self.model_.predict(data, rows), dtype=float)
        if self.is_regression:
            if self.calibrator_ is None:
                return np.full(len(raw), self.base_rate_)
            prob = self.calibrator_.predict_proba((raw / self.reg_scale_)[:, None])[:, 1]
            return np.clip(prob, 0.0, 1.0)
        if self.method == "platt" and self.calibrator_ is not None:
            clipped = np.clip(raw, 1e-4, 1.0 - 1e-4)
            logits = np.log(clipped / (1.0 - clipped))[:, None]
            return np.clip(self.calibrator_.predict_proba(logits)[:, 1], 0.0, 1.0)
        return np.clip(self.base_rate_ + self.weight_ * (raw - self.base_rate_), 0.0, 1.0)


class DistributionEvalModel:
    """walk_forward·open_period를 거쳐 지평 분포 모델과 B1(HAR) 기준선 예측을 함께 내는 평가 래퍼."""

    def __init__(self, mean_model, horizon: int, target_date_col: str | None = None, min_history_years: int = 3):
        mean_model = _build_model_spec(mean_model)
        self.mean_model = mean_model
        self.horizon = int(horizon)
        self.target_date_col = target_date_col
        self.min_history_years = int(min_history_years)
        self.name = f"DistributionEval(h={self.horizon})"
        self.features = list(dict.fromkeys(list(mean_model.features) + list(HAR_FEATURES)))

    def fit(self, data, rows, y):
        rows = np.asarray(rows, dtype=int)
        y_arr = np.asarray(y, dtype=float)
        self.dist_model_ = HorizonDistributionModel(copy.deepcopy(self.mean_model), horizon=self.horizon).fit(
            data, rows, y_arr
        )
        self.b1_model_ = DistributionModel(mean_features=[], scale_features=[], har=True).fit(data, rows, y_arr)

        if isinstance(data.index, pd.DatetimeIndex):
            start_yr = int(data.index[rows].year.min()) + self.min_history_years
            td_col = self.target_date_col or f"target_date_{self.horizon}"
            oos_m, oos_b1 = [], []
            for tr, va in _expanding_oos_splits(data, rows, td_col, start_yr):
                sub_m = HorizonDistributionModel(copy.deepcopy(self.mean_model), horizon=self.horizon).fit(
                    data, rows[tr], y_arr[tr]
                )
                sub_b1 = DistributionModel(mean_features=[], scale_features=[], har=True).fit(
                    data, rows[tr], y_arr[tr]
                )
                oos_m.append(sub_m.residuals(data, rows[va], y_arr[va]))
                oos_b1.append(sub_b1.residuals(data, rows[va], y_arr[va]))
            if oos_m:
                self.dist_model_.calibrate(np.concatenate(oos_m))
                self.b1_model_.calibrate(np.concatenate(oos_b1))
        return self

    def predict(self, data, rows) -> pd.DataFrame:
        mu_m, sigma_m = self.dist_model_.distribution(data, rows)
        _, sigma_b1 = self.b1_model_.distribution(data, rows)
        q_m = self.dist_model_.quantiles(data, rows)
        prob_up = self.dist_model_.prob_up(data, rows)
        return pd.DataFrame({
            "mu_m": mu_m,
            "sigma_m": sigma_m,
            "sigma_b1": sigma_b1,
            "low": q_m[:, 0],
            "mid": q_m[:, 1],
            "high": q_m[:, 2],
            "prob_up": prob_up,
        }, index=data.index[rows])


EWMA_LAMBDA = 0.94  # RiskMetrics(1996)가 일간 자료에 권한 감쇠 계수


def ewma_variance(returns: pd.Series, lam: float = EWMA_LAMBDA) -> pd.Series:
    """EWMA 분산 σ²_{t+1|t} = λ·σ²_{t|t−1} + (1−λ)·r_t². t일 값은 t일까지의 수익률로 낸 다음 날 분산이다.

    결측 수익률(월물 교체일·종가 없는 날)은 건너뛰고 직전 값을 잇는다.
    """
    r = returns.dropna()
    var = (r ** 2).ewm(alpha=1 - lam, adjust=False).mean()
    return var.reindex(returns.index).ffill()


def garch11_variance(returns, omega: float, alpha: float, beta: float, start_var: float) -> np.ndarray:
    """GARCH(1,1) 조건부 분산 s2[t+1] = ω + α·r_t² + β·s2[t] (s2[0] = start_var). 길이는 len(returns) + 1이다.

    s2[t]는 r_0..r_{t−1}만으로 낸 r_t의 분산이고, 마지막 값은 다음 날의 분산 예측이다.
    """
    from scipy.signal import lfilter

    r = np.asarray(returns, dtype=float)
    # 위 점화식을 1차 IIR 필터로 계산한다(파이썬 반복문과 같은 값, tests/test_models.py가 확인)
    rest = lfilter([1.0], [1.0, -beta], omega + alpha * r ** 2, zi=[beta * start_var])[0]
    return np.concatenate([[start_var], rest])


def garch11_fit(returns) -> tuple[float, float, float]:
    """정규분포 가정 GARCH(1,1)의 최대우도 추정 (ω, α, β). returns는 평균을 뺀 일간 수익률이다.

    정상성 조건 α + β < 1을 제약으로 둔다. 최적화가 실패하면 RuntimeError.
    """
    from scipy.optimize import minimize

    r = np.asarray(returns, dtype=float)
    var0 = float(r.var())

    def negative_loglik(theta):
        s2 = garch11_variance(r, *theta, start_var=var0)[:-1]
        return 0.5 * float(np.sum(np.log(s2) + r ** 2 / s2))

    result = minimize(negative_loglik, x0=[0.05 * var0, 0.05, 0.90], method="SLSQP",
                      bounds=[(1e-6 * var0, None), (0.0, 1.0), (0.0, 1.0)],
                      constraints=[{"type": "ineq", "fun": lambda t: 0.999 - t[1] - t[2]}])
    if not result.success:
        raise RuntimeError(f"GARCH(1,1) 추정 실패: {result.message}")
    return tuple(float(v) for v in result.x)


def garch11_mean_variance(next_var, omega: float, alpha: float, beta: float, horizon: int):
    """앞으로 h일 조건부 분산의 평균. k일 뒤 분산은 장기 분산 ω/(1−α−β)로 (α+β)^(k−1)씩 되돌아간다."""
    persistence = alpha + beta
    long_run = omega / (1 - persistence)
    decay = (1 - persistence ** horizon) / ((1 - persistence) * horizon)
    return long_run + (np.asarray(next_var, dtype=float) - long_run) * decay


class VolatilityPanel:
    """노트북 27의 변동성 후보 7개를 같은 행에서 한 번에 학습·예측한다.

    타깃은 v_h = log(다음 h거래일 일간 수익률의 표준편차). predict는 후보마다 한 열인 표를 돌려준다:
    naive(직전 h일 변동성), mean(학습 평균), ewma, garch, har, harx(HAR + 외부 요인), combo(ewma·garch·har 평균).
    EWMA·GARCH는 data["ret"]를 기준일까지 걸러 쓰므로 기준일 뒤의 수익률을 보지 않는다.
    """
    name = "VolatilityPanel"
    COLUMNS = ["naive", "mean", "ewma", "garch", "har", "harx", "combo"]

    def __init__(self, horizon: int, naive_col: str, extra_features=(), target_date_col: str | None = None,
                 lam: float = EWMA_LAMBDA, har_alpha: float = 1.0):
        self.horizon, self.naive_col, self.lam, self.har_alpha = int(horizon), naive_col, lam, har_alpha
        self.extra_features, self.target_date_col = list(extra_features), target_date_col
        self.features = list(dict.fromkeys(HAR_FEATURES + [naive_col] + self.extra_features))

    def fit(self, data, rows, y):
        y = np.asarray(y, dtype=float)
        self.mean_ = float(y.mean())
        self.har_ = RidgeModel(HAR_FEATURES, alpha=self.har_alpha).fit(data, rows, y)
        self.harx_ = RidgeModel(HAR_FEATURES + self.extra_features, alpha=self.har_alpha).fit(data, rows, y)
        # GARCH는 학습 구간(첫 학습 기준일 ~ 학습 행의 마지막 목표일)의 수익률로만 추정한다.
        # 목표일 열이 없으면 마지막 학습 기준일까지. 다른 후보와 같은 학습 창을 쓴다(노트북 27 사전 등록)
        dates = pd.to_datetime(data[self.target_date_col]).iloc[rows] if self.target_date_col else data.index[rows]
        window = (data.index >= data.index[rows].min()) & (data.index <= dates.max())
        known = data.loc[window, "ret"].dropna()
        self.ret_mean_ = float(known.mean())
        scaled = (known.to_numpy() - self.ret_mean_) * 100  # % 단위로 바꿔 최적화를 안정시킨다
        self.start_var_ = float(scaled.var())
        self.garch_ = garch11_fit(scaled)
        return self

    def _garch_log_vol(self, data, rows):
        r = data["ret"].dropna()
        s2 = garch11_variance((r.to_numpy() - self.ret_mean_) * 100, *self.garch_, start_var=self.start_var_)
        next_var = pd.Series(s2[1:], index=r.index).reindex(data.index).ffill().to_numpy()[rows]
        mean_var = garch11_mean_variance(next_var, *self.garch_, horizon=self.horizon)
        return np.log(np.sqrt(mean_var) / 100)

    def predict(self, data, rows):
        ewma = np.log(np.sqrt(ewma_variance(data["ret"], self.lam).to_numpy()[rows]))
        garch = self._garch_log_vol(data, rows)
        har = self.har_.predict(data, rows)
        return pd.DataFrame({
            "naive": data[self.naive_col].to_numpy(float)[rows],
            "mean": np.full(len(rows), self.mean_),
            "ewma": ewma,
            "garch": garch,
            "har": har,
            "harx": self.harx_.predict(data, rows),
            "combo": (ewma + garch + har) / 3,
        }, index=data.index[rows])


WIDTHS = ("har", "garch", "blend")  # 분포 폭 σ(x)의 후보(노트북 28)


class WidthDistributionModel(HorizonDistributionModel):
    """폭 σ(x)만 바꿀 수 있는 지평 분포 모델(노트북 28). 중심 μ와 모양 Z를 만드는 법은 부모와 같다.

    'har'는 HAR 3피처의 DistributionModel(현행), 'garch'는 GARCH(1,1)의 앞으로 h일 평균 분산으로 낸
    h일 수익률 표준편차 √(h·σ̄²), 'blend'는 둘의 기하평균이다. GARCH는 data["ret"]를 기준일까지 걸러 쓴다.
    노트북 28에서 채택 규칙을 통과하지 못해 동결 번들은 쓰지 않는다.
    """

    def __init__(self, mean_model, horizon: int, description: str | None = None, width: str = "har"):
        if width not in WIDTHS:
            raise ValueError(f"알 수 없는 폭: {width!r}")
        super().__init__(mean_model, horizon, description)
        self.width = width

    def fit(self, data, rows, y):
        self._fit_garch(data, np.asarray(rows, dtype=int))  # 부모의 fit이 끝에서 distribution을 부르므로 먼저 추정한다
        return super().fit(data, rows, y)

    def _fit_garch(self, data, rows):
        """학습 구간(첫 학습 기준일 ~ 학습 행의 마지막 목표일)의 보정 수익률로 GARCH(1,1)를 추정한다."""
        last = pd.to_datetime(data[f"target_date_{self.horizon}"]).iloc[rows].max()
        known = data.loc[(data.index >= data.index[rows].min()) & (data.index <= last), "ret"].dropna()
        self.ret_mean_ = float(known.mean())
        scaled = (known.to_numpy() - self.ret_mean_) * 100  # % 단위로 바꿔 최적화를 안정시킨다
        self.start_var_ = float(scaled.var())
        self.garch_ = garch11_fit(scaled)

    def _garch_sigma(self, data, rows) -> np.ndarray:
        """기준일까지의 수익률로 낸 h일 로그수익률의 표준편차 √(h × 앞으로 h일 평균 분산)."""
        r = data["ret"].dropna()
        s2 = garch11_variance((r.to_numpy() - self.ret_mean_) * 100, *self.garch_, start_var=self.start_var_)
        next_var = pd.Series(s2[1:], index=r.index).reindex(data.index).ffill().to_numpy()[rows]
        return np.sqrt(self.horizon * garch11_mean_variance(next_var, *self.garch_, horizon=self.horizon)) / 100

    def distribution(self, data, rows) -> tuple[np.ndarray, np.ndarray]:
        mu, sigma = super().distribution(data, rows)
        if self.width != "har":
            sigma_garch = self._garch_sigma(data, rows)
            sigma = sigma_garch if self.width == "garch" else np.sqrt(sigma * sigma_garch)
        return mu, sigma


class WidthComparison:
    """노트북 28: 중심 μ와 모양 Z를 만드는 법은 같고 폭 σ만 다른 분포 모델 셋(WIDTHS)을 같은 행에서 비교한다.

    HAR·GARCH 폭을 모두 가진 'blend' 모델을 한 번 학습하고 width만 바꿔 쓰므로 세 후보의 중심 μ는 같다.
    모양 Z는 후보마다 학습 구간 안의 연도별 표본 밖 잔차(학습 시작 min_history_years년 뒤부터)로 보정한다.
    predict는 후보마다 80% 범위의 끝과 행별 CRPS를 낸다. data의 타깃 열은 CRPS를 계산할 때만 읽는다.
    """
    name = "WidthComparison"

    def __init__(self, mean_model, horizon: int, target_date_col: str | None = None, min_history_years: int = 3):
        self.mean_model = _build_model_spec(mean_model)
        self.horizon, self.min_history_years = int(horizon), int(min_history_years)
        self.target_date_col = target_date_col or f"target_date_{self.horizon}"
        self.features = list(dict.fromkeys(list(self.mean_model.features) + list(HAR_FEATURES)))

    def _blend(self, data, rows, y):
        return WidthDistributionModel(copy.deepcopy(self.mean_model), self.horizon, width="blend").fit(data, rows, y)

    def fit(self, data, rows, y):
        rows, y = np.asarray(rows, dtype=int), np.asarray(y, dtype=float)
        base = self._blend(data, rows, y)
        start = int(data.index[rows].year.min()) + self.min_history_years
        inner = [(self._blend(data, rows[tr], y[tr]), rows[va], y[va])
                 for tr, va in _expanding_oos_splits(data, rows, self.target_date_col, start)]
        self.models_ = {}
        for width in WIDTHS:
            residuals = []
            for model, va_rows, va_y in inner:
                model.width = width
                residuals.append(model.residuals(data, va_rows, va_y))
            chosen = copy.copy(base)  # 학습한 중심·HAR·GARCH는 공유하고 폭과 모양만 다르게 둔다
            chosen.width = width
            if residuals:
                chosen.calibrate(np.concatenate(residuals))
            self.models_[width] = chosen
        return self

    def predict(self, data, rows):
        rows = np.asarray(rows, dtype=int)
        y = data[f"y_{self.horizon}"].to_numpy(float)[rows]
        out = {}
        for width, model in self.models_.items():
            q = model.quantiles(data, rows)
            out[f"low_{width}"], out[f"high_{width}"] = q[:, 0], q[:, 2]
            out[f"crps_{width}"] = model.crps(data, rows, y)
        return pd.DataFrame(out, index=data.index[rows])


class RefreshComparison:
    """노트북 29: 같은 지평 분포 모델을 '고정'(fixed_end까지 한 번 학습)과 '갱신'(주어진 학습 행 전부)으로 학습해 비교한다.

    walk_forward·open_period가 해마다 넘기는 학습 행 가운데 목표일이 fixed_end 이하인 행만 고정에 쓴다.
    두 방식 모두 fit_oos_calibrated로 학습 자료 안의 연도별 표본 밖 잔차를 모양 Z로 쓴다. 잔차를 쌓기 시작하는
    해는 oos_start_year이고, 없으면 학습 시작 min_history_years년 뒤다. 동결 번들(노트북 22)과 같은 Z를 쓰려면
    oos_start_year=2012로 둔다. predict는 방식마다 80% 범위의 끝과 행별 CRPS를 낸다. 타깃 열은 CRPS를 계산할 때만 읽는다.
    """
    name = "RefreshComparison"
    METHODS = ("fixed", "updated")

    def __init__(self, mean_model, horizon: int, fixed_end: str, min_history_years: int = 3,
                 oos_start_year: int | None = None):
        self.mean_model = _build_model_spec(mean_model)
        self.horizon, self.fixed_end, self.min_history_years = int(horizon), str(fixed_end), int(min_history_years)
        self.oos_start_year = oos_start_year
        self.features = list(dict.fromkeys(list(self.mean_model.features) + list(HAR_FEATURES)))

    def _fit(self, data, rows, y):
        start = self.oos_start_year or int(data.index[rows].year.min()) + self.min_history_years
        return HorizonDistributionModel(copy.deepcopy(self.mean_model), self.horizon).fit_oos_calibrated(
            data, rows, y, target_date_col=f"target_date_{self.horizon}", start_year=start)

    def fit(self, data, rows, y):
        rows, y = np.asarray(rows, dtype=int), np.asarray(y, dtype=float)
        tdate = pd.to_datetime(data[f"target_date_{self.horizon}"]).to_numpy()[rows]
        keep = tdate <= np.datetime64(pd.Timestamp(self.fixed_end))
        if not keep.any():
            raise ValueError(f"목표일이 {self.fixed_end} 이하인 학습 행이 없다")
        self.models_ = {"fixed": self._fit(data, rows[keep], y[keep]), "updated": self._fit(data, rows, y)}
        return self

    def predict(self, data, rows):
        rows = np.asarray(rows, dtype=int)
        y = data[f"y_{self.horizon}"].to_numpy(float)[rows]
        out = {}
        for method, model in self.models_.items():
            q = model.quantiles(data, rows)
            out[f"low_{method}"], out[f"high_{method}"] = q[:, 0], q[:, 2]
            out[f"crps_{method}"] = model.crps(data, rows, y)
        return pd.DataFrame(out, index=data.index[rows])


ONLINE_WINDOW, ONLINE_MINIMUM = 504, 252  # 온라인 보정에 쓰는 확정 잔차 수(약 2년)와 최소 수(약 1년), 노트북 30


class OnlineDistributionModel(HorizonDistributionModel):
    """기준일까지 확정된 표본 밖 잔차로 모양 Z를 기준일마다 다시 맞추는 지평 분포 모델(노트북 30).

    표본 밖 = 목표일이 train_end 뒤라 학습에 쓰지 않은 행. 기준일 t에는 목표일이 t 이하인 행의 표준화 잔차
    (y − μ)/σ 가운데 목표일이 가장 늦은 window개로 모양을 만들고, minimum개보다 적으면 학습 때의 모양을 쓴다.
    노트북 30에서 채택 규칙을 통과하지 못해 동결 번들은 쓰지 않는다.
    """

    @classmethod
    def from_fitted(cls, model: HorizonDistributionModel, train_end, window: int = ONLINE_WINDOW,
                    minimum: int = ONLINE_MINIMUM):
        online = cls.__new__(cls)
        online.__dict__.update(model.__dict__)  # 학습한 중심·폭·모양을 그대로 쓴다
        online.train_end_, online.window_, online.minimum_ = pd.Timestamp(train_end), int(window), int(minimum)
        return online

    def _shapes(self, data, rows) -> list:
        tdate = pd.to_datetime(data[f"target_date_{self.horizon}"])
        y = data[f"y_{self.horizon}"]
        out_of_sample = (tdate > self.train_end_) & y.notna() & data[self.features].notna().all(axis=1)
        known = np.flatnonzero(out_of_sample.to_numpy())
        known = known[np.argsort(tdate.to_numpy()[known], kind="stable")]
        resid = self.residuals(data, known, y.to_numpy(float)[known]) if len(known) else np.empty(0)
        known_dates = tdate.to_numpy()[known]
        shapes = []
        for r in np.asarray(rows, dtype=int):
            k = np.searchsorted(known_dates, data.index[r].to_datetime64(), side="right")  # 기준일까지 확정된 잔차 수
            pool = resid[max(0, k - self.window_):k]
            shapes.append(self.shape_ if len(pool) < self.minimum_ else np.sort(pool - np.median(pool)))
        return shapes

    def quantiles(self, data, rows, levels=LEVELS) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        z = np.array([np.quantile(shape, levels) for shape in self._shapes(data, rows)]).reshape(len(mu), -1)
        return mu[:, None] + sigma[:, None] * z

    def spread(self, data, rows) -> np.ndarray:
        return self.distribution(data, rows)[1] * np.array([np.std(shape) for shape in self._shapes(data, rows)])

    def prob_up(self, data, rows) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        return np.array([1 - np.searchsorted(shape, -m / s, side="right") / len(shape)
                         for shape, m, s in zip(self._shapes(data, rows), mu, sigma)])

    def crps(self, data, rows, y) -> np.ndarray:
        mu, sigma = self.distribution(data, rows)
        return np.array([float(crps_from_shape(m, s, shape, v))
                         for shape, m, s, v in zip(self._shapes(data, rows), mu, sigma, np.asarray(y, dtype=float))])


class OnlineCalibrationComparison:
    """노트북 30: fixed_end까지 한 번 학습한 지평 분포 모델의 동결 Z와 온라인 Z를 같은 행에서 비교한다.

    학습은 RefreshComparison의 '고정'과 같다(목표일이 fixed_end 이하인 학습 행, oos_start_year(없으면 학습 시작
    min_history_years년 뒤)부터의 연도별 표본 밖 잔차로 모양 Z). 동결 번들과 같은 Z는 oos_start_year=2012다. 온라인은 같은 학습 모델에 HorizonDistributionModel.enable_online만 켠 것이다.
    predict는 방식마다 80% 범위의 끝과 행별 CRPS를 낸다. 타깃 열은 CRPS와 확정 잔차를 계산할 때만 읽는다.
    """
    name = "OnlineCalibrationComparison"
    METHODS = ("frozen", "online")

    def __init__(self, mean_model, horizon: int, fixed_end: str, min_history_years: int = 3,
                 oos_start_year: int | None = None):
        self.mean_model = _build_model_spec(mean_model)
        self.horizon, self.fixed_end, self.min_history_years = int(horizon), str(fixed_end), int(min_history_years)
        self.oos_start_year = oos_start_year
        self.features = list(dict.fromkeys(list(self.mean_model.features) + list(HAR_FEATURES)))

    def fit(self, data, rows, y):
        rows, y = np.asarray(rows, dtype=int), np.asarray(y, dtype=float)
        tdate = pd.to_datetime(data[f"target_date_{self.horizon}"]).to_numpy()[rows]
        keep = tdate <= np.datetime64(pd.Timestamp(self.fixed_end))
        if not keep.any():
            raise ValueError(f"목표일이 {self.fixed_end} 이하인 학습 행이 없다")
        start = self.oos_start_year or int(data.index[rows[keep]].year.min()) + self.min_history_years
        frozen = HorizonDistributionModel(copy.deepcopy(self.mean_model), self.horizon).fit_oos_calibrated(
            data, rows[keep], y[keep], target_date_col=f"target_date_{self.horizon}", start_year=start)
        self.models_ = {"frozen": frozen, "online": OnlineDistributionModel.from_fitted(frozen, self.fixed_end)}
        return self

    def predict(self, data, rows):
        rows = np.asarray(rows, dtype=int)
        y = data[f"y_{self.horizon}"].to_numpy(float)[rows]
        out = {}
        for method, model in self.models_.items():
            q = model.quantiles(data, rows)
            out[f"low_{method}"], out[f"high_{method}"] = q[:, 0], q[:, 2]
            out[f"crps_{method}"] = model.crps(data, rows, y)
        return pd.DataFrame(out, index=data.index[rows])


RESEARCH_MODELS = {
    "RandomForestModel": RandomForestModel,
    "RandomForestClassifierModel": RandomForestClassifierModel,
    "LightGBMModel": LightGBMModel,
    "LightGBMClassifier": LightGBMClassifier,
    "CatBoostModel": CatBoostModel,
    "CatBoostClassifierModel": CatBoostClassifierModel,
    "LogisticModel": LogisticModel,
    "ZeroInterceptRidgeModel": ZeroInterceptRidgeModel,
    "ElasticNetModel": ElasticNetModel,
    "HuberLinearModel": HuberLinearModel,
    "CompactDLinearModel": CompactDLinearModel,
    "PyTorchDLinearModel": PyTorchDLinearModel,
    "PyTorchTemporalCNNModel": PyTorchTemporalCNNModel,
    "PyTorchITransformerModel": PyTorchITransformerModel,
    "NeuralCRPSVolatilityModel": NeuralCRPSVolatilityModel,
    "NeuralQuantileRangeModel": NeuralQuantileRangeModel,
    "PLSModel": PLSModel,
    "TargetScaledModel": TargetScaledModel,
    "OverlapThinnedBaggingModel": OverlapThinnedBaggingModel,
    "RollingWindowModel": RollingWindowModel,
    "ForecastCombinationModel": ForecastCombinationModel,
    "CausalFeatureSelectorModel": CausalFeatureSelectorModel,
    "CalibratedClassifierModel": CalibratedClassifierModel,
    "HorizonDistributionModel": HorizonDistributionModel,
    "DistributionEvalModel": DistributionEvalModel,
}
