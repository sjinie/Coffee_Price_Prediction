# 계획: 3분류 타깃과 선택적 예측 (Run 3)

명세: `docs/orca-dev/runs/03-three-class-selective/spec.md`. 아래에서 `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.

## 설계

### 구성 요소와 책임

| 무엇 | 어디 | 책임 |
|---|---|---|
| `three_class` (새 함수) | `coffee/targets.py` | `z_h`를 3분류 라벨로 바꾼다. 경계는 여기 한 곳에만 있다 |
| `ThreeClassModel`, `TrendOnlyModel` (새 클래스) | `coffee/models.py` | 두 학습 방식. 기존 `LogisticModel`·`LightGBMClassifier`를 안에서 쓴다 |
| `walk_forward` (넓힘) | `coffee/validation.py` | 모델의 `predict`가 표(DataFrame)를 돌려주면 그 열을 그대로 싣는다 |
| `direction_call`, `three_class_verdict`, `call_verdict` (새 함수) | `coffee/validation.py` | 3분류 판정(A)과 방향 예측 판정(B) |
| 노트북 15 | `notebooks/15_three_class_selective.ipynb` | 계산 전 등록, 탐색 구간의 후보 12개 판정, 가설, 합성 확인, 리허설 한 번 |

모든 후보는 기존 경로 `explore_folds → walk_forward → 판정`을 그대로 탄다. 리허설도 같은 모델 클래스와 같은 채점 함수를 `open_period`에 넘긴다. 탐색과 리허설의 계산 경로가 하나다.

### 경계와 인터페이스

#### 인터페이스: three_class

```python
# coffee/targets.py
FLAT_K = 0.5  # 보합 경계: |z_h| ≤ FLAT_K·√h

def three_class(z, horizon: int) -> np.ndarray:
    """z_h의 3분류 라벨. 1(상승: z > 0.5·√h), −1(하락: z < −0.5·√h), 0(보합: 그 사이, 경계값 포함). NaN은 NaN."""
```

- 입력 `z`: 1차원 값(배열이나 Series). 출력: 같은 길이의 float 배열.
- `z_h`는 h거래일 수익률을 하루 변동성 σ_t로 나눈 값이라 평소 크기가 √h다. 그래서 경계가 `0.5·√h`다.

#### 인터페이스: 두 모델 클래스

```python
# coffee/models.py
BASE_CLASSIFIERS = {"LogisticModel": LogisticModel, "LightGBMClassifier": LightGBMClassifier}

class ThreeClassModel:
    """상승 대 나머지, 하락 대 나머지 두 분류기로 세 클래스의 확률을 낸다."""
    def __init__(self, features, horizon: int, base: str, params: dict | None = None): ...
    def fit(self, data, rows, y): ...       # y는 z_h의 값
    def predict(self, data, rows) -> pd.DataFrame: ...

class TrendOnlyModel:
    """보합 행을 학습에서 빼고 상승/하락만 배운다. predict()는 P(상승)을 돌려준다."""
    def __init__(self, features, horizon: int, base: str, params: dict | None = None): ...
    def fit(self, data, rows, y): ...       # y는 z_h의 값
    def predict(self, data, rows) -> np.ndarray: ...
```

- `base`는 `BASE_CLASSIFIERS`의 이름이다(문자열인 이유: `open_period`가 `config`를 JSON으로 기록한다). `params`는 그 분류기의 생성자에 `features`와 함께 넘기는 값이다(예: `{"C": 0.1}`). 없는 이름이면 `KeyError`.
- `fit(data, rows, y)` / `predict(data, rows)`는 기존 모델과 같은 모양이다. `rows`는 행 번호 배열, `y`는 그 행의 `z_h`다.
- `ThreeClassModel.fit`: `label = three_class(y, horizon)`. 분류기 둘을 만든다. 하나는 `np.where(label == 1, 1.0, -1.0)`을, 다른 하나는 `np.where(label == -1, 1.0, -1.0)`을 타깃으로 `fit(data, rows, …)`한다(기존 분류기는 `y > 0`을 배운다). 학습 행의 클래스 비율(하락, 보합, 상승)을 기억한다.
- `ThreeClassModel.predict`: 열이 `p_down, p_flat, p_up, base_down, base_flat, base_up`인 DataFrame(행 순서는 `rows`). `p_up`과 `p_down`은 두 분류기의 확률, `p_flat = max(0, 1 − p_up − p_down)`이고, 세 값을 그 합으로 나눠 행마다 합이 1이 되게 한다. `base_*`는 학습 행의 클래스 비율(모든 행에 같은 값)이다.
- `TrendOnlyModel.fit`: `three_class(y, horizon) != 0`인 행만 남겨 분류기 하나를 `fit(data, rows[keep], y[keep])`한다. `predict`는 그 분류기의 `predict`를 그대로 돌려준다(1차원 P(상승)).
- 학습 행에 클래스가 하나뿐일 때는 안에서 쓰는 분류기의 지금 동작 그대로다(`LogisticModel`은 `ValueError`를 내고 `LightGBMClassifier`는 학습된다). 방어 코드를 두지 않는다(학습 구간이 6년 이상이라 실제 자료에서 일어나지 않는다. 계획 리뷰가 탐색 구간의 모든 학습 fold에 세 클래스가 있음을 확인했고, 리허설의 학습 행은 그 행을 모두 포함한다).

#### 인터페이스: walk_forward

```python
# coffee/validation.py (기존 함수. 시그니처는 그대로)
def walk_forward(data, folds, model_class, config: dict, target: str) -> pd.DataFrame: ...
```

- 바뀌는 것 하나: `model.predict`가 DataFrame을 돌려주면, 표에 `pred` 열 대신 그 DataFrame의 열들을 싣는다(인덱스는 평가 행의 기준일로 바꾼다). `y`, `year`, `train_up_rate`는 지금과 같다.
- `predict`가 배열을 돌려주는 기존 모델의 결과는 바뀌지 않는다. fold가 없을 때 돌려주는 빈 표(열 `y, pred, year, train_up_rate`)도 그대로다.

#### 인터페이스: direction_call, three_class_verdict

```python
# coffee/validation.py
def direction_call(prob) -> np.ndarray:
    """세 확률에서 방향 예측을 낸다. prob은 (n, 3)이고 열 순서는 [하락, 보합, 상승]."""

def three_class_verdict(label, prob, base, block: int) -> dict:
    """3분류 판정(A)."""
```

- `direction_call`: 상승 확률이 다른 두 확률보다 **크면** 1, 하락 확률이 다른 두 확률보다 **크면** −1, 그 밖(보합이 가장 크거나 동률)은 0. 길이 n의 배열.
- `three_class_verdict`의 입력: `label`은 길이 n의 실제 라벨(−1, 0, 1). `prob`과 `base`는 (n, 3)이고 열 순서는 [하락, 보합, 상승]이다. `base`는 행마다 그 fold 학습 구간의 클래스 비율이다. `block`은 블록 bootstrap의 블록 길이(예측 주기 h)다. `prob`에 [0, 1] 밖의 값이 있으면 `ValueError`.
- 세 조건:
  1. **AUC.** `auc`는 세 클래스 각각의 "그 클래스 대 나머지" ROC-AUC의 산술평균이다. `evaluate._block_samples(n, block, N_RESAMPLE, SEED)`의 재표본마다 같은 값을 계산하되, 세 클래스가 모두 들어 있는 재표본만 쓴다. `auc_valid`는 쓴 재표본의 비율, `auc_q05`는 그 5% 분위다. `pass_auc = auc_q05 > 0.5`.
  2. **macro-F1.** 예측 클래스는 `direction_call(prob)`이다. `f1_macro`는 세 클래스 F1의 평균이다(실제에도 예측에도 없는 클래스의 F1은 0). 기준선은 넷: `f1_always_up`, `f1_always_flat`, `f1_always_down`(모든 행에 그 클래스), `f1_random`(행마다 `base`의 비율로 클래스를 뽑은 무작위 예측 `N_RESAMPLE`회, seed `SEED`, 그 macro-F1의 평균). `pass_f1 = f1_macro > 네 기준선의 최댓값`.
  3. **Brier.** `brier`는 행마다 `Σ_k (p_k − 1[label = k])²`의 평균, `base_brier`는 `prob` 자리에 `base`를 넣은 값이다. `pass_brier = brier < base_brier`.
- 판정 불가(`undetermined = True`): 평가 행에 세 클래스가 모두 있지 않거나(평가 행 0개 포함), `auc_valid < 0.5`. 이때 `auc_q05`는 NaN, `pass_auc`는 False다. 세 클래스가 모두 있지 않으면 `auc`도 NaN, `auc_valid`는 0.0이고 bootstrap을 돌리지 않는다.
- `passed = (not undetermined) and pass_auc and pass_f1 and pass_brier`.
- 평가 행이 0개여도 예외를 내지 않는다(지표는 NaN, `pass_*`와 `passed`는 False).
- 돌려주는 키: `auc, auc_q05, auc_valid, f1_macro, f1_always_up, f1_always_flat, f1_always_down, f1_random, brier, base_brier, pass_auc, pass_f1, pass_brier, undetermined, passed`. 값은 Python `float`와 `bool`이다.

#### 인터페이스: call_verdict

```python
# coffee/validation.py
def call_verdict(label, call, block: int) -> dict:
    """방향 예측 판정(B). 예측을 내지 않은 행이 있는 예측을 판정한다."""
```

- 입력: `label`은 길이 n의 실제 라벨(−1, 0, 1). `call`은 길이 n의 방향 예측(1 상승, −1 하락, 0 예측을 내지 않음). `block`은 블록 길이(h).
- 값의 정의(모두 평가 행 전체에서 센다):
  - `n`: 평가 행 수. `n_calls`: `call != 0`인 행 수. `n_up_calls`: `call == 1`인 행 수. `coverage = n_calls / n`(예측을 낸 비율).
  - `precision_up`: `call == 1`인 행 가운데 `label == 1`인 비율. `up_rate`: 모든 평가 행 가운데 `label == 1`인 비율(모든 행에 상승이라고 한 예측의 정밀도).
  - `wrong_rate`(상승·하락 오판율): (`call == 1`이고 `label == −1`인 행 수 + `call == −1`이고 `label == 1`인 행 수) / `n_calls`.
  - `wrong_rate_random`: 같은 수의 예측을 무작위 행에 냈을 때의 기대 오판율 = (`n_up_calls` × 하락 비율 + 하락 예측 수 × 상승 비율) / `n_calls`. 하락 비율과 상승 비율은 모든 평가 행에서 센다.
- 두 조건(같은 `_block_samples(n, block, N_RESAMPLE, SEED)` 재표본을 쓴다. 재표본 안에서 위 값들을 다시 계산하고, 상승 예측이 하나도 없는 재표본은 버린다. `valid`는 쓴 재표본의 비율이다):
  1. `precision_gap_q05`: 재표본마다의 `precision_up − up_rate`의 5% 분위. `pass_precision = precision_gap_q05 > 0`.
  2. `wrong_gap_q05`: 재표본마다의 `wrong_rate_random − wrong_rate`의 5% 분위. `pass_wrong = wrong_gap_q05 > 0`.
- 판정 불가(`undetermined = True`): `n_calls < 30`, 또는 `n_calls < 2 * block`, 또는 `n_up_calls == 0`, 또는 `valid < 0.5`. 앞의 세 경우에는 bootstrap을 돌리지 않고 `valid`는 0.0이다. 판정 불가면 두 분위는 NaN, `pass_*`는 False다.
- `passed = (not undetermined) and pass_precision and pass_wrong`.
- 평가 행이 0개여도, 예측이 0개여도 예외를 내지 않는다(계산할 수 없는 비율은 NaN).
- 돌려주는 키: `n, n_calls, n_up_calls, coverage, precision_up, up_rate, wrong_rate, wrong_rate_random, precision_gap_q05, wrong_gap_q05, valid, pass_precision, pass_wrong, undetermined, passed`. 값은 Python `int`, `float`, `bool`이다.

### 데이터 흐름

```text
data/sources/*.parquet ─(date ≤ 2019-12-31로 자름)→ dataset.build(sources, horizons=(5, 20, 60))
   → 주기 h마다 explore_folds(data, 기본 묶음 45개, z_h, target_date_h)        # 네 후보가 같은 fold를 쓴다
   → walk_forward(data, folds, ThreeClassModel | TrendOnlyModel, config, z_h)   # 평가 표
   → 채점 함수 하나(노트북): three_class(y, h)로 라벨 →
        3분류 학습:    three_class_verdict(A) + call_verdict(B, call = direction_call)
        큰 추세만 학습: binary_verdict(그대로) + call_verdict(B, call = 0.6 / 0.4 문턱)
   → 가설 T1·S1·N1, 리허설에 올릴 후보 → notebooks/results/three_class_selective.json
리허설: date ≤ 2021-12-31로 자른 자료 → open_period("rehearsal", "03-three-class-selective", …, 같은 모델 클래스, 같은 config, 같은 채점 함수)
```

### 계산 전 등록

아래 절을 Worker가 노트북 15의 첫 셀(마크다운)에 글자 그대로 옮기고, 그 셀만 든 노트북을 먼저 커밋한다. 셀의 맨 위에 노트북 제목 한 줄(`# 15. 3분류 타깃과 선택적 예측`)과 빈 줄을 둘 수 있다. 제목 아래의 본문은 인용 표시만 떼고 글자 그대로다.

#### 노트북 15의 첫 셀

> **질문.** 가격 변화를 상승·보합·하락으로 나누면 기준선을 이기는가. 확신이 있을 때만 방향을 예측하면 맞는가. 보합 행을 학습에서 빼면(큰 추세만 학습) 방향 예측이 나아지는가.
>
> **자료.** 원자료를 2019-12-31 이하로 자른 뒤 만든 연구용 데이터셋. 타깃은 `z_h`, 예측 주기는 5·20·60거래일이다. 평가는 `coffee.validation.explore_folds`의 탐색 구간(평가 연도 2012–2019, 해마다 그 전해까지로 다시 학습)이다. 피처는 기본 묶음(노트북 12의 처리 방침이 "유지" 또는 "그대로 둠"인 기존 피처 45개)이다.
>
> **3분류 라벨.** `coffee.targets.three_class(z_h, h)`. `z_h > 0.5·√h`이면 상승, `z_h < −0.5·√h`이면 하락, 그 사이(경계값 포함)는 보합이다. 경계는 이 값 하나이고 자료에서 추정하지 않는다.
>
> **후보 12개.** 모델 2 × 학습 방식 2 × 예측 주기 3. 설정, 경계, 문턱은 아래로 고정하고 탐색하지 않는다.
>
> - 모델: `LogisticModel`(C=0.1), `LightGBMClassifier`(기본값: 나무 200개, 학습률 0.03, 잎 7개, 잎의 최소 표본 80, seed 42).
> - 학습 방식: "3분류 학습"(`ThreeClassModel`: 모든 학습 행으로 상승·보합·하락의 확률을 낸다), "큰 추세만 학습"(`TrendOnlyModel`: 보합 행을 학습에서 빼고 상승/하락만 배워 상승 확률을 낸다).
> - 예측 주기: 5·20·60거래일.
>
> 평가는 두 학습 방식 모두 `explore_folds`가 주는 모든 평가 행으로 한다. 실제로 크게 움직인 행만 골라 평가하지 않는다.
>
> **방향 예측(선택적 예측).** 행마다 상승, 하락, "예측을 내지 않음" 가운데 하나다.
>
> - 3분류 학습 후보: `coffee.validation.direction_call`. 상승 확률이 다른 두 확률보다 크면 상승, 하락 확률이 다른 두 확률보다 크면 하락, 그 밖(보합이 가장 크거나 동률)은 예측을 내지 않는다.
> - 큰 추세만 학습 후보: 상승 확률이 0.6 이상이면 상승, 0.4 이하면 하락, 그 사이는 예측을 내지 않는다.
>
> **판정.** 판정은 후보마다 둘이고 하나로 합치지 않는다. 판정 불가(`undetermined`)는 탈락으로 센다. 평가 행이 0개인 후보는 두 판정 모두 판정 불가다. 평가 행의 실제 값이 한 클래스뿐이면(3분류 라벨이 하나이거나, `binary_verdict`에서는 `z_h > 0`이 한쪽뿐이면) 판정 A는 판정 불가이고, 판정 B는 아래 정의대로 계산한다.
>
> - **판정 A(확률과 분류, 모든 평가 행).** 3분류 학습 후보는 `coffee.validation.three_class_verdict(라벨, 세 확률, 그 fold 학습 구간의 클래스 비율, block=h)`. 세 조건(세 클래스의 One-vs-Rest AUC 평균의 블록 bootstrap 5% 분위 > 0.5, 3분류 macro-F1 > 네 기준선, 다중 클래스 Brier < 클래스 비율 기준선)을 모두 만족하면 통과다. 큰 추세만 학습 후보는 보합의 확률이 없으므로 `coffee.validation.binary_verdict(z_h > 0, 상승 확률, 그 fold 학습 구간의 상승 비율, block=h)`를 그대로 쓴다.
> - **판정 B(방향 예측, 예측을 낸 행).** 모든 후보에 `coffee.validation.call_verdict(라벨, 방향 예측, block=h)`. 두 조건을 모두 만족하면 통과다. ① 상승 정밀도(상승이라고 예측한 행 가운데 실제 라벨이 상승인 비율)에서 평가 행의 상승 비율을 뺀 값의 블록 bootstrap 5% 분위 > 0. ② 같은 수의 예측을 무작위 행에 냈을 때의 기대 오판율에서 상승·하락 오판율(상승이라고 예측했는데 실제 하락이거나 그 반대인 행 ÷ 예측을 낸 행)을 뺀 값의 5% 분위 > 0. 예측을 낸 행이 30개보다 적거나, 블록 길이의 2배보다 적거나, 상승 예측이 하나도 없거나, 유효한 재표본이 절반보다 적으면 판정 불가다. 예측을 낸 비율은 통과 조건이 아니고 표에 함께 적는다.
>
> **다중 비교.** 후보 12개, 판정 24개(판정 A 12개: `three_class_verdict` 6개와 `binary_verdict` 6개, 판정 B 12개)를 시험한다. 조건 하나의 우연 통과율이 5%이므로 예측력이 없을 때 판정 B가 우연히 통과하는 수의 기댓값은 많아야 0.6개쯤이다(기댓값이지 상한이 아니다). 결과에 시험한 후보의 수, 판정의 수, 판정별 통과 수를 적는다.
>
> | 가설 | 검증 방법 | 판정 규칙 |
> |---|---|---|
> | T1. 3분류에서 기준선을 이기는 후보가 있다 | 3분류 학습 후보 6개의 `three_class_verdict` | 통과한 후보가 2개 이상이면 지지, 1개면 "우연과 구별할 수 없음", 0개면 기각 |
> | S1. 확신이 있을 때만 낸 방향 예측이 기준선을 이긴다 | 후보 12개의 `call_verdict` | 통과한 후보를 (모델, 주기)로 묶은 수(같은 모델·주기의 두 학습 방식이 둘 다 통과하면 1로 센다)가 2 이상이면 지지, 1이면 "우연과 구별할 수 없음", 0이면 기각 |
> | N1. 보합 행을 학습에서 빼면 방향 예측이 나아진다 | 같은 모델·같은 주기의 6쌍. 큰 추세만 학습 후보와, 같은 fold의 모든 학습 행으로 학습한 같은 모델(`LogisticModel` 또는 `LightGBMClassifier`를 그대로 쓴다. Run 2의 방향 후보와 같은 학습이다)을 같은 평가 행에서 비교한다. 행별 Brier 손실 (상승 확률 − 1[`z_h > 0`])²의 평균 차(큰 추세만 − 모든 행)를 `evaluate.block_bootstrap_mean_diff(block=h)`로 계산한다. 비교용 학습 6번은 판정을 받는 후보가 아니다(후보는 12개 그대로다) | 95% 구간의 위 끝이 0보다 작은 쌍이 2개 이상이면 지지, 아니면 기각. 평가 행이 0개라 차이를 계산할 수 없는 쌍은 "위 끝이 0보다 작은 쌍"으로 세지 않는다 |
>
> **판정 없이 표에만 적는 것.** ① 후보마다 평가 연도별 평가 행 수, 예측을 낸 행 수, AUC(3분류 학습 후보는 세 클래스의 One-vs-Rest AUC 평균, 큰 추세만 학습 후보는 상승 여부의 AUC. 그해에 클래스가 모자라 계산할 수 없으면 값 없음). ② 판정 A에서 AUC 조건은 통과하고 Brier 조건에서만 탈락한 후보의 수(확률 보정이 결과를 바꿀 수 있는 후보의 상한). ③ 주기마다 겹치지 않는 표본 수(평가 행 수 ÷ h). ④ 클래스별 평가 행의 비율.
>
> **후보의 순서.** 후보를 하나 골라야 할 때는 이 순서를 쓴다. 판정 B를 통과한 후보가 앞, 같으면 `call_verdict`의 상승 정밀도 차이의 5% 분위(`precision_gap_q05`)가 큰 쪽(값이 없는 판정 불가 후보는 맨 뒤), 같으면 주기가 짧은 쪽, 같으면 `LogisticModel`, 같으면 3분류 학습.
>
> **리허설에 올릴 후보(하나).** 12개 가운데 위 순서로 첫째인 후보다. 그 후보가 판정 B를 통과했으면 "통과한 후보", 통과하지 못했고 `precision_gap_q05`에 값이 있으면 "통과하지 못한 최선 후보", 12개가 모두 판정 불가라 값이 없으면 "판정 불가인 후보 가운데 순서로 고른 후보"(주기 5일, `LogisticModel`, 3분류 학습)라고 적는다. 어느 경우든 리허설은 한 번 연다. 리허설 구간(2020–2021)은 이 후보 하나로 `open_period`를 한 번만 부르고, 탐색과 같은 채점(그 후보의 판정 A와 판정 B)으로 판정한다. 결과는 판정 B를 기준으로 아래 표의 문장으로 적는다(판정 불가는 탈락으로 읽는다). 결과가 어느 쪽이든 후보를 바꿔 다시 열지 않는다. 개봉이 오류로 끝나 결과가 없으면 다시 열지 않고 "리허설 결과가 없다"고 적는다. 개봉 셀은 `open_period`의 예외를 잡지 않으므로 그 실행은 개봉 셀에서 멈추고(기록에는 오류 줄이 남는다), 노트북을 다시 실행하면 기록의 오류 줄을 읽어 이 문장과 결과 JSON(리허설 결과 없음, 오류 이름)을 남긴다.
>
> | 탐색 구간 | 리허설 구간 | 적는 문장 |
> |---|---|---|
> | 통과 | 통과 | 탐색의 결과가 새 구간에서 한 번 더 확인됐다 |
> | 통과 | 탈락 | 탐색의 결과는 그 구간에 맞춰진 것일 수 있다 |
> | 탈락 | 탈락 | 기준선을 이기지 못한다는 결과가 새 구간에서도 같다 |
> | 탈락 | 통과 | 두 구간의 결과가 엇갈린다. 2년짜리 구간 하나의 통과만으로는 기준선을 이긴다고 보지 않는다 |
>
> **리허설 구간은 한 번 본 구간이다.** Run 2가 이 구간을 `LightGBMClassifier`·기본 묶음·5거래일의 2분류 후보로 열어 탈락을 봤다. 이번 후보의 종류(3분류, 선택적 예측, 주기 5·20·60거래일)는 그 결과를 알고 정한 것이다. 그만큼 이번 리허설 성적은 덜 독립적이다.
>
> **이 실험이 하지 않는 것.** 설정 탐색, 경계와 문턱의 탐색, 확률 보정, 피처 선택. 여기서 탈락한 것은 "이 설정으로는 못 이겼다"이지 "예측할 수 없다"가 아니다.

### 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 3분류 확률을 "상승 대 나머지"와 "하락 대 나머지" 두 2분류기로 낸다 | 기존 `LogisticModel`·`LightGBMClassifier`를 고치지 않고 쓴다. One-vs-Rest AUC와 같은 모양이다 | 다중 클래스 전용 모델 클래스를 새로 쓰기(설정과 테스트가 두 벌이 된다) |
| 두 학습 방식을 `fit / predict` 모양의 모델 클래스로 둔다 | `walk_forward`와 `open_period`가 모델 클래스 하나와 config 하나를 받는다. 탐색과 리허설이 같은 코드를 탄다 | 노트북에서 `walk_forward`를 두 번 불러 합치기(리허설은 `open_period`가 fold를 직접 만들어 같은 방법을 쓸 수 없다) |
| `walk_forward`가 DataFrame 예측을 받게 넓힌다 | 세 확률과 학습 구간의 클래스 비율을 평가 표에 실어야 한다. 기존 호출자의 결과는 그대로다 | 3분류용 `walk_forward`를 따로 만들기(같은 일을 하는 방법이 둘이 된다) |
| 경계는 `0.5·√h` 하나, 문턱은 0.6 / 0.4 하나 | 후보 수를 늘리지 않는다. 자료에서 추정하지 않아 fold마다 바뀌지 않는다 | 학습 구간의 3분위, 경계·문턱 격자 |
| 판정 B의 기준선은 "평가 행의 상승 비율"과 "같은 수의 예측을 무작위 행에 낸 경우" | 예측을 언제 내는지 고르는 능력만 본다. `binary_verdict`의 "늘 상승" 기준선도 평가 행의 라벨을 쓴다 | 학습 구간의 비율(평가 구간의 기본 비율이 달라지면 예측력 없이도 통과하거나 탈락한다) |
| 판정 B의 최소 표본은 "예측 30개, 블록의 2배" | `information_coefficient`와 같은 규칙이라 설명이 하나다 | 예측을 낸 비율의 하한(값의 근거가 없다) |
| 큰 추세만 학습 후보의 판정 A는 `binary_verdict` 그대로 | 보합의 확률이 없다. Run 2의 후보와 바로 견줄 수 있다 | 보합의 확률을 지어내 3분류 판정에 넣기 |
| 한 클래스뿐인 학습 행에 대한 방어 코드를 두지 않는다 | 실제 자료에서 일어나지 않는다. 사용자가 과한 방어를 줄이라고 했다 | 상수 확률로 대신하기 |
| 새 모듈을 만들지 않는다 | 기존 세 모듈에 자리가 있다 | `coffee/selective.py` |

### [Hard] 형태 비교

- **형태 1 (고른 것): 모델 클래스 둘 + 판정 함수 둘.** 학습 방식의 차이를 모델 클래스 안에 넣는다. `walk_forward`, `open_period`, 채점 함수는 후보의 종류를 모른다.
- **형태 2 (버린 것): 노트북에서 조립.** 3분류는 `walk_forward`를 타깃 열 둘(상승 표시, 하락 표시)로 두 번 부르고, 큰 추세만 학습은 fold의 학습 행을 노트북에서 걸러 넘긴다. `coffee`의 변경이 판정 함수뿐이라 더 작다. 그러나 `open_period`는 fold를 직접 만들고 모델 하나만 받으므로 리허설에서는 이 조립을 쓸 수 없다. 리허설용 경로를 따로 만들면 탐색과 리허설의 계산이 달라지고, Run 2에서 문제가 난 곳이 바로 그 차이였다.

## 루프 계획

계획한 루프 수: 2

```text
1-1 판정 함수(W1) ─┐
1-2 라벨·모델(W2) ─┴→ 1-3 노트북 15 탐색(W1)      # 1-3은 계획 리뷰 PASS 뒤에 시작
──────────── 루프 1 리뷰 ────────────
2-1 리허설 개봉(W1) ─→ 2-2 문서(Documenter)
```

### 루프 1: 판정 함수와 탐색 구간의 실험

#### Task 1-1: 판정 함수와 walk_forward

- **담당:** Worker 1
- **설명:** `coffee/validation.py`에 `direction_call`, `three_class_verdict`, `call_verdict`를 더하고 `walk_forward`가 DataFrame 예측을 받게 한다. 테스트를 같은 Task에서 먼저 쓴다.
- **맡은 완료 기준:** 3, 4
- **인터페이스 절:** walk_forward; direction_call, three_class_verdict; call_verdict
- **수락 기준:**
  - [ ] `walk_forward`의 DataFrame 분기를 첫 조각으로 커밋한다(Task 1-2가 기다린다). `predict`가 DataFrame을 돌려주는 가짜 모델로 열과 인덱스를 확인하는 테스트가 있고, 기존 `walk_forward` 테스트가 고치지 않은 채 통과한다.
  - [ ] 두 판정 함수가 "인터페이스 절"의 정의와 키를 그대로 따른다. 완료 기준 3과 4의 (a)(b)(c)마다 테스트가 있다.
  - [ ] 판정 불가의 경계마다 테스트가 있고(예측 29개와 30개, `2 * block`의 바로 아래와 위, 상승 예측 0개), 그 조건을 구현에서 빼면 실패한다.
- **지켜야 할 것:**
  - `binary_verdict`, `open_period`, `explore_folds`, `information_coefficient`는 고치지 않는다. `walk_forward`는 분기 하나만 더한다.
  - 재표본은 `evaluate._block_samples(n, block, N_RESAMPLE, SEED)`를 쓴다. `N_RESAMPLE`과 `SEED`를 인자로 만들지 않는다.
  - 인터페이스에 없는 인자, 옵션, 입력 검사를 더하지 않는다. 새 의존성을 더하지 않는다.
  - 테스트의 합성 자료는 `tests/test_validation.py`의 기존 `binary_verdict` 테스트(`signal_sample`)와 같은 방식으로 만든다.
- **알아둘 것:** Task 1-2(다른 Worker)가 동시에 `coffee/targets.py`, `coffee/models.py`와 그 테스트를 고친다. 그 파일은 건드리지 않는다.
- **검증 명령:** `PY -m pytest tests/test_validation.py`, `PY -m pytest`
- **수정 가능한 파일:** `coffee/validation.py`, `tests/test_validation.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** M

#### Task 1-2: 3분류 라벨과 두 모델 클래스

- **담당:** Worker 2
- **설명:** `coffee/targets.py`에 `three_class`를, `coffee/models.py`에 `BASE_CLASSIFIERS`, `ThreeClassModel`, `TrendOnlyModel`을 더한다. 테스트를 같은 Task에서 먼저 쓴다.
- **맡은 완료 기준:** 1, 2
- **인터페이스 절:** three_class; 두 모델 클래스; walk_forward
- **수락 기준:**
  - [ ] `three_class`와 두 클래스가 "인터페이스 절"의 정의를 그대로 따른다. 완료 기준 1의 (a)(b), 2의 (a)(b)(c)마다 테스트가 있다.
  - [ ] 2(b)의 테스트는 `TrendOnlyModel.fit`에서 보합 행을 거르는 줄을 빼면 실패한다. 1(a)의 테스트는 경계값(`z`가 정확히 `0.5·√h`와 `−0.5·√h`)이 보합임을 확인한다.
  - [ ] 2(c)의 테스트는 두 클래스를 `walk_forward`에 넘겨, `ThreeClassModel`의 표에 `p_down, p_flat, p_up, base_down, base_flat, base_up, y, year, train_up_rate` 열이 있고 `TrendOnlyModel`의 표에 `pred` 열이 있음을 확인한다.
- **지켜야 할 것:**
  - `LogisticModel`, `LightGBMClassifier`와 기존 함수는 고치지 않는다. `coffee/models.py`가 `coffee.targets`를 import해도 되는지(순환 import)를 먼저 확인하고, 안 되면 묻는다.
  - 인터페이스에 없는 인자, 옵션, 방어 코드를 더하지 않는다. 학습 행에 클래스가 하나뿐일 때의 처리를 넣지 않는다.
- **알아둘 것:** `walk_forward`의 DataFrame 분기는 Task 1-1(다른 Worker)이 `coffee/validation.py`에 첫 조각으로 커밋한다. 2(c)의 테스트는 그 커밋 뒤에 통과한다. 아직 없으면 다른 조각을 먼저 하고, 다 끝냈는데도 없으면 조율 담당에게 묻는다. `coffee/validation.py`와 `tests/test_validation.py`는 건드리지 않는다.
- **검증 명령:** `PY -m pytest tests/test_targets.py tests/test_models.py`, `PY -m pytest`
- **수정 가능한 파일:** `coffee/targets.py`, `coffee/models.py`, `tests/test_targets.py`, `tests/test_models.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-3: 노트북 15, 탐색 구간의 판정

- **담당:** Worker 1
- **설명:** `notebooks/15_three_class_selective.ipynb`가 생긴다. "계산 전 등록"의 절을 옮긴 셀만 든 노트북을 먼저 커밋한 뒤, 후보 12개를 탐색 구간에서 판정하고 가설 T1·S1·N1과 리허설에 올릴 후보를 계산 결과에서 낸다. 리허설 구간은 이 Task에서 열지 않는다.
- **맡은 완료 기준:** 5, 6, 7, 8
- **인터페이스 절:** three_class; 두 모델 클래스; walk_forward; direction_call, three_class_verdict; call_verdict
- **옮길 블록:** 노트북 15의 첫 셀
- **수락 기준:**
  - [ ] 첫 셀만 든 커밋이 계산 셀을 담은 커밋보다 앞선다. 첫 셀의 본문이 "옮길 블록"과 글자 그대로다.
  - [ ] 후보 하나의 계산은 `explore_folds(data, 기본 묶음, f"z_{h}", f"target_date_{h}")` → `walk_forward(data, folds, 모델 클래스, config, f"z_{h}")` → 채점 함수 하나의 순서뿐이다. 후보 수 12와 판정 수 24를 `assert`한다. 노트북에 `open_period` 호출이 없다.
  - [ ] 탐색 루프, 채점, 가설 판정, 리허설 후보 고르기는 각각 함수이고, 합성 확인 셀이 같은 함수를 평가 행이 0개인 표, 한 클래스뿐인 표, fold가 없는 자료, 12개가 모두 판정 불가인 판정 표로 돌려 `assert`한다. 기대 결과는 완료 기준 8의 것이다(0행인 표와 fold가 없는 자료는 두 판정 모두 판정 불가, 한 클래스뿐인 표는 판정 A가 판정 불가이고 판정 B는 `passed`가 거짓). 12개가 모두 판정 불가인 판정 표에서는 등록한 순서의 첫 후보(주기 5일, `LogisticModel`, 3분류 학습)가 나온다.
- **지켜야 할 것:**
  - **첫 커밋**은 "옮길 블록"을 글자 그대로 옮긴 마크다운 셀 하나만 담는다(그 위에 노트북 제목 `# 15. 3분류 타깃과 선택적 예측` 한 줄과 빈 줄을 둘 수 있다. 본문과 표는 한 글자도 바꾸지 않는다). 커밋 메시지에 "계산 전 등록"이라고 적는다. 둘째 커밋부터 계산을 더하고 첫 셀은 고치지 않는다. 블록의 문장이 두 가지로 읽히면 계산하기 전에 묻는다. 결과를 본 뒤 규칙을 바꿔야 한다고 판단하면 바꾸지 말고 멈춰서 묻는다.
  - **자료 범위.** `notebooks/14_direction_by_horizon.ipynb`의 첫 코드 셀과 같은 방식으로, 원자료를 읽은 직후 소스마다 `date <= 2019-12-31`인 행만 남긴 사본으로만 `build(sources, horizons=(5, 20, 60))`을 부른다. 입력 관측일의 최댓값과, 학습·평가에 쓴 행의 기준일·목표일 최댓값을 출력하고 2019-12-31 이하인지 `assert`한다. 평가 행의 기준일 최솟값이 2012-01-01 이상인지도 `assert`한다.
  - 기본 묶음은 손으로 적지 않는다. 노트북 14와 같은 방법(`common.load_result("feature_stationarity")`에서 처리가 "유지"·"그대로 둠"인 이름에서 `CANDIDATE_FEATURES`를 뺀 45개)으로 만들고 45를 `assert`한다.
  - 후보의 config는 `{"features": 기본 묶음, "horizon": h, "base": "LogisticModel", "params": {"C": 0.1}}` 또는 `{"features": 기본 묶음, "horizon": h, "base": "LightGBMClassifier", "params": {}}`이다. N1의 비교용 학습은 `LogisticModel`·`LightGBMClassifier`를 `{"features": 기본 묶음, "C": 0.1}`·`{"features": 기본 묶음}`으로 같은 fold에 그대로 넘긴다.
  - 채점 함수는 하나이고 평가 표, 학습 방식, 주기를 받는다. 다음 루프의 리허설이 이 함수를 `open_period`의 `score`로 넘기므로, 평가 행이 0개인 표(열이 `y, pred, year, train_up_rate`뿐이다)에서도 예외 없이 두 판정을 돌려주고 결과가 `json.dumps`로 직렬화돼야 한다.
  - 판정 함수는 `coffee.validation`의 것을 그대로 부른다. 노트북 안에 판정 로직을 다시 쓰지 않는다. `coffee/` 아래 파일, 다른 노트북, `notebooks/period_openings.jsonl`은 고치지 않는다.
  - 결론(판정별 통과 수, 가설 판정, 리허설에 올릴 후보와 그 종류)은 고정된 문장이 아니라 계산 결과에서 출력한다. 마크다운 셀에 결과 수치를 손으로 적지 않는다.
  - 결과는 `common.save_result("three_class_selective", {...})`로 저장한다. 완료 기준 6이 요구하는 값을 모두 담고, 두 번 실행한 JSON이 같아야 한다(시각을 넣지 않는다).
  - 그림은 하나면 된다(`common.save_fig(fig, "15_….png")`, 한국어 표시). 표의 열 이름도 한국어다.
  - 설정, 경계, 문턱을 바꿔 보지 않는다. 12개가 모두 탈락해도 그것이 결과다.
  - 노트북은 처음부터 끝까지 다시 실행한 상태(출력 포함)로 커밋한다.
- **알아둘 것:** 판정 함수와 모델 클래스는 Task 1-1, 1-2가 만들었다. `notebooks/14_direction_by_horizon.ipynb`가 같은 구조(`explore`, `conclude`, `hypotheses`, 합성 확인 셀)의 앞선 예다. 구조를 따르되 그 파일은 고치지 않는다. `notebooks/period_openings.jsonl`에는 Run 2의 줄이 있다. 지우지 않는다.
- **검증 명령:** `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/15_three_class_selective.ipynb` (오류 없음, 두 번 실행한 JSON이 같다), `PY -m pytest`, `git diff --stat main -- notebooks/period_openings.jsonl` (빈 출력)
- **수정 가능한 파일:** `notebooks/15_three_class_selective.ipynb`, `notebooks/results/three_class_selective.json`, `docs/images/15_*.png`
- **선행 Task:** 1-1, 1-2, 계획 리뷰 PASS
- **분야:** 없음
- **크기:** M

### 루프 2: 리허설 개봉과 문서

루프 1의 리뷰가 PASS한 뒤에 시작한다. 루프 1의 결과에 따라 "알아둘 것"은 덧붙일 수 있다. 수락 기준과 검증 명령은 아래로 고정한다.

#### Task 2-1: 리허설 개봉

- **담당:** Worker 1
- **설명:** 노트북 15의 끝에 리허설 절을 더하고, 탐색이 고른 후보 하나로 리허설 구간(2020–2021)을 이 Run의 이름으로 한 번 연다. 결과를 등록한 표의 문장으로 적고 결과 JSON에 더한다.
- **맡은 완료 기준:** 8, 9
- **수락 기준:**
  - [ ] 리허설 절은 `date <= 2021-12-31`로 자른 자료로 만든 데이터셋과, 탐색 부분이 고른 후보의 모델 클래스·config, 탐색 부분의 채점 함수를 그대로 `open_period("rehearsal", "03-three-class-selective", …)`에 넘긴다. 후보를 손으로 적지 않는다.
  - [ ] 개봉 셀은 "이 Run의 리허설 기록이 있으면 읽고 없을 때만 연다"이고 `open_period`의 예외를 잡지 않는다. 기록에서 리허설 결과를 정하는 부분은 함수이고, 실제 호출보다 앞의 셀이 그 함수를 합성 기록 셋(이 Run의 줄이 없음, 정상 줄 하나, 오류 줄 하나)으로, 채점 함수를 리허설 자료 모양의 합성 표 둘(0행, 한 클래스)로 `assert`한다. 오류 줄에서는 "리허설 결과가 없다"가 나온다.
  - [ ] 개봉 뒤 `notebooks/period_openings.jsonl`에 줄 하나만 늘었고, 노트북을 한 번 더 실행해도 그 파일과 결과 JSON이 바이트 단위로 같다.
- **지켜야 할 것:**
  - 실제 개봉은 한 번이고 순서는 셋이다. ① 사전 점검: 개봉 셀의 **바로 앞 셀까지만** 담은 노트북 사본(개봉 셀과 그 뒤는 넣지 않는다)을 저장소 밖 임시 위치에 만들어 `--ExecutePreprocessor.cwd=notebooks`로 실행한다. 사본에 `open_period(` 호출이 없는 것을 `grep`으로 확인한 뒤 실행하고, 합성 확인 셀이 통과하고 `git diff --stat main -- notebooks/period_openings.jsonl`이 비어 있는 것을 본다. ② 개봉: 노트북 전체를 검증 명령의 nbconvert로 실행한다. 이 실행이 유일한 개봉이다. ③ 재실행: 같은 명령을 한 번 더 실행해 기록과 결과 JSON이 그대로인지 본다.
  - 개봉(②)이 오류로 끝나면 기록 파일을 고치지 않고 그 자리에서 멈춰, 오류와 기록에 생긴 줄을 조율 담당에게 질문으로 보내고 기다린다. 조율 담당이 기록을 확인하고 답한 뒤에, 같은 Worker가 이 Task 안에서 노트북을 다시 실행해(기록의 오류 줄을 읽는 분기) "리허설 결과가 없다"와 결과 JSON을 남기고 ③을 한다. 어느 경우에도 `open_period`를 다시 부르지 않는다.
  - 합성 확인은 `open_period`를 부르지 않는다. `notebooks/period_openings.jsonl`의 Run 2 줄을 지우거나 고치지 않는다. 파일을 지운 채로 노트북을 실행하지 않는다.
  - 첫 셀과 탐색 부분의 셀은 고치지 않는다(결과 JSON에 리허설 결과를 더하는 저장은 리허설 절에서 한다). 리허설 결과의 문장은 등록한 표에서 판정 B를 기준으로 계산해 출력한다. 손으로 적지 않는다.
  - 리허설 구간의 자료로 다른 후보를 평가하거나, 설정을 바꿔 다시 보지 않는다. 봉인 구간(2022년 이후)의 자료는 읽은 직후 버린다.
  - 결과 JSON에 담을 것: 후보(모델, 학습 방식, 주기, 고른 이유의 종류), 개봉 시각은 기록 파일에서 읽은 값, 리허설의 판정 A와 판정 B의 모든 키, 평가 행 수와 기준일·목표일 범위, 등록한 표의 문장, "Run 2가 이 구간을 한 번 봤다"는 사실.
- **알아둘 것:** `notebooks/14_direction_by_horizon.ipynb`의 리허설 절(자료 자르기, `read_openings`, 개봉 셀, 재실행 때 읽기)이 같은 구조의 앞선 예다. `open_period`는 `score`가 예외를 내도 기록에 오류 줄을 남기고, 같은 Run 이름으로 다시 부르면 `RuntimeError`를 낸다. 루프 1이 만든 것: 노트북 15의 셀 `define`에 `score(table, mode, h)`(평가 표, 학습 방식, 주기를 받아 `{"평가 행 수", "판정 A", "판정 B"}`를 돌려준다. 판정 dict의 NaN은 그대로 둔다), `conclude(verdicts)`(리허설에 올릴 후보), `plain`(NaN을 null로 바꾼다), `three_class_result`(결과 JSON의 dict)가 있고, 셀 `synthetic_run`이 합성 확인, 셀 `save_run`이 결과 저장이다. `open_period`의 `score`에는 `score`를 그대로 감싼 함수를 넘기고(평가 행 수와 날짜 범위를 더하고 `plain`으로 NaN을 null로 바꾸는 것까지는 된다. 판정 로직을 다시 쓰지 않는다), 리허설의 채점이 탐색의 `score`와 같은 값을 내는지를 합성 표로 `assert`한다. 루프 1의 탐색 결과: 12개 모두 탈락이고 리허설에 올릴 후보는 `LightGBMClassifier`·큰 추세만 학습·5거래일("통과하지 못한 최선 후보")이다. 이 값은 손으로 적지 말고 `conclude`의 결과에서 읽는다.
- **검증 명령:** ① 사전 점검의 사본 실행(오류 없음)과 `git diff --stat main -- notebooks/period_openings.jsonl` (빈 출력) → ② `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/15_three_class_selective.ipynb` → `git diff --numstat main -- notebooks/period_openings.jsonl` (`1	0`으로 시작) → `shasum notebooks/period_openings.jsonl notebooks/results/three_class_selective.json` → ③ 같은 nbconvert 명령을 한 번 더 → 같은 `shasum` (두 해시가 그대로) → `PY -m pytest`
- **수정 가능한 파일:** `notebooks/15_three_class_selective.ipynb`, `notebooks/results/three_class_selective.json`, `notebooks/period_openings.jsonl`, `docs/images/15_*.png`
- **선행 Task:** 루프 1의 리뷰 PASS
- **분야:** 없음
- **크기:** S

#### Task 2-2: 개발 기록과 구조 문서

- **담당:** Documenter
- **설명:** `docs/development_log.md`에 이 Run의 새 항목 둘(결과, 누가 무엇을 찾았나)을 37–39번과 같은 형식으로 더하고, `docs/architecture.md`의 연구 경로 절에 3분류 라벨, 두 학습 방식, 두 판정을 적는다.
- **맡은 완료 기준:** 12
- **수락 기준:**
  - [ ] 완료 기준 12가 요구하는 내용이 두 파일에 있고, 기존 항목은 고치지 않았다.
  - [ ] 문서에 적은 수치마다 출처(결과 JSON의 키 경로 또는 개봉 기록의 필드)를 완료 보고에 표로 적는다. 표의 모든 값이 출처와 같다.
  - [ ] "누가 무엇을 찾았나"는 Coordinator가 넘긴 사실 목록(사용자, 리뷰 AI, Worker, Coordinator 각각이 찾은 것)과 같다.
- **검증 명령:** `git diff main -- docs/development_log.md | grep '^-[^-]'` (빈 출력: 기존 줄을 지우지 않았다), Coordinator가 완료 보고의 출처 표를 `notebooks/results/three_class_selective.json`과 `notebooks/period_openings.jsonl`에서 읽은 값과 명령으로 대조한다
- **수정 가능한 파일:** `docs/development_log.md`, `docs/architecture.md`
- **선행 Task:** 2-1
- **분야:** 없음
- **크기:** S

마지막 루프의 리뷰가 완료 기준 10, 11을 Run 전체로 확인한다.

### 루프 3: PR 리뷰의 지적 수정

PR #22의 독립 리뷰(사용자의 별도 세션, 검토 커밋 `cbf2108`, 원문 `reviews/pr-22.md`)가 병합을 보류했다. 계획한 루프 수(2)를 넘지만 사용자가 수정 조건을 직접 정했다("빈 결과도 저장할 수 있도록 수정하고, 모든 fold가 빈 경우를 회귀 테스트로 확인"). 회귀 확인은 pytest가 아니라 노트북의 합성 확인 셀에 둔다. 노트북 셀은 `matplotlib`를 import하는데 CI의 pytest 환경에는 `matplotlib`가 없어, 셀을 실행하는 pytest는 CI에서 건너뛰게 된다. Run 2의 같은 종류의 지적(노트북 14)도 합성 확인 셀로 고쳤다. 이 루프는 Reviewer를 따로 부르지 않고 Coordinator의 기계적 검사와 PR의 재리뷰로 확인한다(사용자 지시로 줄인 검증).

#### Task 3-1: 빈 fold에서도 결과 저장을 지나 리허설 개봉 호출에 닿는다

- **담당:** Worker (claude-opus-5-5)
- **설명:** 노트북 15의 결과 저장 셀(`save_run`)은 탐색에 쓴 행이 하나도 없으면(모든 후보의 fold가 빔) `assert INPUT_END <= END and USED["기준일"]`에서 `AssertionError`로 멈춰 리허설 절에 닿지 못한다. 첫 셀의 등록은 "12개가 모두 판정 불가여도 리허설은 한 번 연다"이다. 이 경우에도 저장을 지나 개봉 호출에 닿게 고치고, 그 경로를 합성 확인 셀이 같은 함수로 돌리게 한다.
- **맡은 완료 기준:** 8, 9, 11
- **수락 기준:**
  - [ ] 탐색 결과의 날짜 검사(`INPUT_END <= END`, `check_dates`)와 저장할 dict 만들기가 `define` 셀의 함수 하나에 있고, `save_run` 셀은 그 함수가 돌려준 것을 저장한다(검사가 저장보다 먼저다). 쓴 행의 날짜 목록이 비어도 검사를 통과한다. 쓴 행이 있을 때의 상한 검사(기준일·목표일이 2019-12-31 이하)는 그대로다. `save_run` 셀에 함수 밖의 `assert`가 남지 않는다.
  - [ ] `synthetic_run` 셀이 fold가 없는 자료의 판정 표(`v_syn`, `pairs_syn`, `years_syn`, `used_syn`)를 **그 같은 함수**에 넣어 예외 없이 dict를 받고 `json.dumps`로 직렬화한다.
  - [ ] 리허설 절에서 "탐색 판정 표에서 리허설 후보를 정하는 것"(후보 이름, 모델 클래스, config, 타깃 열, 탐색의 판정 B)과 "후보 하나로 개봉 함수를 부르는 것"이 각각 함수이고, 개봉하는 함수는 개봉 함수(실제로는 `open_period`)를 인자로 받는다. `rehearsal_open` 셀은 기록에 이 Run의 줄이 없을 때만 그 함수에 실제 `open_period`를 넘긴다(지금의 조건 그대로).
  - [ ] `rehearsal_synthetic_run` 셀이 그 두 함수를 `v_syn`(12개가 모두 판정 불가인 판정 표)과 호출 인자만 기록하는 대역으로 돌려 다음을 `assert`한다. 대역이 정확히 한 번 불린다. `candidate`가 `LogisticModel · 3분류 학습 · 5거래일`이고 `model_class`가 `ThreeClassModel`이며 config의 `base`가 `LogisticModel`, `horizon`이 5다. 대역이 받은 `score`에 평가 행이 0개인 표를 넣으면 예외 없이 두 판정 모두 판정 불가다. 대역은 파일에 쓰지 않는다.
  - [ ] 수정을 되돌리면 합성 확인이 실패한다. (a) 날짜 검사 함수에 `assert used["기준일"]`을 넣으면 `synthetic_run` 셀이 실패한다. (b) 후보를 정하는 함수가 판정 표를 무시하고 실제 후보(`LightGBMClassifier`·큰 추세만 학습·5거래일)를 돌려주게 바꾸면 `rehearsal_synthetic_run` 셀이 실패한다. 두 실패 출력을 결정 기록에 붙인다. 변이는 저장소 밖 사본에서 하고(개봉 셀 앞까지만 실행), 커밋하지 않는다.
  - [ ] 노트북 15를 처음부터 끝까지 다시 실행한 뒤 `notebooks/results/three_class_selective.json`과 `notebooks/period_openings.jsonl`이 실행 전과 바이트 단위로 같다. 실제 `open_period`는 불리지 않는다(이 Run의 기록이 이미 있다).
- **지켜야 할 것:**
  - 첫 셀(`registration`)은 한 글자도 고치지 않는다. 판정 규칙, 후보, 순서, 문턱, 채점은 바꾸지 않는다. 실제 자료의 출력 수치가 달라지면 안 된다.
  - 실제 리허설을 다시 열지 않는다. 노트북을 실행하기 전에 `notebooks/period_openings.jsonl`이 두 줄이고 둘째 줄의 `run`이 `03-three-class-selective`인지 확인한다. 아니면 실행하지 말고 멈춰서 묻는다. 그 파일을 지우거나 옮기거나 다른 이름으로 바꾸지 않는다.
  - 합성 확인에서 실제 `open_period`를 부르지 않는다. 대역은 인자를 리스트에 담기만 한다.
  - 고치는 범위는 위 수락 기준에 필요한 만큼이다. 새 클래스, 새 모듈, 새 파일, 설정 옵션을 만들지 않는다. 뒤의 셀이 쓰는 이름(`CANDIDATE`, `CLASS_R`, `CONFIG_R` 등)은 그대로 두고 함수의 결과에서 채워도 된다. `coffee/` 아래와 `tests/`는 고치지 않는다(고쳐야 한다고 판단하면 멈추고 묻는다).
  - 노트북은 처음부터 끝까지 다시 실행한 상태(출력 포함)로 커밋한다. 커밋 제목은 Conventional Commits 형식(`fix(notebooks): …`)이다. `Run:`, `Task:` 줄은 메시지의 마지막 단락에 둔다.
- **알아둘 것:** PR 리뷰 원문은 `docs/orca-dev/runs/03-three-class-selective/reviews/pr-22.md`다. `check_dates`와 `three_class_result`는 이미 빈 입력을 처리하고 `synthetic_run` 셀이 둘을 따로 돌린다. 빠진 것은 `save_run` 셀 안의 인라인 `assert`다(합성 확인이 닿지 않는 자리). `rehearsal_setup` 셀은 후보 준비를 전역 이름(`H_R`, `MODEL_R`, `MODE_R`, `CLASS_R`, `CONFIG_R`, `TARGET_R`, `TARGET_DATE_R`, `explore_row`, `CANDIDATE`, `REASON`)으로 하고 `rehearsal_score(table)`가 `MODE_R`, `H_R`, `data_r`를 전역에서 읽는다. `rehearsal_open` 셀은 개봉 뒤 `(opening["candidate"], opening["model"], opening["config"]) == (CANDIDATE, CLASS_R.__name__, CONFIG_R)`를 `assert`한다. 사본 노트북을 다른 폴더에서 실행할 때 nbconvert의 `--ExecutePreprocessor.cwd`는 없는 옵션이다. `nbclient.NotebookClient(nb, resources={"metadata": {"path": "notebooks"}})`를 쓴다(`decisions/2-1.md`). 사본에는 `rehearsal_open` 셀과 그 뒤를 넣지 않는다. `data/sources/`는 이 워크트리에 있다(git에는 없다).
- **검증 명령:** `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/15_three_class_selective.ipynb` (오류 없음), `git status --short notebooks/results notebooks/period_openings.jsonl` (빈 출력), `PY -m pytest` (219 passed, 17 skipped)
- **수정 가능한 파일:** `notebooks/15_three_class_selective.ipynb`, `docs/images/15_three_class_selective.png`(다시 실행해 바이트가 달라질 때만)
- **선행 Task:** 없음
- **분야:** 없음
- **크기:** S

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 채점 함수가 리허설에서 예외를 낸다 | `open_period`는 예외도 개봉으로 기록한다. 이번 Run의 리허설을 잃는다 | 탐색과 같은 함수를 쓰고, 개봉 전에 빈 표·한 클래스뿐인 표·빈 fold로 돌린다(완료 기준 8). 루프 1의 리뷰가 개봉보다 앞선다 |
| `notebooks/period_openings.jsonl`이 지워지거나 Run 2의 줄이 바뀐다 | Run 2의 리허설이 다시 열릴 수 있다 | 루프 1에서는 이 파일이 수정 가능한 파일이 아니다. 검증 명령으로 변경이 없는지 본다 |
| 1-1, 1-2를 계획 리뷰와 나란히 시작한다 | 리뷰가 판정 정의를 바꾸게 하면 다시 고쳐야 한다 | 계산 전 등록(1-3)은 PASS 뒤에만 시작한다. 정의가 바뀌면 새 커밋으로 고친다 |
| 60거래일은 독립 표본이 30개쯤이다 | 판정 불가나 넓은 구간이 많다 | 등록한 대로 판정 불가는 탈락으로 세고, 겹치지 않는 표본 수를 표에 적는다 |

## 구현 중 정한 것

- (2026-12-05, 사용자) 인터뷰의 추천 답으로 확정하고 구현을 시작한다. 과한 구현과 검증 방어를 줄인다. 줄인 항목은 명세의 "사용자 지시로 줄인 것"에 있다.
- (2026-12-05, 계획 리뷰 `reviews/0-plan.md`, FAIL 차단 3건) 반영한 것: ① 완료 기준 8과 등록 문구, Task 1-3의 수락 기준에 "한 클래스뿐인 표"의 모양과 판정별 기대 결과를 적었다. ② 등록 문구에 첫 개봉이 오류로 끝났을 때의 경로(그 실행은 멈추고, 다시 실행하면 기록을 읽어 문장을 남긴다)를 적었다. ③ 루프 2를 윤곽에서 Task 2-1, 2-2(수락 기준과 검증 명령 포함)로 바꿨다. 사소 2건(한 클래스 학습 때 두 분류기의 동작이 다르다는 것, "0.6개"가 기댓값이라는 것)도 문장을 고쳤다. 인터페이스의 시그니처와 정의는 바뀌지 않았다. Task 1-1, 1-2의 지시서는 고치기 전의 계획(커밋 `a18169e`)에서 만든 것이고, 그 두 Task에 걸리는 문장 가운데 바뀐 것은 "두 모델 클래스" 절의 한 클래스 학습 문장 하나다(구현할 것은 그대로 "방어 코드를 두지 않는다").
- (2026-12-05, 계획 재확인 `reviews/0-plan-2.md`, FAIL 차단 1건) 이전 지적 1·3은 해결, 2는 등록 문구는 맞고 Task 2-1의 실행 순서가 두 가지로 읽힌다는 지적이 남았다. Task 2-1에 사전 점검이 어디서 끝나는지(개봉 셀의 바로 앞 셀까지, 사본으로)와 개봉이 오류로 끝났을 때 누가 언제 다시 실행하는지(조율 담당의 답 뒤에 같은 Worker가 같은 Task에서)를 적었다. 리뷰 한도(두 번)를 다 썼으므로 세 번째 계획 리뷰는 받지 않는다. 남은 지적은 루프 2의 Task 2-1에만 걸리므로 Task 1-3은 시작하고, 루프 2는 사용자가 이 처리를 확인한 뒤에 띄운다.
- (2026-12-05, Worker 2의 보고) Task 1-1, 1-2 지시서의 "인터페이스" 절이 비어 있었다. 지시서를 계획에서 뽑는 Coordinator의 스크립트가 코드 블록 안의 `# coffee/…` 주석을 제목으로 읽어 절을 첫 줄에서 잘랐다. 두 Worker는 `plan.md`의 "경계와 인터페이스" 절을 직접 읽어 구현했다. 이미 읽힌 두 지시서는 고쳐 쓰지 않는다. 스크립트를 고쳤고 Task 1-3부터는 고친 스크립트로 만든다.
- (2026-12-05, 루프 1 코드 리뷰 `reviews/1-code.md`, FAIL 차단 3건) ① Task 1-1의 테스트가 변이 둘(`pass_f1`의 기준선 `max`→`min`, 정밀도 차의 5% 분위→95%)을 잡지 못한다(원인: Worker 판단). ② 노트북 15의 연도별 표가 화면 출력에서 2014–2017년 열을 생략한다(원인: Worker 판단. JSON에는 96행이 모두 있다). ③ Task 1-1, 1-2 지시서의 인터페이스 본문이 빠졌다(원인: 지시서. 위의 스크립트 결함). 처리: ①은 Task 1-1의 Worker가 테스트를 더한다. ②는 Task 1-3의 Worker가 표를 모든 열이 보이게 출력한다(계산과 JSON은 바꾸지 않는다). ③은 Coordinator가 두 지시서를 고친 스크립트로 다시 만들어 커밋했다(인터페이스 본문은 지금의 계획에서 글자 그대로). 리뷰어가 구현에서 빠진 계약이 없음을 확인했으므로 Task 1-2의 Worker에게는 다시 보내지 않는다.
- (2026-12-05, 루프 1 재확인 `reviews/1-code-2.md`, PASS) 루프 1을 마쳤다. Task 2-1의 "알아둘 것"에 루프 1이 만든 함수와 탐색 결과를 덧붙였다.
- (2026-12-05, 사용자) 계획 재확인에 남은 차단 지적 1건은 세 번째 계획 리뷰 없이 반영한 것으로 두고 리허설 개봉(루프 2)을 진행한다.
- (2026-12-05, Task 2-1의 Worker의 보고, 루프 2 코드 리뷰 `reviews/2-code.md`의 사소 2) Task 2-1에 적은 사전 점검 명령의 `--ExecutePreprocessor.cwd=notebooks`는 nbconvert 7.17.1에 없는 옵션이다(경고만 내고 무시되어 커널이 사본이 있는 폴더에서 돈다). Coordinator가 확인 없이 적은 것이다. Worker는 `nbclient.NotebookClient(nb, resources={"metadata": {"path": "notebooks"}})`로 사전 점검을 했다(`decisions/2-1.md`. Run 2의 Task 2-1과 같은 방법). 위 Task 2-1의 문장과 이미 읽힌 지시서는 고치지 않는다.
- (2026-12-05, PR #22의 리뷰 `reviews/pr-22.md`, 병합 보류) 모든 fold가 비면 `save_run` 셀의 함수 밖 `assert`에서 멈춘다. 루프 3의 Task 3-1로 고쳤다(`1526897`, `9f7f067`). 회귀 확인을 pytest가 아니라 노트북의 합성 확인 셀에 둔 이유는 "루프 3"의 머리말에 있다. Worker가 `explore_row` 전역을 없애고 `REHEARSAL["explore_passed"]`로 바꾼 것은 받아들였다(쓰는 곳이 한 곳이다). 이 루프는 Reviewer를 부르지 않았다. Coordinator가 확인한 것은 `evidence/loop3.txt`다.
- (2026-12-05, 루프 2 코드 리뷰 `reviews/2-code.md`, PASS, 사소 2건) 사소 1(개발 기록 40번의 제목이 후보 수와 판정 수를 섞어 씀)은 Coordinator가 제목을 고쳤다. 사소 2는 바로 위 항목이다.
