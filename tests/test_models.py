import numpy as np
import pandas as pd
import pytest

from coffee.evaluate import usable_rows
from coffee.features import (ALL_FEATURES, BASE_CLIMATE_FEATURES, CLIMATE_CYCLE_FEATURES,
                             COMPRESSED_CLIMATE_CYCLE_FEATURES, COMPRESSED_SERVING_FEATURES,
                             ECONOMIC_SIGN_PRIORS, FEATURE_GROUPS, build_dataset)
from coffee.models import (HAR_FEATURES, BundlePairModel, CatBoostModel, DistributionEvalModel, DistributionModel,
                           DLinearModel, ForecastCombinationModel, HorizonDistributionModel, LightGBMClassifier,
                           LightGBMModel, LogisticModel, Momentum, Naive, RidgeModel, ScaledReturn, ShrunkProbability,
                           ShrunkReturn, TargetScaledModel, ThreeClassModel, TrendOnlyModel, _chronological_split,
                           _moving_average, buy_signal, crps_from_shape, load_bundle, price_range, return_model,
                           save_bundle)
from coffee.targets import three_class
from coffee.validation import explore_folds, walk_forward


@pytest.fixture
def dataset(sources):
    data = build_dataset(sources)
    train = usable_rows(data, ALL_FEATURES, 20, "2015-01-01", "2015-12-31", fit_end="2015-12-31")
    test = usable_rows(data, ALL_FEATURES, 20, "2016-01-01", "2016-06-30")
    return data, train, test


def test_every_model_fits_and_predicts_one_value_per_row(dataset):
    data, train, test = dataset
    y = data["y_20"].to_numpy()[train]
    features = FEATURE_GROUPS["price"] + FEATURE_GROUPS["macro"]
    for model in (Naive(), Momentum(20), RidgeModel(features), LightGBMModel(features, n_estimators=20),
                  DLinearModel(FEATURE_GROUPS["price"]), ScaledReturn(RidgeModel(features), 20)):
        predictions = model.fit(data, train, y).predict(data, test)
        assert predictions.shape == (len(test),) and np.isfinite(predictions).all()


def test_classifiers_return_probabilities(dataset):
    data, train, test = dataset
    y = data["y_20"].to_numpy()[train]
    for model in (LogisticModel(FEATURE_GROUPS["price"]), LightGBMClassifier(FEATURE_GROUPS["price"], n_estimators=20)):
        prob = model.fit(data, train, y).predict(data, test)
        assert ((prob >= 0) & (prob <= 1)).all()


def test_scaled_return_restores_original_units(dataset):
    data, train, test = dataset
    y = data["y_20"].to_numpy()[train]
    scale = data["vol_60"].to_numpy()[test] * np.sqrt(20)
    inner = RidgeModel(FEATURE_GROUPS["price"]).fit(data, train, y / (data["vol_60"].to_numpy()[train] * np.sqrt(20)))
    wrapped = ScaledReturn(RidgeModel(FEATURE_GROUPS["price"]), 20).fit(data, train, y)
    assert np.allclose(wrapped.predict(data, test), inner.predict(data, test) * scale)


def test_har_scale_is_fitted_on_training_rows(dataset):
    data, train, test = dataset
    y = data["y_20"].to_numpy()[train]
    model = return_model("Ridge", FEATURE_GROUPS["price"], 20, scale="har").fit(data, train, y)
    target = data["v_20"].to_numpy()
    known = train[~np.isnan(target[train])]
    har = RidgeModel(HAR_FEATURES, alpha=1).fit(data, known, target[known])  # 학습 행의 앞으로 20일 변동성
    expected = model.model.predict(data, test) * np.exp(har.predict(data, test)) * np.sqrt(20)
    assert np.allclose(model.predict(data, test), expected)
    assert set(HAR_FEATURES) <= set(model.features)  # 파이프라인이 HAR 입력이 있는 행만 예측하도록


def test_shrunk_return_and_tuned_settings(dataset):
    data, train, test = dataset
    y = data["y_20"].to_numpy()[train]
    base = return_model("Ridge", FEATURE_GROUPS["price"], 20).fit(data, train, y)
    assert base.model.alpha == 100  # 인자가 없으면 03의 설정 그대로
    shrunk = ShrunkReturn(return_model("Ridge", FEATURE_GROUPS["price"], 20), 0.3).fit(data, train, y)
    assert np.allclose(shrunk.predict(data, test), 0.3 * base.predict(data, test))
    tuned = return_model("LightGBM", FEATURE_GROUPS["price"], 20, params={"num_leaves": 3})
    assert tuned.model.params["num_leaves"] == 3 and tuned.model.params["n_estimators"] == 150


def test_moving_average_keeps_length_and_trend_plus_rest_restores_window():
    windows = np.arange(60, dtype=float).reshape(1, 60, 1)
    trend = _moving_average(windows, 25)
    assert trend.shape == windows.shape
    assert np.allclose(trend[0, 12:48, 0], windows[0, 12:48, 0])  # 직선의 이동평균은 그 직선


def test_saved_bundle_predicts_the_same_and_rejects_changed_files(dataset, tmp_path):
    data, train, test = dataset
    model = RidgeModel(FEATURE_GROUPS["price"]).fit(data, train, data["y_20"].to_numpy()[train])
    save_bundle(tmp_path, {20: model}, {"version": "test", "horizons": {"20": {"signal_precision": float("nan")}}})
    loaded, metadata = load_bundle(tmp_path)
    assert metadata["version"] == "test"
    assert metadata["horizons"]["20"]["signal_precision"] is None  # NaN은 null로(DB jsonb·브라우저가 받는 JSON)
    assert "NaN" not in (tmp_path / "metadata.json").read_text(encoding="utf-8")
    assert np.array_equal(loaded[20].predict(data, test), model.predict(data, test))
    (tmp_path / "h20.joblib").write_bytes(b"changed")
    with pytest.raises(ValueError, match="해시"):
        load_bundle(tmp_path)


def test_horizon_distribution_model_round_trip_and_nan_resilience(sources, tmp_path):
    from coffee.dataset import build_serving_dataset

    ops = {k: v for k, v in sources.items() if not k.startswith("candidate_")}
    data = build_serving_dataset(ops)
    train = usable_rows(data, COMPRESSED_SERVING_FEATURES, 60, "2015-01-01", "2015-12-31", fit_end="2015-12-31")
    test = usable_rows(data, COMPRESSED_SERVING_FEATURES, 60, "2016-01-01", "2016-06-30")

    m20 = HorizonDistributionModel(
        ForecastCombinationModel(COMPRESSED_CLIMATE_CYCLE_FEATURES, horizon=20, method="mean",
                                 sign_priors=ECONOMIC_SIGN_PRIORS, inner_filter=False, inner_shrink=False, alpha=100.0),
        horizon=20,
    ).fit(data, train, data["y_20"].to_numpy()[train])
    m60 = HorizonDistributionModel(
        TargetScaledModel(CatBoostModel(COMPRESSED_SERVING_FEATURES, iterations=20, depth=3, l2_leaf_reg=30.0),
                          horizon=60, winsor_q=0.02, inner_shrink=False, center_target=True),
        horizon=60,
    ).fit(data, train, data["y_60"].to_numpy()[train])

    for m in (m20, m60):
        low, mid, high = m.quantiles(data, test).T
        assert np.all(low <= mid) and np.all(mid <= high)
        prob = m.prob_up(data, test)
        decided = prob != 0.5
        assert np.array_equal((prob > 0.5)[decided], (mid > 0)[decided])
        assert (m.spread(data, test) > 0).all()
        assert (m.crps(data, test, data[f"y_{m.horizon}"].to_numpy()[test]) > 0).all()

    spoiled = data.copy()
    spoiled.loc[spoiled.index[test[0]], "br_rain90_z_ma60"] = np.nan
    spoiled.loc[spoiled.index[test[0]], "sigma"] = np.nan
    q_spoiled = m60.quantiles(spoiled, test[:2])
    assert np.isfinite(q_spoiled).all()

    save_bundle(tmp_path, {20: m20, 60: m60}, {"version": "test-20-60"})
    loaded, _ = load_bundle(tmp_path)
    np.testing.assert_allclose(loaded[20].quantiles(data, test), m20.quantiles(data, test))
    np.testing.assert_allclose(loaded[60].quantiles(data, test), m60.quantiles(data, test))


def test_shrunk_probability_moves_toward_training_up_rate(dataset):
    data, train, test = dataset
    y = data["y_20"].to_numpy()[train]
    inner = LogisticModel(FEATURE_GROUPS["price"]).fit(data, train, y).predict(data, test)
    for weight in (0.0, 0.25, 1.0):
        model = ShrunkProbability(LogisticModel(FEATURE_GROUPS["price"]), weight).fit(data, train, y)
        assert model.base_ == (y > 0).mean()
        assert np.allclose(model.predict(data, test), model.base_ + weight * (inner - model.base_))


def test_buy_signal_and_price_range():
    assert buy_signal([0.61, 0.5, 0.39, 0.6], 0.6).tolist() == ["buy", "hold", "wait", "buy"]
    assert buy_signal([0.9, 0.1], None).tolist() == ["hold", "hold"]  # 근거 있는 기준이 없으면 신호를 내지 않는다
    low, high = price_range(100.0, np.log(0.02), 20, 1.0)
    half = 1.2815515655446004 * 0.02 * np.sqrt(20)  # 80% 범위의 로그 반폭
    assert np.isclose(low, 100 * np.exp(-half)) and np.isclose(high, 100 * np.exp(half))
    low, high = price_range(100.0, np.log(0.02), 20, 1.0, center=0.05)  # 예측 가격 100·e^0.05를 가운데에 둔다
    assert np.isclose(np.sqrt(low * high), 100 * np.exp(0.05)) and np.isclose(high / low, np.exp(2 * half))


def test_distribution_model_learns_center_and_width_and_keeps_outputs_consistent():
    rng = np.random.default_rng(0)
    n = 3000
    data = pd.DataFrame({"signal": rng.normal(size=n), "noise": rng.normal(size=n),
                         **{name: rng.normal(size=n) for name in HAR_FEATURES}})
    sigma = 0.05 * np.exp(0.5 * data["log_vol_20"].to_numpy())  # 폭은 HAR 입력 하나가 정한다
    y = 0.02 * data["signal"].to_numpy() + sigma * rng.normal(size=n)
    fit, test = np.arange(2000), np.arange(2000, n)
    model = DistributionModel(["signal", "noise"], ["noise"], alpha_mean=1, alpha_scale=1).fit(data, fit, y[fit])

    mu, s = model.distribution(data, test)
    assert np.corrcoef(mu, data["signal"].to_numpy()[test])[0, 1] > 0.95  # 방향(중심)
    assert np.corrcoef(np.log(s), np.log(sigma[test]))[0, 1] > 0.9         # 변동폭
    low, mid, high = model.quantiles(data, test).T
    assert np.all(low <= mid) and np.all(mid <= high)
    assert 0.75 < np.mean((y[test] >= low) & (y[test] <= high)) < 0.85      # 80% 범위
    prob = model.prob_up(data, test)
    assert np.array_equal((prob > 0.5)[prob != 0.5], (mid > 0)[prob != 0.5])  # 확률과 가운데가 같은 분포에서 나온다
    assert np.allclose(model.predict(data, test), mid) and (model.crps(data, test, y[test]) > 0).all()

    flat = DistributionModel(["signal", "noise"], ["noise"], alpha_mean=1e9, alpha_scale=1e9).fit(data, fit, y[fit])
    flat_mu, flat_sigma = flat.distribution(data, test)
    assert np.ptp(flat_mu) < 1e-3 * np.ptp(mu) and np.corrcoef(np.log(flat_sigma), np.log(sigma[test]))[0, 1] > 0.9
    assert set(flat.coefficients()["scale"]) == {*HAR_FEATURES, "noise"}  # 벌점이 커도 HAR 폭은 남는다


def test_distribution_model_starts_from_current_price_survives_bad_inputs_and_recalibrates():
    rng = np.random.default_rng(1)
    n = 2000
    data = pd.DataFrame({"noise": rng.normal(size=n), **{name: rng.normal(size=n) for name in HAR_FEATURES}})
    y = 0.03 + 0.05 * rng.standard_t(4, size=n)  # 학습 구간에 평균 추세가 있어도
    fit = np.arange(1500)
    model = DistributionModel(["noise"], ["noise"], alpha_mean=1e9).fit(data, fit, y[fit])
    test = np.arange(1500, n)
    assert np.allclose(model.predict(data, test), 0, atol=1e-6)  # 가운데는 현재가에서 출발한다
    assert np.allclose(model.prob_up(data, test), 0.5, atol=0.01)  # 모양의 중앙값이 0이라 방향을 말하지 않는다

    spoiled = data.copy()
    spoiled.loc[test[0], "noise"] = 1e6  # 오류 시세 같은 극단 입력
    sigma = model.distribution(spoiled, test)[1]
    assert np.isfinite(sigma).all() and sigma[0] < 10 * np.median(sigma)  # 입력을 잘라 폭이 터지지 않는다

    narrow = model.quantiles(data, test)
    model.calibrate(2 * model.residuals(data, test, y[test]))  # 표본 밖 잔차가 두 배 넓으면
    assert np.isclose(np.median(model.shape_), 0)
    assert np.all(np.diff(model.quantiles(data, test)[:, [0, 2]]) > np.diff(narrow[:, [0, 2]]))  # 범위도 넓어진다


def make_z_data(seed=0, n=600):
    """피처 둘과 z_4(첫 피처를 따르는 값)로 된 합성 표."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 2))
    z = 2 * x[:, 0] + rng.normal(size=n)
    return pd.DataFrame({"x1": x[:, 0], "x2": x[:, 1], "z_4": z}, index=pd.bdate_range("2010-01-01", periods=n))


@pytest.mark.parametrize("base, params", [("LogisticModel", None), ("LightGBMClassifier", {"n_estimators": 20})])
def test_three_class_model_gives_nonnegative_probabilities_summing_to_one(base, params):
    data = make_z_data()
    train, test = np.arange(400), np.arange(400, 600)
    z = data["z_4"].to_numpy()
    out = ThreeClassModel(["x1", "x2"], 4, base, params).fit(data, train, z[train]).predict(data, test)
    assert list(out.columns) == ["p_down", "p_flat", "p_up", "base_down", "base_flat", "base_up"]
    probs = out[["p_down", "p_flat", "p_up"]].to_numpy()
    assert len(out) == len(test) and (probs >= 0).all()
    np.testing.assert_allclose(probs.sum(axis=1), 1)
    label = three_class(z[train], 4)
    rates = [np.mean(label == -1), np.mean(label == 0), np.mean(label == 1)]
    np.testing.assert_allclose(out[["base_down", "base_flat", "base_up"]].to_numpy(), np.tile(rates, (len(test), 1)))


def test_trend_only_model_ignores_flat_training_rows():
    data = make_z_data()
    train, test = np.arange(400), np.arange(400, 600)
    z = data["z_4"].to_numpy()
    flat = train[three_class(z[train], 4) == 0]
    changed = data.copy()
    changed.iloc[flat, :2] = np.random.default_rng(1).normal(5, 3, (len(flat), 2))
    pred = TrendOnlyModel(["x1", "x2"], 4, "LogisticModel").fit(data, train, z[train]).predict(data, test)
    again = TrendOnlyModel(["x1", "x2"], 4, "LogisticModel").fit(changed, train, z[train]).predict(changed, test)
    assert len(flat) > 0 and pred.shape == (len(test),) and ((pred >= 0) & (pred <= 1)).all()
    np.testing.assert_allclose(pred, again)


def test_both_models_run_through_walk_forward():
    data = make_z_data()
    folds = [(2011, np.arange(300), np.arange(300, 450)), (2012, np.arange(450), np.arange(450, 600))]
    config = {"features": ["x1", "x2"], "horizon": 4, "base": "LogisticModel"}
    three = walk_forward(data, folds, ThreeClassModel, config, "z_4")
    assert {"p_down", "p_flat", "p_up", "base_down", "base_flat", "base_up", "y", "year",
            "train_up_rate"} <= set(three.columns)
    assert len(three) == 300
    trend = walk_forward(data, folds, TrendOnlyModel, config, "z_4")
    assert "pred" in trend.columns and len(trend) == 300


BASES = [("LogisticModel", None), ("LightGBMClassifier", {"n_estimators": 20})]


@pytest.mark.parametrize("base, params", BASES)
def test_bundle_pair_model_matches_the_classifier_trained_on_each_bundle(base, params):
    data = make_z_data()
    train, test = np.arange(400), np.arange(400, 600)
    z = data["z_4"].to_numpy()
    classifier = {"LogisticModel": LogisticModel, "LightGBMClassifier": LightGBMClassifier}[base]
    # z_4는 x1을 따르므로 x1을 extra에 두어야 두 묶음의 예측이 확실히 갈린다
    out = BundlePairModel(["x2"], ["x1"], base, params).fit(data, train, z[train]).predict(data, test)
    alone = classifier(["x2"], **(params or {})).fit(data, train, z[train]).predict(data, test)
    both = classifier(["x2", "x1"], **(params or {})).fit(data, train, z[train]).predict(data, test)
    assert isinstance(out, pd.DataFrame) and list(out.columns) == ["p_base", "p_tail"] and len(out) == len(test)
    np.testing.assert_allclose(out["p_base"], alone)
    np.testing.assert_allclose(out["p_tail"], both)
    assert not np.allclose(alone, both)  # 두 묶음이 실제로 다른 예측을 내야 위 비교가 무언가를 확인한다


@pytest.mark.parametrize("base, params", BASES)
def test_bundle_pair_model_runs_through_walk_forward(base, params):
    data = make_z_data()
    folds = [(2011, np.arange(300), np.arange(300, 450)), (2012, np.arange(450), np.arange(450, 600))]
    config = {"features": ["x1"], "extra": ["x2"], "base": base, "params": params}
    table = walk_forward(data, folds, BundlePairModel, config, "z_4")
    assert {"p_base", "p_tail", "y", "year", "train_up_rate"} <= set(table.columns) and len(table) == 300
    assert table[["p_base", "p_tail"]].notna().all().all()


# --- PooledPairModel (Run 5) ---
# 아직 없는 클래스라 테스트 함수 안에서 가져온다. 그래야 이 파일의 다른 테스트 수집이 깨지지 않는다.

POOLED_ASSETS = ["KC", "SB", "CC"]


def make_pooled_data(seed=0, start="2005-06-01", end="2013-12-31"):
    """build_pooled의 모양을 흉내 낸 합성 표: 같은 날짜가 자산 수만큼 겹치고, 같은 날짜 안에서는 자산 순서다.

    KC의 z_4는 x1을 따르고 다른 자산은 x1의 반대로 움직인다. 그래서 KC만 배운 분류기와 모두를 배운
    분류기의 예측이 갈린다. 자산마다 z_4를 다르게 옮겨 상승 비율도 다르게 한다.
    """
    dates = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    parts = []
    for slope, shift, asset in zip([2.0, -2.0, -1.0], [0.0, 0.8, -0.8], POOLED_ASSETS):
        x = rng.normal(size=(len(dates), 2))
        z = slope * x[:, 0] + shift + rng.normal(size=len(dates))
        parts.append(pd.DataFrame({"asset": asset, "x1": x[:, 0], "x2": x[:, 1], "z_4": z,
                                   "target_date_4": pd.Series(dates).shift(-4).to_numpy(),
                                   "order": POOLED_ASSETS.index(asset)}, index=dates))
    data = pd.concat(parts).rename_axis("date").sort_values(["date", "order"], kind="stable").drop(columns="order")
    data.iloc[-4 * len(POOLED_ASSETS):, data.columns.get_loc("z_4")] = np.nan  # 목표일이 없는 마지막 행
    return data


def pooled_split(data):
    dates = data.index
    train = np.flatnonzero(dates < "2010-01-01")
    test = np.flatnonzero((dates >= "2010-01-01") & (dates < "2011-01-01"))
    return train, test


@pytest.mark.parametrize("base, params", BASES)
def test_pooled_pair_model_matches_classifier_trained_on_kc_rows_and_on_all_rows(base, params):
    from coffee.models import PooledPairModel

    data = make_pooled_data()
    train, test = pooled_split(data)
    z = data["z_4"].to_numpy()
    kc = train[data["asset"].to_numpy()[train] == "KC"]
    classifier = {"LogisticModel": LogisticModel, "LightGBMClassifier": LightGBMClassifier}[base]
    out = PooledPairModel(["x1", "x2"], base, params).fit(data, train, z[train]).predict(data, test)
    single = classifier(["x1", "x2"], **(params or {})).fit(data, kc, z[kc]).predict(data, test)
    pooled = classifier(["x1", "x2"], **(params or {})).fit(data, train, z[train]).predict(data, test)
    assert isinstance(out, pd.DataFrame) and len(out) == len(test)
    assert list(out.columns) == ["asset", "p_single", "p_pooled", "base"]
    np.testing.assert_allclose(out["p_single"], single)
    np.testing.assert_allclose(out["p_pooled"], pooled)
    assert not np.allclose(single, pooled)  # 두 분류기가 실제로 다른 예측을 내야 위 비교가 무언가를 확인한다


def test_pooled_pair_model_gives_each_row_its_asset_and_that_assets_training_up_rate():
    from coffee.models import PooledPairModel

    data = make_pooled_data()
    train, test = pooled_split(data)
    z = data["z_4"].to_numpy()
    asset = data["asset"].to_numpy()
    out = PooledPairModel(["x1", "x2"], "LogisticModel").fit(data, train, z[train]).predict(data, test)
    assert list(out["asset"]) == list(asset[test])
    rates = {name: float(np.mean(z[train][asset[train] == name] > 0)) for name in POOLED_ASSETS}
    assert len(set(rates.values())) == len(POOLED_ASSETS)  # 자산마다 비율이 달라야 자산별 기준선을 확인한다
    np.testing.assert_allclose(out["base"], [rates[name] for name in asset[test]])


def test_pooled_pair_model_rejects_evaluation_asset_missing_from_training_rows():
    from coffee.models import PooledPairModel

    data = make_pooled_data()
    train, test = pooled_split(data)
    z = data["z_4"].to_numpy()
    train = train[data["asset"].to_numpy()[train] != "CC"]  # 평가 행에는 CC가 있다
    model = PooledPairModel(["x1", "x2"], "LogisticModel").fit(data, train, z[train])
    with pytest.raises(KeyError):
        model.predict(data, test)


@pytest.mark.parametrize("base, params", BASES)
def test_pooled_pair_model_runs_through_explore_folds_and_walk_forward(base, params):
    from coffee.models import PooledPairModel
    from coffee.validation import explore_folds

    data = make_pooled_data()
    folds = explore_folds(data, ["x1", "x2"], "z_4", "target_date_4")
    assert [year for year, _, _ in folds] == [2012, 2013]
    config = {"features": ["x1", "x2"], "base": base, "params": params}
    table = walk_forward(data, folds, PooledPairModel, config, "z_4")
    assert {"asset", "p_single", "p_pooled", "base", "y", "year", "train_up_rate"} <= set(table.columns)
    assert len(table) == sum(len(test) for _, _, test in folds)
    assert table[["p_single", "p_pooled", "base"]].notna().all().all()
    assert set(table["asset"]) == set(POOLED_ASSETS)


def test_chronological_split_enforces_horizon_target_date_and_gap_embargo():
    dates = pd.bdate_range("2015-01-01", periods=400)
    targets = pd.Series(dates, index=dates).shift(-120)
    data = pd.DataFrame({"x": np.arange(len(dates), dtype=float), "target_date_120": targets}, index=dates)
    rows = np.arange(260)  # 0..259 모두 target_date_120 이 채워져 있음
    y = np.zeros(len(rows))

    # lookback=40 이어도 horizon=120 이면 target_date_120 >= validation 시작일인 행을 제거한다
    tr, _, va, _ = _chronological_split(data, rows, y, min_gap=40, horizon=120, target_date_col="target_date_120")
    assert va is not None and len(tr) >= 16
    assert (pd.to_datetime(data["target_date_120"].iloc[tr]) < data.index[va[0]]).all()
    assert va[0] - tr[-1] >= 120

    # target_date 열이 없어도 gap = max(min_gap, horizon) = 120 간격을 지킨다
    tr2, _, va2, _ = _chronological_split(data[["x"]], rows, y, min_gap=40, horizon=120)
    assert va2 is not None and va2[0] - tr2[-1] >= 120


def test_distribution_eval_wrapper_and_oos_calibration_are_causal(sources):
    from coffee.dataset import build_serving_dataset

    ops = {k: v for k, v in sources.items() if not k.startswith("candidate_")}
    data = build_serving_dataset(ops, horizons=(20,))
    mean_spec = {
        "class": "ForecastCombinationModel",
        "params": {
            "features": ["ret_20", "vol_20"], "horizon": 20, "method": "mean",
            "sign_priors": {"ret_20": 1}, "inner_filter": False, "inner_shrink": False,
            "alpha": 100.0, "target_date_col": "target_date_20",
        },
    }
    folds = explore_folds(data, ["ret_20", "vol_20"] + list(HAR_FEATURES), "y_20", "target_date_20")
    assert len(folds) >= 2
    table = walk_forward(
        data, folds[-2:], DistributionEvalModel,
        {"mean_model": mean_spec, "horizon": 20, "target_date_col": "target_date_20", "min_history_years": 2},
        "y_20",
    )
    expected_cols = {"mu_m", "sigma_m", "sigma_b1", "low", "mid", "high", "prob_up", "y", "year", "train_up_rate"}
    assert expected_cols <= set(table.columns)
    assert table[list(expected_cols)].notna().all().all()
    assert np.all(table["low"] <= table["mid"]) and np.all(table["mid"] <= table["high"])

    # fit_oos_calibrated는 넘긴 rows 안에서만 OOS 잔차 모양을 보정한다(미래 행 변조에 불변)
    year_tr, tr_rows, _ = folds[-1]
    spoiled = data.copy()
    later = spoiled.index >= f"{year_tr}-01-01"
    spoiled.loc[later, "y_20"] = 9.0

    m1 = HorizonDistributionModel(mean_spec, horizon=20).fit_oos_calibrated(
        data, tr_rows, data["y_20"].to_numpy()[tr_rows], target_date_col="target_date_20", start_year=2012
    )
    m2 = HorizonDistributionModel(mean_spec, horizon=20).fit_oos_calibrated(
        spoiled, tr_rows, spoiled["y_20"].to_numpy()[tr_rows], target_date_col="target_date_20", start_year=2012
    )
    np.testing.assert_allclose(m1.shape_, m2.shape_)
    # crps_from_shape가 HorizonDistributionModel.crps와 정확히 일치한다
    np.testing.assert_allclose(
        m1.crps(data, tr_rows[:20], data["y_20"].to_numpy()[tr_rows[:20]]),
        crps_from_shape(*m1.distribution(data, tr_rows[:20]), m1.shape_, data["y_20"].to_numpy()[tr_rows[:20]]),
    )


def _simulate_garch(n, omega, alpha, beta, seed=0):
    rng = np.random.default_rng(seed)
    r, var = np.empty(n), omega / (1 - alpha - beta)
    for t in range(n):
        r[t] = np.sqrt(var) * rng.standard_normal()
        var = omega + alpha * r[t] ** 2 + beta * var
    return r


def test_garch11_filter_matches_loop_and_fit_recovers_parameters():
    from coffee.research_models import garch11_fit, garch11_mean_variance, garch11_variance

    r = _simulate_garch(6000, omega=0.05, alpha=0.08, beta=0.90)
    s2 = garch11_variance(r, 0.05, 0.08, 0.90, start_var=1.0)
    loop = [1.0]
    for value in r:
        loop.append(0.05 + 0.08 * value ** 2 + 0.90 * loop[-1])
    assert np.allclose(s2, loop)

    omega, alpha, beta = garch11_fit(r)
    assert abs(alpha - 0.08) < 0.03 and abs(beta - 0.90) < 0.04 and alpha + beta < 1
    # 1일 평균은 다음 날 분산 그대로, 아주 긴 지평은 장기 분산으로 수렴한다
    assert np.isclose(garch11_mean_variance(3.0, omega, alpha, beta, 1), 3.0)
    assert np.isclose(garch11_mean_variance(3.0, omega, alpha, beta, 100000), omega / (1 - alpha - beta), rtol=1e-3)
    # 중간 지평은 k일 뒤 분산 예측 LR + (α+β)^(k−1)(σ²−LR)를 1..h일 평균한 값과 같다
    long_run = omega / (1 - alpha - beta)
    brute = np.mean([long_run + (alpha + beta) ** (k - 1) * (3.0 - long_run) for k in range(1, 21)])
    assert np.isclose(garch11_mean_variance(3.0, omega, alpha, beta, 20), brute)


def test_volatility_panel_uses_only_returns_known_at_origin(sources):
    from coffee.dataset import build
    from coffee.research_models import VolatilityPanel

    data = build(sources)
    data["v_20"] = np.log(data["ret"].rolling(20, min_periods=19).std().shift(-20))
    rows = np.flatnonzero((data[HAR_FEATURES + ["v_20"]].notna().all(axis=1)).to_numpy())
    train, test = rows[(rows >= 60) & (rows < 300)], rows[(rows >= 320) & (rows < 340)]
    y = data["v_20"].to_numpy()
    panel = VolatilityPanel(20, "log_vol_20", target_date_col="target_date_20").fit(data, train, y[train])
    panel.garch_ = (0.05, 0.08, 0.90)  # 합성 수익률은 군집이 없어 추정 α가 0이다. 과거에 반응하는 모수로 바꿔 검사한다
    full = panel.predict(data, test)
    assert list(full.columns) == VolatilityPanel.COLUMNS and np.isfinite(full.to_numpy()).all()

    # 기준일 t까지만 남긴 자료로 낸 예측이 전체 자료로 낸 예측과 같다(수익률이 없는 기준일 포함)
    gap = next(int(r) for r in rows if r > 340 and np.isnan(data["ret"].iloc[r]))
    for t in list(test) + [gap]:
        alone = panel.predict(data.iloc[:t + 1], np.array([t]))
        assert np.allclose(alone[["ewma", "garch"]].to_numpy(), panel.predict(data, np.array([t]))[["ewma", "garch"]].to_numpy())

    # GARCH는 학습 창(첫 학습 기준일 ~ 마지막 목표일) 밖의 수익률을 보지 않는다
    last_target = pd.to_datetime(data["target_date_20"]).iloc[train].max()
    outside = (data.index < data.index[train[0]]) | (data.index > last_target)
    changed = data.copy()
    changed.loc[outside, "ret"] = changed.loc[outside, "ret"] * 5
    refit = VolatilityPanel(20, "log_vol_20", target_date_col="target_date_20").fit(changed, train, y[train])
    base = VolatilityPanel(20, "log_vol_20", target_date_col="target_date_20").fit(data, train, y[train])
    assert refit.garch_ == base.garch_ and refit.ret_mean_ == base.ret_mean_ and refit.start_var_ == base.start_var_


def test_width_distribution_model_options(sources):
    from coffee.dataset import build
    from coffee.research_models import WidthDistributionModel

    data = build(sources)
    rows = np.flatnonzero((data[HAR_FEATURES + ["y_20"]].notna().all(axis=1)).to_numpy())
    train, test = rows[(rows >= 60) & (rows < 300)], rows[(rows >= 320) & (rows < 340)]
    y = data["y_20"].to_numpy()
    with pytest.raises(ValueError):
        WidthDistributionModel(Naive(), horizon=20, width="ewma")

    model = WidthDistributionModel(Naive(), horizon=20, width="blend").fit(data, train, y[train])
    model.garch_ = (0.05, 0.08, 0.90)  # 합성 수익률은 군집이 없어 α가 0으로 추정된다. 과거에 반응하는 모수로 검사한다
    _, s_blend = model.distribution(data, test)
    model.width = "garch"
    _, s_garch = model.distribution(data, test)
    model.width = "har"
    _, s_har = model.distribution(data, test)
    assert np.allclose(s_blend, np.sqrt(s_har * s_garch)) and not np.allclose(s_garch, s_har)
    # 'har'는 부모(현행 서빙 모델)와 같은 폭이다
    parent = HorizonDistributionModel(Naive(), horizon=20).fit(data, train, y[train])
    assert np.allclose(parent.distribution(data, test)[1], s_har)

    # GARCH 폭은 기준일 t까지의 수익률만 쓴다(수익률이 없는 기준일 포함)
    model.width = "garch"
    gap = next(int(r) for r in rows if r > 340 and np.isnan(data["ret"].iloc[r]))
    for t in list(test) + [gap]:
        alone = model.distribution(data.iloc[:t + 1], np.array([t]))[1]
        assert np.allclose(alone, model.distribution(data, np.array([t]))[1])


def test_width_comparison_shares_center_and_differs_only_in_width(sources):
    from coffee.dataset import build
    from coffee.research_models import WIDTHS, WidthComparison

    data = build(sources)
    rows = np.flatnonzero((data[HAR_FEATURES + ["y_20"]].notna().all(axis=1)).to_numpy())
    train, test = rows[rows < 300], rows[(rows >= 320) & (rows < 340)]
    model = WidthComparison(Naive(), horizon=20, min_history_years=0).fit(data, train, data["y_20"].to_numpy()[train])
    table = model.predict(data, test)
    assert set(table.columns) == {f"{k}_{w}" for k in ("low", "high", "crps") for w in WIDTHS}
    assert np.isfinite(table.to_numpy()).all() and (table["crps_har"] >= 0).all()
    mus = [m.distribution(data, test)[0] for m in model.models_.values()]
    assert all(np.allclose(mus[0], mu) for mu in mus[1:])  # 중심은 세 후보가 같다


def test_refresh_comparison_fixed_uses_only_rows_up_to_fixed_end(sources):
    from coffee.dataset import build
    from coffee.research_models import RefreshComparison

    data = build(sources)
    rows = np.flatnonzero((data[HAR_FEATURES + ["y_20"]].notna().all(axis=1)).to_numpy())
    train, test = rows[rows < 500], rows[(rows >= 520) & (rows < 540)]
    y = data["y_20"].to_numpy()
    fixed_end = "2015-06-30"
    model = RefreshComparison(Naive(), horizon=20, fixed_end=fixed_end, min_history_years=0).fit(data, train, y[train])
    table = model.predict(data, test)
    assert set(table.columns) == {f"{k}_{m}" for k in ("low", "high", "crps") for m in RefreshComparison.METHODS}
    assert np.isfinite(table.to_numpy()).all()

    # 고정은 fixed_end 뒤에 목표일이 있는 학습 행을 바꿔도 그대로다
    tdate = pd.to_datetime(data["target_date_20"])
    later = train[(tdate.iloc[train] > pd.Timestamp(fixed_end)).to_numpy()]
    assert len(later) > 0
    changed = y.copy()
    changed[later] = changed[later] + 0.3
    again = RefreshComparison(Naive(), horizon=20, fixed_end=fixed_end, min_history_years=0).fit(data, train, changed[train])
    assert np.allclose(again.predict(data, test)["crps_fixed"], table["crps_fixed"])
    assert not np.allclose(again.predict(data, test)["low_updated"], table["low_updated"])

    # oos_start_year를 주면 그 해부터의 표본 밖 잔차로 Z를 만든다(동결 번들과 같은 규칙)
    keep = train[(tdate.iloc[train] <= pd.Timestamp(fixed_end)).to_numpy()]
    bundle_like = HorizonDistributionModel(Naive(), horizon=20).fit_oos_calibrated(
        data, keep, y[keep], target_date_col="target_date_20", start_year=2015)
    pinned = RefreshComparison(Naive(), horizon=20, fixed_end=fixed_end, oos_start_year=2015).fit(data, train, y[train])
    assert np.allclose(pinned.models_["fixed"].quantiles(data, test), bundle_like.quantiles(data, test))

def test_online_calibration_uses_only_residuals_settled_by_origin(sources):
    from coffee.dataset import build
    from coffee.research_models import OnlineDistributionModel

    data = build(sources)
    rows = np.flatnonzero((data[HAR_FEATURES + ["y_20"]].notna().all(axis=1)).to_numpy())
    train = rows[rows < 300]
    y = data["y_20"].to_numpy()
    train_end = data["target_date_20"].iloc[train].max()
    model = HorizonDistributionModel(Naive(), horizon=20).fit(data, train, y[train])
    frozen = model.quantiles(data, rows[-5:])
    online = OnlineDistributionModel.from_fitted(model, train_end, window=60, minimum=30)
    later = rows[rows > 420][:20]

    # 확정 잔차가 최소보다 적은 기준일은 동결한 모양 그대로다
    first = rows[rows > 300][:1]
    assert np.allclose(online.quantiles(data, first), model.quantiles(data, first))
    # 충분히 쌓이면 모양이 바뀐다
    assert not np.allclose(online.quantiles(data, later), model.quantiles(data, later))
    # 기준일 뒤에야 확정되는 타깃을 바꿔도 그 기준일의 범위·CRPS·상승 확률은 그대로다
    t = later[-1]
    changed = data.copy()
    unsettled = pd.to_datetime(changed["target_date_20"]) > changed.index[t]
    changed.loc[unsettled, "y_20"] = changed.loc[unsettled, "y_20"] * 3
    for method in ("quantiles", "prob_up", "spread"):
        assert np.allclose(getattr(online, method)(changed, np.array([t])), getattr(online, method)(data, np.array([t])))
    # 원래 모델은 바뀌지 않는다
    assert np.allclose(model.quantiles(data, rows[-5:]), frozen)


def test_online_calibration_comparison_columns(sources):
    from coffee.dataset import build
    from coffee.research_models import OnlineCalibrationComparison

    data = build(sources)
    rows = np.flatnonzero((data[HAR_FEATURES + ["y_20"]].notna().all(axis=1)).to_numpy())
    train, test = rows[rows < 500], rows[(rows >= 520) & (rows < 540)]
    model = OnlineCalibrationComparison(Naive(), horizon=20, fixed_end="2015-06-30", min_history_years=0)
    table = model.fit(data, train, data["y_20"].to_numpy()[train]).predict(data, test)
    assert set(table.columns) == {f"{k}_{m}" for k in ("low", "high", "crps") for m in OnlineCalibrationComparison.METHODS}
    assert np.isfinite(table.to_numpy()).all()

    # oos_start_year를 주면 동결 Z를 그 해부터의 표본 밖 잔차로 만든다(동결 번들과 같은 규칙)
    y = data["y_20"].to_numpy()
    keep = train[(pd.to_datetime(data["target_date_20"]).iloc[train] <= pd.Timestamp("2015-06-30")).to_numpy()]
    bundle_like = HorizonDistributionModel(Naive(), horizon=20).fit_oos_calibrated(
        data, keep, y[keep], target_date_col="target_date_20", start_year=2015)
    pinned = OnlineCalibrationComparison(Naive(), horizon=20, fixed_end="2015-06-30", oos_start_year=2015).fit(data, train, y[train])
    assert np.allclose(pinned.models_["frozen"].quantiles(data, test), bundle_like.quantiles(data, test))
    default = OnlineCalibrationComparison(Naive(), horizon=20, fixed_end="2015-06-30").fit(data, train, y[train])  # 2017년부터라 표본 밖 잔차 없음
    assert not np.allclose(pinned.models_["frozen"].quantiles(data, test), default.models_["frozen"].quantiles(data, test))
