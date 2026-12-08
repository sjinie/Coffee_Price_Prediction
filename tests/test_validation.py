"""탐색·리허설·봉인 구간의 분할, 개봉 기록, 고정 설정 walk-forward, 2분류 판정의 계약."""
import copy
import inspect
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from coffee import evaluate, validation
from coffee.config import TRAIN_START
from coffee.validation import N_RESAMPLE, binary_verdict, explore_folds, open_period, walk_forward

H = 2  # 2거래일 뒤: 2026-12-30(수) → 2027-01-01(금), 2021-12-30(목) → 2022-01-03(월)
FEATURES, TARGET, TARGET_DATE = ["x"], f"y_{H}", f"target_date_{H}"


def make_data(seed=0) -> pd.DataFrame:
    """기준일 인덱스, 피처 하나, 타깃, 목표일로 된 합성 표. TRAIN_START 전 행과 결측 행을 일부러 넣는다."""
    dates = pd.bdate_range("2005-06-01", "2030-12-31")
    rng = np.random.default_rng(seed)
    data = pd.DataFrame({"x": rng.normal(0, 1, len(dates)), TARGET: rng.normal(0, 0.02, len(dates))}, index=dates)
    data[TARGET_DATE] = pd.Series(dates).shift(-H).to_numpy()
    data.iloc[-H:, data.columns.get_loc(TARGET)] = np.nan
    data.loc["2015-06-15", "x"] = np.nan
    data.loc["2016-03-01", TARGET] = np.nan
    # 리허설 구간 끝의 경계 행: 기준일은 2026년이지만 목표일은 2027년
    assert data.loc["2026-12-30", TARGET_DATE] == pd.Timestamp("2027-01-01")
    return data


def make_model_class(pred=0.01):
    """받은 설정과 행 번호를 기록하고 상수를 예측하는 모델. 테스트마다 새 클래스라 기록이 섞이지 않는다."""
    class Recorder:
        instances = []

        def __init__(self, **config):
            self.received = config
            self.config = copy.deepcopy(config)  # 만들어질 때 받은 설정
            self.fit_rows = self.fit_y = self.predict_rows = None
            Recorder.instances.append(self)

        def fit(self, data, rows, y):
            self.fit_rows, self.fit_y = np.asarray(rows), np.asarray(y, float)
            return self

        def predict(self, data, rows):
            self.predict_rows = np.asarray(rows)
            return np.full(len(rows), pred)

    return Recorder


def target_dates(data, rows):
    return pd.DatetimeIndex(data[TARGET_DATE].to_numpy()[rows])


def assert_fold_rules(data, year, train, test, last_year):
    """fold 규칙: 학습은 TRAIN_START 이후·목표일 Y−1년 말 이하, 평가는 기준일 Y년·목표일 구간 끝 이하, 결측 없음."""
    assert len(train) and len(test)
    assert data.index[train].min() >= TRAIN_START
    assert target_dates(data, train).max() <= pd.Timestamp(f"{year - 1}-12-31")
    assert (data.index[test].year == year).all()
    assert target_dates(data, test).max() <= pd.Timestamp(f"{last_year}-12-31")
    for rows in (train, test):
        assert data[FEATURES + [TARGET]].iloc[rows].notna().all().all()


def read_log(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def opener(data, log_path, model_class, config=None, score=None, **overrides):
    """open_period를 같은 합성 자료로 부르는 도우미."""
    args = dict(period="rehearsal", run="run-1", candidate="상수", reason="리허설 확인", data=data, features=FEATURES,
                target=TARGET, target_date=TARGET_DATE, model_class=model_class,
                config={"level": 0.3, "tags": ["a"]} if config is None else config,
                score=score or (lambda table: {"rows": len(table)}), log_path=log_path)
    return open_period(**{**args, **overrides})


# --- 8(a) 탐색 분할은 2021년을 넘지 않는다 ---

def test_explore_folds_has_no_argument_to_choose_a_period():
    assert list(inspect.signature(explore_folds).parameters) == ["data", "features", "target", "target_date"]
    assert validation.PERIODS == {"explore": (2012, 2021), "rehearsal": (2022, 2026), "sealed": (2027, 2030)}


def test_explore_folds_never_reach_past_2021():
    data = make_data()
    folds = explore_folds(data, FEATURES, TARGET, TARGET_DATE)
    assert [year for year, _, _ in folds] == list(range(2012, 2022))
    for year, train, test in folds:
        for rows in (train, test):
            assert data.index[rows].max() <= pd.Timestamp("2021-12-31")
            assert target_dates(data, rows).max() <= pd.Timestamp("2021-12-31")
    last_test = data.index[folds[-1][2]]
    # 기준일은 2021년이지만 목표일이 2022-01-03인 행은 빠지고, 목표일이 2021-12-31인 행은 남는다
    assert pd.Timestamp("2021-12-30") not in last_test and pd.Timestamp("2021-12-29") in last_test


def test_rehearsal_drops_evaluation_row_whose_target_is_in_2027(tmp_path):
    data, seen = make_data(), []
    opener(data, tmp_path / "openings.jsonl", make_model_class(),
           score=lambda table: seen.append(table.copy()) or {"ok": True})
    index = seen[0].index
    assert pd.Timestamp("2026-12-30") not in index  # 목표일 2027-01-01
    assert pd.Timestamp("2026-12-29") in index  # 목표일 2026-12-31
    assert index.min() >= pd.Timestamp("2022-01-01") and index.max() <= pd.Timestamp("2026-12-31")


# --- 8(b) 학습 행의 목표일은 fold의 학습 구간 끝을 넘지 않는다 ---

def test_explore_folds_follow_fold_rules():
    data = make_data()
    folds = explore_folds(data, FEATURES, TARGET, TARGET_DATE)
    for year, train, test in folds:
        assert_fold_rules(data, year, train, test, last_year=2021)
    # 학습 구간 끝 바로 앞 행: 기준일 2020-12-29(화) → 목표일 2020-12-31은 2021년 fold 학습에 들어간다
    year, train, _ = folds[-1]
    assert pd.Timestamp("2020-12-29") in data.index[train] and pd.Timestamp("2020-12-30") not in data.index[train]


@pytest.mark.parametrize("period", ["rehearsal", "sealed"])
def test_period_folds_follow_fold_rules(tmp_path, period):
    data, model_class = make_data(), make_model_class()
    opener(data, tmp_path / "openings.jsonl", model_class, period=period)
    first, last = validation.PERIODS[period]
    years = []
    for model in model_class.instances:
        year = int(data.index[model.predict_rows].year[0])
        years.append(year)
        assert_fold_rules(data, year, model.fit_rows, model.predict_rows, last_year=last)
    assert years == list(range(first, last + 1))


# --- 8(c) 리허설·봉인 구간은 open_period로만 열리고 열 때마다 기록된다 ---

def test_open_period_appends_one_line_and_returns_score(tmp_path):
    data, log_path, seen = make_data(), tmp_path / "openings.jsonl", []
    config = {"level": 0.3, "tags": ["a"]}

    def score(table):
        seen.append(table.copy())
        return {"rmse": 0.5}

    assert not log_path.exists()
    result = opener(data, log_path, make_model_class(), config=config, score=score, candidate="상수 0.01",
                    reason="리허설 첫 확인")
    assert result == {"rmse": 0.5}
    (entry,) = read_log(log_path)
    assert set(entry) == {"opened_at", "period", "run", "candidate", "reason", "model", "config", "result", "error"}
    assert entry["period"] == "rehearsal" and entry["run"] == "run-1"
    assert entry["candidate"] == "상수 0.01" and entry["reason"] == "리허설 첫 확인"
    assert entry["config"] == config and entry["result"] == {"rmse": 0.5} and entry["error"] is None
    assert entry["model"]
    pd.Timestamp(entry["opened_at"])  # 날짜로 읽힌다

    # 채점 함수는 그 구간 평가 행으로 만든 표만 받는다
    (table,) = seen
    assert {"y", "pred", "year", "train_up_rate"} <= set(table.columns)
    assert set(table["year"]) == {2022, 2023, 2024, 2025, 2026}
    assert table.index.min() >= pd.Timestamp("2022-01-01") and table.index.max() <= pd.Timestamp("2026-12-31")

    opener(data, log_path, make_model_class(), run="run-2")
    assert [line["run"] for line in read_log(log_path)] == ["run-1", "run-2"]


@pytest.mark.parametrize("period", ["explore", "test", ""])
def test_open_period_rejects_explore_and_unknown_periods(tmp_path, period):
    model_class = make_model_class()
    with pytest.raises(ValueError):
        opener(make_data(), tmp_path / "openings.jsonl", model_class, period=period)
    assert model_class.instances == []


@pytest.mark.parametrize("field", ["candidate", "reason"])
def test_open_period_requires_candidate_and_reason(tmp_path, field):
    model_class = make_model_class()
    with pytest.raises(ValueError):
        opener(make_data(), tmp_path / "openings.jsonl", model_class, **{field: ""})
    assert model_class.instances == []


def test_sealed_period_opens_only_once(tmp_path):
    data, log_path = make_data(), tmp_path / "openings.jsonl"
    opener(data, log_path, make_model_class(), period="sealed")
    model_class = make_model_class()
    with pytest.raises(RuntimeError):
        opener(data, log_path, model_class, period="sealed", run="run-2")  # 다른 Run이어도 두 번째는 안 된다
    assert model_class.instances == [] and len(read_log(log_path)) == 1


def test_sealed_period_refuses_when_log_already_has_sealed_entry(tmp_path):
    log_path = tmp_path / "openings.jsonl"
    log_path.write_text(json.dumps({"opened_at": "2026-01-01", "period": "sealed", "run": "run-0",
                                    "candidate": "이전", "reason": "이전", "model": "Recorder", "config": {},
                                    "result": None, "error": "ValueError"}) + "\n")
    model_class = make_model_class()
    with pytest.raises(RuntimeError):
        opener(make_data(), log_path, model_class, period="sealed")
    assert model_class.instances == []


def test_rehearsal_opens_once_per_run(tmp_path):
    data, log_path = make_data(), tmp_path / "openings.jsonl"
    opener(data, log_path, make_model_class(), run="run-1")
    model_class = make_model_class()
    with pytest.raises(RuntimeError):
        opener(data, log_path, model_class, run="run-1")
    assert model_class.instances == []
    opener(data, log_path, make_model_class(), run="run-2")
    assert [line["run"] for line in read_log(log_path)] == ["run-1", "run-2"]


def test_failed_model_is_logged_and_counts_as_an_opening(tmp_path):
    class Broken(make_model_class()):
        def fit(self, data, rows, y):
            raise ZeroDivisionError("학습 실패")

    data, log_path = make_data(), tmp_path / "openings.jsonl"
    with pytest.raises(ZeroDivisionError):
        opener(data, log_path, Broken)
    (entry,) = read_log(log_path)
    assert entry["result"] is None and "ZeroDivisionError" in entry["error"]

    model_class = make_model_class()
    with pytest.raises(RuntimeError):  # 실패한 시도도 한 번으로 센다
        opener(data, log_path, model_class)
    assert model_class.instances == []


def test_failed_score_is_logged(tmp_path):
    def score(table):
        raise KeyError("없는 열")

    log_path = tmp_path / "openings.jsonl"
    with pytest.raises(KeyError):
        opener(make_data(), log_path, make_model_class(), period="sealed", score=score)
    (entry,) = read_log(log_path)
    assert entry["period"] == "sealed" and entry["result"] is None and "KeyError" in entry["error"]




def _interrupt(table):
    raise KeyboardInterrupt


@pytest.mark.parametrize("score, error", [
    (_interrupt, KeyboardInterrupt),  # Exception이 아닌 예외로 채점이 끝난다
    (lambda table: {"value": object()}, TypeError),  # 채점 결과를 JSON으로 쓸 수 없다
])
def test_interrupted_or_unwritable_opening_is_logged_and_counted(tmp_path, score, error):
    log_path, calls = tmp_path / "openings.jsonl", []

    def counted(table):
        calls.append(len(table))
        return score(table)

    with pytest.raises(error):
        opener(make_data(), log_path, make_model_class(), period="sealed", score=counted)
    (entry,) = read_log(log_path)
    assert entry["result"] is None and entry["error"]

    with pytest.raises(RuntimeError):  # 끝나지 못한 시도도 한 번으로 센다
        opener(make_data(), log_path, make_model_class(), period="sealed", run="run-2", score=counted)
    assert len(calls) == 1

def test_sealed_period_opened_concurrently_scores_only_once(tmp_path):
    """두 호출이 동시에 봉인 구간을 열어도 한 호출만 채점하고, 다른 호출은 기록을 보고 멈춘다."""
    data, log_path, scored = make_data(), tmp_path / "openings.jsonl", []
    start = threading.Barrier(2)

    def score(table):
        scored.append(len(table))
        time.sleep(0.3)  # 첫 호출이 채점하는 동안 둘째 호출이 기록을 확인하도록 틈을 둔다
        return {"rows": len(table)}

    def open_once(run):
        start.wait(timeout=5)
        try:
            return opener(data, log_path, make_model_class(), period="sealed", run=run, score=score)
        except RuntimeError as exc:
            return exc

    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(open_once, ["run-a", "run-b"]))
    assert sum(isinstance(outcome, RuntimeError) for outcome in outcomes) == 1
    assert sum(isinstance(outcome, dict) for outcome in outcomes) == 1
    assert len(scored) == 1 and len(read_log(log_path)) == 1


@pytest.mark.parametrize("make_path", [
    lambda tmp_path: tmp_path,  # 기록 경로가 이미 있는 폴더
    lambda tmp_path: (tmp_path / "file").touch() or tmp_path / "file" / "openings.jsonl",  # 상위 경로가 파일
])
def test_open_period_fails_before_model_when_log_cannot_be_opened(tmp_path, make_path):
    model_class, scored = make_model_class(), []
    with pytest.raises(OSError):
        opener(make_data(), make_path(tmp_path), model_class, period="sealed",
               score=lambda table: scored.append(table) or {})
    assert model_class.instances == [] and scored == []

# --- 8(d) 고정된 설정으로 fold마다 새 모델을 맞춘다 ---

def test_walk_forward_builds_new_model_per_fold_with_same_config():
    data, model_class = make_data(), make_model_class(pred=0.01)
    folds = explore_folds(data, FEATURES, TARGET, TARGET_DATE)
    config = {"level": 0.3, "tags": ["a"]}
    table = walk_forward(data, folds, model_class, config, TARGET)

    assert len(model_class.instances) == len(folds)
    assert len({id(model) for model in model_class.instances}) == len(folds)
    y = data[TARGET].to_numpy()
    for model, (year, train, test) in zip(model_class.instances, folds):
        assert model.config == config
        assert np.array_equal(np.sort(model.fit_rows), np.sort(train))
        assert np.allclose(model.fit_y, y[model.fit_rows])
        assert np.array_equal(np.sort(model.predict_rows), np.sort(test))

    # 평가 행마다 한 줄, 인덱스는 기준일
    test_rows = np.concatenate([test for _, _, test in folds])
    assert len(table) == len(test_rows)
    assert table.index.sort_values().equals(data.index[test_rows].sort_values())
    assert np.allclose(table["y"], data.loc[table.index, TARGET]) and np.allclose(table["pred"], 0.01)
    for year, train, test in folds:
        in_year = table[table["year"] == year]
        assert len(in_year) == len(test)
        assert np.allclose(in_year["train_up_rate"], (y[train] > 0).mean())


def test_walk_forward_gives_each_fold_the_original_config():
    class Mutating(make_model_class()):
        def fit(self, data, rows, y):
            self.received["tags"].append("바뀜")  # 한 fold의 모델이 받은 설정을 고친다
            self.received["level"] = 99
            return super().fit(data, rows, y)

    data = make_data()
    config = {"level": 0.3, "tags": ["a"]}
    walk_forward(data, explore_folds(data, FEATURES, TARGET, TARGET_DATE), Mutating, config, TARGET)
    assert all(model.config == {"level": 0.3, "tags": ["a"]} for model in Mutating.instances)
    assert config == {"level": 0.3, "tags": ["a"]}


def test_sealed_period_refits_each_year_with_fixed_config_and_logs_it(tmp_path):
    data, model_class, log_path = make_data(), make_model_class(), tmp_path / "openings.jsonl"
    config = {"level": 0.3, "tags": ["a"]}
    opener(data, log_path, model_class, config=config, period="sealed")
    assert len(model_class.instances) == 4  # 2027 … 2030년마다 하나
    assert all(model.config == config for model in model_class.instances)
    ends = [target_dates(data, model.fit_rows).max() for model in model_class.instances]
    assert ends == sorted(ends) and len(set(ends)) == 4  # 해마다 학습 구간이 늘어 다시 맞춘다
    assert read_log(log_path)[0]["config"] == config


# --- 10. 2분류 판정 ---

def macro_f1(up, pred) -> np.ndarray:
    """행마다(마지막 축) 상승·하락 F1의 평균. pred는 여러 시행을 쌓은 2차원도 받는다."""
    up, pred = np.asarray(up, bool), np.asarray(pred, bool)
    scores = []
    for actual, predicted in ((up, pred), (~up, ~pred)):
        tp = (actual & predicted).sum(-1)
        denominator = actual.sum(-1) + predicted.sum(-1)
        scores.append(np.where(denominator > 0, 2 * tp / np.maximum(denominator, 1), 0.0))
    return (scores[0] + scores[1]) / 2


def signal_sample(n=750, seed=1):
    rng = np.random.default_rng(seed)
    up = (rng.random(n) < 0.5).astype(int)
    prob = np.clip(0.5 + 0.25 * (2 * up - 1) + rng.normal(0, 0.15, n), 0.01, 0.99)
    return up, prob


def assert_same_result(first, second):
    assert first.keys() == second.keys()
    for key in first:
        assert first[key] == second[key] or (np.isnan(first[key]) and np.isnan(second[key])), key


def test_binary_verdict_rejects_random_scores():
    rng = np.random.default_rng(2)
    up, prob = (rng.random(750) < 0.5).astype(int), rng.random(750)
    assert abs(roc_auc_score(up, prob) - 0.5) < 0.03  # 정말 신호가 없는 자료
    result = binary_verdict(up, prob, np.full(750, 0.5), block=20)
    assert not result["undetermined"]
    assert not result["pass_auc"] and not result["pass_brier"] and not result["passed"]


def test_binary_verdict_passes_planted_signal():
    up, prob = signal_sample()
    base_rate = np.full(len(up), 0.55)
    result = binary_verdict(up, prob, base_rate, block=20)
    assert result["pass_auc"] and result["pass_f1"] and result["pass_brier"]
    assert result["passed"] and not result["undetermined"]

    # 각 값의 정의
    pred = prob >= 0.5
    p = up.mean()
    assert np.isclose(result["auc"], roc_auc_score(up, prob))
    assert result["auc_q05"] > 0.5 and result["auc_valid"] == 1.0
    assert np.isclose(result["f1_macro"], macro_f1(up, pred))
    assert np.isclose(result["f1_always_up"], p / (1 + p))
    assert np.isclose(result["f1_always_down"], (1 - p) / (2 - p))
    assert np.isclose(result["brier"], np.mean((prob - up) ** 2))
    assert np.isclose(result["base_brier"], np.mean((base_rate - up) ** 2))
    best = max(result["f1_always_up"], result["f1_always_down"], result["f1_random"])
    assert result["pass_f1"] == (result["f1_macro"] > best)


def test_binary_verdict_is_reproducible():
    up, prob = signal_sample()
    base_rate = np.full(len(up), 0.55)
    assert_same_result(binary_verdict(up, prob, base_rate, block=20), binary_verdict(up, prob, base_rate, block=20))


def test_random_baseline_averages_1000_draws_at_training_rate():
    assert N_RESAMPLE == 1000
    assert list(inspect.signature(binary_verdict).parameters) == ["up", "prob_up", "base_rate", "block"]
    rng = np.random.default_rng(3)
    up = (rng.random(500) < 0.5).astype(int)
    prob = rng.random(500)
    result = binary_verdict(up, prob, np.full(500, 0.7), block=5)
    # 학습 구간 상승 비율 0.7로 뽑은 무작위 예측의 macro-F1 기댓값(시행 20,000번). 한 번만 뽑으면 이만큼 가깝지 않다
    expected = macro_f1(up, np.random.default_rng(99).random((20_000, 500)) < 0.7).mean()
    assert abs(result["f1_random"] - expected) < 0.003


def test_binary_verdict_bootstraps_1000_times_with_block_samples(monkeypatch):
    calls, real = [], evaluate._block_samples

    def fake(n, block, n_boot, seed):
        calls.append((n, block, n_boot))
        return real(n, block, n_boot, seed)

    monkeypatch.setattr(evaluate, "_block_samples", fake)
    monkeypatch.setattr(validation, "_block_samples", fake, raising=False)  # from … import 로 가져온 경우
    up, prob = signal_sample()
    binary_verdict(up, prob, np.full(len(up), 0.55), block=20)
    assert (len(up), 20, 1000) in calls



def test_binary_verdict_fails_when_only_f1_condition_fails():
    # 순위는 완벽하고(AUC) 확률도 기준선보다 낫지만(Brier) 모두 0.5 아래라 늘 하락을 예측한다(F1)
    up = np.tile([0, 1], 100)
    result = binary_verdict(up, np.where(up == 1, 0.49, 0.01), np.full(len(up), 0.5), block=5)
    assert result["pass_auc"] and result["pass_brier"] and not result["pass_f1"]
    assert not result["passed"]


@pytest.mark.parametrize("bad", [1.1, -0.1])
def test_binary_verdict_rejects_probability_outside_unit_interval(bad):
    up, prob = signal_sample(n=200)
    prob = prob.copy()
    prob[0] = bad
    with pytest.raises(ValueError):
        binary_verdict(up, prob, np.full(200, 0.55), block=5)

def test_binary_verdict_is_undetermined_with_one_class():
    up, prob = np.ones(200, int), np.linspace(0.1, 0.9, 200)
    result = binary_verdict(up, prob, np.full(200, 0.5), block=5)
    assert result["undetermined"] and np.isnan(result["auc_q05"])
    assert not result["pass_auc"] and not result["passed"]


@pytest.mark.parametrize("single_class, undetermined", [(600, True), (400, False)])
def test_binary_verdict_drops_single_class_bootstrap_samples(monkeypatch, single_class, undetermined):
    """한 클래스만 든 bootstrap 표본은 빼고, 남은 표본이 절반이 안 되면 판정 불가다."""
    def fake(n, block, n_boot, seed):
        for i in range(n_boot):
            yield np.zeros(n, int) if i < single_class else np.arange(n)  # 0번 행 하나만 → 한 클래스

    monkeypatch.setattr(evaluate, "_block_samples", fake)
    monkeypatch.setattr(validation, "_block_samples", fake, raising=False)
    up, prob = signal_sample(n=200)
    result = binary_verdict(up, prob, np.full(200, 0.55), block=5)
    assert np.isclose(result["auc_valid"], 1 - single_class / 1000)
    assert result["undetermined"] == undetermined
    if undetermined:
        assert np.isnan(result["auc_q05"]) and not result["pass_auc"] and not result["passed"]
    else:  # 남은 표본은 모두 원래 자료라 5% 분위가 원래 AUC와 같다
        assert np.isclose(result["auc_q05"], roc_auc_score(up, prob)) and result["passed"]


# ---------- information_coefficient ----------
# 아직 없는 함수라 테스트 함수 안에서 가져온다. 그래야 이 파일의 다른 테스트 수집이 깨지지 않는다.

IC_KEYS = {"ic", "low", "high", "n", "valid", "significant"}


def test_information_coefficient_is_positive_and_significant_for_same_order():
    from coffee.validation import information_coefficient

    rng = np.random.default_rng(0)
    feature = np.arange(500, dtype=float)
    target = feature + rng.normal(0, 50, 500)
    result = information_coefficient(feature, target, block=20)
    assert set(result) == IC_KEYS
    assert np.isclose(result["ic"], pd.Series(feature).corr(pd.Series(target), method="spearman"))
    assert result["ic"] > 0 and result["low"] > 0
    assert result["low"] <= result["ic"] <= result["high"]
    assert result["significant"] and result["n"] == 500 and result["valid"] == 1.0


def test_information_coefficient_interval_contains_zero_for_unrelated_data():
    from coffee.validation import information_coefficient

    rng = np.random.default_rng(7)
    result = information_coefficient(rng.normal(size=800), rng.normal(size=800), block=20)
    assert result["low"] <= 0 <= result["high"]
    assert not result["significant"]


def test_information_coefficient_drops_rows_with_missing_feature_or_target():
    from coffee.validation import information_coefficient

    rng = np.random.default_rng(1)
    feature, target = rng.normal(size=300), rng.normal(size=300)
    feature[[3, 50, 120]] = np.nan
    target[[50, 200]] = np.nan
    keep = ~np.isnan(feature) & ~np.isnan(target)
    result = information_coefficient(feature, target, block=10)
    assert result["n"] == 296
    assert_same_result(result, information_coefficient(feature[keep], target[keep], block=10))


def test_information_coefficient_is_the_same_for_the_same_input():
    from coffee.validation import information_coefficient

    rng = np.random.default_rng(2)
    feature, target = rng.normal(size=400), rng.normal(size=400)
    assert_same_result(information_coefficient(feature, target, block=20),
                       information_coefficient(feature.copy(), target.copy(), block=20))


@pytest.mark.parametrize("feature, target", [
    (np.arange(29.0), np.arange(29.0)),          # 행 30개 미만
    (np.ones(100), np.arange(100.0)),            # 피처가 상수
    (np.arange(100.0), np.full(100, 3.0)),       # 타깃이 상수
    (np.r_[np.arange(29.0), np.full(10, np.nan)], np.arange(39.0)),  # 결측을 빼면 29행
])
def test_information_coefficient_is_nan_with_too_few_rows_or_constant_input(feature, target):
    from coffee.validation import information_coefficient

    result = information_coefficient(feature, target, block=5)
    assert np.isnan(result["ic"]) and np.isnan(result["low"]) and np.isnan(result["high"])
    assert result["valid"] == 0.0 and not result["significant"]


def test_information_coefficient_has_no_interval_when_rows_are_fewer_than_two_blocks():
    """30행에 block=120이면 재표본이 모두 원래 표본의 순환이라 구간이 한 점이 된다. 구간을 내지 않는다."""
    from coffee.validation import information_coefficient

    feature = np.arange(30.0)
    target = np.random.default_rng(3).permutation(30).astype(float)
    result = information_coefficient(feature, target, block=120)
    assert np.isclose(result["ic"], pd.Series(feature).corr(pd.Series(target), method="spearman"))
    assert np.isnan(result["low"]) and np.isnan(result["high"])
    assert result["n"] == 30 and result["valid"] == 0.0 and not result["significant"]


def test_information_coefficient_gives_interval_from_exactly_two_blocks():
    """block=20이면 39행은 구간이 없고(n < block으로 바꾸면 잡힌다), 정확히 40행부터 구간이 나온다."""
    from coffee.validation import information_coefficient

    rng = np.random.default_rng(5)
    feature, target = rng.normal(size=40), rng.normal(size=40)
    short = information_coefficient(feature[:39], target[:39], block=20)
    assert np.isfinite(short["ic"]) and np.isnan(short["low"]) and np.isnan(short["high"])
    assert short["valid"] == 0.0 and not short["significant"]
    full = information_coefficient(feature, target, block=20)
    assert np.isfinite(full["low"]) and np.isfinite(full["high"])


def test_information_coefficient_has_no_interval_when_no_resample_is_valid(monkeypatch):
    from coffee import validation

    # 모든 재표본이 상수인 자연스러운 입력은 만들 수 없어, 계약이 정한 _block_samples를 같은 행만 담은 재표본으로 바꾼다.
    monkeypatch.setattr(validation, "_block_samples",
                        lambda n, block, size, seed: [np.zeros(n, dtype=int)] * size)
    result = validation.information_coefficient(np.arange(39.0), np.arange(39.0), block=10)
    assert result["ic"] == pytest.approx(1.0)
    assert np.isnan(result["low"]) and np.isnan(result["high"])
    assert result["valid"] == 0.0 and not result["significant"]


def test_information_coefficient_skips_constant_resamples():
    """피처에 0이 아닌 값이 하나뿐이면 그 행을 뽑지 않은 재표본은 상수다. 그 표본을 빼고 구간을 낸다."""
    from coffee.validation import information_coefficient

    n, block = 60, 20
    feature = np.zeros(n)
    feature[0] = 1.0
    constant = sum(0 not in rows for rows in evaluate._block_samples(n, block, N_RESAMPLE, 42))
    assert 0 < constant < N_RESAMPLE  # 이 입력에서 상수 재표본이 실제로 생긴다
    result = information_coefficient(feature, np.random.default_rng(4).normal(size=n), block=block)
    assert 0 < result["valid"] < 1
    assert np.isfinite(result["low"]) and np.isfinite(result["high"])


@pytest.mark.parametrize("block", [0, -1])
def test_information_coefficient_rejects_block_below_one(block):
    from coffee.validation import information_coefficient

    with pytest.raises(ValueError):
        information_coefficient(np.arange(100.0), np.arange(100.0), block=block)


def test_information_coefficient_rejects_different_lengths():
    from coffee.validation import information_coefficient

    with pytest.raises(ValueError):
        information_coefficient(np.arange(100.0), np.arange(99.0), block=5)


# ---------- walk_forward: predict가 표를 돌려줄 때 ----------

def test_walk_forward_puts_dataframe_prediction_columns_in_place_of_pred():
    class TableModel(make_model_class()):
        def predict(self, data, rows):
            super().predict(data, rows)
            return pd.DataFrame({"p_up": np.full(len(rows), 0.6), "p_down": np.asarray(rows, float)})

    data = make_data()
    folds = explore_folds(data, FEATURES, TARGET, TARGET_DATE)
    table = walk_forward(data, folds, TableModel, {}, TARGET)

    assert list(table.columns) == ["y", "p_up", "p_down", "year", "train_up_rate"]
    test_rows = np.concatenate([test for _, _, test in folds])
    assert table.index.equals(data.index[test_rows])  # 인덱스는 평가 행의 기준일(행 순서 그대로)
    assert np.allclose(table["p_up"], 0.6) and np.allclose(table["p_down"], test_rows)
    assert np.allclose(table["y"], data[TARGET].to_numpy()[test_rows])


# ---------- 3분류 판정(A) ----------
# 아직 없는 함수라 validation 모듈의 속성으로 부른다. 그래야 다른 테스트 수집이 깨지지 않는다.

CLASSES = np.array([-1, 0, 1])  # prob·base의 열 순서: [하락, 보합, 상승]
THREE_CLASS_KEYS = {"auc", "auc_q05", "auc_valid", "f1_macro", "f1_always_up", "f1_always_flat", "f1_always_down",
                    "f1_random", "brier", "base_brier", "pass_auc", "pass_f1", "pass_brier", "undetermined", "passed"}


def three_class_sample(n=750, seed=1):
    """signal_sample과 같은 방식: 실제 클래스의 확률을 높이고 잡음을 더한다."""
    rng = np.random.default_rng(seed)
    label = rng.choice(CLASSES, n)
    onehot = (label[:, None] == CLASSES).astype(float)
    prob = np.clip(1 / 3 + 0.3 * (onehot - 1 / 3) + rng.normal(0, 0.1, (n, 3)), 0.01, None)
    return label, prob / prob.sum(axis=1, keepdims=True)


def macro_f1_3(label, pred) -> np.ndarray:
    """마지막 축 기준 세 클래스 F1의 평균. 실제에도 예측에도 없는 클래스의 F1은 0."""
    scores = []
    for k in CLASSES:
        actual, predicted = label == k, pred == k
        tp = (actual & predicted).sum(-1)
        denominator = actual.sum(-1) + predicted.sum(-1)
        scores.append(np.where(denominator > 0, 2 * tp / np.maximum(denominator, 1), 0.0))
    return sum(scores) / 3


def spy_block_samples(monkeypatch):
    calls, real = [], evaluate._block_samples

    def fake(n, block, n_boot, seed):
        calls.append((n, block, n_boot, seed))
        return real(n, block, n_boot, seed)

    monkeypatch.setattr(evaluate, "_block_samples", fake)
    monkeypatch.setattr(validation, "_block_samples", fake)
    return calls


@pytest.mark.parametrize("prob, call", [
    ([0.2, 0.3, 0.5], 1),
    ([0.5, 0.3, 0.2], -1),
    ([0.3, 0.4, 0.3], 0),   # 보합이 가장 크다
    ([0.4, 0.2, 0.4], 0),   # 상승과 하락이 동률
    ([0.2, 0.4, 0.4], 0),   # 상승과 보합이 동률
    ([0.4, 0.4, 0.2], 0),   # 하락과 보합이 동률
])
def test_direction_call_needs_strictly_largest_probability(prob, call):
    assert list(validation.direction_call(np.array([prob]))) == [call]


def test_three_class_verdict_rejects_random_probabilities():
    rng = np.random.default_rng(2)
    label, prob = rng.choice(CLASSES, 750), rng.dirichlet(np.ones(3), 750)
    result = validation.three_class_verdict(label, prob, np.full((750, 3), 1 / 3), block=20)
    assert not result["undetermined"]
    assert not result["pass_auc"] and not result["pass_brier"] and not result["passed"]


def test_three_class_verdict_passes_planted_signal(monkeypatch):
    calls = spy_block_samples(monkeypatch)
    label, prob = three_class_sample()
    base = np.tile([0.3, 0.3, 0.4], (len(label), 1))
    result = validation.three_class_verdict(label, prob, base, block=20)
    assert set(result) == THREE_CLASS_KEYS
    assert all(type(value) in (float, bool) for value in result.values())
    assert result["pass_auc"] and result["pass_f1"] and result["pass_brier"]
    assert result["passed"] and not result["undetermined"]
    assert calls == [(len(label), 20, N_RESAMPLE, validation.SEED)]

    # 각 값의 정의
    onehot = (label[:, None] == CLASSES).astype(float)
    assert np.isclose(result["auc"], np.mean([roc_auc_score(onehot[:, k], prob[:, k]) for k in range(3)]))
    assert result["auc_q05"] > 0.5 and result["auc_valid"] == 1.0
    assert np.isclose(result["f1_macro"], macro_f1_3(label, validation.direction_call(prob)))
    for name, k in (("f1_always_down", -1), ("f1_always_flat", 0), ("f1_always_up", 1)):
        assert np.isclose(result[name], macro_f1_3(label, np.full(len(label), k))), name
    assert np.isclose(result["brier"], np.mean(((prob - onehot) ** 2).sum(axis=1)))
    assert np.isclose(result["base_brier"], np.mean(((base - onehot) ** 2).sum(axis=1)))


def test_three_class_random_baseline_draws_classes_at_training_rate():
    rng = np.random.default_rng(3)
    label, prob = rng.choice(CLASSES, 500), rng.dirichlet(np.ones(3), 500)
    base = np.tile([0.2, 0.2, 0.6], (500, 1))
    result = validation.three_class_verdict(label, prob, base, block=5)
    # 학습 비율 [0.2, 0.2, 0.6]으로 뽑은 무작위 예측의 macro-F1 기댓값(시행 20,000번)
    draws = CLASSES[np.random.default_rng(99).choice(3, (20_000, 500), p=[0.2, 0.2, 0.6])]
    assert abs(result["f1_random"] - macro_f1_3(label, draws).mean()) < 0.003


def test_three_class_verdict_is_reproducible():
    label, prob = three_class_sample()
    base = np.full((len(label), 3), 1 / 3)
    assert_same_result(validation.three_class_verdict(label, prob, base, block=20),
                       validation.three_class_verdict(label, prob, base, block=20))


@pytest.mark.parametrize("bad", [1.1, -0.1])
def test_three_class_verdict_rejects_probability_outside_unit_interval(bad):
    label, prob = three_class_sample(n=200)
    prob = prob.copy()
    prob[0, 1] = bad
    with pytest.raises(ValueError):
        validation.three_class_verdict(label, prob, np.full((200, 3), 1 / 3), block=5)


@pytest.mark.parametrize("n, classes", [(0, CLASSES), (200, [-1, 1]), (200, [0])])
def test_three_class_verdict_is_undetermined_without_all_three_classes(monkeypatch, n, classes):
    calls = spy_block_samples(monkeypatch)
    rng = np.random.default_rng(4)
    label, prob = rng.choice(classes, n), rng.dirichlet(np.ones(3), n)
    result = validation.three_class_verdict(label, prob, np.full((n, 3), 1 / 3), block=5)
    assert result["undetermined"] and not result["passed"] and not result["pass_auc"]
    assert np.isnan(result["auc"]) and np.isnan(result["auc_q05"]) and result["auc_valid"] == 0.0
    assert calls == []  # bootstrap을 돌리지 않는다
    if n == 0:
        assert not result["pass_f1"] and not result["pass_brier"]
        assert all(np.isnan(result[key]) for key in ("f1_macro", "f1_random", "brier", "base_brier"))


@pytest.mark.parametrize("missing_three, undetermined", [(501, True), (500, False)])
def test_three_class_verdict_drops_resamples_without_all_three_classes(monkeypatch, missing_three, undetermined):
    """세 클래스가 모두 들지 않은 재표본은 빼고, 남은 재표본이 절반보다 적으면 판정 불가다."""
    def fake(n, block, n_boot, seed):
        for i in range(n_boot):
            yield np.zeros(n, int) if i < missing_three else np.arange(n)  # 0번 행 하나만 → 한 클래스

    monkeypatch.setattr(evaluate, "_block_samples", fake)
    monkeypatch.setattr(validation, "_block_samples", fake)
    label, prob = three_class_sample(n=200)
    result = validation.three_class_verdict(label, prob, np.full((200, 3), 1 / 3), block=5)
    assert np.isclose(result["auc_valid"], 1 - missing_three / 1000)
    assert result["undetermined"] == undetermined
    if undetermined:
        assert np.isnan(result["auc_q05"]) and not result["pass_auc"] and not result["passed"]
    else:  # 남은 재표본은 모두 원래 자료라 5% 분위가 원래 AUC와 같다
        assert np.isclose(result["auc_q05"], result["auc"]) and result["passed"]


# ---------- 방향 예측 판정(B) ----------

CALL_KEYS = {"n", "n_calls", "n_up_calls", "coverage", "precision_up", "up_rate", "wrong_rate", "wrong_rate_random",
             "precision_gap_q05", "wrong_gap_q05", "valid", "pass_precision", "pass_wrong", "undetermined", "passed"}


def call_sample(n=750, seed=1):
    """signal_sample과 같은 방식: 40% 행에서만 예측을 내고, 실제 방향을 90% 맞힌다(보합이면 아무 방향)."""
    rng = np.random.default_rng(seed)
    label = rng.choice(CLASSES, n)
    direction = np.where(label != 0, label, rng.choice([-1, 1], n))
    direction = np.where(rng.random(n) < 0.9, direction, -direction)
    return label, np.where(rng.random(n) < 0.4, direction, 0)


def assert_call_undetermined_without_bootstrap(result, calls):
    assert result["undetermined"] and not result["passed"]
    assert not result["pass_precision"] and not result["pass_wrong"]
    assert np.isnan(result["precision_gap_q05"]) and np.isnan(result["wrong_gap_q05"])
    assert result["valid"] == 0.0 and calls == []


def test_call_verdict_rejects_random_calls():
    rng = np.random.default_rng(2)
    label, call = rng.choice(CLASSES, 750), rng.choice(CLASSES, 750)
    result = validation.call_verdict(label, call, block=20)
    assert not result["undetermined"]
    assert not result["passed"]


def test_call_verdict_passes_planted_signal(monkeypatch):
    calls = spy_block_samples(monkeypatch)
    label, call = call_sample()
    result = validation.call_verdict(label, call, block=20)
    assert set(result) == CALL_KEYS
    assert result["pass_precision"] and result["pass_wrong"]
    assert result["passed"] and not result["undetermined"] and result["valid"] == 1.0
    assert calls == [(len(label), 20, N_RESAMPLE, validation.SEED)]


def test_call_verdict_values_follow_their_definitions():
    label = np.array([1, 1, -1, 0, -1, 1])
    call = np.array([1, -1, 1, 0, 0, 1])
    result = validation.call_verdict(label, call, block=1)
    assert (result["n"], result["n_calls"], result["n_up_calls"]) == (6, 4, 3)
    assert all(type(result[key]) is int for key in ("n", "n_calls", "n_up_calls"))
    assert all(type(value) in (int, float, bool) for value in result.values())
    assert np.isclose(result["coverage"], 4 / 6)
    assert np.isclose(result["precision_up"], 2 / 3) and np.isclose(result["up_rate"], 3 / 6)
    assert np.isclose(result["wrong_rate"], 2 / 4)  # 상승 예측·실제 하락 1개 + 하락 예측·실제 상승 1개
    assert np.isclose(result["wrong_rate_random"], (3 * 2 / 6 + 1 * 3 / 6) / 4)
    assert result["undetermined"]  # 예측 4개 < 30


def test_call_verdict_is_reproducible():
    label, call = call_sample()
    assert_same_result(validation.call_verdict(label, call, block=20), validation.call_verdict(label, call, block=20))


@pytest.mark.parametrize("n_calls, undetermined", [(29, True), (30, False)])
def test_call_verdict_needs_30_calls(monkeypatch, n_calls, undetermined):
    calls = spy_block_samples(monkeypatch)
    label = np.random.default_rng(5).choice(CLASSES, 200)
    call = np.zeros(200, int)
    call[:n_calls] = 1
    result = validation.call_verdict(label, call, block=5)  # 2·block = 10이라 이 조건만 걸린다
    assert result["n_calls"] == n_calls
    if undetermined:
        assert_call_undetermined_without_bootstrap(result, calls)
    else:
        assert not result["undetermined"] and result["valid"] >= 0.5 and len(calls) == 1


@pytest.mark.parametrize("n_calls, undetermined", [(39, True), (40, False)])
def test_call_verdict_needs_two_blocks_of_calls(monkeypatch, n_calls, undetermined):
    calls = spy_block_samples(monkeypatch)
    label = np.random.default_rng(6).choice(CLASSES, 400)
    call = np.zeros(400, int)
    call[:n_calls] = 1
    result = validation.call_verdict(label, call, block=20)  # 예측이 30개 이상이라 2·block 조건만 걸린다
    if undetermined:
        assert_call_undetermined_without_bootstrap(result, calls)
    else:
        assert not result["undetermined"] and result["valid"] >= 0.5 and len(calls) == 1


def test_call_verdict_is_undetermined_without_up_calls(monkeypatch):
    calls = spy_block_samples(monkeypatch)
    label = np.random.default_rng(7).choice(CLASSES, 200)
    call = np.zeros(200, int)
    call[:50] = -1
    result = validation.call_verdict(label, call, block=5)
    assert result["n_calls"] == 50 and result["n_up_calls"] == 0
    assert np.isnan(result["precision_up"])
    assert_call_undetermined_without_bootstrap(result, calls)


@pytest.mark.parametrize("label, call", [
    (np.array([], int), np.array([], int)),  # 평가 행 0개
    (np.array([1, -1, 0, 1]), np.zeros(4, int)),  # 예측 0개
])
def test_call_verdict_is_undetermined_without_rows_or_calls(monkeypatch, label, call):
    calls = spy_block_samples(monkeypatch)
    result = validation.call_verdict(label, call, block=5)
    assert set(result) == CALL_KEYS and result["n"] == len(label) and result["n_calls"] == 0
    assert np.isnan(result["precision_up"]) and np.isnan(result["wrong_rate"])
    assert np.isnan(result["wrong_rate_random"])
    assert_call_undetermined_without_bootstrap(result, calls)


@pytest.mark.parametrize("without_up_calls, undetermined", [(501, True), (500, False)])
def test_call_verdict_drops_resamples_without_up_calls(monkeypatch, without_up_calls, undetermined):
    """상승 예측이 없는 재표본은 빼고, 남은 재표본이 절반보다 적으면 판정 불가다."""
    def fake(n, block, n_boot, seed):
        for i in range(n_boot):
            yield np.zeros(n, int) if i < without_up_calls else np.arange(n)  # 0번 행(예측 없음) 하나만

    monkeypatch.setattr(evaluate, "_block_samples", fake)
    monkeypatch.setattr(validation, "_block_samples", fake)
    label, call = call_sample()
    call[0] = 0
    result = validation.call_verdict(label, call, block=20)
    assert np.isclose(result["valid"], 1 - without_up_calls / 1000)
    assert result["undetermined"] == undetermined
    if undetermined:
        assert np.isnan(result["precision_gap_q05"]) and np.isnan(result["wrong_gap_q05"])
        assert not result["pass_precision"] and not result["pass_wrong"] and not result["passed"]
    else:  # 남은 재표본은 모두 원래 자료라 5% 분위가 원래 값의 차이와 같다
        assert np.isclose(result["precision_gap_q05"], result["precision_up"] - result["up_rate"])
        assert np.isclose(result["wrong_gap_q05"], result["wrong_rate_random"] - result["wrong_rate"])
        assert result["passed"]


def test_three_class_f1_must_beat_the_best_baseline_not_the_worst():
    """macro-F1이 '늘 한 클래스' 기준선(0.167)보다는 높고 무작위 기준선(약 0.333)보다는 낮으면 탈락한다."""
    label = np.tile(CLASSES, 100)
    # 상승·보합 행은 상승, 하락 행은 보합으로 예측한다 → macro-F1 = (2/3 + 0 + 0) / 3
    prob = np.where((label == -1)[:, None], [0.2, 0.6, 0.2], [0.1, 0.2, 0.7])
    result = validation.three_class_verdict(label, prob, np.full((300, 3), 1 / 3), block=5)
    assert np.isclose(result["f1_macro"], 2 / 9)
    assert max(result["f1_always_up"], result["f1_always_flat"], result["f1_always_down"]) < result["f1_macro"]
    assert result["f1_macro"] < result["f1_random"]
    assert not result["pass_f1"] and not result["passed"]


def test_call_verdict_gaps_are_5_percent_quantiles_of_resampled_gaps():
    label, call = call_sample()
    precision_gaps, wrong_gaps = [], []
    for idx in evaluate._block_samples(len(label), 20, N_RESAMPLE, validation.SEED):
        sample_label, sample_call = label[idx], call[idx]
        up_calls, down_calls = sample_call == 1, sample_call == -1
        if not up_calls.any():
            continue
        up_rate, down_rate = np.mean(sample_label == 1), np.mean(sample_label == -1)
        n_calls = up_calls.sum() + down_calls.sum()
        wrong = np.sum(up_calls & (sample_label == -1)) + np.sum(down_calls & (sample_label == 1))
        precision_gaps.append(np.mean(sample_label[up_calls] == 1) - up_rate)
        wrong_gaps.append((up_calls.sum() * down_rate + down_calls.sum() * up_rate - wrong) / n_calls)
    result = validation.call_verdict(label, call, block=20)
    assert np.isclose(result["precision_gap_q05"], np.percentile(precision_gaps, 5))
    assert np.isclose(result["wrong_gap_q05"], np.percentile(wrong_gaps, 5))
    # 5% 분위는 95% 분위와 실제로 다르다(분위 수준을 바꾸면 위 비교가 실패한다)
    assert np.percentile(precision_gaps, 5) < np.percentile(precision_gaps, 95) - 0.01
    assert np.percentile(wrong_gaps, 5) < np.percentile(wrong_gaps, 95) - 0.01


def test_count_events_is_zero_for_empty_input():
    assert validation.count_events([], gap=5) == 0


def test_count_events_splits_only_when_off_days_reach_gap():
    # 10과 14 사이의 꺼진 날은 3개(gap − 1)라 한 사건이고, 14와 19 사이는 4개(gap)라 다른 사건이다
    assert validation.count_events([10, 14], gap=4) == 1
    assert validation.count_events([14, 19], gap=4) == 2
    assert validation.count_events([10, 11, 12, 14, 19, 30], gap=4) == 3


def test_count_events_sorts_shuffled_positions():
    assert validation.count_events([19, 10, 14], gap=4) == 2


# ---------- date_block_verdict (Run 5) ----------
# 아직 없는 함수라 테스트 함수 안에서 가져온다(모듈 속성으로 읽는다).

def pooled_sample(n_dates=300, per_date=3, seed=4):
    """날짜마다 서로 다른 행이 per_date개 있는 신호 표본. 날짜는 오름차순이고 같은 날짜 행은 붙어 있다."""
    up, prob = signal_sample(n=n_dates * per_date, seed=seed)
    dates = pd.bdate_range("2012-01-02", periods=n_dates).repeat(per_date)
    base = np.tile(np.linspace(0.45, 0.6, per_date), n_dates)
    return dates, up, prob, base


def test_date_block_verdict_returns_the_same_keys_as_binary_verdict():
    dates, up, prob, base = pooled_sample()
    result = validation.date_block_verdict(dates, up, prob, base, block=20)
    assert list(result) == list(binary_verdict(up, prob, base, block=20))


@pytest.mark.parametrize("k", [2, 5])
def test_date_block_verdict_resamples_whole_dates(k):
    """날짜마다 같은 행을 k번 겹치면, 날짜를 통째로 뽑는 bootstrap은 겹치지 않은 한 벌의 행 bootstrap과 같다."""
    up, prob = signal_sample(n=300, seed=5)
    up, prob = up.copy(), prob.copy()
    prob[up == 1] -= 0.3  # AUC 하한이 0.5 근처에 오게 신호를 약하게 한다
    prob = np.clip(prob, 0.01, 0.99)
    base = np.full(300, 0.55)
    dates = pd.bdate_range("2012-01-02", periods=300)
    once = binary_verdict(up, prob, base, block=10)
    repeated = validation.date_block_verdict(dates.repeat(k), np.repeat(up, k), np.repeat(prob, k),
                                             np.repeat(base, k), block=10)
    assert not once["undetermined"]
    assert np.isclose(repeated["auc_q05"], once["auc_q05"])
    assert repeated["auc_valid"] == once["auc_valid"] and repeated["pass_auc"] == once["pass_auc"]
    # 행 단위로 뽑았다면 표본 크기가 k배라 하한이 달라진다
    by_row = binary_verdict(np.repeat(up, k), np.repeat(prob, k), np.repeat(base, k), block=10)
    assert not np.isclose(by_row["auc_q05"], once["auc_q05"])


def test_date_block_verdict_draws_blocks_over_distinct_dates(monkeypatch):
    calls, real = [], evaluate._block_samples

    def fake(n, block, n_boot, seed):
        calls.append((n, block, n_boot, seed))
        return real(n, block, n_boot, seed)

    monkeypatch.setattr(evaluate, "_block_samples", fake)
    monkeypatch.setattr(validation, "_block_samples", fake)
    dates, up, prob, base = pooled_sample(n_dates=300, per_date=3)
    validation.date_block_verdict(dates, up, prob, base, block=20)
    assert (300, 20, N_RESAMPLE, validation.SEED) in calls


def test_date_block_verdict_keeps_binary_verdict_point_values():
    dates, up, prob, base = pooled_sample()
    result = validation.date_block_verdict(dates, up, prob, base, block=20)
    expected = binary_verdict(up, prob, base, block=20)
    for key in ("auc", "f1_macro", "f1_always_up", "f1_always_down", "f1_random", "brier", "base_brier",
                "pass_f1", "pass_brier"):
        assert np.isclose(result[key], expected[key]), key


def test_date_block_verdict_ignores_row_order():
    dates, up, prob, base = pooled_sample()
    order = np.random.default_rng(6).permutation(len(up))
    first = validation.date_block_verdict(dates, up, prob, base, block=20)
    shuffled = validation.date_block_verdict(dates[order], up[order], prob[order], base[order], block=20)
    assert not first["undetermined"]
    assert np.isclose(shuffled["auc_q05"], first["auc_q05"]) and shuffled["auc_valid"] == first["auc_valid"]


def test_date_block_verdict_is_undetermined_with_one_class():
    dates = pd.bdate_range("2012-01-02", periods=100).repeat(2)
    result = validation.date_block_verdict(dates, np.ones(200, int), np.linspace(0.1, 0.9, 200),
                                           np.full(200, 0.5), block=5)
    assert result["undetermined"] and np.isnan(result["auc_q05"])
    assert not result["pass_auc"] and not result["passed"]


def test_date_block_verdict_is_undetermined_without_rows():
    result = validation.date_block_verdict(pd.DatetimeIndex([]), np.array([], int), np.array([], float),
                                           np.array([], float), block=5)
    assert list(result) == list(binary_verdict(*signal_sample(n=50), np.full(50, 0.5), block=5))
    assert result["undetermined"] and np.isnan(result["auc_q05"])
    assert not result["pass_auc"] and not result["passed"]
