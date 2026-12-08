"""예측 모델과 artifact 저장.

모든 모델은 같은 방식으로 쓴다.

    model.fit(data, rows, y)     # data: build_dataset() 결과, rows: 학습 행 번호, y: 타깃
    model.predict(data, rows)    # → 로그수익률 예측

창 입력 모델(DLinear)은 각 행 직전 LOOKBACK 거래일을 함께 본다. LSTM은 torch가 필요해
서비스 패키지에 넣지 않고 노트북(03)에서만 정의한다.
"""
import copy
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.special import ndtr
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .evaluate import LOOKBACK, crps_normal
from .targets import three_class


class Naive:
    """가격이 그대로라고 예측한다(수익률 0). 모든 모델이 넘어야 하는 기준선."""
    name = "Naive"

    def __init__(self, features=()):
        self.features = list(features)

    def fit(self, data, rows, y):
        return self

    def predict(self, data, rows):
        return np.zeros(len(rows))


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


HAR_FEATURES = ["log_vol_5", "log_vol_20", "log_vol_60"]  # 04의 HAR 입력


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


def buy_signal(prob_up, threshold: float | None) -> np.ndarray:
    """상승 확률 ≥ threshold면 'buy'(지금 구매), ≤ 1−threshold면 'wait'(미루기), 그 사이는 'hold'(보류).

    threshold가 None이면 근거 있는 기준을 찾지 못했다는 뜻이라 늘 'hold'다(노트북 07).
    """
    prob_up = np.asarray(prob_up, float)
    if threshold is None:
        return np.full(prob_up.shape, "hold")
    return np.where(prob_up >= threshold, "buy", np.where(prob_up <= 1 - threshold, "wait", "hold"))


Z80 = 1.2815515655446004  # 표준정규 90% 분위수. 양쪽 10%씩 뺀 80% 범위


def price_range(close, log_vol, horizon: int, multiplier: float, center=0.0):
    """h거래일 뒤 가격의 80% 범위: close · exp(r̂ ± 1.28 · k · σ · √h).

    σ는 예측한 일간 변동성(exp(log_vol)), r̂(center)은 예측 로그수익률이다. 범위는 예측 가격을 가운데에 둔다.
    """
    half = Z80 * multiplier * np.exp(np.asarray(log_vol, float)) * np.sqrt(horizon)
    center = np.asarray(center, float)
    close = np.asarray(close, float)
    return close * np.exp(center - half), close * np.exp(center + half)


LEVELS = (0.1, 0.5, 0.9)  # 80% 범위의 아래 끝, 가운데, 위 끝
CLIP = 5.0  # 표준화한 입력의 한계. 오류 시세나 처음 보는 값 하나가 지수식 폭을 터뜨리지 않게 한다


class DistributionModel:
    """h거래일 뒤 로그수익률의 분포 y = μ(x) + σ(x)·Z(노트북 07). 범위·상승 확률·신호가 모두 이 분포에서 나온다.

    - 중심 μ(x) = w·x: 분포가 현재가 위에 놓이는지 아래에 놓이는지(방향). 절편이 없어 피처가 학습 구간
      평균이면 현재가 유지다. 07 v1에서 절편(과거 평균 추세)이 오차를 키웠다.
    - 폭 log σ(x) = b + u·HAR + v·x: 변동폭. HAR(log_vol_5/20/60)은 04에서 기준선을 넘은 변동성 입력이다.
    - 모양 Z: 표준화 잔차 (y − μ)/σ의 실제 분포에서 중앙값을 0으로 맞춘 것. 서리 급등 같은 꼬리와 비대칭만
      담고 방향은 담지 않는다. fit은 학습 행 잔차로 두고, calibrate로 표본 밖 잔차로 바꾼다.

    μ와 σ는 정규분포 CRPS의 합 하나를 최소화해 함께 맞춘다. 폭의 절편과 HAR 계수에는 벌점이 없고 피처
    계수 w·v에는 L2 벌점(alpha_mean, alpha_scale)을 준다. 벌점이 아주 크면 μ는 0, σ는 HAR만 남는다.
    피처는 학습 행으로 표준화해 ±CLIP에서 자르고, 타깃은 학습 행의 표준편차로 나눠 벌점의 크기가 지평과
    무관하게 한다. 학습·평가 행은 피처가 모두 있다. 서빙 때 공개가 늦어 빠진 피처는 학습 구간 평균
    (표준화 값 0)으로 보고, 파이프라인이 결측을 경고한다.
    """
    name = "분포"

    def __init__(self, mean_features=(), scale_features=(), har: bool = True,
                 alpha_mean: float = 1000.0, alpha_scale: float = 1000.0):
        self.mean_features, self.scale_features = list(mean_features), list(scale_features)
        self.har, self.alpha_mean, self.alpha_scale = har, alpha_mean, alpha_scale
        self.har_features = HAR_FEATURES if har else []
        self.features = list(dict.fromkeys(self.mean_features + self.scale_features + self.har_features))

    def _x(self, data, rows):
        x = np.clip((data[self.features].to_numpy(float)[rows] - self.center_) / self.spread_, -CLIP, CLIP)
        return np.nan_to_num(x, nan=0.0)

    def _split(self, theta):
        m, k = len(self.mean_features), len(self.har_features)
        return theta[:m], theta[m], theta[m + 1:m + 1 + k], theta[m + 1 + k:]

    def _heads(self, x, theta):
        """표준화한 단위의 μ와 log σ."""
        w, b, u, v = self._split(theta)
        return x[:, self.mean_] @ w, b + x[:, self.har_] @ u + x[:, self.scale_] @ v

    def _objective(self, theta, x, y):
        mu, eta = self._heads(x, theta)
        sigma = np.exp(eta)
        z = (y - mu) / sigma
        cdf, pdf = ndtr(z), np.exp(-z ** 2 / 2) / np.sqrt(2 * np.pi)
        d_mu, d_eta = 1 - 2 * cdf, sigma * (2 * pdf - 1 / np.sqrt(np.pi))  # CRPS의 μ, log σ 미분
        w, _, _, v = self._split(theta)
        loss = crps_normal(y, mu, sigma).sum() + self.alpha_mean * w @ w + self.alpha_scale * v @ v
        grad = np.concatenate([x[:, self.mean_].T @ d_mu + 2 * self.alpha_mean * w, [d_eta.sum()],
                               x[:, self.har_].T @ d_eta, x[:, self.scale_].T @ d_eta + 2 * self.alpha_scale * v])
        return loss, grad

    def fit(self, data, rows, y):
        from scipy.optimize import minimize

        raw = data[self.features].to_numpy(float)[rows]
        self.center_, spread = raw.mean(axis=0), raw.std(axis=0)
        self.spread_ = np.where(spread > 0, spread, 1.0)  # 학습 행에서 늘 같은 값(수집 전 뉴스 0)은 영향이 없다
        column = {name: i for i, name in enumerate(self.features)}
        self.mean_, self.har_, self.scale_ = (np.array([column[name] for name in names], dtype=int)
                                              for names in (self.mean_features, self.har_features, self.scale_features))
        y = np.asarray(y, float)
        self.y_scale_ = float(np.std(y))
        x, target = self._x(data, rows), y / self.y_scale_
        start = np.zeros(1 + len(self.mean_) + len(self.har_) + len(self.scale_))
        result = minimize(self._objective, start, args=(x, target), jac=True, method="L-BFGS-B",
                          options={"maxiter": 5000})
        if not result.success:
            raise RuntimeError(f"분포 모델 학습이 수렴하지 않음: {result.message}")
        self.theta_ = result.x
        return self.calibrate(self.residuals(data, rows, y))

    def residuals(self, data, rows, y) -> np.ndarray:
        """표준화 잔차 (y − μ)/σ. 학습에 쓰지 않은 행으로 계산하면 calibrate에 넣을 표본 밖 잔차다."""
        mu, sigma = self.distribution(data, rows)
        return (np.asarray(y, float) - mu) / sigma

    def calibrate(self, residuals):
        """모양 Z를 주어진 표준화 잔차로 바꾼다. 중앙값을 0으로 맞춰 꼬리·비대칭만 남긴다."""
        residuals = np.asarray(residuals, float)
        self.shape_ = np.sort(residuals - np.median(residuals))
        m = len(self.shape_)
        self.half_spread_ = float(np.sum((2 * np.arange(1, m + 1) - m - 1) * self.shape_) / m ** 2)  # E|Z − Z'| / 2
        return self

    def distribution(self, data, rows) -> tuple[np.ndarray, np.ndarray]:
        """기준일마다 로그수익률 단위의 (μ, σ)."""
        mu, eta = self._heads(self._x(data, rows), self.theta_)
        return self.y_scale_ * mu, self.y_scale_ * np.exp(eta)

    def quantiles(self, data, rows, levels=LEVELS) -> np.ndarray:
        """(행, 분위) 로그수익률 분위수. 기본은 80% 범위의 아래 끝·가운데·위 끝."""
        mu, sigma = self.distribution(data, rows)
        return mu[:, None] + sigma[:, None] * np.quantile(self.shape_, levels)[None, :]

    def spread(self, data, rows) -> np.ndarray:
        """예측 분포의 표준편차(로그수익률 단위) = σ × 모양의 표준편차."""
        return self.distribution(data, rows)[1] * float(np.std(self.shape_))

    def prob_up(self, data, rows) -> np.ndarray:
        """분포 가운데 현재가보다 위(로그수익률 > 0)에 있는 비율."""
        mu, sigma = self.distribution(data, rows)
        return 1 - np.searchsorted(self.shape_, -mu / sigma, side="right") / len(self.shape_)

    def predict(self, data, rows):
        """분포의 가운데(중앙값) 로그수익률. 맞히려는 값이 아니라 범위의 중심이다."""
        return self.quantiles(data, rows, [0.5])[:, 0]

    def crps(self, data, rows, y) -> np.ndarray:
        """행마다 CRPS(예측 분포, 실제) = E|X − y| − E|X − X'|/2. 낮을수록 좋다."""
        mu, sigma = self.distribution(data, rows)
        u = (np.asarray(y, float) - mu) / sigma
        m, cum = len(self.shape_), np.concatenate([[0.0], np.cumsum(self.shape_)])
        k = np.searchsorted(self.shape_, u, side="right")  # u 이하인 잔차 수
        mean_abs = (k * u - cum[k] + (cum[-1] - cum[k]) - (m - k) * u) / m
        return sigma * (mean_abs - self.half_spread_)

    def coefficients(self) -> dict:
        """표준화한 피처 1단위가 μ(타깃 표준편차 단위)와 log σ를 얼마나 움직이는지."""
        w, _, u, v = self._split(self.theta_)
        return {"mean": dict(zip(self.mean_features, w.tolist())),
                "scale": dict(zip(self.har_features + self.scale_features, np.concatenate([u, v]).tolist()))}

    def describe(self) -> str:
        return (f"분포 모델 (중심: 피처 {len(self.mean_features)}개, L2 α={self.alpha_mean:g} / "
                f"폭: {'HAR + ' if self.har else ''}피처 {len(self.scale_features)}개, L2 α={self.alpha_scale:g} / CRPS 학습)")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json_safe(value):
    """NaN·무한대를 null로 바꾼다. PostgreSQL jsonb와 브라우저의 JSON.parse는 NaN을 받지 않는다."""
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def save_bundle(directory: Path, models: dict[int, object], metadata: dict) -> None:
    """지평별 모델(h5.joblib …)과 metadata.json을 저장한다. 파일 해시도 함께 적는다.

    신호를 내지 않는 지평의 신호 적중률처럼 정의되지 않는 값(NaN)은 null로 쓴다.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    files = {}
    for horizon, model in models.items():
        path = directory / f"h{horizon}.joblib"
        joblib.dump(model, path)
        files[path.name] = _sha256(path)
    document = _json_safe({**metadata, "files": files})
    text = json.dumps(document, indent=2, ensure_ascii=False, default=str, allow_nan=False)
    (directory / "metadata.json").write_text(text + "\n", encoding="utf-8")


def load_bundle(directory: Path) -> tuple[dict[int, object], dict]:
    """저장한 모델을 읽는다. 해시가 다르면(파일이 바뀌었으면) 읽지 않는다."""
    directory = Path(directory)
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    models = {}
    for name, digest in metadata["files"].items():
        path = directory / name
        if _sha256(path) != digest:
            raise ValueError(f"모델 파일 해시가 metadata와 다릅니다: {name}")
        models[int(name.removeprefix("h").removesuffix(".joblib"))] = joblib.load(path)
    return models, metadata


# --- 20·60·120거래일 재편 및 연구용 모델 (Run 6+) ---


def _fit_scaler(raw: np.ndarray, clip: float | None = CLIP) -> tuple[np.ndarray, np.ndarray]:
    """학습 행 입력의 열별 평균·표준편차를 구한다. 상수·전부 결측 열은 표준편차 1로 둔다."""
    with np.errstate(invalid="ignore"):
        center = np.nanmean(raw, axis=0)
        spread = np.nanstd(raw, axis=0)
    center = np.where(np.isfinite(center), center, 0.0)
    spread = np.where(np.isfinite(spread) & (spread > 0), spread, 1.0)
    return center, spread


def _transform_scaled(raw: np.ndarray, center: np.ndarray, spread: np.ndarray,
                      clip: float | None = CLIP) -> np.ndarray:
    """표준화 후 ±clip에서 자르고, 남은 결측은 학습 평균(0)으로 채운다."""
    scaled = (raw - center) / spread
    if clip is not None:
        scaled = np.clip(scaled, -clip, clip)
    return np.nan_to_num(scaled, nan=0.0)


def _make_windows(values: np.ndarray, rows: np.ndarray, lookback: int) -> np.ndarray:
    """(len(rows), lookback, n_features) 창 배열. 앞쪽 창이 짧으면 0으로 채운다."""
    n_feat = values.shape[1]
    windows = np.zeros((len(rows), lookback, n_feat), dtype=float)
    for i, row in enumerate(rows):
        start = max(0, int(row) - lookback + 1)
        chunk = values[start:int(row) + 1]
        windows[i, lookback - len(chunk):] = chunk
    return windows


def _inner_year_folds(data: pd.DataFrame, rows: np.ndarray,
                      target_date_col: str | None = None, horizon: int | None = None) -> list[tuple[np.ndarray, np.ndarray]]:
    """학습 행 rows 안에서만 누수 없이 나누는 안쪽 연도별(또는 시간순) expanding fold.

    돌려주는 각 튜플은 rows 배열 내부의 인덱스 (train_pos, val_pos)다.
    """
    rows = np.asarray(rows, dtype=int)
    if len(rows) < 30:
        return []
    td_col = target_date_col or (f"target_date_{horizon}" if horizon is not None else None)
    has_td = td_col is not None and td_col in data.columns
    if isinstance(data.index, pd.DatetimeIndex):
        origin = data.index[rows]
        years = np.sort(origin.year.unique())
        if len(years) >= 4:
            tdate = pd.to_datetime(data[td_col]).to_numpy()[rows] if has_td else None
            min_hist = 3 if len(years) >= 5 else 2
            start_yr = int(years[max(min_hist, len(years) // 3)])
            folds = []
            for yr in years:
                if yr < start_yr:
                    continue
                tr_mask = origin.year < yr
                if tdate is not None:
                    tr_mask &= tdate <= np.datetime64(f"{yr - 1}-12-31")
                te_mask = origin.year == yr
                if tr_mask.sum() >= 20 and te_mask.sum() >= 5:
                    folds.append((np.flatnonzero(tr_mask), np.flatnonzero(te_mask)))
            if folds:
                return folds

    order = np.argsort(rows)
    n = len(order)
    gap = int(horizon) if horizon is not None else 0
    cuts = [n // 3, (2 * n) // 3, n]
    folds = []
    for k in range(2):
        tr_end = max(0, cuts[k] - gap)
        if tr_end >= 20 and (cuts[k + 1] - cuts[k]) >= 5:
            folds.append((order[:tr_end], order[cuts[k]:cuts[k + 1]]))
    return folds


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


class CatBoostModel:
    """CatBoost 회귀. catboost는 fit() 안에서만 지연 import해 서빙·기본 의존성을 건드리지 않는다."""
    name = "CatBoost"

    def __init__(self, features, iterations: int = 300, learning_rate: float = 0.03,
                 depth: int = 4, l2_leaf_reg: float = 25.0, loss_function: str = "RMSE", seed: int = 42):
        self.features = list(features)
        self.params = dict(iterations=iterations, learning_rate=learning_rate, depth=depth,
                           l2_leaf_reg=l2_leaf_reg, loss_function=loss_function,
                           random_seed=seed, thread_count=1, verbose=0, allow_writing_files=False)

    def _x(self, data, rows):
        return data[self.features].to_numpy(float)[rows]

    def fit(self, data, rows, y):
        from catboost import CatBoostRegressor

        self.model_ = CatBoostRegressor(**self.params).fit(self._x(data, rows), y)
        self.feature_importances_ = np.asarray(self.model_.get_feature_importance(), dtype=float)
        return self

    def predict(self, data, rows):
        return np.asarray(self.model_.predict(self._x(data, rows)), dtype=float)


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


class TargetScaledModel:
    """타깃을 σ_t로 정규화하고 극단 수익률을 윈저라이징해 학습한 뒤 안쪽 OOS 축소 λ를 곱한다."""

    def __init__(self, base_model, sigma_col: str = "sigma", horizon: int = 20,
                 winsor_q: float = 0.02, inner_shrink: bool = True,
                 center_target: bool = False, target_date_col: str | None = None):
        base_model = _build_model_spec(base_model)
        self.base_model = base_model
        self.sigma_col = sigma_col
        self.horizon = horizon
        self.winsor_q = winsor_q
        self.inner_shrink = inner_shrink
        self.center_target = center_target
        self.target_date_col = target_date_col
        self.name = f"TargetScaled({getattr(base_model, 'name', type(base_model).__name__)})"
        self.features = list(dict.fromkeys(list(base_model.features) + [sigma_col]))

    def _sigma(self, data, rows, fallback: float | None = None) -> np.ndarray:
        raw = data[self.sigma_col].to_numpy(float)[rows]
        fill = fallback if fallback is not None else self.sigma_fallback_
        return np.maximum(np.where(np.isfinite(raw) & (raw > 0), raw, fill), 1e-6)

    def _winsorized_z(self, y: np.ndarray, sigma: np.ndarray) -> np.ndarray:
        z = y / sigma
        if 0.0 < self.winsor_q < 0.5 and len(z) >= 10:
            low, high = np.quantile(z, [self.winsor_q, 1.0 - self.winsor_q])
            z = np.clip(z, low, high)
        if self.center_target and len(z) > 0:
            z = z - float(np.mean(z))
        return z

    def fit(self, data, rows, y):
        from .evaluate import shrink_weight

        rows = np.asarray(rows, dtype=int)
        y = np.asarray(y, dtype=float)
        raw_sig = data[self.sigma_col].to_numpy(float)[rows]
        valid_sig = raw_sig[np.isfinite(raw_sig) & (raw_sig > 0)]
        self.sigma_fallback_ = float(np.median(valid_sig)) if len(valid_sig) else 0.02
        sigma = self._sigma(data, rows, self.sigma_fallback_)

        self.shrink_ = 1.0
        if self.inner_shrink:
            inner_preds, inner_true = [], []
            for tr_pos, te_pos in _inner_year_folds(data, rows, self.target_date_col, self.horizon):
                z_tr = self._winsorized_z(y[tr_pos], sigma[tr_pos])
                inner_model = copy.deepcopy(self.base_model).fit(data, rows[tr_pos], z_tr)
                inner_preds.append(inner_model.predict(data, rows[te_pos]) * sigma[te_pos])
                inner_true.append(y[te_pos])
            if inner_true:
                self.shrink_ = shrink_weight(np.concatenate(inner_true), np.concatenate(inner_preds))

        z_full = self._winsorized_z(y, sigma)
        self.model_ = copy.deepcopy(self.base_model).fit(data, rows, z_full)
        return self

    def predict(self, data, rows):
        return self.shrink_ * self.model_.predict(data, rows) * self._sigma(data, rows)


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


class ForecastCombinationModel:
    """단변량 예측 결합(Rapach-Strauss-Zhou 2010) + 경제적 부호 제약(Campbell-Thompson 2008).

    피처마다 절편 없는 단변량 Ridge 기울기를 구한 뒤, 사전 부호 제약·안쪽 R² 필터링을 거쳐
    trimmed_mean / median / mean / inv_mse 방식으로 결합한다.
    """
    name = "ForecastCombination"

    def __init__(self, features, horizon: int = 20, method: str = "trimmed_mean",
                 sign_priors: dict[str, int] | None = None, inner_filter: bool = False,
                 inner_shrink: bool = False, alpha: float = 100.0, clip: float = CLIP,
                 trim: float = 0.1, target_date_col: str | None = None):
        self.features = list(features)
        self.horizon = horizon
        self.method = method
        self.sign_priors = dict(sign_priors) if sign_priors else {}
        self.inner_filter = inner_filter
        self.inner_shrink = inner_shrink
        self.alpha = alpha
        self.clip = clip
        self.trim = trim
        self.target_date_col = target_date_col

    def _fit_betas(self, x_scaled: np.ndarray, y: np.ndarray) -> np.ndarray:
        denom = np.sum(x_scaled ** 2, axis=0) + self.alpha
        betas = np.sum(x_scaled * y[:, None], axis=0) / denom
        for j, feat in enumerate(self.features):
            prior = self.sign_priors.get(feat)
            if prior is not None:
                if (prior > 0 and betas[j] < 0) or (prior < 0 and betas[j] > 0):
                    betas[j] = 0.0
        return betas

    def _combine(self, preds_mat: np.ndarray, active_mask: np.ndarray, inv_weights: np.ndarray | None) -> np.ndarray:
        from scipy.stats import trim_mean

        if not np.any(active_mask):
            return np.zeros(len(preds_mat), dtype=float)
        if self.method == "inv_mse" and inv_weights is not None:
            return preds_mat @ inv_weights
        sub = preds_mat[:, active_mask]
        if self.method == "median":
            return np.median(sub, axis=1)
        if self.method == "trimmed_mean" and sub.shape[1] >= 3:
            return trim_mean(sub, proportiontocut=self.trim, axis=1)
        return np.mean(sub, axis=1)

    def fit(self, data, rows, y):
        from .evaluate import shrink_weight

        rows = np.asarray(rows, dtype=int)
        y = np.asarray(y, dtype=float)
        raw = data[self.features].to_numpy(float)

        n_feat = len(self.features)
        self.active_mask_ = np.ones(n_feat, dtype=bool)
        self.inv_weights_ = np.full(n_feat, 1.0 / max(1, n_feat))
        self.shrink_ = 1.0

        need_inner = self.inner_filter or self.method == "inv_mse" or self.inner_shrink
        if need_inner:
            folds = _inner_year_folds(data, rows, self.target_date_col, self.horizon)
            if folds:
                p_list, y_list = [], []
                for tr_pos, te_pos in folds:
                    c, s = _fit_scaler(raw[rows[tr_pos]], self.clip)
                    x_tr = _transform_scaled(raw[rows[tr_pos]], c, s, self.clip)
                    x_te = _transform_scaled(raw[rows[te_pos]], c, s, self.clip)
                    betas = self._fit_betas(x_tr, y[tr_pos])
                    p_list.append(x_te * betas[None, :])
                    y_list.append(y[te_pos])
                p_inner = np.vstack(p_list)
                y_inner = np.concatenate(y_list)
                mse_j = np.mean((y_inner[:, None] - p_inner) ** 2, axis=0)
                naive_mse = float(np.mean(y_inner ** 2))
                if self.inner_filter:
                    self.active_mask_ = mse_j < naive_mse
                if self.method == "inv_mse":
                    w = np.where(self.active_mask_, 1.0 / np.maximum(mse_j, 1e-12), 0.0)
                    total = float(w.sum())
                    self.inv_weights_ = w / total if total > 0 else np.zeros(n_feat)
                if self.inner_shrink:
                    comb_inner = self._combine(p_inner, self.active_mask_, self.inv_weights_)
                    self.shrink_ = shrink_weight(y_inner, comb_inner)

        self.center_, self.spread_ = _fit_scaler(raw[rows], self.clip)
        x_full = _transform_scaled(raw[rows], self.center_, self.spread_, self.clip)
        self.betas_ = self._fit_betas(x_full, y)
        return self

    def predict(self, data, rows):
        x = _transform_scaled(data[self.features].to_numpy(float)[rows], self.center_, self.spread_, self.clip)
        preds_mat = x * self.betas_[None, :]
        return self.shrink_ * self._combine(preds_mat, self.active_mask_, self.inv_weights_)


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


def crps_from_shape(mu, sigma, shape, y) -> np.ndarray:
    """중앙값 0의 표준화 잔차 모양 `shape`과 (mu, sigma)가 만드는 경험적 분포의 행별 CRPS."""
    mu_arr = np.asarray(mu, dtype=float)
    sigma_arr = np.asarray(sigma, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    s = np.sort(np.asarray(shape, dtype=float))
    m = len(s)
    half_spread = float(np.sum((2 * np.arange(1, m + 1) - m - 1) * s) / m ** 2)
    u = (y_arr - mu_arr) / sigma_arr
    cum = np.concatenate([[0.0], np.cumsum(s)])
    k = np.searchsorted(s, u, side="right")
    mean_abs = (k * u - cum[k] + (cum[-1] - cum[k]) - (m - k) * u) / m
    return sigma_arr * (mean_abs - half_spread)


def _expanding_oos_splits(data: pd.DataFrame, rows: np.ndarray, td_col: str, start_year: int):
    """rows 내부에서 연도별 (학습 위치 마스크, 검증 위치 마스크)를 만든다. 목표일 embargo를 지킨다."""
    if not isinstance(data.index, pd.DatetimeIndex):
        return []
    origin = data.index[rows]
    years = sorted(int(yr) for yr in origin.year.unique() if int(yr) >= int(start_year))
    if not years:
        return []
    tdate = pd.to_datetime(data[td_col]).to_numpy()[rows] if td_col in data.columns else None
    splits = []
    for yr in years:
        train_end = pd.Timestamp(f"{yr - 1}-12-31")
        tr_mask = origin <= train_end
        if tdate is not None:
            tr_mask &= pd.notna(tdate) & (tdate <= np.datetime64(train_end))
        va_mask = origin.year == yr
        if tr_mask.any() and va_mask.any():
            splits.append((tr_mask, va_mask))
    return splits


class HorizonDistributionModel:
    """지평별 대표 회귀 모델 μ(x) + HAR 조건부 변동성 σ(x) × OOS 잔차 모양 Z를 결합한 서빙 분포 모델."""

    def __init__(self, mean_model, horizon: int, description: str | None = None):
        mean_model = _build_model_spec(mean_model)
        self.mean_model = mean_model
        self.horizon = int(horizon)
        self.description = description
        self.name = f"HorizonDistribution(h={self.horizon})"
        self.features = list(dict.fromkeys(list(mean_model.features) + list(HAR_FEATURES)))

    def fit(self, data, rows, y):
        rows = np.asarray(rows, dtype=int)
        y_arr = np.asarray(y, dtype=float)
        self.mean_model_ = copy.deepcopy(self.mean_model).fit(data, rows, y_arr)
        self.scale_model_ = DistributionModel(mean_features=[], scale_features=[], har=True).fit(data, rows, y_arr)
        return self.calibrate(self.residuals(data, rows, y_arr))

    def fit_oos_calibrated(self, data, rows, y, target_date_col: str | None = None, start_year: int = 2012):
        """rows 전체로 모델을 학습한 뒤, rows 내부의 연도별 expanding OOS 잔차만으로 분포 모양 Z를 보정한다."""
        rows = np.asarray(rows, dtype=int)
        y_arr = np.asarray(y, dtype=float)
        self.fit(data, rows, y_arr)
        td_col = target_date_col or f"target_date_{self.horizon}"
        oos = [
            HorizonDistributionModel(copy.deepcopy(self.mean_model), horizon=self.horizon)
            .fit(data, rows[tr], y_arr[tr])
            .residuals(data, rows[va], y_arr[va])
            for tr, va in _expanding_oos_splits(data, rows, td_col, start_year)
        ]
        if oos:
            self.calibrate(np.concatenate(oos))
        return self

    def distribution(self, data, rows) -> tuple[np.ndarray, np.ndarray]:
        mu = np.asarray(self.mean_model_.predict(data, rows), dtype=float)
        _, sigma = self.scale_model_.distribution(data, rows)
        return mu, sigma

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
        return crps_from_shape(mu, sigma, self.shape_, y)

    def describe(self) -> str:
        if self.description:
            return self.description
        base_name = getattr(self.mean_model, "name", type(self.mean_model).__name__)
        return f"{base_name} (중심 μ: 피처 {len(self.mean_model.features)}개) + HAR 변동성 σ(x) × OOS 잔차 Z"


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


def _build_model_spec(spec):
    """JSON 직렬화용 {"class": 이름, "params": ...} 명세를 모델 객체로 바꾼다."""
    if not isinstance(spec, dict):
        return spec
    cls_name = spec["class"]
    if cls_name not in RESEARCH_MODELS:
        raise KeyError(f"알 수 없는 연구 모델 명세입니다: {cls_name!r}")
    return RESEARCH_MODELS[cls_name](**copy.deepcopy(spec.get("params", {})))
