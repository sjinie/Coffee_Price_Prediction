"""탐색·리허설·봉인 구간의 분할, 개봉 기록, 고정 설정 walk-forward, 2분류 판정."""
import copy
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from .config import ROOT, TRAIN_START
from .evaluate import _block_samples

PERIODS = {"explore": (2012, 2021), "rehearsal": (2022, 2026), "sealed": (2027, 2030)}
RESEARCH_HORIZONS = (20, 60, 120)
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
    predict가 DataFrame을 돌려주면 pred 열 대신 그 DataFrame의 열들을 싣는다.
    """
    y = data[target].to_numpy()
    parts = []
    for year, train, test in folds:
        model = model_class(**copy.deepcopy(config))
        model.fit(data, train, y[train])
        pred = model.predict(data, test)
        # 표를 돌려주는 모델(3분류 확률 등)은 pred 자리에 그 열들을 싣는다
        columns = ({name: pred[name].to_numpy() for name in pred.columns} if isinstance(pred, pd.DataFrame)
                   else {"pred": np.asarray(pred, dtype=float)})
        train_up_rate = float(np.mean(y[train] > 0))
        parts.append(pd.DataFrame(
            {"y": y[test], **columns, "year": year, "train_up_rate": train_up_rate},
            index=data.index[test],
        ))
    if not parts:
        return pd.DataFrame(columns=["y", "pred", "year", "train_up_rate"], index=data.index[:0])
    return pd.concat(parts)


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"JSON으로 직렬화할 수 없는 값이다: {type(value).__name__}")


def _read_openings(handle) -> list[dict]:
    handle.seek(0)
    return [json.loads(line) for line in handle.read().splitlines() if line.strip()]


def _write_opening(handle, entry: dict) -> None:
    line = json.dumps(entry, ensure_ascii=False, default=_json_default) + "\n"
    handle.seek(0, 2)
    handle.write(line)
    handle.flush()


def open_period(period: str, run: str, candidate: str, reason: str, data, features, target, target_date,
                model_class, config: dict, score, log_path=OPENINGS) -> dict:
    """리허설·봉인 구간을 연다.

    period는 "rehearsal" 또는 "sealed"만 받는다. 기록 파일을 열고 배타 잠금을 건 상태에서
    기존 기록을 확인한 뒤 walk_forward와 score(평가 표)를 실행하고 결과를 한 줄 덧붙인다.
    실행 중 예외가 나도 기록을 남긴 뒤 예외를 그대로 올린다.
    """
    if period not in ("rehearsal", "sealed"):
        raise ValueError(f"열 수 없는 구간이다: {period!r}")
    if not isinstance(candidate, str) or not candidate.strip():
        raise ValueError("candidate는 비어 있을 수 없다")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("reason은 비어 있을 수 없다")

    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            entries = _read_openings(handle)
            if period == "sealed" and any(entry.get("period") == "sealed" for entry in entries):
                raise RuntimeError("봉인 구간은 이미 열렸다")
            if period == "rehearsal" and any(entry.get("period") == "rehearsal" and entry.get("run") == run
                                             for entry in entries):
                raise RuntimeError(f"{run}에서 리허설 구간은 이미 열렸다")

            config_snapshot = copy.deepcopy(config)
            entry = {
                "opened_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "period": period,
                "run": run,
                "candidate": candidate,
                "reason": reason,
                "model": getattr(model_class, "__name__", str(model_class)),
                "config": config_snapshot,
                "result": None,
                "error": None,
            }
            json.dumps(entry, ensure_ascii=False, default=_json_default)
            try:
                folds = _period_folds(period, data, features, target, target_date)
                table = walk_forward(data, folds, model_class, config_snapshot, target)
                result = score(table)
                entry["result"] = result
                _write_opening(handle, entry)
            except BaseException as exc:
                entry["result"] = None
                entry["error"] = type(exc).__name__
                _write_opening(handle, entry)
                raise

            return result
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _macro_f1(up: np.ndarray, pred: np.ndarray) -> np.ndarray:
    """마지막 축을 기준으로 상승·하락 두 클래스 F1의 평균을 계산한다."""
    scores = []
    for actual, predicted in ((up, pred), (~up, ~pred)):
        tp = (actual & predicted).sum(axis=-1)
        denom = actual.sum(axis=-1) + predicted.sum(axis=-1)
        scores.append(np.where(denom > 0, 2 * tp / np.maximum(denom, 1), 0.0))
    return (scores[0] + scores[1]) / 2


def binary_verdict(up, prob_up, base_rate, block: int) -> dict:
    """2분류 판정.

    up: 실제 상승 여부(0/1), prob_up: 상승 확률, base_rate: 행마다 그 fold 학습 구간의 상승 비율.
    block은 블록 bootstrap의 블록 길이(예측 주기 h)다.
    """
    up_bool = np.asarray(up, dtype=bool)
    up_float = up_bool.astype(float)
    prob = np.asarray(prob_up, dtype=float)
    if not np.all((prob >= 0.0) & (prob <= 1.0)):
        raise ValueError("prob_up은 [0, 1] 범위여야 한다")
    base = np.broadcast_to(np.asarray(base_rate, dtype=float), prob.shape)
    n = len(up_bool)
    pred = prob >= 0.5

    has_two_classes = bool(up_bool.any() and not up_bool.all())
    if has_two_classes:
        auc = float(roc_auc_score(up_bool, prob))
        boot_aucs = []
        for idx in _block_samples(n, block, N_RESAMPLE, SEED):
            sample_up = up_bool[idx]
            if sample_up.any() and not sample_up.all():
                boot_aucs.append(roc_auc_score(sample_up, prob[idx]))
        auc_valid = float(len(boot_aucs) / N_RESAMPLE)
        undetermined = auc_valid < 0.5
        if undetermined:
            auc_q05 = float("nan")
            pass_auc = False
        else:
            auc_q05 = float(np.percentile(boot_aucs, 5))
            pass_auc = bool(auc_q05 > 0.5)
    else:
        auc = float("nan")
        auc_valid = 0.0
        auc_q05 = float("nan")
        undetermined = True
        pass_auc = False

    f1_macro = float(_macro_f1(up_bool, pred))
    f1_always_up = float(_macro_f1(up_bool, np.ones(n, dtype=bool)))
    f1_always_down = float(_macro_f1(up_bool, np.zeros(n, dtype=bool)))
    rng = np.random.default_rng(SEED)
    random_pred = rng.random((N_RESAMPLE, n)) < base
    f1_random = float(_macro_f1(up_bool, random_pred).mean())
    pass_f1 = bool(f1_macro > max(f1_always_up, f1_always_down, f1_random))

    brier = float(np.mean((prob - up_float) ** 2))
    base_brier = float(np.mean((base - up_float) ** 2))
    pass_brier = bool(brier < base_brier)

    passed = bool((not undetermined) and pass_auc and pass_f1 and pass_brier)
    return {
        "auc": auc,
        "auc_q05": auc_q05,
        "auc_valid": auc_valid,
        "f1_macro": f1_macro,
        "f1_always_up": f1_always_up,
        "f1_always_down": f1_always_down,
        "f1_random": f1_random,
        "brier": brier,
        "base_brier": base_brier,
        "pass_auc": pass_auc,
        "pass_f1": pass_f1,
        "pass_brier": pass_brier,
        "undetermined": undetermined,
        "passed": passed,
    }


CLASSES = np.array([-1, 0, 1])  # 3분류 확률 열의 순서: [하락, 보합, 상승]


def direction_call(prob) -> np.ndarray:
    """세 확률에서 방향 예측을 낸다. prob은 (n, 3)이고 열 순서는 [하락, 보합, 상승].

    상승 확률이 다른 두 확률보다 크면 1, 하락 확률이 다른 두 확률보다 크면 −1, 그 밖(보합이 가장 크거나 동률)은 0.
    """
    p = np.asarray(prob, dtype=float)
    down, flat, up = p[:, 0], p[:, 1], p[:, 2]
    return np.where((up > down) & (up > flat), 1, np.where((down > up) & (down > flat), -1, 0))


def _macro_f1_3(label: np.ndarray, pred: np.ndarray) -> np.ndarray:
    """마지막 축을 기준으로 세 클래스 F1의 평균. 실제에도 예측에도 없는 클래스의 F1은 0."""
    scores = []
    for k in CLASSES:
        actual, predicted = label == k, pred == k
        tp = (actual & predicted).sum(axis=-1)
        denom = actual.sum(axis=-1) + predicted.sum(axis=-1)
        scores.append(np.where(denom > 0, 2 * tp / np.maximum(denom, 1), 0.0))
    return sum(scores) / 3


def three_class_verdict(label, prob, base, block: int) -> dict:
    """3분류 판정(A).

    label: 실제 라벨(−1, 0, 1). prob, base: (n, 3)이고 열 순서는 [하락, 보합, 상승].
    base는 행마다 그 fold 학습 구간의 클래스 비율이다. block은 블록 bootstrap의 블록 길이(예측 주기 h)다.
    """
    label = np.asarray(label)
    prob = np.asarray(prob, dtype=float)
    base = np.asarray(base, dtype=float)
    if not np.all((prob >= 0.0) & (prob <= 1.0)):
        raise ValueError("prob은 [0, 1] 범위여야 한다")
    n = len(label)
    nan = float("nan")
    onehot = (label[:, None] == CLASSES).astype(float)

    def mean_auc(rows) -> float:
        return float(np.mean([roc_auc_score(onehot[rows, k], prob[rows, k]) for k in range(3)]))

    if onehot.any(axis=0).all():
        auc = mean_auc(slice(None))
        boot_aucs = [mean_auc(idx) for idx in _block_samples(n, block, N_RESAMPLE, SEED)
                     if onehot[idx].any(axis=0).all()]
        auc_valid = float(len(boot_aucs) / N_RESAMPLE)
        undetermined = auc_valid < 0.5
        auc_q05 = nan if undetermined else float(np.percentile(boot_aucs, 5))
    else:
        auc, auc_valid, auc_q05, undetermined = nan, 0.0, nan, True
    pass_auc = bool(auc_q05 > 0.5)  # NaN이면 False

    if n:
        f1_macro = float(_macro_f1_3(label, direction_call(prob)))
        f1_always_up, f1_always_flat, f1_always_down = (float(_macro_f1_3(label, np.full(n, k))) for k in (1, 0, -1))
        # 행마다 base의 비율로 클래스를 뽑는다: 균등 난수가 누적 비율의 경계 몇 개를 넘었는지가 클래스 번호다
        draws = np.random.default_rng(SEED).random((N_RESAMPLE, n))
        random_pred = CLASSES[(draws[..., None] >= np.cumsum(base, axis=1)[:, :2]).sum(axis=-1)]
        f1_random = float(_macro_f1_3(label, random_pred).mean())
        brier = float(np.mean(((prob - onehot) ** 2).sum(axis=1)))
        base_brier = float(np.mean(((base - onehot) ** 2).sum(axis=1)))
    else:
        f1_macro = f1_always_up = f1_always_flat = f1_always_down = f1_random = brier = base_brier = nan
    pass_f1 = bool(f1_macro > max(f1_always_up, f1_always_flat, f1_always_down, f1_random))
    pass_brier = bool(brier < base_brier)

    passed = bool((not undetermined) and pass_auc and pass_f1 and pass_brier)
    return {
        "auc": auc,
        "auc_q05": auc_q05,
        "auc_valid": auc_valid,
        "f1_macro": f1_macro,
        "f1_always_up": f1_always_up,
        "f1_always_flat": f1_always_flat,
        "f1_always_down": f1_always_down,
        "f1_random": f1_random,
        "brier": brier,
        "base_brier": base_brier,
        "pass_auc": pass_auc,
        "pass_f1": pass_f1,
        "pass_brier": pass_brier,
        "undetermined": undetermined,
        "passed": passed,
    }


def _ratio(count, total) -> float:
    return float(count / total) if total else float("nan")


def _call_rates(label: np.ndarray, call: np.ndarray) -> dict:
    """방향 예측의 정밀도·오판율과 그 기준값. 계산할 수 없는 비율은 NaN."""
    up, down = label == 1, label == -1
    n_calls, n_up_calls = int(np.sum(call != 0)), int(np.sum(call == 1))
    up_rate, down_rate = _ratio(up.sum(), len(label)), _ratio(down.sum(), len(label))
    wrong = np.sum((call == 1) & down) + np.sum((call == -1) & up)
    return {
        "precision_up": _ratio(np.sum((call == 1) & up), n_up_calls),
        "up_rate": up_rate,
        "wrong_rate": _ratio(wrong, n_calls),
        # 같은 수의 상승·하락 예측을 무작위 행에 냈을 때의 기대 오판율
        "wrong_rate_random": _ratio(n_up_calls * down_rate + (n_calls - n_up_calls) * up_rate, n_calls),
    }


def call_verdict(label, call, block: int) -> dict:
    """방향 예측 판정(B). 예측을 내지 않은 행이 있는 예측을 판정한다.

    label: 실제 라벨(−1, 0, 1). call: 방향 예측(1 상승, −1 하락, 0 예측을 내지 않음).
    block은 블록 bootstrap의 블록 길이(예측 주기 h)다.
    """
    label = np.asarray(label)
    call = np.asarray(call)
    n = len(label)
    n_calls, n_up_calls = int(np.sum(call != 0)), int(np.sum(call == 1))
    rates = _call_rates(label, call)

    precision_gaps, wrong_gaps = [], []
    if n_calls >= 30 and n_calls >= 2 * block and n_up_calls > 0:
        for idx in _block_samples(n, block, N_RESAMPLE, SEED):
            if np.any(call[idx] == 1):
                sample = _call_rates(label[idx], call[idx])
                precision_gaps.append(sample["precision_up"] - sample["up_rate"])
                wrong_gaps.append(sample["wrong_rate_random"] - sample["wrong_rate"])
    valid = float(len(precision_gaps) / N_RESAMPLE)  # bootstrap을 돌리지 않았으면 0.0
    undetermined = valid < 0.5
    if undetermined:
        precision_gap_q05 = wrong_gap_q05 = float("nan")
    else:
        precision_gap_q05 = float(np.percentile(precision_gaps, 5))
        wrong_gap_q05 = float(np.percentile(wrong_gaps, 5))
    pass_precision = bool(precision_gap_q05 > 0)  # NaN이면 False
    pass_wrong = bool(wrong_gap_q05 > 0)

    return {
        "n": n,
        "n_calls": n_calls,
        "n_up_calls": n_up_calls,
        "coverage": _ratio(n_calls, n),
        **rates,
        "precision_gap_q05": precision_gap_q05,
        "wrong_gap_q05": wrong_gap_q05,
        "valid": valid,
        "pass_precision": pass_precision,
        "pass_wrong": pass_wrong,
        "undetermined": undetermined,
        "passed": bool((not undetermined) and pass_precision and pass_wrong),
    }


def _spearman(x: np.ndarray, y: np.ndarray) -> float:
    if x.min() == x.max() or y.min() == y.max():
        return float("nan")
    rx = pd.Series(x).rank().to_numpy()
    ry = pd.Series(y).rank().to_numpy()
    return float(np.corrcoef(rx, ry)[0, 1])


def information_coefficient(feature, target, block: int) -> dict:
    """피처와 타깃의 Spearman 순위 상관(IC)과 원형 블록 bootstrap 95% 구간.

    feature, target: 같은 길이의 1차원 값. 행의 순서가 시간 순서다. 둘 중 하나라도 NaN인 행은 뺀다.
    block: 블록 길이(예측 주기 h). 1보다 작으면 ValueError.
    돌려주는 값: ic, low, high(2.5%·97.5% 백분위), n(쓴 행 수), valid(상관을 계산할 수 있었던
    재표본의 비율), significant(구간이 0을 포함하지 않음).
    남은 행이 30개보다 적거나 한쪽이 상수면 ic·low·high는 NaN, valid는 0.0, significant는 False다.
    남은 행이 block의 2배보다 적으면 low·high는 NaN, valid는 0.0, significant는 False다(ic는 그대로 낸다).
    """
    if block < 1:
        raise ValueError(f"block은 1 이상이어야 한다: {block!r}")
    x = np.asarray(feature, dtype=float)
    y = np.asarray(target, dtype=float)
    if x.ndim != 1 or y.ndim != 1 or len(x) != len(y):
        raise ValueError("feature와 target은 같은 길이의 1차원 값이어야 한다")

    keep = ~np.isnan(x) & ~np.isnan(y)
    x, y = x[keep], y[keep]
    n = int(len(x))
    nan = float("nan")
    if n < 30:
        return {"ic": nan, "low": nan, "high": nan, "n": n, "valid": 0.0, "significant": False}

    ic = _spearman(x, y)
    if np.isnan(ic) or n < 2 * block:
        return {"ic": ic, "low": nan, "high": nan, "n": n, "valid": 0.0, "significant": False}

    boot = []
    for idx in _block_samples(n, block, N_RESAMPLE, SEED):
        corr = _spearman(x[idx], y[idx])
        if not np.isnan(corr):
            boot.append(corr)
    if not boot:
        return {"ic": ic, "low": nan, "high": nan, "n": n, "valid": 0.0, "significant": False}

    low, high = (float(v) for v in np.percentile(boot, [2.5, 97.5]))
    return {
        "ic": ic,
        "low": low,
        "high": high,
        "n": n,
        "valid": float(len(boot) / N_RESAMPLE),
        "significant": bool(low > 0.0 or high < 0.0),
    }


def count_events(positions, gap: int) -> int:
    """켜진 날의 위치(거래일 축에서의 정수 위치)에서 서로 떨어진 사건의 수.

    이웃한 두 위치 사이의 꺼진 날 수(차이 − 1)가 gap 이상이면 다른 사건이다. 빈 입력은 0.
    순서가 섞인 입력은 정렬해서 센다.
    """
    pos = np.sort(np.asarray(positions, dtype=int))
    if len(pos) == 0:
        return 0
    return int(1 + np.sum(np.diff(pos) - 1 >= gap))


def date_block_verdict(dates, up, prob_up, base_rate, block: int) -> dict:
    """binary_verdict와 같은 키를 돌려준다. AUC의 bootstrap만 날짜 블록 단위로 바꾼다."""
    result = binary_verdict(up, prob_up, base_rate, block)
    up_bool = np.asarray(up, dtype=bool)
    if not (up_bool.any() and not up_bool.all()):
        return result

    prob = np.asarray(prob_up, dtype=float)
    date_values = pd.DatetimeIndex(dates).to_numpy()
    # 서로 다른 날짜를 오름차순으로 놓고, 같은 날짜 안에서는 입력 순서를 유지한다
    order = np.argsort(date_values, kind="stable")
    _, start_idx = np.unique(date_values[order], return_index=True)
    groups = np.split(order, start_idx[1:])

    boot_aucs = []
    for date_idx in _block_samples(len(groups), block, N_RESAMPLE, SEED):
        idx = np.concatenate([groups[i] for i in date_idx])
        sample_up = up_bool[idx]
        if sample_up.any() and not sample_up.all():
            boot_aucs.append(roc_auc_score(sample_up, prob[idx]))
    auc_valid = float(len(boot_aucs) / N_RESAMPLE)
    undetermined = auc_valid < 0.5
    auc_q05 = float("nan") if undetermined else float(np.percentile(boot_aucs, 5))
    pass_auc = bool((not undetermined) and (auc_q05 > 0.5))

    result.update({
        "auc_q05": auc_q05,
        "auc_valid": auc_valid,
        "pass_auc": pass_auc,
        "undetermined": undetermined,
        "passed": bool((not undetermined) and pass_auc and result["pass_f1"] and result["pass_brier"]),
    })
    return result


def diebold_mariano_hac(loss_model, loss_naive, horizon: int) -> dict:
    """Newey-West Bartlett HAC + Harvey-Leybourne-Newbold(1997) 소표본 보정 단측 DM 검정.

    귀무가설은 두 손실 평균이 같다는 것이고, 대립가설은 모델 손실이 기준선보다 작다(E[d] < 0)이다.
    표본이 max(30, 2*horizon)보다 작거나 장기 분산이 0 이하면 undetermined=True를 돌려준다.
    """
    from scipy.stats import t as student_t

    if horizon < 1:
        raise ValueError(f"horizon은 1 이상이어야 한다: {horizon!r}")
    lm = np.asarray(loss_model, dtype=float)
    ln = np.asarray(loss_naive, dtype=float)
    if lm.ndim != 1 or ln.ndim != 1 or len(lm) != len(ln):
        raise ValueError("loss_model과 loss_naive는 같은 길이의 1차원 값이어야 한다")
    d = lm - ln
    d = d[np.isfinite(d)]
    n = int(len(d))
    bandwidth = max(0, int(horizon) - 1)
    nan = float("nan")
    mean_diff = float(np.mean(d)) if n > 0 else nan

    if n < max(30, 2 * int(horizon)):
        return {"stat": nan, "pvalue": nan, "n": n, "bandwidth": bandwidth,
                "mean_diff": mean_diff, "undetermined": True}

    e = d - mean_diff
    lrv = float(np.dot(e, e) / n)
    for lag in range(1, bandwidth + 1):
        weight = 1.0 - lag / (bandwidth + 1)
        cov = float(np.dot(e[lag:], e[:n - lag]) / n)
        lrv += 2.0 * weight * cov
    if not np.isfinite(lrv) or lrv <= 1e-18:
        return {"stat": nan, "pvalue": nan, "n": n, "bandwidth": bandwidth,
                "mean_diff": mean_diff, "undetermined": True}

    h = int(horizon)
    hln = np.sqrt((n + 1.0 - 2.0 * h + h * (h - 1.0) / n) / n)
    stat = float((mean_diff / np.sqrt(lrv / n)) * hln)
    pvalue = float(student_t.cdf(stat, df=n - 1))
    return {"stat": stat, "pvalue": pvalue, "n": n, "bandwidth": bandwidth,
            "mean_diff": mean_diff, "undetermined": False}


def regression_verdict(y_true, y_pred, block: int) -> dict:
    """연속 수익률 예측의 Naive(0) 대비 통계적 유의성 판정.

    블록 길이 block의 원형 블록 bootstrap(1,000회)과 HAC 보정 Diebold-Mariano 검정을 함께 쓴다.
    """
    if block < 1:
        raise ValueError(f"block은 1 이상이어야 한다: {block!r}")
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    if y.ndim != 1 or p.ndim != 1 or len(y) != len(p):
        raise ValueError("y_true와 y_pred는 같은 길이의 1차원 값이어야 한다")
    keep = np.isfinite(y) & np.isfinite(p)
    y, p = y[keep], p[keep]
    n = int(len(y))
    nan = float("nan")

    if n == 0:
        return {
            "n": 0, "rmse": nan, "naive_rmse": nan, "rmse_diff_pct": nan,
            "mae": nan, "naive_mae": nan, "mae_diff_pct": nan, "r2_oos": nan,
            "spearman": nan, "dir_acc": nan, "auc": nan,
            "rmse_diff_low": nan, "rmse_diff_high": nan, "rmse_diff_q95": nan,
            "mae_diff_low": nan, "mae_diff_high": nan, "mae_diff_q95": nan,
            "dm_stat": nan, "dm_pvalue": nan, "dm_mae_stat": nan, "dm_mae_pvalue": nan,
            "pass_rmse_ci": False, "pass_rmse_q95": False, "pass_dm": False,
            "undetermined": True, "passed": False, "passed_one_sided": False,
        }

    sq_err, sq_naive = (y - p) ** 2, y ** 2
    abs_err, abs_naive = np.abs(y - p), np.abs(y)
    rmse = float(np.sqrt(np.mean(sq_err)))
    naive_rmse = float(np.sqrt(np.mean(sq_naive)))
    rmse_diff_pct = float((rmse / naive_rmse - 1.0) * 100.0) if naive_rmse > 0 else nan
    mae = float(np.mean(abs_err))
    naive_mae = float(np.mean(abs_naive))
    mae_diff_pct = float((mae / naive_mae - 1.0) * 100.0) if naive_mae > 0 else nan
    r2_oos = float(1.0 - np.mean(sq_err) / np.mean(sq_naive)) if naive_rmse > 0 else nan
    spearman = _spearman(p, y) if n >= 2 else nan

    moved = y != 0
    dir_acc = float(np.mean(np.sign(p[moved]) == np.sign(y[moved]))) if moved.any() and not np.all(p == 0) else nan
    up = y[moved] > 0
    auc = float(roc_auc_score(up, p[moved])) if moved.any() and up.any() and not up.all() else nan

    if n < max(30, 2 * int(block)):
        undetermined = True
        rmse_diff_low = rmse_diff_high = rmse_diff_q95 = nan
        mae_diff_low = mae_diff_high = mae_diff_q95 = nan
    else:
        undetermined = False
        rmse_diffs, mae_diffs = [], []
        for idx in _block_samples(n, int(block), N_RESAMPLE, SEED):
            rmse_diffs.append(np.sqrt(sq_err[idx].mean()) - np.sqrt(sq_naive[idx].mean()))
            mae_diffs.append(abs_err[idx].mean() - abs_naive[idx].mean())
        rmse_diff_low, rmse_diff_high = (float(v) for v in np.percentile(rmse_diffs, [2.5, 97.5]))
        rmse_diff_q95 = float(np.percentile(rmse_diffs, 95))
        mae_diff_low, mae_diff_high = (float(v) for v in np.percentile(mae_diffs, [2.5, 97.5]))
        mae_diff_q95 = float(np.percentile(mae_diffs, 95))

    dm = diebold_mariano_hac(sq_err, sq_naive, int(block))
    dm_mae = diebold_mariano_hac(abs_err, abs_naive, int(block))
    pass_rmse_ci = bool((not undetermined) and (rmse_diff_high < 0.0))
    pass_rmse_q95 = bool((not undetermined) and (rmse_diff_q95 < 0.0))
    pass_dm = bool((not dm["undetermined"]) and (dm["stat"] < 0.0) and (dm["pvalue"] < 0.05))
    return {
        "n": n, "rmse": rmse, "naive_rmse": naive_rmse, "rmse_diff_pct": rmse_diff_pct,
        "mae": mae, "naive_mae": naive_mae, "mae_diff_pct": mae_diff_pct, "r2_oos": r2_oos,
        "spearman": spearman, "dir_acc": dir_acc, "auc": auc,
        "rmse_diff_low": rmse_diff_low, "rmse_diff_high": rmse_diff_high, "rmse_diff_q95": rmse_diff_q95,
        "mae_diff_low": mae_diff_low, "mae_diff_high": mae_diff_high, "mae_diff_q95": mae_diff_q95,
        "dm_stat": dm["stat"], "dm_pvalue": dm["pvalue"],
        "dm_mae_stat": dm_mae["stat"], "dm_mae_pvalue": dm_mae["pvalue"],
        "pass_rmse_ci": pass_rmse_ci, "pass_rmse_q95": pass_rmse_q95, "pass_dm": pass_dm,
        "undetermined": bool(undetermined or dm["undetermined"]),
        "passed": bool(pass_rmse_ci and pass_dm),
        "passed_one_sided": bool(pass_rmse_q95 and pass_dm),
    }


def benjamini_hochberg(pvalues: list[float], alpha: float = 0.05) -> list[dict]:
    """Benjamini-Hochberg 다중 비교 보정(FDR q-value 계산). 결측 p-value는 제외하고 원래 위치에 남긴다."""
    nan = float("nan")
    raw = [float(p) if p is not None else nan for p in pvalues]
    valid_idx = [i for i, p in enumerate(raw) if np.isfinite(p)]
    out = [{"pvalue": p, "qvalue": nan, "reject": False} for p in raw]
    m = len(valid_idx)
    if m == 0:
        return out

    order = sorted(valid_idx, key=lambda idx: raw[idx])
    scaled = np.array([raw[idx] * m / rank for rank, idx in enumerate(order, start=1)], dtype=float)
    qvals = np.minimum(1.0, np.minimum.accumulate(scaled[::-1])[::-1])
    for idx, q in zip(order, qvals):
        out[idx] = {"pvalue": raw[idx], "qvalue": float(q), "reject": bool(q <= alpha)}
    return out


def cafe_procurement_backtest(y_true, y_pred, horizon: int, threshold: float = 0.0) -> dict:
    """카페 원두 재고 구매 시뮬레이션.

    y_pred > threshold이면 지금 선매수(+y_true 절감), y_pred < -threshold이면 매수 연기(-y_true 절감),
    그 사이는 보류(0)로 계산해 정기 구매(Naive) 대비 평균 절감률(%)과 신뢰구간을 낸다.
    """
    if horizon < 1:
        raise ValueError(f"horizon은 1 이상이어야 한다: {horizon!r}")
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    if y.ndim != 1 or p.ndim != 1 or len(y) != len(p):
        raise ValueError("y_true와 y_pred는 같은 길이의 1차원 값이어야 한다")
    keep = np.isfinite(y) & np.isfinite(p)
    y, p = y[keep], p[keep]
    n = int(len(y))
    nan = float("nan")
    if n == 0:
        return {
            "n": 0, "n_signals": 0, "coverage": nan, "buy_rate": nan, "wait_rate": nan,
            "hit_rate": nan, "mean_savings_pct": nan, "signal_savings_pct": nan,
            "savings_low_pct": nan, "savings_high_pct": nan, "savings_q05_pct": nan,
            "dm_stat": nan, "dm_pvalue": nan,
        }

    signal = np.where(p > threshold, 1, np.where(p < -threshold, -1, 0))
    savings = np.where(signal == 1, y, np.where(signal == -1, -y, 0.0)) * 100.0
    active = signal != 0
    sig_moved = active & (y != 0)
    hit_rate = (float(np.mean(((signal[sig_moved] == 1) & (y[sig_moved] > 0))
                              | ((signal[sig_moved] == -1) & (y[sig_moved] < 0))))
                if sig_moved.any() else nan)

    if n >= max(30, 2 * int(horizon)):
        boot = [savings[idx].mean() for idx in _block_samples(n, int(horizon), N_RESAMPLE, SEED)]
        low, high = (float(v) for v in np.percentile(boot, [2.5, 97.5]))
        q05 = float(np.percentile(boot, 5))
    else:
        low = high = q05 = nan

    dm = diebold_mariano_hac(-savings, np.zeros(n), int(horizon))
    return {
        "n": n,
        "n_signals": int(active.sum()),
        "coverage": float(active.mean()),
        "buy_rate": float(np.mean(signal == 1)),
        "wait_rate": float(np.mean(signal == -1)),
        "hit_rate": hit_rate,
        "mean_savings_pct": float(savings.mean()),
        "signal_savings_pct": float(savings[active].mean()) if active.any() else nan,
        "savings_low_pct": low,
        "savings_high_pct": high,
        "savings_q05_pct": q05,
        "dm_stat": dm["stat"],
        "dm_pvalue": dm["pvalue"],
    }
