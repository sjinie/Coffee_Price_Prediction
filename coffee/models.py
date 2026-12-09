"""예측 모델과 artifact 저장.

모든 모델은 같은 방식으로 쓴다.

    model.fit(data, rows, y)     # data: build_dataset() 결과, rows: 학습 행 번호, y: 타깃
    model.predict(data, rows)    # → 로그수익률 예측

동결 번들(model_artifacts/)이 쓰는 모델과 번들 저장·읽기만 여기에 둔다. 나머지 모델은
research_models.py에 있고 이름은 계속 coffee.models에서 가져올 수 있다. 번들에 넣을 클래스는
이 파일에 두고 동결한다.
"""
import copy
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.special import ndtr

from .evaluate import crps_normal


class Naive:
    """가격이 그대로라고 예측한다(수익률 0). 모든 모델이 넘어야 하는 기준선."""
    name = "Naive"

    def __init__(self, features=()):
        self.features = list(features)

    def fit(self, data, rows, y):
        return self

    def predict(self, data, rows):
        return np.zeros(len(rows))


HAR_FEATURES = ["log_vol_5", "log_vol_20", "log_vol_60"]  # 04의 HAR 입력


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


# --- 20·60·120거래일 서빙 모델과 그 헬퍼 ---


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


def _build_model_spec(spec):
    """JSON 직렬화용 {"class": 이름, "params": ...} 명세를 모델 객체로 바꾼다."""
    if not isinstance(spec, dict):
        return spec
    from .research_models import RESEARCH_MODELS  # 등록표에 연구용 클래스가 함께 있어 쓸 때 가져온다
    cls_name = spec["class"]
    if cls_name not in RESEARCH_MODELS:
        raise KeyError(f"알 수 없는 연구 모델 명세입니다: {cls_name!r}")
    return RESEARCH_MODELS[cls_name](**copy.deepcopy(spec.get("params", {})))


def __getattr__(name: str):
    """옮긴 연구용 이름을 처음 찾을 때 research_models에서 가져온다.

    노트북과 테스트의 `from coffee.models import …`를 그대로 두기 위해서다. 일일 배치는 이 함수를 거치지 않는다.
    """
    if name.startswith("__"):
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from . import research_models
    return getattr(research_models, name)
