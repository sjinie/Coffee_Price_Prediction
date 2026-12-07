# 계획: 극단치(Tail-event) 피처 (Run 4)

## 설계

### 구성 요소와 책임

| 구성 요소 | 위치 | 책임 |
|---|---|---|
| `TAIL_FEATURES`, `tail_features(frame)` | `coffee/features.py` (새로 더함) | 거래일 축의 표에서 극단치 피처 7개를 만든다. 기존 함수와 운영 경로는 건드리지 않는다 |
| `count_events(positions, gap)` | `coffee/validation.py` (새로 더함) | 켜진 날의 위치에서 서로 떨어진 사건의 수를 센다 |
| `BundlePairModel` | `coffee/models.py` (새로 더함) | 같은 분류기를 기본 묶음과 기본 + 극단치 묶음으로 한 번씩 학습해 두 상승 확률을 한 표로 낸다. `walk_forward`와 `open_period`가 그대로 쓴다 |
| 노트북 16 | `notebooks/16_tail_event_features.ipynb` (새 파일) | 계산 전 등록, 사건, 채점 함수, 탐색, 합성 확인, 가설 판정, 리허설 |

새 모듈은 없다. `binary_verdict`, `call_verdict`, `walk_forward`, `open_period`, `explore_folds`, `evaluate.block_bootstrap_mean_diff`, `dataset.build`는 그대로 쓴다.

### 경계와 인터페이스

```python
# coffee/features.py
TAIL_FEATURES = ["big_move_n20", "drawdown_250", "cot_net_pct_3y", "br_cold_excess_21", "br_cold_since",
                 "br_drought_excess_63", "br_drought_since"]

def tail_features(frame: pd.DataFrame) -> pd.DataFrame:
    """극단치 피처 7개(TAIL_FEATURES의 순서와 이름). frame은 거래일이 한 행인 표이고
    열 ret, log_price, sigma, cot_net_oi, br_tmin7_z_frost, br_rain90_z를 가진다(dataset.build의 결과).
    돌려주는 표의 인덱스는 frame과 같다. 모든 값은 그 행과 그 앞 행의 입력만으로 계산한다."""

# coffee/validation.py
def count_events(positions, gap: int) -> int:
    """켜진 날의 위치(거래일 축에서의 정수 위치)에서 서로 떨어진 사건의 수.
    이웃한 두 위치 사이의 꺼진 날 수(차이 − 1)가 gap 이상이면 다른 사건이다. 빈 입력은 0.
    순서가 섞인 입력은 정렬해서 센다."""

# coffee/models.py
class BundlePairModel:
    """같은 분류기를 features로 한 번, features + extra로 한 번 학습한다."""
    def __init__(self, features, extra, base: str, params: dict | None = None): ...
    def fit(self, data, rows, y): ...          # y는 z_h. 두 분류기 모두 y > 0을 배운다. self를 돌려준다
    def predict(self, data, rows) -> pd.DataFrame: ...  # 열 p_base, p_tail (상승 확률)
```

- `base`는 `BASE_CLASSIFIERS`의 이름 문자열(`"LogisticModel"`, `"LightGBMClassifier"`)이다. `ThreeClassModel`과 같은 이유다(설정을 JSON으로 기록한다).
- 오류: `tail_features`는 필요한 열이 없으면 pandas의 `KeyError`가 그대로 난다. `BundlePairModel`은 `base`가 목록에 없으면 `KeyError`다. 따로 감싸지 않는다.
- 노트북의 fold는 `explore_folds(data, BASIC + TAIL_FEATURES, f"z_{h}", f"target_date_{h}")`로 만든다. 52개가 모두 있는 행만 쓰므로 두 묶음의 학습 행과 평가 행이 같다.

#### 노트북 16의 함수 계약

- **`score(평가 표, 자료, 주기)`.** 탐색, 합성 확인, 리허설이 같은 함수를 부른다. 평가 표는 `walk_forward`의 결과이고, 사건의 켜짐은 자료에서 평가 표의 인덱스(기준일)로 찾는다. 돌려주는 값은 JSON으로 쓸 수 있는 dict다(`open_period`가 기록에 그대로 쓴다. 결측은 `None`).
  - **평가 행이 0개인 표.** fold가 없으면 `walk_forward`는 열이 `y, pred, year, train_up_rate`뿐인 빈 표를 돌려준다(`p_base`, `p_tail` 열이 없다). `score`는 행 수를 먼저 보고, 0이면 확률 열을 읽지 않고 두 후보의 판정 A를 판정 불가, 사건 5개의 사건 수를 0, 판정 E를 판정 불가, 묶음 비교를 값 없음으로 돌려준다.
- **`check_folds(folds, y)`.** 탐색 함수가 `walk_forward`를 부르기 전에 부른다. 어느 fold든 학습 행의 `y > 0`이 한 클래스뿐이면 `AssertionError`로 멈춘다(`LogisticModel`은 한 클래스로 학습하지 못한다. 방어 코드를 넣어 넘어가지 않고 멈춘다). fold가 없으면 그냥 지난다.
- **`check_rehearsal_train(자료, 피처, 주기)`.** `open_rehearsal`이 `open_period`를 부르기 전에 부른다. 리허설 첫 fold(평가 연도 2020)의 학습 행, 곧 기준일이 `coffee.config.TRAIN_START` 이후이고 목표일이 2019-12-31 이하이며 피처 52개와 `z_h`에 결측이 없는 행의 `z_h > 0`이 한 클래스뿐이면 `AssertionError`로 멈춘다(개봉 기록을 쓰기 전이다). 그런 행이 하나도 없으면 그냥 지난다(그때는 `open_period` 안에서 fold가 생기지 않는다). 이 검사는 목표일이 2019-12-31 이하인 타깃만 읽는다. 평가 연도 2021의 학습 행은 이 행들을 포함하므로 따로 보지 않는다. 탐색의 `check_folds`를 지났다고 리허설이 보장되지는 않는다(탐색에 fold가 없어도 리허설에는 있을 수 있다. 계획 리뷰의 재확인이 재현했다).
- **`open_rehearsal(쌍, 자료, 기록 경로, score=score)`.** 기록(`기록 경로`)에 이 Run의 리허설 줄이 없을 때만 `check_rehearsal_train`을 지난 뒤 `open_period("rehearsal", RUN, …, log_path=기록 경로)`를 한 번 부른다. `open_period`가 예외를 올리면(그때 `open_period`는 이미 오류 줄을 기록했다) `Exception`을 잡아 넘어가고(`check_rehearsal_train`의 `AssertionError`는 `open_period` 밖이라 잡지 않는다), 어느 경우든 기록을 다시 읽어 이 Run의 줄을 돌려준다. 실제 실행은 `coffee.validation.OPENINGS`를, 합성 확인은 임시 파일 경로를 넘긴다. 합성 확인도 대역이 아니라 실제 `open_period`를 부른다.
- **`rehearsal_result(기록의 줄, 탐색 판정)`.** 기록의 줄에서 결과와 문장을 만든다. `error`가 있으면 결과 없이 "리허설 결과가 없다"와 오류 이름을 낸다. 날짜 검사(평가 기준일·목표일이 2020-01-01–2021-12-31)는 이 함수 안에 있다.
- **저장 함수 둘(탐색 결과, 리허설 결과).** 저장할 함수를 인자로 받는다. 실제 실행은 `common.save_result`, 합성 확인은 받은 값을 담아 두기만 하는 대역을 넘긴다.
- **`synthetic_run()`.** 합성 확인 전체를 부르는 함수 하나. `assert`가 있는 함수와 저장·개봉을 부르는 함수는 모두 여기서 닿아야 한다(`nb_check.py`가 본다).

#### 극단치 피처의 정의

`t`는 행(거래일), 창은 모두 그 행을 포함해 뒤로 센 거래일 수다.

| 피처 | 정의 | 결측 |
|---|---|---|
| `big_move_n20` | `big_t = 1`(`\|ret_t\| > 2·sigma_{t−1}`일 때) 또는 `0`. 최근 20행의 `big` 합 | 먼저 `sigma_{t−1}`을 본다. 결측이면 `ret_t`와 상관없이 `big_t`가 결측이다. `sigma_{t−1}`이 있고 `ret_t`가 결측이면 `big_t = 0`. 창 20행이 다 차지 않았거나 창에 `big`의 결측이 있으면 결측 |
| `drawdown_250` | `log_price_t − max(log_price_{t−249 … t})`. 0 이하 | 창 250행이 다 차지 않았거나 결측이 있으면 결측 |
| `cot_net_pct_3y` | 직전 756행(`t` 제외)의 `cot_net_oi` 가운데 결측이 아닌 값 중 `cot_net_oi_t`보다 작은 값의 비율(0–1) | `cot_net_oi_t`가 결측이거나 직전 756행의 결측이 아닌 값이 504개보다 적으면 결측 |
| `br_cold_excess_21` | 최근 21행의 `max(0, −2 − br_tmin7_z_frost)` 합 | 창 21행이 다 차지 않았거나 창에 `br_tmin7_z_frost`의 결측이 있으면 결측(부분합을 내지 않는다) |
| `br_cold_since` | `br_tmin7_z_frost ≤ −2`였던 가장 최근 행(`t` 포함)부터 지난 행 수. 그 행 자신은 0. 250에서 자른다 | 아직 그런 행이 없으면 250. `br_tmin7_z_frost`의 첫 유효값보다 앞의 행은 결측. 그 뒤의 결측 행은 꺼진 날로 보고 수를 이어 센다 |
| `br_drought_excess_63` | 최근 63행의 `max(0, −1.5 − br_rain90_z)` 합 | 창 63행이 다 차지 않았거나 창에 `br_rain90_z`의 결측이 있으면 결측(부분합을 내지 않는다) |
| `br_drought_since` | `br_rain90_z ≤ −1.5`였던 가장 최근 행부터 지난 행 수. `br_cold_since`와 같은 규칙 | `br_cold_since`와 같다 |

기준값(2, 20, 250, 756, 504, −2, 21, −1.5, 63, 자르는 값 250)은 `coffee/features.py`의 모듈 상수로 한 곳에 둔다.

### 데이터 흐름

```text
원자료(관측일 ≤ 끝날로 자름) → dataset.build(sources, horizons=(5, 20, 60)) → frame
frame.join(tail_features(frame)) → data                       (열: 기존 + TAIL_FEATURES)
사건 표: data의 극단치 피처에 고정 기준값을 댄 bool 열 5개     (노트북의 함수)
주기 h, 모델 m마다:
  folds = explore_folds(data, BASIC + TAIL_FEATURES, z_h, target_date_h)
  table = walk_forward(data, folds, BundlePairModel, {features: BASIC, extra: TAIL_FEATURES, base: m, params}, z_h)
  score(table, data, h) → 판정 A 둘(p_base, p_tail), 묶음 비교, 사건 5개의 사건 수·판정 E·사건 행의 묶음 비교
리허설: open_period("rehearsal", RUN, …, BundlePairModel, 같은 config, score=lambda table: score(table, data_r, h))
```

### 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 극단치 피처를 `build`의 결과(거래일 축)에서 계산한다 | 입력 열이 이미 시점 규칙(공개 지연, as-of)을 거친 값이라 뒤로만 보는 창이면 미래 정보가 섞이지 않는다. 운영 경로의 `climate_summary`를 건드리지 않는다 | 달력일 축의 `climate_summary` 안에 인자를 더해 계산(운영 함수에 분기가 생긴다) |
| `tail_features`를 `build` 안에서 부르지 않고 노트북이 붙인다 | `tests/test_dataset.py`의 `test_build_output_without_horizons_is_unchanged_by_this_run`이 `build`의 열 목록을 고정한다. 노트북 10–15의 입력도 그대로 남는다 | `build`에 열을 더하고 회귀 테스트의 기대값을 고친다 |
| 두 묶음을 `BundlePairModel` 하나로 학습한다 | 한 번의 `walk_forward`가 같은 행의 두 예측을 준다. `open_period`는 Run마다 한 번이라 리허설에서 두 묶음을 비교하려면 한 모델 클래스여야 한다. 탐색과 리허설의 채점 함수가 하나가 된다 | 묶음마다 `walk_forward`를 따로 부르고 리허설은 극단치 묶음만 연다(리허설에서 묶음 비교를 못 한다) |
| 사건 조건부 판정은 `call_verdict`를 그대로 쓴다 | "사건이 켜진 행은 모델의 방향, 꺼진 행은 예측을 내지 않음"으로 넘기면 된다. 새 판정 함수가 필요 없다 | 사건 행만 잘라 `binary_verdict`에 넣기(블록 bootstrap이 끊긴 행을 이어 붙인다) |
| 사건 수가 10 미만이면 판정 불가 | 블록 bootstrap은 독립인 덩어리가 몇 개뿐이면 구간을 믿기 어렵다. 수는 결과를 보기 전에 고정했다(인터뷰 Q3) | 켜진 행 수로만 판단(`call_verdict`의 30행 기준. 한 사건이 100일 이어져도 통과한다) |
| X2는 사건이 켜진 평가 행만 시간 순서로 모아 `block_bootstrap_mean_diff(block=h)`에 넣는다 | 사용자가 승인한 Q4가 "사건이 켜진 행"의 구간이다. 추정하는 값이 사건 행의 평균 그대로라 읽기 쉽다. 한계: 떨어진 두 사건의 끝과 처음이 한 블록에 들어갈 수 있다(사건 수가 10 이상인 칸에만 구간을 낸다) | 손실 차에 켜짐 0/1을 곱해 모든 평가 행에서 재기(시간 순서는 지키지만 분모가 모든 평가 행이라 다른 평균의 구간이 된다. 계획 리뷰의 재확인이 Q4와 다르다고 짚었다) |
| 학습 행이 한 클래스뿐인 fold가 있으면 멈춘다 | 기존 분류기에 방어 코드를 넣지 않는다(Run 3과 같다). 조용히 넘어가면 후보마다 평가 행이 달라진다 | fold를 건너뛰기, 모델에 한 클래스 분기 넣기 |
| 개봉 함수가 `open_period`의 예외를 잡고 기록을 읽는다 | 예외가 나도 기록에는 오류 줄이 남고 다시 열 수 없다. 첫 실행에서 "리허설 결과가 없다"를 저장까지 하려면 그 줄을 읽어 이어 가야 한다. 합성 확인이 임시 기록 경로로 같은 길을 지난다 | 예외를 잡지 않고 멈춘 뒤 다시 실행(Run 3. 첫 실행은 결과를 저장하지 못한다) |
| 사건의 기준값은 노트북의 함수 한 곳에 둔다 | 사건은 피처에 고정값을 댄 비교 다섯 줄이고 판정에만 쓴다. Run 3의 문턱(0.6 / 0.4)과 같은 자리다 | `coffee/`에 사건 모듈을 만든다 |

### [Hard] 형태 비교

- **형태 A (고름).** 순수 함수 `tail_features(frame)`가 `build`의 결과에서 7개 열을 만든다. 묶음 비교는 `BundlePairModel` 하나.
- **형태 B.** `climate_summary(…, tail=True)`와 `candidate_features`, `_price_features`에 각각 열을 더하고 `build`가 모두 싣는다. 묶음 비교는 `walk_forward` 두 번.
- 고른 이유: A는 상태(극단치의 기준값)의 주인이 한 곳이고, 호출하는 쪽은 `data.join(tail_features(data))` 한 줄만 안다. B는 운영 경로의 세 함수에 분기가 생기고 `build`의 회귀 테스트를 고쳐야 하며, 리허설에서 두 묶음을 같은 개봉으로 비교할 수 없다.

## 계산 전 등록

노트북 16의 첫 셀(markdown)에 아래 구분선 사이의 글을 글자 그대로 옮긴다.

<!-- 등록 시작 -->
# 16. 극단치(Tail-event) 피처

**질문.** 극단치 피처 7개를 기본 묶음에 더하면 방향 예측이 나아지는가. 드문 사건이 켜진 날에만 방향을 예측하면 기준선을 이기는가.

**출발점.** Run 2(2분류 후보 24개)와 Run 3(3분류·선택적 예측의 판정 24개)은 탐색 구간에서 통과가 0이었다. 그 판정들은 모든 평가 행의 평균이라 드문 사건의 신호는 보이지 않는다.

**자료.** 원자료를 2019-12-31 이하로 자른 뒤 만든 연구용 데이터셋(`coffee.dataset.build`)에 `coffee.features.tail_features`의 열을 붙인 표. 타깃은 `z_h > 0`(상승 여부), 예측 주기는 5·20·60거래일이다. 평가는 `coffee.validation.explore_folds`의 탐색 구간(평가 연도 2012–2019, 해마다 그 전해까지로 다시 학습)이다.

**극단치 피처 7개(`coffee.features.TAIL_FEATURES`).** 모두 거래일 축에서 그날과 그 앞의 값만으로 계산한다. 기준값은 아래 값으로 고정하고 바꿔 보지 않는다.

| 피처 | 정의 |
|---|---|
| `big_move_n20` | 최근 20거래일 가운데 보정 일간 수익률의 크기가 전날 σ(`sigma`)의 2배를 넘은 날 수 |
| `drawdown_250` | 보정 로그 가격에서 최근 250거래일(그날 포함) 최고값을 뺀 값. 0 이하 |
| `cot_net_pct_3y` | 직전 756거래일(그날 제외, 값 504개 이상)의 `cot_net_oi` 가운데 그날 값보다 작은 값의 비율 |
| `br_cold_excess_21` | 최근 21거래일의 `max(0, −2 − br_tmin7_z_frost)` 합(서리철 한파의 강도) |
| `br_cold_since` | `br_tmin7_z_frost ≤ −2`였던 가장 최근 거래일부터 지난 거래일 수(250에서 자른다) |
| `br_drought_excess_63` | 최근 63거래일의 `max(0, −1.5 − br_rain90_z)` 합(가뭄의 강도) |
| `br_drought_since` | `br_rain90_z ≤ −1.5`였던 가장 최근 거래일부터 지난 거래일 수(250에서 자른다) |

기본 묶음에 이미 있는 극단치 성격의 기후 피처(`br_cold_days30`, `br_drought_days90`, `br_tmin7_z_frost`, `br_rain30_z_flowering`, `co_wet_days90`)와 같은 것은 만들지 않았다. 새 기후 피처는 같은 기준(z −2, z −1.5)을 넘은 정도와 마지막으로 넘은 뒤 지난 시간이다.

**묶음 둘.** 기본 묶음(노트북 12의 결과 `feature_stationarity.json`에서 처리 방침이 "유지" 또는 "그대로 둠"인 피처 가운데 후보 소스 피처 `coffee.features.CANDIDATE_FEATURES`를 뺀 45개. Run 2·3의 기본 묶음과 같다)과 기본 + 극단치 묶음(52개). 두 묶음은 52개 피처가 모두 있는 행으로 만든 같은 fold에서 학습하고 같은 평가 행에서 평가한다(`coffee.models.BundlePairModel`).

**후보 12개.** 모델 2 × 예측 주기 3 × 묶음 2. 설정은 아래로 고정하고 탐색하지 않는다.

- 모델: `LogisticModel`(C=0.1), `LightGBMClassifier`(기본값: 나무 200개, 학습률 0.03, 잎 7개, 잎의 최소 표본 80, seed 42).
- 예측 주기: 5·20·60거래일.
- 같은 모델·같은 주기의 기본 묶음 후보와 기본 + 극단치 묶음 후보를 "쌍"이라 부른다. 쌍은 6개다.

**사건 5개.** 극단치 피처에 고정 기준값을 댄 것이다. 타깃을 보지 않고 탐색 구간에서 미리 세어 본 수는 `docs/orca-dev/runs/04-tail-event-features/research/00-event-count.txt`에 있다(그때의 E5·E6은 창을 조금 다르게 센 근삿값이다).

| 사건 | 켜지는 조건 |
|---|---|
| E1 큰 움직임의 몰림 | `big_move_n20 ≥ 3` |
| E3 투기 순매수 극단 | `cot_net_pct_3y ≥ 0.95` |
| E4 투기 순매도 극단 | `cot_net_pct_3y ≤ 0.05` |
| E5 브라질 서리철 한파 | `br_cold_since ≤ 20` |
| E6 브라질 가뭄 | `br_drought_since ≤ 62` |

E2(250거래일 고점 대비 −20% 이하)는 미리 세어 보니 탐색 구간의 77%에서 켜져 있어 사건에서 뺐다. `drawdown_250`은 피처로만 쓴다. 번호는 세어 본 기록과 맞추려고 그대로 둔다.

**사건 수.** 며칠이 아니라 서로 떨어진 사건의 수다. `coffee.validation.count_events(켜진 평가 행의 거래일 축 위치, gap=h)`로 센다. 켜진 두 평가 행 사이의 거래일(평가 행이 아닌 날도 센다)이 h일 이상 꺼져 있으면 다른 사건이고, 그보다 가까우면 같은 사건이다. 기준일이 h거래일보다 가까운 두 행은 타깃의 창이 겹쳐 독립인 관측이 아니기 때문이다. 사건 수는 사건과 주기마다 하나이고 같은 주기의 두 모델에서 같다.

**판정.** 판정 불가(`undetermined`)는 탈락으로 센다. 판정은 합치지 않는다.

- **판정 A(확률과 분류, 모든 평가 행).** 후보 12개 모두에 `coffee.validation.binary_verdict(z_h > 0, 상승 확률, 그 fold 학습 구간의 상승 비율, block=h)`. 세 조건(AUC의 블록 bootstrap 5% 분위 > 0.5, macro-F1 > 세 기준선, Brier < 기본 비율 기준선)을 모두 만족하면 통과다.
- **판정 E(사건 조건부 방향 예측).** 기본 + 극단치 묶음 후보 6개 × 사건 5개 = 30칸. 사건 수가 10보다 적으면 그 칸은 판정 불가다(`call_verdict`의 값은 표에 적되 판정에 쓰지 않는다). 10 이상이면 `coffee.validation.call_verdict(라벨, 방향 예측, block=h)`의 결과를 그대로 따른다(그 함수의 판정 불가 조건도 그대로다). 라벨은 `z_h`의 부호(양수 1, 음수 −1, 0은 0)이고, 방향 예측은 사건이 켜진 평가 행에서는 모델의 방향(상승 확률 ≥ 0.5이면 1, 아니면 −1), 꺼진 행에서는 0(예측을 내지 않음)이다. 기본 묶음 후보에는 판정 E를 내지 않는다.

**먼저 적어 두는 경우.**

- 통과 0개: 아래 가설의 "0개" 줄을 따른다. 리허설에 올릴 쌍의 표기는 AUC 5% 분위에 값이 있는 쌍이 하나라도 있으면 "통과하지 못한 최선 후보"이고, 6쌍 모두 판정 불가라 값이 없으면 "판정 불가인 후보 가운데 순서로 고른 후보"다(아래 "리허설에 올릴 쌍").
- 전원 판정 불가: 판정 A가 12개 모두 판정 불가이면 X0은 기각이다. 사건 수가 10 이상인 (사건, 주기)가 하나도 없으면 X2와 X3은 기각이 아니라 "판정 불가"다.
- 동률: 후보의 순서는 아래 "후보의 순서"의 뒤 기준으로 가린다. 마지막 기준(모델)까지 가면 동률이 남지 않는다.
- 값이 없는 경우: 판정 불가라 5% 분위가 없는 후보는 순서에서 값이 있는 후보 뒤에 둔다. 묶음 비교의 구간을 계산할 수 없는 쌍은 "위 끝이 0보다 작은 쌍"으로 세지 않는다.
- 평가 행 0개: 판정 A와 판정 E 모두 판정 불가, 사건 수 0, 묶음 비교는 계산하지 않는다.
- 학습 행이 한 클래스뿐인 fold: 탐색에서 어느 후보든 학습 행의 `z_h > 0`이 한쪽뿐인 fold가 있으면 계산을 멈추고 결과를 내지 않는다. 리허설은 열기 전에 첫 fold(평가 연도 2020)의 학습 행(목표일이 2019-12-31 이하인 행)을 같은 방법으로 보고, 한쪽뿐이면 열지 않고 멈춘다(개봉 기록을 쓰지 않는다). 학습 행이 없어 fold가 생기지 않는 경우는 멈추지 않는다(평가 행 0개의 규칙을 따른다). 멈춘 경우의 규칙은 새 셀에 따로 적는다(이 셀은 고치지 않는다).
- 사건 0번: 사건 수 0이므로 판정 E는 판정 불가다. 그 사건의 사건 행 묶음 비교는 계산하지 않고 값 없음으로 적는다.
- 사건 1–9번: 판정 E는 판정 불가다. X2의 구간은 계산하지 않고, 사건이 켜진 행만의 Brier 평균 차(구간 없음)와 `call_verdict`의 값만 표에 적는다.
- 판정마다 기대 결과가 다른 입력: 모든 평가 행이 상승뿐이면(한 클래스) 판정 A는 판정 불가다. 판정 E는 사건 수가 10 이상이면 `call_verdict`의 조건을 그대로 따른다. 예를 들어 그 표에서 모든 행의 상승 확률이 0.8이고(모든 켜진 행에 상승을 예측한다) 사건이 10번 이상 켜지고 켜진 행이 `max(30, 2h)`개 이상이면 판정 E는 계산되고 탈락이다(상승 정밀도와 상승 비율이 같아 차이가 0이다). 같은 표에서 상승 확률이 0.4이면 상승 예측이 없어 `call_verdict`가 판정 불가를 낸다. 사건이 9번이면 확률과 상관없이 판정 E는 판정 불가다.

**가설.**

| 가설 | 검증 방법 | 판정 규칙 |
|---|---|---|
| X0. 극단치 피처를 더한 후보가 기준선을 이긴다 | 기본 + 극단치 묶음 후보 6개의 판정 A | 통과가 2개 이상이면 지지, 1개면 "우연과 구별할 수 없음", 0개면 기각 |
| X1. 극단치 피처를 더하면 모든 평가 행에서 확률이 나아진다 | 6쌍. 행별 Brier 손실 (상승 확률 − 1[`z_h > 0`])²의 평균 차(기본 + 극단치 − 기본)를 `coffee.evaluate.block_bootstrap_mean_diff(block=h)`로 계산한다 | 95% 구간의 위 끝이 0보다 작은 쌍이 2개 이상이면 지지, 아니면 기각 |
| X2. 극단치 피처를 더하면 사건이 켜진 행에서 확률이 나아진다 | 사건 수가 10 이상인 (사건, 주기)마다 두 모델. 그 사건이 켜진 평가 행만 시간 순서로 모아, 행별 Brier 손실의 평균 차(기본 + 극단치 − 기본)를 같은 함수(`block=h`)로 계산한다. 떨어진 두 사건의 행이 한 블록에 들어갈 수 있다는 한계가 있다 | 위 끝이 0보다 작은 것을 (사건, 주기)로 묶은 수(두 모델이 모두 그래도 1로 센다)가 2 이상이면 지지, 1이면 "우연과 구별할 수 없음", 0이면 기각. 사건 수가 10 이상인 (사건, 주기)가 없으면 "판정 불가" |
| X3. 사건이 켜진 날의 방향 예측이 기준선을 이긴다 | 판정 E 30칸 | 통과한 칸을 (사건, 주기)로 묶은 수(두 모델이 모두 통과해도 1로 센다)가 2 이상이면 지지, 1이면 "우연과 구별할 수 없음", 0이면 기각. 사건 수가 10 이상인 (사건, 주기)가 없으면 "판정 불가" |

**다중 비교.** 후보 12개, 판정 A 12개, 판정 E 30칸을 시험한다. 미리 세어 본 수로는 판정 E 가운데 사건 수가 10 이상일 것은 E1의 세 주기와 E4의 5·20거래일(모델 둘씩 10칸쯤)이고 나머지는 판정 불가일 것으로 본다. 조건 하나의 우연 통과율이 5%이므로 예측력이 없을 때 판정 E가 우연히 통과하는 수의 기댓값은 많아야 0.5칸쯤이다(기댓값이지 상한이 아니다). 결과에 시험한 후보의 수, 판정의 수, 사건 수가 10 이상인 칸의 수, 판정별 통과 수를 적는다.

**판정 없이 표에만 적는 것.** ① 사건과 주기마다 켜진 평가 행 수, 사건 수, 켜진 행의 상승 비율, 켜진 행에서 낸 상승 예측과 하락 예측의 수와 맞은 수(판정 불가인 칸도 적는다). ② 사건 수가 1–9인 (쌍, 사건)의 사건이 켜진 행만의 Brier 평균 차(구간 없음. 사건이 0번이면 값 없음). ③ 후보마다 평가 연도별 평가 행 수와 AUC(그해에 클래스가 하나뿐이면 값 없음). ④ 주기마다 겹치지 않는 표본 수(평가 행 수 ÷ h).

**후보의 순서.** 쌍을 하나 골라야 할 때는 이 순서를 쓴다. 기본 + 극단치 묶음 후보가 판정 A를 통과한 쌍이 앞, 같으면 그 후보의 AUC 5% 분위가 큰 쪽(값이 없는 판정 불가 후보는 맨 뒤), 같으면 주기가 짧은 쪽, 같으면 `LogisticModel`.

**리허설에 올릴 쌍(하나).** 6쌍 가운데 위 순서로 첫째인 쌍이다. 그 쌍의 기본 + 극단치 묶음 후보가 판정 A를 통과했으면 "통과한 후보", 통과하지 못했고 AUC 5% 분위에 값이 있으면 "통과하지 못한 최선 후보", 6쌍이 모두 판정 불가라 값이 없으면 "판정 불가인 후보 가운데 순서로 고른 후보"(주기 5일, `LogisticModel`)라고 적는다. 어느 경우든 리허설 구간(2020–2021)은 이 쌍 하나로 `coffee.validation.open_period`를 한 번만 부르고, 탐색과 같은 채점 함수로 채점한다. 결과는 기본 + 극단치 묶음 후보의 판정 A를 기준으로 아래 표의 문장으로 적고(판정 불가는 탈락으로 읽는다), 묶음 비교(모든 평가 행)의 차이와 구간을 함께 적는다. 사건 조건부 수치는 같은 규칙으로 계산해 적되 결론에 쓰지 않는다(2년에는 사건이 10번에 못 미칠 것으로 본다). 결과가 어느 쪽이든 후보를 바꿔 다시 열지 않는다. 개봉이 오류로 끝나 결과가 없으면 다시 열지 않고 "리허설 결과가 없다"와 기록에 남은 오류의 이름을 적는다(개봉 함수가 그 예외를 받아 기록을 읽고 이어 가므로 첫 실행에서 이 문장이 저장된다).

| 탐색 구간 | 리허설 구간 | 적는 문장 |
|---|---|---|
| 통과 | 통과 | 탐색의 결과가 이미 본 구간에서 같은 방향이었다 |
| 통과 | 탈락 | 탐색의 결과는 그 구간에 맞춰진 것일 수 있다 |
| 탈락 | 탈락 | 기준선을 이기지 못한다는 결과가 리허설 구간에서도 같다 |
| 탈락 | 통과 | 두 구간의 결과가 엇갈린다. 세 번째 보는 2년짜리 구간 하나의 통과만으로는 기준선을 이긴다고 보지 않는다 |

**리허설 구간은 세 번째 보는 구간이다.** Run 2와 Run 3이 이 구간을 한 번씩 열었고 둘 다 탈락을 봤다. 2021년 7월 브라질 서리가 이 구간에 있고, 서리 피처(`br_cold_excess_21`, `br_cold_since`)와 사건 E5는 그 일을 아는 상태에서 고른 것이다. 그래서 이번 리허설은 독립 검증이 아니라 탐색과 같은 방향인지 보는 확인이다.

**이 실험이 하지 않는 것.** 기준값과 창 길이의 탐색, 설정 탐색, 확률 보정, 피처 선택. 여기서 탈락한 것은 "이 설정으로는 못 이겼다"이지 "예측할 수 없다"가 아니다. 사건 수가 모자라 판정 불가인 것은 "8년으로는 판정할 수 없다"이지 "신호가 없다"가 아니다.
<!-- 등록 끝 -->

## 루프 계획

계획한 루프 수: 2

기준선: `PY -m pytest`는 Run 전에 219 passed, 17 skipped(수집 236)다. `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.

### 루프 1

Task 1-1과 1-2는 나란히 돈다(파일이 겹치지 않는다). 1-3은 둘이 끝난 뒤, 그리고 계획 리뷰가 PASS한 뒤에 시작한다.

#### Task 1-1: 극단치 피처 함수

- **담당:** Worker 1 (claude-opus-5-5)
- **설명:** `coffee/features.py`에 `TAIL_FEATURES`와 `tail_features(frame)`를 더한다. 기존 줄은 지우거나 고치지 않는다. 테스트를 먼저 쓴다.
- **맡은 완료 기준:**
  - 1. `coffee.features`에 `TAIL_FEATURES`(이름 7개)와 `tail_features(frame)`가 있고 테스트가 다음을 확인한다. (a) 일곱 피처가 `plan.md`의 "극단치 피처의 정의"대로 계산된다(손으로 계산한 작은 입력). (b) 어느 행의 값도 그 뒤 행의 입력을 바꿔서는 달라지지 않는다. (c) 입력이 결측일 때의 값이 정의와 같다. (확인: `PY -m pytest tests/test_tail_features.py`)
- **수락 기준:**
  - [ ] 완료 기준 1의 (a)(b)(c)를 확인하는 테스트가 `tests/test_tail_features.py`에 있고 통과한다. 피처마다 기준값의 경계(예: 정확히 2σ, 정확히 −2)를 넣은 사례가 하나 이상 있다.
  - [ ] `git diff --numstat main -- coffee/features.py`의 지운 줄 수가 0이고 `PY -m pytest tests/test_dataset.py tests/test_features.py`가 Task 전과 같이 통과한다.
  - [ ] 실제 자료로 `build(sources)`에 `tail_features`를 붙였을 때 2012–2019의 `big_move_n20 ≥ 3`인 날 수가 225, `cot_net_pct_3y ≥ 0.95`인 날 수가 139, `≤ 0.05`인 날 수가 433이다(Coordinator가 미리 센 수. 다르면 고치지 말고 차이를 보고한다).
- **검증 명령:**
  - `PY -m pytest tests/test_tail_features.py tests/test_dataset.py tests/test_features.py`
  - `git diff --numstat main -- coffee/features.py`
  - `PY docs/orca-dev/runs/04-tail-event-features/evidence/tail_counts.py` (타깃 열을 읽지 않는다. 첫 세 줄이 225, 139, 433)
- **수정 가능한 파일:**
  - `coffee/features.py`
  - `tests/test_tail_features.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-2: 사건 수 세기와 묶음 쌍 모델

- **담당:** Worker 2 (claude-opus-5-5)
- **설명:** `coffee/validation.py`에 `count_events`를, `coffee/models.py`에 `BundlePairModel`을 더한다. 기존 함수와 클래스는 고치지 않는다. 테스트를 먼저 쓴다.
- **맡은 완료 기준:**
  - 2. `coffee.validation.count_events(positions, gap)`가 있고 테스트가 다음을 확인한다. (a) 빈 입력은 0이다. (b) 켜진 위치 사이에 꺼진 날이 `gap`개보다 적으면 한 사건으로, `gap`개 이상이면 다른 사건으로 센다. (확인: `PY -m pytest tests/test_validation.py`)
  - 3. `coffee.models.BundlePairModel`이 있고 테스트가 다음을 확인한다. (a) `predict`가 돌려주는 표의 `p_base`는 같은 분류기를 `features`만으로 학습한 예측과 같고 `p_tail`은 `features + extra`로 학습한 예측과 같다. (b) `walk_forward`에 그대로 넘길 수 있고 평가 표에 `p_base`, `p_tail` 열이 있다. (확인: `PY -m pytest tests/test_models.py tests/test_validation.py`)
- **수락 기준:**
  - [ ] 완료 기준 2의 (a)(b)를 확인하는 테스트가 있고, 꺼진 날이 정확히 `gap − 1`개인 사례(한 사건)와 정확히 `gap`개인 사례(두 사건)가 둘 다 있다.
  - [ ] 완료 기준 3의 (a)(b)를 확인하는 테스트가 있고, `BASE_CLASSIFIERS`의 두 분류기 모두로 확인한다.
  - [ ] `git diff --numstat main -- coffee/models.py coffee/validation.py`의 지운 줄 수가 0이다.
- **검증 명령:**
  - `PY -m pytest tests/test_models.py tests/test_validation.py`
  - `git diff --numstat main -- coffee/models.py coffee/validation.py`
- **수정 가능한 파일:**
  - `coffee/models.py`
  - `coffee/validation.py`
  - `tests/test_models.py`
  - `tests/test_validation.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-3: 노트북 16의 계산 전 등록과 탐색 구간의 판정

- **담당:** Worker 1 (claude-opus-5-5, 1-1을 마친 뒤)
- **설명:** 노트북 16을 만든다. 첫 커밋은 "계산 전 등록"의 글만 담은 첫 셀 하나다. 그다음 자료, 사건, 채점 함수, 탐색 함수, 가설과 후보 고르기, 결과 저장 함수, 합성 확인을 더하고 탐색 구간의 결과를 낸다. 리허설 구간은 열지 않는다.
- **맡은 완료 기준:**
  - 4. 노트북 16의 첫 셀에 가설, 후보, 극단치의 기준값, 사건, 판정 규칙이 `plan.md`의 "계산 전 등록"과 글자 그대로 적혀 있고, 그 셀만 담은 커밋이 결과를 담은 커밋보다 앞선다. (확인: `git log --oneline -- notebooks/16_*.ipynb`, 첫 셀과 `plan.md`의 대조)
  - 5. 노트북 16의 결과에 후보 12개의 판정 A(`binary_verdict`), 기본 + 극단치 후보 6개 × 사건 5개의 판정 E 30칸(사건 수, 켜진 평가 행 수, 판정 불가 여부, `call_verdict`의 값), 묶음 비교 6쌍의 Brier 차와 95% 구간(모든 평가 행), 사건 수가 10 이상인 (쌍, 사건)마다 사건이 켜진 평가 행만의 Brier 평균 차와 95% 구간, 사건 수가 1–9인 (쌍, 사건)마다 사건이 켜진 행만의 Brier 평균 차(구간 없음)가 표로 있다. 시험한 후보의 수(12), 판정 A의 수(12), 판정 E의 수(30)와 그 가운데 사건 수가 10 이상인 수, 판정별 통과 수, 가설 X0·X1·X2·X3의 판정, 리허설에 올릴 후보가 계산 결과에서 출력되고 `notebooks/results/tail_event_features.json`에 있다. (확인: 노트북 실행 결과, JSON)
  - 6. 노트북 16의 탐색 부분은 2019-12-31 이하로 자른 원자료로 만든 데이터셋만 쓴다. 입력 관측일의 최댓값과 학습·평가에 쓴 행의 기준일·목표일 최댓값이 출력돼 있고 모두 2019-12-31 이하다. (확인: 노트북의 자료 범위 출력과 검사 함수)
  - 7. 노트북 16의 `assert`, `save_result` 호출, `open_period` 호출은 모두 함수 본문 안에 있고, 그 함수들은 합성 확인이 부른다. 셀의 최상위에는 `assert`, `if`, `for`, `while`, `try`가 없다. (확인: `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`가 `OK`를 출력하고 종료 코드 0. 이 스크립트는 함수의 기본 인자·데코레이터·어노테이션을 함수 밖으로 보고, `assert`·저장·개봉이 있는 함수가 `synthetic_run`에서 호출(또는 호출의 인자로 넘김)로 닿는지도 본다. 실제로 불렸는지는 완료 기준 8의 합성 확인이 임시 기록의 줄 수로 확인한다)
  - 8. (이 Task는 (a)–(d)와, (e) 가운데 결과 저장 함수(저장 대역)까지를 맡는다. (e)의 리허설 후보부터와 (f)는 Task 2-1이 맡는다.) 노트북 16의 합성 확인이 실제 `open_period` 호출보다 앞에 있고, 실제 자료가 지나는 것과 같은 함수를 아래 합성 입력으로 돌려 모두 예외 없이 끝난다. (a) 평가 행이 0개인 표: 판정 A와 판정 E가 모두 판정 불가다. (b) 한 클래스뿐인 표(모든 행의 `z_h`가 `2·√h`, 두 확률이 모두 0.8)에서 사건이 10번 이상 켜지고 켜진 행이 `max(30, 2h)`개 이상이면: 판정 A는 판정 불가, 판정 E는 계산되고 탈락이다. (c) 같은 표에서 사건이 9번만 켜지면: 판정 E는 판정 불가다. (d) 사건이 한 번도 켜지지 않는 표: 사건 수 0, 판정 E는 판정 불가다. (e) fold가 없는 자료(피처 하나가 모두 결측): 탐색 함수부터 가설, 후보 고르기, 결과 저장 함수(저장 대역), 리허설 후보, 개봉 함수(기록 경로를 임시 파일로 준 실제 `open_period`), 리허설 결과 함수, 리허설 저장 함수(저장 대역)까지 지나고, 후보 12개의 판정이 모두 판정 불가이며, 가설 X0·X1은 기각, X2·X3은 판정 불가, 고른 후보는 등록한 순서의 첫 후보다. (f) 같은 자료에서 채점 함수가 예외를 내게 한 개봉: 임시 기록에 오류 줄이 하나 남고, 개봉 함수는 예외를 올리지 않으며, 리허설 결과 함수가 "리허설 결과가 없다"를 낸다. 같은 임시 기록으로 개봉 함수를 다시 불러도 줄이 늘지 않는다. 어느 입력에서도 통과(`passed`가 참)인 판정이 없다. (확인: 노트북 실행 결과, 셀의 순서)
- **수락 기준:**
  - [ ] 첫 셀만 담은 커밋이 먼저 있고, 첫 셀의 글이 `plan.md`의 `<!-- 등록 시작 -->`과 `<!-- 등록 끝 -->` 사이와 글자 그대로 같다.
  - [ ] 채점은 함수 하나(`score(평가 표, 자료, 주기)`)이고 탐색과 합성 확인이 같은 함수를 부른다. 함수들은 "노트북 16의 함수 계약"을 따른다(0행 표는 확률 열을 읽지 않는다, `check_folds`, 저장할 함수를 인자로 받는 저장 함수, `synthetic_run` 하나). 날짜 검사(`2019-12-31` 이하)는 저장 함수 안에 있다.
  - [ ] 합성 확인의 기대값 가운데 둘 이상을 골라 "채점 함수의 해당 조건을 되돌리면 합성 확인이 실패한다"를 실행으로 확인하고 출력을 결정 기록에 적는다(예: 사건 수 기준 `< 10`을 지우면 (c)가 실패한다). `check_folds`도 학습 행이 한 클래스뿐인 합성 fold에서 멈추는 것을 `synthetic_run` 안에서 확인한다.
- **검증 명령:**
  - `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/16_tail_event_features.ipynb`
  - `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`
  - `PY -m pytest`
  - `git diff --stat main -- notebooks/period_openings.jsonl` (출력이 비어 있어야 한다)
- **수정 가능한 파일:**
  - `notebooks/16_tail_event_features.ipynb`
  - `notebooks/results/tail_event_features.json`
  - `docs/images/16_tail_event_features.png`
- **선행 Task:** 1-1, 1-2, 계획 리뷰 PASS
- **분야:** 없음
- **크기:** M

### 루프 2

루프 1의 코드 리뷰가 PASS한 뒤에 시작한다. Task의 설계는 아래로 정해져 있고, 루프 1에서 알게 된 것(함수 이름, 주의점)만 지시서의 "알아둘 것"에 더한다.

#### Task 2-1: 리허설 개봉

- **담당:** Worker (claude-opus-5-5, 새 세션)
- **설명:** 노트북 16에 리허설 절을 더한다. 리허설 쌍을 고르는 함수, `open_rehearsal`, `rehearsal_result`, 리허설 결과를 저장하는 함수를 "노트북 16의 함수 계약"대로 두고, `synthetic_run`을 fold가 없는 자료로 실제 `open_period`(임시 기록 경로)와 저장 대역까지 잇는다. 그다음 실제로 한 번 연다.
- **맡은 완료 기준:**
  - 7. 노트북 16의 `assert`, `save_result` 호출, `open_period` 호출은 모두 함수 본문 안에 있고, 그 함수들은 합성 확인이 부른다. 셀의 최상위에는 `assert`, `if`, `for`, `while`, `try`가 없다. (확인: `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`가 `OK`를 출력하고 종료 코드 0. 이 스크립트는 함수의 기본 인자·데코레이터·어노테이션을 함수 밖으로 보고, `assert`·저장·개봉이 있는 함수가 `synthetic_run`에서 호출(또는 호출의 인자로 넘김)로 닿는지도 본다. 실제로 불렸는지는 완료 기준 8의 합성 확인이 임시 기록의 줄 수로 확인한다)
  - 8. (이 Task는 (e)의 리허설 후보부터와 (f)를 맡고, 루프 1이 채운 (a)–(d)가 그대로인지 확인한다.) 노트북 16의 합성 확인이 실제 `open_period` 호출보다 앞에 있고, 실제 자료가 지나는 것과 같은 함수를 아래 합성 입력으로 돌려 모두 예외 없이 끝난다. (a) 평가 행이 0개인 표: 판정 A와 판정 E가 모두 판정 불가다. (b) 한 클래스뿐인 표(모든 행의 `z_h`가 `2·√h`, 두 확률이 모두 0.8)에서 사건이 10번 이상 켜지고 켜진 행이 `max(30, 2h)`개 이상이면: 판정 A는 판정 불가, 판정 E는 계산되고 탈락이다. (c) 같은 표에서 사건이 9번만 켜지면: 판정 E는 판정 불가다. (d) 사건이 한 번도 켜지지 않는 표: 사건 수 0, 판정 E는 판정 불가다. (e) fold가 없는 자료(피처 하나가 모두 결측): 탐색 함수부터 가설, 후보 고르기, 결과 저장 함수(저장 대역), 리허설 후보, 개봉 함수(기록 경로를 임시 파일로 준 실제 `open_period`), 리허설 결과 함수, 리허설 저장 함수(저장 대역)까지 지나고, 후보 12개의 판정이 모두 판정 불가이며, 가설 X0·X1은 기각, X2·X3은 판정 불가, 고른 후보는 등록한 순서의 첫 후보다. (f) 같은 자료에서 채점 함수가 예외를 내게 한 개봉: 임시 기록에 오류 줄이 하나 남고, 개봉 함수는 예외를 올리지 않으며, 리허설 결과 함수가 "리허설 결과가 없다"를 낸다. 같은 임시 기록으로 개봉 함수를 다시 불러도 줄이 늘지 않는다. 어느 입력에서도 통과(`passed`가 참)인 판정이 없다. (확인: 노트북 실행 결과, 셀의 순서)
  - 9. 리허설 구간을 이 Run의 이름으로 한 번 열었다. `notebooks/period_openings.jsonl`에 `run`이 `04-tail-event-features`이고 `period`가 `rehearsal`인 줄이 정확히 하나 있고, `sealed`인 줄은 없고, Run 2와 Run 3의 줄은 `main`의 것과 바이트 단위로 같다. 노트북 16을 다시 실행해도 줄이 늘지 않고 결과 JSON이 같다. (확인: 기록 파일, `git diff main -- notebooks/period_openings.jsonl`이 줄 하나의 추가만 보인다, 재실행 전후 해시)
  - 11. `PY -m pytest`가 통과한다. 수집한 테스트 수가 Run 전(236개: 219 passed, 17 skipped)보다 줄지 않았다. 노트북 16은 처음부터 끝까지 오류 없이 다시 실행된다. (확인: 명령 출력, `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/16_tail_event_features.ipynb`)
- **수락 기준:**
  - [ ] `synthetic_run`은 임시 기록 파일의 줄 수로 실제 `open_period`가 불렸음을 `assert`한다((e)는 정상 줄 하나, (f)는 오류 줄 하나, 다시 불러도 그대로). 이름만 읽고 부르지 않는 합성 확인은 이 `assert`에서 걸린다.
  - [ ] 리허설용 자료는 원자료를 다시 읽은 직후 관측일 2021-12-31 이하만 남긴 사본으로 만든다. 채점은 탐색과 같은 `score`다. 리허설의 `assert`, 저장, `open_period` 호출은 모두 `synthetic_run`에서 닿는 함수 안에 있다.
  - [ ] 개봉 전에 "개봉 셀과 그 뒤의 모든 셀을 뺀" 사본을 실행해 `synthetic_run`까지 오류가 없는 것을 본 뒤에만 전체를 실행한다. (f)의 기대값 가운데 하나를 골라 "개봉 함수의 `except`를 지우면 합성 확인이 실패한다"를 사본에서 실행으로 확인하고 출력을 결정 기록에 적는다.
  - [ ] 개봉 뒤 `git diff --numstat main -- notebooks/period_openings.jsonl`이 `1\t0`이고, 한 번 더 실행해도 기록과 결과 JSON의 `shasum`이 같다.
- **검증 명령:** (순서대로)
  1. `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb` → `OK`
  2. 개봉 전 사본 실행(저장소 밖 임시 폴더에 사본을 쓰고, 개봉 셀부터 끝까지의 셀을 뺀 뒤): `nbclient.NotebookClient(nb, timeout=None, resources={"metadata": {"path": "notebooks"}}).execute()`. `--ExecutePreprocessor.cwd`는 쓰지 않는다(nbconvert에 없는 옵션이다). 실행 뒤 `git diff --stat main -- notebooks/period_openings.jsonl`의 출력이 비어 있어야 한다.
  3. `shasum notebooks/period_openings.jsonl` (개봉 전. `main`과 같다)
  4. `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/16_tail_event_features.ipynb` (여기서 한 번 열린다. 사본이 덮어쓴 결과 JSON도 이 실행이 다시 쓴다)
  5. `git diff --numstat main -- notebooks/period_openings.jsonl` → `1\t0`. `git diff main -- notebooks/period_openings.jsonl | grep '^-[^-]'` → 빈 출력
  6. `shasum notebooks/period_openings.jsonl notebooks/results/tail_event_features.json` → 4번을 한 번 더 실행 → 같은 `shasum`
  7. `PY -m pytest`
- **지켜야 할 것:** `notebooks/period_openings.jsonl`을 지우거나 옮기거나 손으로 고치지 않는다. 노트북 14·15를 실행하지 않는다. 개봉이 오류 줄로 끝나도 다시 열지 않고 줄을 지우지 않는다. 그 경우에도 노트북의 그 실행은 끝까지 가서 "리허설 결과가 없다"를 저장하므로(개봉 함수가 예외를 받는다), 검증 명령 5–7을 그대로 마친 뒤 완료 보고의 "결과"에 개봉이 오류로 끝났다는 것과 기록의 오류 이름을 적는다. 고쳐서 다시 열려고 하지 않는다.
- **수정 가능한 파일:**
  - `notebooks/16_tail_event_features.ipynb`
  - `notebooks/results/tail_event_features.json`
  - `notebooks/period_openings.jsonl`
  - `docs/images/16_tail_event_features.png`
- **선행 Task:** 루프 1의 코드 리뷰 PASS
- **분야:** 없음
- **크기:** M

#### Task 2-2: 개발 기록과 구조 문서

- **담당:** Documenter (claude-sonnet-5-5). 커밋은 Coordinator가 한다.
- **설명:** 결과 JSON과 개봉 기록을 읽어 개발 기록의 새 항목과 구조 문서의 새 절을 쓴다.
- **맡은 완료 기준:**
  - 12. `docs/development_log.md`에 이 Run의 결과(사건 수, 후보 수, 판정별 통과 수, 판정 불가인 칸의 수, 가설 판정, 리허설 결과)와 "누가 무엇을 찾았나"가 새 항목으로 있다. 리허설 구간을 세 번째로 열었고 서리 피처가 2021년 7월 서리의 결과를 아는 상태에서 고른 것이라는 점이 적혀 있다. `docs/architecture.md`에 극단치 피처, 사건과 사건 수, 판정 E가 적혀 있다. 문서의 수치는 결과 JSON과 같다. (확인: 두 파일의 내용, JSON과의 대조)
- **수락 기준:**
  - [ ] 개발 기록의 새 항목은 42번부터이고 기존 항목(1–41번)의 줄을 고치지 않는다. 구조 문서는 "3분류 라벨과 두 판정 (Run 3)" 다음에 새 절을 더하고 "탐색·리허설·봉인 구간"의 개봉 기록 문장(줄 수, Run 이름)만 고친다.
  - [ ] 문서에 적은 모든 수치 옆에 그 값이 있는 JSON의 키를 Coordinator에게 보고한다(문서에는 넣지 않는다). Coordinator가 그 목록으로 JSON과 대조한다.
  - [ ] "누가 무엇을 찾았나"는 Coordinator가 넘긴 사실 목록(`reviews/`의 보고서, 결정 기록)에 있는 것만 적는다.
- **검증 명령:**
  - `git diff main -- docs/development_log.md | grep '^-[^-]'` → 빈 출력(기존 줄을 지우지 않았다)
  - `grep -n '^## 4[2-9]\|^### 극단치' docs/development_log.md docs/architecture.md`
  - Coordinator의 대조: Documenter가 보고한 (수치, JSON 키) 목록을 `PY -c`로 `notebooks/results/tail_event_features.json`에서 읽어 같은지 본다
- **수정 가능한 파일:**
  - `docs/development_log.md`
  - `docs/architecture.md`
- **선행 Task:** 2-1
- **분야:** 없음
- **크기:** S

### 루프 3 (PR 리뷰의 지적 수정)

PR #23의 리뷰(`reviews/3-pr.md`, 별도 세션)가 병합을 보류했다. 지적 둘은 실제 결과가 지나지 않는 경로의 것이다. 리허설은 다시 열지 않는다.

#### Task 3-1: 기존 개봉 줄의 후보 확인과 희소 사건의 구간

- **담당:** Worker (claude-opus-5-5)
- **설명:** ① `open_rehearsal`이 기록의 기존 줄을 돌려주기 전에 그 줄의 후보·모델·설정이 지금 고른 쌍과 같은지 확인하고, 다르면 저장 전에 멈춘다. ② 사건이 켜진 평가 행의 수가 블록 길이(예측 주기 `h`) 이하이면 사건 행 묶음 비교의 구간을 내지 않고 평균만 적으며 X2의 근거에서 뺀다.
- **맡은 완료 기준:**
  - 5. (이 Task는 사건 행의 구간에 예외 하나를 더한다: 사건 수가 10 이상이어도 켜진 평가 행의 수가 블록 길이 `h` 이하이면 구간 없이 평균 차만 적는다.) 노트북 16의 결과에 후보 12개의 판정 A(`binary_verdict`), 기본 + 극단치 후보 6개 × 사건 5개의 판정 E 30칸(사건 수, 켜진 평가 행 수, 판정 불가 여부, `call_verdict`의 값), 묶음 비교 6쌍의 Brier 차와 95% 구간(모든 평가 행), 사건 수가 10 이상인 (쌍, 사건)마다 사건이 켜진 평가 행만의 Brier 평균 차와 95% 구간, 사건 수가 1–9인 (쌍, 사건)마다 사건이 켜진 행만의 Brier 평균 차(구간 없음)가 표로 있다. 시험한 후보의 수(12), 판정 A의 수(12), 판정 E의 수(30)와 그 가운데 사건 수가 10 이상인 수, 판정별 통과 수, 가설 X0·X1·X2·X3의 판정, 리허설에 올릴 후보가 계산 결과에서 출력되고 `notebooks/results/tail_event_features.json`에 있다. (확인: 노트북 실행 결과, JSON)
  - 9. (이 Task는 다시 실행했을 때의 경로를 고친다. 개봉은 하지 않는다.) 리허설 구간을 이 Run의 이름으로 한 번 열었다. `notebooks/period_openings.jsonl`에 `run`이 `04-tail-event-features`이고 `period`가 `rehearsal`인 줄이 정확히 하나 있고, `sealed`인 줄은 없고, Run 2와 Run 3의 줄은 `main`의 것과 바이트 단위로 같다. 노트북 16을 다시 실행해도 줄이 늘지 않고 결과 JSON이 같다. (확인: 기록 파일, `git diff main -- notebooks/period_openings.jsonl`이 줄 하나의 추가만 보인다, 재실행 전후 해시)
- **수락 기준:**
  - [ ] 기록에 이 Run의 리허설 줄이 있는데 그 줄의 `candidate`, `model`, `config` 가운데 하나라도 지금의 쌍과 다르면 `open_rehearsal`이 `AssertionError`로 멈춘다(개봉 함수를 부르지 않고, 기록 파일의 바이트가 그대로이고, 저장 함수에 닿지 않는다). 같으면 지금처럼 그 줄을 돌려준다.
  - [ ] `synthetic_run`이 위의 불일치 경로를 임시 기록으로 확인한다(후보 이름만 다른 쌍, 설정만 다른 쌍). 이 확인을 지우거나 비교를 `True`로 바꾼 변이에서 `synthetic_run`이 실패한다.
  - [ ] `score`가 사건 수 10 이상이고 켜진 평가 행의 수가 `h` 이하인 사건에 `{"diff": 평균, "low": None, "high": None}`을 낸다. `hypotheses`의 X2는 구간이 있는 (사건, 주기)만 근거로 센다(분모와 분자 모두). 구간이 있는 (사건, 주기)가 하나도 없으면 X2는 "판정 불가"다. X3과 판정 E는 바꾸지 않는다(`call_verdict`가 이미 예측 수 30 미만·`2h` 미만을 판정 불가로 둔다).
  - [ ] `synthetic_run`이 리뷰의 재현 입력(주기 60, 서로 61거래일 떨어진 사건 10개가 하루씩 켜진 표, 손실 차가 섞인 두 확률)으로 구간이 `None`이고 X2가 그 칸을 세지 않음을 확인한다. `h` 이하 조건을 지운 변이에서 `synthetic_run`이 실패한다.
  - [ ] 노트북에 등록 뒤에 더한 예외를 적은 markdown 셀이 있다(첫 셀이 아니다). 첫 셀은 글자 그대로다.
  - [ ] 실제 결과가 그대로다: 재실행 뒤 `notebooks/results/tail_event_features.json`과 `notebooks/period_openings.jsonl`의 `shasum`이 실행 전과 같다.
- **검증 명령:** (`PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`)
  - `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb` → `OK`
  - 변이 실험: 작업 폴더 밖의 사본(합성 확인 셀까지만 남긴 것)에서 위 세 변이와 앞 루프의 네 변이(`if True`, `is not None`, `except` 지우기, `check_rehearsal_train`의 `assert` 지우기)가 모두 `synthetic_run`을 실패시킨다
  - `grep -c 04-tail-event-features notebooks/period_openings.jsonl` → `1`을 확인한 뒤 `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/16_tail_event_features.ipynb`
  - `shasum notebooks/period_openings.jsonl notebooks/results/tail_event_features.json` → `b2fa9299a38fe13fe9515ecaf144571601c51287`, `34a2730e16f8d53da058b3c0f189bdaafa9ac8f4`
  - `PY -m pytest` → 241 passed, 17 skipped
- **수정 가능한 파일:**
  - `notebooks/16_tail_event_features.ipynb`
  - `docs/images/16_tail_event_features.png` (재실행으로 바이트가 바뀐 경우만)
  - `docs/orca-dev/runs/04-tail-event-features/decisions/3-1.md`
- **선행 Task:** 2-1
- **분야:** 없음
- **크기:** S

### 루프마다 하는 기계적 검사 (완료 기준 10)

루프 1과 루프 2의 끝에서 Coordinator가 실행한다.

- 10. 운영 경로와 지난 실험이 바뀌지 않았다. `git diff --stat main -- model_artifacts coffee/pipeline.py coffee/api.py coffee/db.py coffee/dataset.py coffee/sources.py frontend 'notebooks/0*.ipynb' 'notebooks/1[0-5]*.ipynb' notebooks/results/direction_by_horizon.json notebooks/results/ic_by_horizon.json notebooks/results/three_class_selective.json`의 출력이 비어 있다. `git diff --numstat main -- coffee/features.py`의 지운 줄 수가 0이다(더하기만 했다). (확인: 두 명령의 출력)
- `PY -m pytest` (수집 236개 이상), `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 실제 `open_period` 호출이 합성 확인이 닿지 않은 코드에서 멈춘다 | 리허설이 오류 줄로 닫히고 다시 열 수 없다 | 완료 기준 7(스크립트 검사)과 8(e)(f). 합성 확인이 임시 기록 경로로 실제 `open_period`를 부른다. 개봉 전 사본 실행. 코드 리뷰 지시서에 "fold가 없는 자료를 탐색 셀부터 개봉 대역까지 실제 셀로 돌려 본다"를 넣는다 |
| 사건 수가 10 이상인 칸이 예상(10칸쯤)보다 적다 | X2·X3이 판정 불가 | 등록한 대로 "판정 불가"로 적는다. 기준을 바꾸지 않는다 |
| `cot_net_pct_3y`의 504개 조건 때문에 학습 행이 줄어 두 묶음의 fold가 Run 2와 달라진다 | Run 2의 수치와 평가 행 수가 다르다 | 같은 행에서 기본 묶음을 다시 학습하므로 비교는 유효하다. 평가 행 수를 결과에 적는다 |
| `features.py`를 고치다 운영 피처가 바뀐다 | 일일 배치의 입력이 달라진다 | 더하기만 한다(지운 줄 0). `test_build_dataset_output_is_unchanged_by_this_run`과 `test_build_output_without_horizons_is_unchanged_by_this_run`이 통과해야 한다 |
| 노트북을 리허설 기록 없이 실행한다 | 리허설이 다시 열린다 | 지시서에 "기록 파일을 지우거나 옮기지 않는다, 노트북 14·15를 실행하지 않는다"를 적는다 |

## 구현 중 정한 것

- **계획 리뷰(`reviews/0-plan.md`, FAIL, 차단 8건)를 반영했다 (2026-12-06).** ① 기본 묶음의 조건에 "후보 소스 피처를 뺀"을 적었다. ② X2의 추정량과 사건 행만의 평균(점추정)을 나눠 적고 사건 1–9번의 표 출력을 정했다. ③ 한 클래스 표의 판정 E 기대값을 확률 0.8인 입력으로 한정했다. ④ 0행 표는 확률 열을 읽지 않는다, 학습 행이 한 클래스뿐인 fold는 `check_folds`로 멈춘다. ⑤ `nb_check.py`가 기본 인자·데코레이터와 `synthetic_run`에서의 도달을 본다. ⑥ 개봉 함수가 예외를 받아 기록을 읽고, 합성 확인은 임시 기록 경로로 실제 `open_period`를 부른다. 사본은 개봉 셀과 그 뒤를 모두 뺀다. ⑦ 루프 2의 Task와 완료 기준 10의 검사를 명령까지 적었고 Task 1-1에 집계 명령(`evidence/tail_counts.py`)을 더했다. ⑧ 결측의 우선순위와 창의 최소 관측 수를 적었다.
- **계획 재확인(`reviews/0-plan-2.md`, FAIL, 차단 5건)을 반영했다 (2026-12-06). 리뷰 한도(두 번)를 다 써서 세 번째 리뷰는 받지 않았다.** ① X2와 완료 기준 5의 구간을 사용자가 승인한 Q4대로 "사건이 켜진 평가 행만"의 구간으로 되돌렸다(첫 수정에서 Coordinator가 분모를 모든 평가 행으로 바꿨던 것). ② 학습 행이 한 클래스뿐인지 리허설에서도 개봉 전에 본다(`check_rehearsal_train`). ③ `nb_check.py`가 어노테이션을 함수 밖으로 보고 "이름만 읽는 것"은 닿은 것으로 치지 않는다. 실제 호출은 합성 확인이 임시 기록의 줄 수로 `assert`한다. ④ 개봉이 오류로 끝나도 그 실행은 저장까지 가고 Worker는 검증을 마친 뒤 보고한다. ⑤ 전원 판정 불가일 때의 후보 표기를 하나로 정했다. 사용자의 확인을 받기 전에는 리허설을 여는 Task 2-1을 띄우지 않는다(Run 3과 같다).
- **Task 1-3은 계획 리뷰의 PASS 없이 시작했다 (Coordinator의 잘못).** 명세는 PASS 뒤에 시작한다고 했는데, 재확인이 FAIL인 상태에서 지적을 반영하고 바로 띄웠다. 코드 리뷰(`reviews/1-code.md` 차단 2)가 짚었고 사용자가 2026-12-07에 "사실대로 기록하고 진행"을 골랐다(명세의 "사용자 지시로 줄인 것"에 적었다). Task 2-1도 이 승인으로 띄운다.
- **코드 리뷰의 차단 1(Worker 판단)을 Task 1-3의 Worker가 고쳤다 (`e06ab96`).** 그림을 그리는 `draw`를 함수로 옮겨 `synthetic_run`이 리뷰의 재현값으로 부르고, 두 확률이 다른 합성 표로 "사건이 켜진 행만"을 확인하고, 판정 E 표의 열 이름을 화면에서 한국어로 바꿨다. 결과 JSON의 해시는 전후가 같다.
- **Task 1-1, 1-2는 이 수정 전에 끝났다.** 수정 ⑧은 구현(`5eb6fb2`)이 이미 그렇게 돼 있다(`sigma_{t−1}`이 결측이면 결측, 창은 `min_periods` = 창 길이). `tail_counts.py`는 225, 139, 433을 출력했고 E5는 173일, E6은 425일이다(미리 센 근삿값은 173, 420).
- **PR #23의 리뷰(`reviews/3-pr.md`)가 병합을 보류했고 루프 3으로 고친다 (2026-12-07).** ① 기존 개봉 줄을 다시 쓸 때 그 줄의 후보·모델·설정을 지금의 쌍과 비교한다. 지금까지는 Run 이름과 구간만 봐서, 탐색이 다른 쌍을 고르면 옛 쌍의 결과가 새 쌍의 이름으로 저장될 수 있었다. ② **등록 뒤에 더한 예외:** 사건 수가 10 이상이어도 켜진 평가 행의 수가 블록 길이(`h`) 이하이면 사건 행의 구간을 내지 않고 X2의 근거에서 뺀다. 원형 블록 bootstrap은 행 수가 블록 길이 이하이면 매번 같은 행을 순서만 바꿔 뽑아 구간이 한 점이 된다. 등록 글("계산 전 등록")과 노트북의 첫 셀은 고치지 않고 예외를 여기와 노트북의 별도 셀, 개발 기록에 적는다. 결과를 본 뒤에 더한 규칙이지만 실제 결과에는 해당하는 칸이 없다(사건 수 10 이상인 칸은 모두 켜진 행이 블록 길이보다 많다. 리뷰가 확인했고 Task 3-1이 결과 JSON의 해시로 다시 확인한다). 기준은 리뷰가 적은 "블록 길이 이하" 그대로이고 다른 값을 시험하지 않는다.
