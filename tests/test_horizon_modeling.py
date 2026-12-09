"""20·60·120거래일 재편 연구용 피처·평가·모델 계약 및 누수 차단 테스트."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from conftest import make_sources
from coffee.dataset import build
from coffee.features import (
    ALL_107_FEATURES,
    BASE_CLIMATE_FEATURES,
    CLIMATE_CYCLE_FEATURES,
    COMPRESSED_CLIMATE_CYCLE_FEATURES,
    COMPRESSED_FEATURES,
    COMPRESSED_SERVING_FEATURES,
    COMPRESSED_SERVING_GROUPS,
    ECONOMIC_SIGN_PRIORS,
    ENGINEERED_FEATURES,
    SERVING_FEATURE_GROUPS,
    STATIONARY_BASE_45,
    collinearity_report,
    compressed_features,
    engineered_features,
)
from coffee.models import (
    CalibratedClassifierModel,
    CatBoostClassifierModel,
    CatBoostModel,
    CausalFeatureSelectorModel,
    CompactDLinearModel,
    ElasticNetModel,
    ForecastCombinationModel,
    HuberLinearModel,
    NeuralCRPSVolatilityModel,
    NeuralQuantileRangeModel,
    OverlapThinnedBaggingModel,
    PLSModel,
    PyTorchDLinearModel,
    PyTorchITransformerModel,
    PyTorchTemporalCNNModel,
    RandomForestClassifierModel,
    RandomForestModel,
    RidgeModel,
    RollingWindowModel,
    TargetScaledModel,
    ZeroInterceptRidgeModel,
)
from coffee.validation import (
    RESEARCH_HORIZONS,
    benjamini_hochberg,
    binary_verdict,
    cafe_procurement_backtest,
    diebold_mariano_hac,
    open_period,
    regression_verdict,
    walk_forward,
)


def test_models_module_defers_heavy_imports():
    """coffee.models import만으로는 torch와 catboost를 메모리에 올리지 않는다."""
    code = (
        "import sys, coffee.models; "
        "assert 'torch' not in sys.modules; "
        "assert 'catboost' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr


def test_engineered_features_are_strictly_causal_and_match_schema():
    """기준일 이후 원천 데이터를 모두 변조해도 기준일까지의 engineered_features는 비트 단위로 같다."""
    sources = make_sources(start="2010-01-01", end="2018-12-31", seed=7)
    cutoff = pd.Timestamp("2016-06-30")

    before_data = build(sources, horizons=RESEARCH_HORIZONS)
    before_eng = engineered_features(before_data, sources)
    assert list(before_eng.columns) == ENGINEERED_FEATURES
    assert before_eng.index.equals(before_data.index)

    changed = {name: frame.copy() for name, frame in sources.items()}
    for frame in changed.values():
        later = frame["date"] > cutoff
        numeric = frame.select_dtypes("number").columns
        frame.loc[later, numeric] = frame.loc[later, numeric] * 1.9 + 5.0
    after_data = build(changed, horizons=RESEARCH_HORIZONS)
    after_eng = engineered_features(after_data, changed)

    pd.testing.assert_frame_equal(before_eng.loc[:cutoff], after_eng.loc[:cutoff])
    assert before_eng.loc[:cutoff].notna().any().all()


def test_diebold_mariano_hac_and_regression_verdict():
    rng = np.random.default_rng(11)
    n = 300
    signal = rng.normal(0.0, 0.08, n)
    noise = rng.normal(0.0, 0.03, n)
    y = signal + noise

    good = regression_verdict(y, signal, block=20)
    assert not good["undetermined"]
    assert good["pass_rmse_ci"] and good["pass_dm"] and good["passed"]
    assert good["r2_oos"] > 0.5 and good["spearman"] > 0.7

    naive = regression_verdict(y, np.zeros(n), block=20)
    assert not naive["passed"]
    assert np.isnan(naive["dir_acc"])

    bad = regression_verdict(y, -signal, block=20)
    assert not bad["passed"] and bad["dm_stat"] > 0 and bad["dm_pvalue"] > 0.5

    small = regression_verdict(y[:35], signal[:35], block=20)
    assert small["undetermined"] and not small["passed"]

    dm_zero = diebold_mariano_hac(np.ones(80), np.ones(80), horizon=20)
    assert dm_zero["undetermined"]


def test_benjamini_hochberg_handles_valid_and_nan():
    res = benjamini_hochberg([0.001, 0.02, float("nan"), 0.04, 0.50], alpha=0.05)
    assert len(res) == 5
    assert np.isclose(res[0]["qvalue"], 0.004) and res[0]["reject"]
    assert np.isclose(res[1]["qvalue"], 0.04) and res[1]["reject"]
    assert np.isnan(res[2]["qvalue"]) and not res[2]["reject"]
    assert np.isclose(res[3]["qvalue"], 0.04 * 4 / 3) and not res[3]["reject"]
    assert np.isclose(res[4]["qvalue"], 0.50) and not res[4]["reject"]


def test_cafe_procurement_backtest():
    y = np.array([0.05, -0.04, 0.03, -0.02] * 25)
    perfect = cafe_procurement_backtest(y, y, horizon=10, threshold=0.0)
    assert np.isclose(perfect["hit_rate"], 1.0)
    assert np.isclose(perfect["coverage"], 1.0)
    assert perfect["mean_savings_pct"] > 3.0 and perfect["savings_low_pct"] > 0.0

    filtered = cafe_procurement_backtest(y, y, horizon=10, threshold=0.035)
    assert 0.4 < filtered["coverage"] < 0.6

    wrong = cafe_procurement_backtest(y, -y, horizon=10, threshold=0.0)
    assert np.isclose(wrong["hit_rate"], 0.0) and wrong["mean_savings_pct"] < -3.0


def _synthetic_research_frame(n: int = 360, seed: int = 19) -> tuple[pd.DataFrame, list[str]]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2012-01-02", periods=n)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    x3 = rng.normal(size=n)
    sigma = rng.uniform(0.015, 0.03, n)
    y = (0.04 * x1 - 0.02 * x2 + rng.normal(0.0, 0.02, n)) * (sigma / 0.02)
    target_dates = pd.Series(dates, index=dates).shift(-20)
    df = pd.DataFrame({
        "f1": x1, "f2": x2, "f3": x3,
        "sigma": sigma,
        "y_20": y,
        "target_date_20": target_dates,
    }, index=dates)
    return df, ["f1", "f2", "f3"]


def test_all_new_models_fit_predict_and_prevent_test_target_leakage():
    df, feats = _synthetic_research_frame(n=360)
    train = np.arange(0, 240)
    test = np.arange(260, 330)
    y = df["y_20"].to_numpy()

    regressors = [
        RandomForestModel(feats, n_estimators=20, max_depth=3, min_samples_leaf=20),
        CatBoostModel(feats, iterations=30, depth=3, l2_leaf_reg=10.0),
        ZeroInterceptRidgeModel(feats, alpha=10.0),
        ElasticNetModel(feats, alpha=0.005, l1_ratio=0.5),
        HuberLinearModel(feats, alpha=10.0),
        CompactDLinearModel(feats, alpha=50.0, lookback=20, kernel=5),
        PLSModel(feats, n_components=2, fit_intercept=False),
        ForecastCombinationModel(feats, horizon=20, method="trimmed_mean", inner_filter=True, inner_shrink=True),
        TargetScaledModel(ZeroInterceptRidgeModel(feats, alpha=10.0), horizon=20, inner_shrink=True),
        OverlapThinnedBaggingModel(ZeroInterceptRidgeModel(feats, alpha=10.0), step=5, decay_half_life_years=2.0),
        RollingWindowModel(ZeroInterceptRidgeModel(feats, alpha=10.0), window_years=1, min_rows=60),
        CausalFeatureSelectorModel(feats, ZeroInterceptRidgeModel, {"alpha": 10.0}, top_k=2, method="ic_stability"),
    ]
    spoiled = df.copy()
    spoiled.loc[df.index[test], "y_20"] = 999.0  # 평가 행의 정답을 극단값으로 오염
    for model in regressors:
        fitted = model.fit(df, train, y[train])
        p1 = fitted.predict(df, test)
        p2 = fitted.predict(spoiled, test)
        assert p1.shape == (len(test),) and np.isfinite(p1).all()
        np.testing.assert_allclose(p1, p2)

    classifiers = [
        RandomForestClassifierModel(feats, n_estimators=20, max_depth=3, min_samples_leaf=20),
        CatBoostClassifierModel(feats, iterations=30, depth=3, l2_leaf_reg=10.0),
        CalibratedClassifierModel(RandomForestClassifierModel(feats, n_estimators=20, min_samples_leaf=20),
                                  horizon=20, method="shrink", is_regression=False),
        CalibratedClassifierModel(ZeroInterceptRidgeModel(feats, alpha=10.0),
                                  horizon=20, method="platt", is_regression=True),
    ]
    for clf in classifiers:
        prob = clf.fit(df, train, y[train]).predict(df, test)
        assert prob.shape == (len(test),) and np.isfinite(prob).all()
        assert np.all((prob >= 0.0) & (prob <= 1.0))


def test_zero_intercept_and_campbell_thompson_sign_priors():
    rng = np.random.default_rng(23)
    n = 300
    dates = pd.bdate_range("2013-01-01", periods=n)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    # y는 강한 양의 평균(+0.5)과 x2의 음의 관계를 가진다
    y = 0.5 + 0.1 * x1 - 0.2 * x2 + rng.normal(0, 0.05, n)
    df = pd.DataFrame({"x1": x1, "x2": x2, "y_20": y, "target_date_20": dates}, index=dates)
    train = np.arange(240)
    # x1, x2가 정확히 학습 평균일 때 절편 없는 모델은 0을 예측해야 한다
    mean_row = pd.DataFrame({"x1": [x1[train].mean()], "x2": [x2[train].mean()]},
                            index=[pd.Timestamp("2014-01-01")])

    for m in (ZeroInterceptRidgeModel(["x1", "x2"], alpha=10.0), PLSModel(["x1", "x2"], n_components=2, fit_intercept=False)):
        m.fit(df, train, y[train])
        pred_mean = m.predict(mean_row, np.array([0]))
        assert np.isclose(pred_mean[0], 0.0, atol=1e-10)

    # x2는 실제 음의 상관(-0.2)이지만 사전 부호를 +1로 고정하면 계수가 0으로 잘려야 한다
    comb = ForecastCombinationModel(["x1", "x2"], horizon=20, method="mean",
                                    sign_priors={"x1": 1, "x2": 1}, alpha=1.0).fit(df, train, y[train])
    assert comb.betas_[0] > 0.0 and comb.betas_[1] == 0.0


def test_walk_forward_integration_with_research_horizons():
    df, feats = _synthetic_research_frame(n=400)
    folds = [(2012, np.arange(0, 220), np.arange(240, 300)), (2013, np.arange(0, 280), np.arange(300, 360))]
    table = walk_forward(df, folds, ZeroInterceptRidgeModel, {"features": feats, "alpha": 100.0}, "y_20")
    assert len(table) == 120 and table["pred"].notna().all()
    assert len(STATIONARY_BASE_45) == 45 and len(ENGINEERED_FEATURES) == 62


def test_target_scaled_center_target_removes_constant_bull_drift():
    rng = np.random.default_rng(31)
    n = 300
    dates = pd.bdate_range("2012-01-02", periods=n)
    df = pd.DataFrame({
        "f1": rng.normal(size=n),
        "sigma": np.full(n, 0.02),
    }, index=dates)
    # 순수 양의 상수 추세(+0.10)만 있는 경우: center_target=True는 0을 예측해야 한다
    y = np.full(n, 0.10)
    train, test = np.arange(200), np.arange(200, 260)
    uncentered = TargetScaledModel(
        RandomForestModel(["f1"], n_estimators=20, max_depth=3, min_samples_leaf=20),
        horizon=20, winsor_q=0.0, inner_shrink=False, center_target=False,
    ).fit(df, train, y[train])
    centered = TargetScaledModel(
        RandomForestModel(["f1"], n_estimators=20, max_depth=3, min_samples_leaf=20),
        horizon=20, winsor_q=0.0, inner_shrink=False, center_target=True,
    ).fit(df, train, y[train])
    assert np.allclose(uncentered.predict(df, test), 0.10, atol=1e-6)
    assert np.allclose(centered.predict(df, test), 0.0, atol=1e-6)


def test_json_serializable_model_specs_match_instances_and_work_with_open_period(tmp_path):
    """JSON 직렬화 가능한 dict/str 모델 명세가 직접 인스턴스와 같고 open_period로 기록된다."""
    assert len(ALL_107_FEATURES) == 107
    assert set(CLIMATE_CYCLE_FEATURES) <= set(ALL_107_FEATURES)
    assert len(BASE_CLIMATE_FEATURES) == len(STATIONARY_BASE_45) + 17
    assert "br_rain90_z" in ECONOMIC_SIGN_PRIORS

    rng = np.random.default_rng(77)
    dates = pd.bdate_range("2018-01-02", periods=1600)
    n = len(dates)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    x3 = rng.normal(size=n)
    sigma = rng.uniform(0.015, 0.03, n)
    y = (0.05 * x1 + rng.normal(0.0, 0.02, n)) * (sigma / 0.02)
    df = pd.DataFrame({
        "f1": x1, "f2": x2, "f3": x3, "sigma": sigma,
        "y_20": y, "target_date_20": pd.Series(dates, index=dates).shift(-20),
    }, index=dates)
    feats = ["f1", "f2", "f3"]
    train = np.arange(0, 400)
    test = np.arange(430, 560)

    inst_ts = TargetScaledModel(ZeroInterceptRidgeModel(feats, alpha=10.0), horizon=20, inner_shrink=True, center_target=True)
    cfg_ts = json.loads(json.dumps({
        "base_model": {"class": "ZeroInterceptRidgeModel", "params": {"features": feats, "alpha": 10.0}},
        "horizon": 20, "inner_shrink": True, "center_target": True,
    }))
    spec_ts = TargetScaledModel(**cfg_ts)
    np.testing.assert_allclose(
        inst_ts.fit(df, train, df["y_20"].to_numpy()[train]).predict(df, test),
        spec_ts.fit(df, train, df["y_20"].to_numpy()[train]).predict(df, test),
    )

    inst_cal = CalibratedClassifierModel(
        CausalFeatureSelectorModel(feats, RandomForestClassifierModel, {"n_estimators": 20, "min_samples_leaf": 20},
                                   top_k=2, method="rf_importance", horizon=20),
        horizon=20, method="platt",
    )
    cfg_cal = json.loads(json.dumps({
        "base_model": {
            "class": "CausalFeatureSelectorModel",
            "params": {
                "features": feats, "base_class": "RandomForestClassifierModel",
                "base_params": {"n_estimators": 20, "min_samples_leaf": 20},
                "top_k": 2, "method": "rf_importance", "horizon": 20,
            },
        },
        "horizon": 20, "method": "platt",
    }))
    spec_cal = CalibratedClassifierModel(**cfg_cal)
    np.testing.assert_allclose(
        inst_cal.fit(df, train, df["y_20"].to_numpy()[train]).predict(df, test),
        spec_cal.fit(df, train, df["y_20"].to_numpy()[train]).predict(df, test),
    )

    # open_period("rehearsal", ...) 합성 데이터 통합 검증 (임시 log_path 사용)
    log_path = tmp_path / "openings.jsonl"
    out = open_period(
        period="rehearsal",
        run="unit-test-rehearsal",
        candidate="CalPlatt(CausalTop2(RF))",
        reason="합성 직렬화 확인",
        data=df,
        features=feats,
        target="y_20",
        target_date="target_date_20",
        model_class=CalibratedClassifierModel,
        config=cfg_cal,
        score=lambda t: binary_verdict(t["y"] > 0, t["pred"], t["train_up_rate"], block=20),
        log_path=log_path,
    )
    assert not out["undetermined"] and out["auc"] > 0.5
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["error"] is None
    flat = [f for g in SERVING_FEATURE_GROUPS.values() for f in g]
    assert len(flat) == len(BASE_CLIMATE_FEATURES) and set(flat) == set(BASE_CLIMATE_FEATURES)


def test_pytorch_dlinear_model_fits_and_predicts_causally():
    """PyTorchDLinearModel 회귀 및 미래 정답 격리 검증(torch 미설치 CI 환경에서는 건너뜀)."""
    pytest.importorskip("torch")
    df, feats = _synthetic_research_frame(n=360)
    train = np.arange(0, 240)
    test = np.arange(260, 330)
    y = df["y_20"].to_numpy()
    spoiled = df.copy()
    spoiled.loc[df.index[test], "y_20"] = 999.0

    fitted = PyTorchDLinearModel(feats, lookback=20, kernel=5, epochs=10, batch_size=32).fit(df, train, y[train])
    p1 = fitted.predict(df, test)
    p2 = fitted.predict(spoiled, test)
    assert p1.shape == (len(test),) and np.isfinite(p1).all()
    np.testing.assert_allclose(p1, p2)


def test_compressed_features_are_causal_and_eliminate_high_vif():
    """압축 피처 3종·직교화 집합(36·26)·공선성 진단(collinearity_report)과 인과성을 검증한다."""
    assert len(COMPRESSED_FEATURES) == 3
    flat = [f for g in COMPRESSED_SERVING_GROUPS.values() for f in g]
    assert len(flat) == 36 and flat == COMPRESSED_SERVING_FEATURES and len(set(flat)) == 36
    assert len(COMPRESSED_CLIMATE_CYCLE_FEATURES) == 26
    assert set(COMPRESSED_CLIMATE_CYCLE_FEATURES) < set(COMPRESSED_SERVING_FEATURES)
    assert ECONOMIC_SIGN_PRIORS["br_rain30_anom"] == -1

    sources = make_sources(start="2010-01-01", end="2018-12-31", seed=13)
    cutoff = pd.Timestamp("2016-06-30")
    before_base = build(sources, horizons=RESEARCH_HORIZONS)
    before_comp = compressed_features(before_base)
    assert list(before_comp.columns) == COMPRESSED_FEATURES
    assert before_comp.index.equals(before_base.index)

    # 산술 항등식 확인
    valid = before_base.join(before_comp).dropna(
        subset=["br_sul_minas_rain_anom", "br_cerrado_rain_anom", "br_alta_mogiana_rain_anom",
                "log_vol_5", "log_vol_20", "log_vol_60"]
    )
    expected_rain30 = valid[
        ["br_sul_minas_rain_anom", "br_cerrado_rain_anom", "br_alta_mogiana_rain_anom"]
    ].mean(axis=1)
    pd.testing.assert_series_equal(valid["br_rain30_anom"], expected_rain30, check_names=False)
    pd.testing.assert_series_equal(valid["vol_spread_20_60"], valid["log_vol_20"] - valid["log_vol_60"], check_names=False)
    pd.testing.assert_series_equal(valid["vol_spread_5_20"], valid["log_vol_5"] - valid["log_vol_20"], check_names=False)

    # 미래 원자료 변조 불변성
    changed = {name: frame.copy() for name, frame in sources.items()}
    for frame in changed.values():
        later = frame["date"] > cutoff
        numeric = frame.select_dtypes("number").columns
        frame.loc[later, numeric] = frame.loc[later, numeric] * 2.3 + 4.0
    after_comp = compressed_features(build(changed, horizons=RESEARCH_HORIZONS))
    pd.testing.assert_frame_equal(before_comp.loc[:cutoff], after_comp.loc[:cutoff])

    # collinearity_report 공선/직교 판별 검증
    rng = np.random.default_rng(101)
    z1 = rng.normal(size=300)
    z2 = rng.normal(size=300)
    z3 = rng.normal(size=300)
    syn = pd.DataFrame({
        "a": z1,
        "b": 0.99 * z1 + rng.normal(0, 0.05, 300),
        "c": z2,
        "d": z3,
    })
    rep_col = collinearity_report(syn, ["a", "b", "c"], corr_threshold=0.9)
    assert rep_col["vif_gt_10"] >= 2 and rep_col["max_abs_corr"] > 0.95
    assert rep_col["top_corr_pair"] == ["a", "b"]

    rep_orth = collinearity_report(syn, ["a", "c", "d"], corr_threshold=0.7)
    assert rep_orth["vif_gt_5"] == 0 and rep_orth["max_vif"] < 2.0 and rep_orth["high_corr_pairs"] == []


def test_lightweight_dl_and_probabilistic_neural_models_are_causal():
    """경량 딥러닝(TCNN·iTransformer)과 CRPS·분위 신경망의 출력·비교차성·인과성 검증."""
    pytest.importorskip("torch")
    df, feats = _synthetic_research_frame(n=260, seed=41)
    rng = np.random.default_rng(42)
    df["log_vol_5"] = rng.normal(-3.7, 0.2, len(df))
    df["log_vol_20"] = rng.normal(-3.8, 0.15, len(df))
    df["log_vol_60"] = rng.normal(-3.85, 0.1, len(df))

    train = np.arange(0, 180)
    test = np.arange(200, 235)
    y = df["y_20"].to_numpy()
    spoiled = df.copy()
    spoiled.loc[df.index[test], "y_20"] = 999.0

    for model in (
        PyTorchTemporalCNNModel(feats, lookback=20, hidden=8, epochs=8, batch_size=32),
        PyTorchITransformerModel(feats, lookback=20, d_model=8, nhead=2, dim_feedforward=16, epochs=8, batch_size=32),
    ):
        fitted = model.fit(df, train, y[train])
        p1 = fitted.predict(df, test)
        p2 = fitted.predict(spoiled, test)
        assert p1.shape == (len(test),) and np.isfinite(p1).all()
        np.testing.assert_allclose(p1, p2)

    crps_m = NeuralCRPSVolatilityModel(scale_features=feats, har=True, hidden=8, epochs=12, batch_size=32, horizon=20)
    crps_m.fit(df, train, y[train])
    cal_rows = np.arange(180, 200)
    crps_m.calibrate(crps_m.residuals(df, cal_rows, y[cal_rows]))
    q_crps = crps_m.quantiles(df, test)
    assert q_crps.shape == (len(test), 3) and np.isfinite(q_crps).all()
    assert np.all(q_crps[:, 0] < q_crps[:, 1]) and np.all(q_crps[:, 1] < q_crps[:, 2])
    c_vals = crps_m.crps(df, test, y[test])
    assert c_vals.shape == (len(test),) and np.isfinite(c_vals).all() and np.all(c_vals >= 0.0)
    np.testing.assert_allclose(crps_m.quantiles(df, test), crps_m.quantiles(spoiled, test))

    qr_m = NeuralQuantileRangeModel(features=feats, har=True, hidden=8, epochs=12, batch_size=32, horizon=20)
    qr_m.fit(df, train, y[train])
    q_qr = qr_m.quantiles(df, test)
    assert q_qr.shape == (len(test), 3) and np.isfinite(q_qr).all()
    assert np.all(q_qr[:, 0] < q_qr[:, 1]) and np.all(q_qr[:, 1] < q_qr[:, 2])
    np.testing.assert_allclose(qr_m.quantiles(df, test), qr_m.quantiles(spoiled, test))


def test_research_models_load_only_on_demand():
    """일일 배치는 research_models를 읽지 않고, 옮긴 이름은 coffee.models에서 같은 객체로 찾힌다."""
    code = (
        "import sys, coffee.pipeline; "
        "assert 'coffee.research_models' not in sys.modules; "
        "assert 'torch' not in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    code = (
        "import coffee.research_models, coffee.models; "
        "assert coffee.models.PooledPairModel is coffee.research_models.PooledPairModel"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
