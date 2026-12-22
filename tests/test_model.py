import numpy as np
import pandas as pd
import pytest

from coffee.config import ARTIFACTS_DIR, HORIZONS, SETTINGS
from coffee.evaluate import GRID
from coffee.features import CLIMATE, SIGNS
from coffee.model import LinearCenter, NoChange, PriceRangeModel, load_models, past_years, save_models, shrink_weight

LAST_YEAR = pd.Timestamp("2015-12-31")


def test_past_years_never_learns_from_results_not_yet_known():
    dates = pd.bdate_range("2006-01-02", "2015-12-31")
    target_date = (dates + pd.Timedelta(days=90)).to_numpy()
    splits = list(past_years(dates.year.to_numpy(), target_date))
    assert len(splits) == 7  # 10년 가운데 앞의 3년은 배우기만 한다
    for train, test in splits:
        assert target_date[train].max() < dates[test].min().to_datetime64()


def test_changing_the_future_does_not_change_the_fitted_model(trained):
    data, models = trained
    changed = data.copy()
    unknown = changed["target_date_20"] > LAST_YEAR
    changed.loc[unknown, "y_20"] = 9.9
    again = PriceRangeModel(20, LinearCenter(), first_error_year=2014).fit(changed, LAST_YEAR)
    rows = np.arange(len(data) - 50, len(data))
    np.testing.assert_array_equal(again.quantiles(changed, rows), models[20].quantiles(data, rows))


def test_past_errors_come_from_years_the_center_had_not_seen(trained):
    class OnlyLater(NoChange):
        """배운 결과가 나온 날보다 뒤의 기준일만 예측하는지 확인한다."""
        def fit(self, data, rows, y, target_date):
            self.last_known = target_date.max()
            return self

        def predict(self, data, rows):
            assert (data.index[rows] > self.last_known).all()
            return super().predict(data, rows)

    PriceRangeModel(20, OnlyLater(), first_error_year=2012).fit(trained[0], LAST_YEAR)


@pytest.mark.parametrize("horizon", HORIZONS)
def test_range_price_and_probability_come_from_one_distribution(trained, horizon):
    data, models = trained
    model, rows = models[horizon], np.arange(len(data) - 200, len(data))
    q = model.quantiles(data, rows, GRID)
    assert (np.diff(q, axis=1) >= 0).all()
    # 분위 지점을 넘을 확률은 1 − 분위
    assert np.allclose(model.prob_above(data, rows, q[:, 17]), 0.1, atol=0.01)
    up = model.prob_above(data, rows, 0.0)
    assert ((up > 0.5) == (q[:, 9] > 0))[np.abs(up - 0.5) > 0.01].all()


@pytest.mark.parametrize("horizon", HORIZONS)
def test_contributions_add_up_to_the_center(trained, horizon):
    data, models = trained
    center, rows = models[horizon].center_, np.arange(len(data) - 100, len(data))
    gap = center.contributions(data, rows).sum(axis=1) - center.predict(data, rows)
    assert np.ptp(gap) < 1e-3 and np.abs(gap).max() < 0.01  # 트리는 기준값(학습 평균)만큼만 다르다


def test_slopes_against_economic_knowledge_are_dropped(trained):
    slopes = trained[1][20].center_.slopes_
    signs = np.array([SIGNS.get(name, 0) for name in CLIMATE])
    assert (slopes * signs >= 0).all() and (slopes[signs != 0] == 0).any()


def test_a_late_feature_does_not_break_the_forecast(trained):
    data, models = trained
    late = data.copy()
    late.loc[late.index[-1], ["br_rain90_z", "ret_20"]] = np.nan
    for model in models.values():
        assert np.isfinite(model.quantiles(late, [len(late) - 1])).all()


def test_shrink_weight_trusts_only_what_worked():
    y = np.array([1.0, -1.0, 2.0])
    assert shrink_weight(y, y) == 1.0 and shrink_weight(y, -y) == 0.0 and shrink_weight(y, 2 * y) == 0.5
    assert shrink_weight(y, np.zeros(3)) == 0.0


def test_saved_models_are_checked_by_hash(trained, tmp_path):
    data, models = trained
    save_models(tmp_path, models, {"train_end": "2015-12-31"})
    loaded, metadata = load_models(tmp_path)
    rows = np.arange(len(data) - 5, len(data))
    np.testing.assert_array_equal(loaded[60].quantiles(data, rows), models[60].quantiles(data, rows))
    (tmp_path / "h20.joblib").write_bytes(b"broken")
    with pytest.raises(ValueError, match="해시"):
        load_models(tmp_path)


def test_served_files_match_their_metadata():
    models, metadata = load_models(ARTIFACTS_DIR / SETTINGS["model_version"])
    assert sorted(models) == list(HORIZONS) and metadata["train_end"] == "2021-12-31"
    for h, model in models.items():
        described = metadata["horizons"][str(h)]
        assert model.features == described["features"]
        assert (model.train_rows_, len(model.errors_)) == (described["train_rows"], described["error_rows"])
