"""h거래일 뒤 가격의 분포 = 가운데(트리) + 폭(변동성) × 모양(과거에 틀린 정도).

    model = PriceRangeModel(horizon=20, features=..., signs=...)
    model.fit(data, rows, y)            # data: build_serving_dataset() 결과, rows: 학습 행 번호, y: 로그수익률
    model.quantiles(data, rows)         # 80% 범위의 아래 끝·가운데·위 끝(로그수익률)
    model.prob_up(data, rows)           # 지금보다 오를 확률
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import ndtr

LEVELS = (0.1, 0.5, 0.9)  # 80% 범위의 아래 끝, 가운데, 위 끝
VOL_FEATURES = ["log_vol_5", "log_vol_20", "log_vol_60"]  # 최근 1주·1개월·3개월 변동성
FIRST_OOS_YEAR = 2009  # 2006–2008년으로 배운 뒤 처음 예측해 보는 해. 여기부터의 오차로 축소 비율과 모양을 정한다


class WidthModel:
    """폭 log σ = b + u·[최근 1주·1개월·3개월 변동성]. 변동성은 몰려다니므로 최근 값이 앞으로의 폭을 알려 준다(HAR).

    h일 수익률이 N(0, σ²)일 때의 CRPS(예측 분포와 실제 값의 거리)를 가장 작게 하는 계수를 찾는다.
    """

    def _x(self, data, rows):
        x = (data[VOL_FEATURES].to_numpy(float)[rows] - self.center_) / self.spread_
        return np.nan_to_num(np.clip(x, -5, 5))

    def fit(self, data, rows, y):
        raw = data[VOL_FEATURES].to_numpy(float)[rows]
        self.center_, self.spread_ = raw.mean(axis=0), raw.std(axis=0)
        self.unit_ = float(np.std(y))
        x, target = self._x(data, rows), np.asarray(y, float) / self.unit_

        def loss(theta):
            sigma = np.exp(theta[0] + x @ theta[1:])
            z = target / sigma
            pdf = np.exp(-z ** 2 / 2) / np.sqrt(2 * np.pi)
            crps = sigma * (z * (2 * ndtr(z) - 1) + 2 * pdf - 1 / np.sqrt(np.pi))
            slope = sigma * (2 * pdf - 1 / np.sqrt(np.pi))  # CRPS를 log σ로 미분한 값
            return crps.sum(), np.concatenate([[slope.sum()], x.T @ slope])

        result = minimize(loss, np.zeros(1 + len(VOL_FEATURES)), jac=True, method="L-BFGS-B")
        if not result.success:
            raise RuntimeError(f"폭 모델 학습이 수렴하지 않음: {result.message}")
        self.theta_ = result.x
        return self

    def predict(self, data, rows) -> np.ndarray:
        return self.unit_ * np.exp(self.theta_[0] + self._x(data, rows) @ self.theta_[1:])


class TreeCenter:
    """가운데: 얕은 트리가 배운 h일 로그수익률.

    - 배우는 값은 수익률을 그날의 변동성(σ_t·√h)으로 나눈 값이다. 출렁이던 시기 몇 해가 학습을 지배하지 않는다.
    - 학습 구간의 평균을 뺀다. 2006–2011년 강세장의 평균 추세를 그 뒤 시기로 옮기지 않기 위해서다.
    - signs: 피처가 커질 때 가격이 움직여야 하는 방향(+1, −1). 트리가 이를 어기는 분기를 만들지 못한다(단조 제약).
    """

    def __init__(self, horizon: int, features, signs=None, library: str = "lightgbm"):
        self.horizon, self.features, self.signs, self.library = horizon, list(features), dict(signs or {}), library

    def _tree(self):
        monotone = [self.signs.get(name, 0) for name in self.features]
        if self.library == "lightgbm":
            from lightgbm import LGBMRegressor
            return LGBMRegressor(n_estimators=200, learning_rate=0.03, num_leaves=4, min_child_samples=200,
                                 colsample_bytree=0.5, subsample=0.8, subsample_freq=1, reg_lambda=30.0,
                                 monotone_constraints=monotone, monotone_constraints_method="advanced",
                                 random_state=42, n_jobs=1, verbose=-1)
        from catboost import CatBoostRegressor
        return CatBoostRegressor(iterations=200, learning_rate=0.03, depth=3, l2_leaf_reg=30.0, rsm=0.5,
                                 monotone_constraints=monotone, random_seed=42, thread_count=1, verbose=0,
                                 allow_writing_files=False)

    def _scale(self, data, rows):
        return data["sigma"].to_numpy(float)[rows] * np.sqrt(self.horizon)

    def fit(self, data, rows, y):
        z = np.asarray(y, float) / self._scale(data, rows)
        z = np.clip(z, *np.quantile(z, [0.02, 0.98]))
        self.tree_ = self._tree().fit(data[self.features].to_numpy(float)[rows], z - z.mean())
        return self

    def predict(self, data, rows) -> np.ndarray:
        return self.tree_.predict(data[self.features].to_numpy(float)[rows]) * self._scale(data, rows)
