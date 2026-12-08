# 계획: 여러 원자재를 묶은 방향 예측 (Run 5)

`PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.

## 설계

### 구성 요소와 책임

| 구성 요소 | 위치 | 책임 |
|---|---|---|
| `softs` 설정 | `configs/settings.yaml` (더함) | 자산 다섯의 Yahoo 기호, CFTC 시장 코드, 인도월, LTD 규칙. 값의 주인은 여기 한 곳이다 |
| `softs_jobs()`, `fetch_cot(…, market_code=None)` | `coffee/sources.py` (더함, 인자 하나 더함) | KC를 뺀 네 자산의 가격·COT 수집 목록. 일일 배치는 읽지 않는다 |
| `roll_adjusted(close, months, month_shift, from_end)` | `coffee/rollover.py` (더함) | 달력 규칙 하나로 교체일을 정하고 보정 가격을 만든다. `adjusted_prices`가 이것을 불러 KC의 결과를 그대로 낸다 |
| `ASSETS`, `COMMON_FEATURES`, `build_pooled(sources, horizons)` | `coffee/pooled.py` (새 모듈) | 다섯 자산의 공통 피처와 타깃을 (날짜, 자산)이 한 행인 표로 만든다. 자산별 표준화를 숨긴다 |
| `PooledPairModel` | `coffee/models.py` (더함) | 같은 분류기를 KC 학습 행만으로 한 번, 모든 학습 행으로 한 번 학습해 두 상승 확률과 자산별 기준선을 한 표로 낸다 |
| `date_block_verdict(dates, up, prob_up, base_rate, block)` | `coffee/validation.py` (더함) | 같은 날짜의 행을 통째로 뽑는 블록 bootstrap으로 낸 2분류 판정(보조 판정) |
| 노트북 17 | `notebooks/17_pooled_softs_direction.ipynb` (새 파일) | 계산 전 등록, 합성 확인, 탐색, 가설과 종료 규칙의 판정, 결과 저장 |

`binary_verdict`, `walk_forward`, `explore_folds`, `open_period`, `evaluate.block_bootstrap_mean_diff`, `dataset.build`, `candidate_features`, `_price_features`, `cycle_features`, `base_targets`, `update_all`, `load_sources`는 고치지 않고 그대로 쓴다.

### 경계와 인터페이스

```yaml
# configs/settings.yaml (맨 아래에 더한다)
# 묶음 학습(Run 5)용 소프트 원자재. 일일 배치(source_jobs)는 이 목록을 읽지 않는다.
# LTD(마지막 거래일) = delivery_months의 달에서 ltd_month_shift만큼 옮긴 달의, 끝에서 ltd_from_end번째 거래일.
# cot_skip: 피처에 쓰지 않는 COT 집계일(정정되거나 늦게 나온 집계분. 근거: Run 5의 research/01-cot-other-markets.md).
softs:
  KC: {symbol: "KC=F", cot_market_code: "083731", delivery_months: [3, 5, 7, 9, 12], ltd_month_shift: 0, ltd_from_end: 9, cot_skip: []}
  SB: {symbol: "SB=F", cot_market_code: "080732", delivery_months: [3, 5, 7, 10], ltd_month_shift: -1, ltd_from_end: 1, cot_skip: ["2017-03-28"]}
  CC: {symbol: "CC=F", cot_market_code: "073732", delivery_months: [3, 5, 7, 9, 12], ltd_month_shift: 0, ltd_from_end: 12, cot_skip: ["2010-04-20"]}
  CT: {symbol: "CT=F", cot_market_code: "033661", delivery_months: [3, 5, 7, 10, 12], ltd_month_shift: 0, ltd_from_end: 17, cot_skip: []}
  OJ: {symbol: "OJ=F", cot_market_code: "040701", delivery_months: [1, 3, 5, 7, 9, 11], ltd_month_shift: 0, ltd_from_end: 15, cot_skip: ["2013-03-19", "2013-03-26", "2013-04-02", "2013-04-09"]}
```

시장 코드는 2026-12-07에 CFTC API로 확인했다(다섯 모두 2005-01-04부터 주간 행이 있다). `cot_skip`의 근거는 `research/01-cot-other-markets.md`다. KC의 정정은 기존 표(`candidates.cot.delayed`)가 다루므로 비어 있다.

```python
# coffee/sources.py
def fetch_cot(start: date, end: date, market_code: str | None = None) -> pd.DataFrame:
    """market_code가 None이면 지금처럼 SETTINGS["candidates"]["cot"]["market_code"](Coffee C)를 조회한다.
    나머지 동작(열, 검사, SourceError)은 그대로다."""

def softs_jobs():
    """source_jobs와 같은 형식(이름, 수집 함수, 값 열, 수집 시작일)의 목록 8개. 일일 배치는 받지 않는다.
    SETTINGS["softs"]에서 KC를 뺀 자산마다, 설정에 적힌 순서로:
      ("soft_<자산 소문자>_prices", partial(fetch_yahoo, symbol), ["close"], collect_start)
      ("soft_<자산 소문자>_cot", partial(fetch_cot, market_code=code), COT 값 열 다섯, collect_start)
    KC는 기존 소스 "prices"와 "candidate_cot"를 쓰므로 목록에 없다."""

# coffee/rollover.py
def roll_adjusted(close: pd.Series, months=DELIVERY_MONTHS, month_shift: int = 0, from_end: int = 9) -> pd.DataFrame:
    """close: 거래일 축 위의 종가(가격이 없는 날은 NaN). 돌려주는 열: log_price, ret, roll_day
    (뜻은 adjusted_prices의 같은 열과 같다).
    LTD = 인도월(months)에서 month_shift만큼 옮긴 달의, 끝에서 from_end번째 거래일
    (0이면 인도월, -1이면 인도월의 전달). 그달의 거래일이 from_end개보다 적으면 그 LTD는 없다.
    교체일 = LTD 다음에 처음으로 종가가 있는 거래일. 달력은 adjusted_prices처럼 축의 앞뒤 두 달까지 늘려 센다."""

def adjusted_prices(close):  # 시그니처와 결과는 그대로. roll_adjusted(close)에 delivery_window를 붙인다
```

```python
# coffee/pooled.py
ASSETS = list(SETTINGS["softs"])            # ["KC", "SB", "CC", "CT", "OJ"]
STANDARDIZED = ["ret_1", "ret_5", "ret_20", "ret_60", "ret_250", "ma_gap_60",
                "vol_5", "vol_20", "vol_60", "vol_ratio_5_60", "vol_ratio_20_60", "volume_chg",
                "cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60"]
COMMON_FEATURES = STANDARDIZED + ["month_sin", "month_cos", "dow_1", "dow_2", "dow_3", "dow_4"]   # 22개
STANDARDIZE_MIN = 250

def build_pooled(sources: dict, horizons=(5, 20)) -> pd.DataFrame:
    """다섯 자산의 공통 피처와 타깃. (날짜, 자산)이 한 행이다.

    sources: load_sources(jobs=[*source_jobs(), *candidate_jobs(), *softs_jobs()])의 결과.
      쓰는 키: "prices"(KC 가격), "candidate_cot"(KC의 COT), "candidate_dollar", "candidate_vix",
      다른 자산의 "soft_<소문자>_prices", "soft_<소문자>_cot". 다른 키는 읽지 않는다.
    돌려주는 표: 인덱스는 날짜(DatetimeIndex, 이름 "date", 같은 날짜가 자산 수만큼 겹친다).
      날짜 오름차순, 같은 날짜 안에서는 ASSETS의 순서. 열:
      asset, close, log_price, ret, roll_day, COMMON_FEATURES 22개(STANDARDIZED는 표준화된 값),
      horizons의 값마다 y_{h}, z_{h}, target_date_{h}, 그리고 sigma.
    필요한 소스가 없으면 KeyError가 그대로 난다. 따로 감싸지 않는다."""
```

- `build_pooled`는 `clean_sources`를 부르지 않는다. `clean_sources`는 가격·COT·달러 지수를 바꾸지 않으므로(`SPIKE_SERIES`에 없다. `AGENTS.md`: "커피 가격·금리·강수는 바꾸지 않고") 부르지 않아도 KC 행의 타깃이 `dataset.build`와 같다(완료 기준 3(b)의 테스트가 지킨다).
- 자산의 COT에서 `cot_skip`에 적힌 집계일(`date` 열)의 행을 뺀 뒤 피처를 만든다.
- 자산 하나의 표는 그 자산 가격의 첫날–끝날의 `trading_sessions` 축에서 만든다. 종가가 없는 거래일의 행도 남긴다(`dataset.build`와 같다).
- 모델과 fold는 이 표를 `explore_folds(data, COMMON_FEATURES, f"z_{h}", f"target_date_{h}")`와 `walk_forward`에 그대로 넘겨 쓴다. 두 함수는 행의 위치와 인덱스의 날짜만 쓰므로 날짜가 겹친 표에서도 같은 시점 규칙(학습 행: 기준일 ≥ 2006-01-01, 목표일 ≤ 평가 전년 말)이 모든 자산의 행에 적용된다.

#### 공통 피처의 정의

`t`는 그 자산의 거래일 축의 행이다. 표준화 전의 값을 먼저 만든다.

| 피처 | 표준화 전의 정의 |
|---|---|
| `ret_1`, `ret_5`, `ret_20`, `ret_60`, `ma_gap_60`, `vol_5`, `vol_20`, `vol_60`, `vol_ratio_5_60`, `vol_ratio_20_60` | `coffee.features._price_features(np.exp(log_price), ret, RESEARCH_MIN_OBS)`의 같은 이름 열(`log_price`, `ret`는 그 자산의 `roll_adjusted` 결과) |
| `ret_250` | `log_price_t − log_price_{t−250}` |
| `volume_chg` | `log(m5_t / m60_t)`. `m5`는 최근 5행(그 행 포함)의 거래량 평균으로 값이 3개 이상 있어야 하고, `m60`은 최근 60행의 평균으로 값이 40개 이상 있어야 한다. 거래량이 0 이하이거나 없는 날은 값이 없는 날로 보고 평균에서 뺀다. 조건을 못 채우면 결측 |
| `cot_net_oi`, `cot_net_oi_chg_4w`, `dollar_chg_20`, `dollar_chg_60` | `coffee.features.candidate_features(s, sessions)`의 같은 이름 열. `s`는 `sources`에서 `"candidate_cot"`만 그 자산의 COT(`cot_skip`의 집계일을 뺀 것)로 바꾼 dict다(KC는 그대로). 커피의 공개 지연·정정 표와 14일 만료 규칙이 다섯 자산에 같게 적용된다 |
| `month_sin`, `month_cos` | `coffee.features.cycle_features(sessions)`의 같은 이름 열. 표준화하지 않는다 |
| `dow_1` … `dow_4` | 요일이 화·수·목·금이면 각각 1.0, 아니면 0.0(월요일은 넷 다 0). 표준화하지 않는다 |

**표준화.** `STANDARDIZED`의 열마다, 자산마다 따로: `(x_t − mean_t) / std_t`. `mean_t`와 `std_t`는 그 자산의 첫 행부터 `t`까지(그 행 포함) 결측이 아닌 값의 평균과 표본 표준편차(ddof=1)다. 결측이 아닌 값이 `STANDARDIZE_MIN`(250)개 미만이거나 `x_t`가 결측이거나 `std_t`가 0이면 결측이다. 뒤 행의 값은 쓰지 않는다.

```python
# coffee/models.py
class PooledPairModel:
    """같은 분류기를 single 자산의 학습 행만으로 한 번, 모든 학습 행으로 한 번 학습한다."""
    def __init__(self, features, base: str, params: dict | None = None, single: str = "KC"): ...
    def fit(self, data, rows, y): ...
        # data에는 asset 열이 있다. rows는 모든 자산의 학습 행(위치), y는 z_h.
        # 두 분류기 모두 y > 0을 배운다. 자산마다 학습 행의 (y > 0) 비율을 기억한다. self를 돌려준다
    def predict(self, data, rows) -> pd.DataFrame: ...
        # 열(이 순서): asset(그 행의 자산), p_single(single 행만 학습한 분류기의 상승 확률),
        # p_pooled(모든 행을 학습한 분류기의 상승 확률), base(그 행의 자산의 학습 구간 상승 비율)
```

- `base`는 `BASE_CLASSIFIERS`의 이름 문자열이다(`BundlePairModel`과 같다. 목록에 없으면 `KeyError`).
- 학습 행에 `single` 자산의 행이 없으면 기존 분류기의 오류(빈 입력의 `ValueError`)가 그대로 난다. 평가 행의 자산이 학습 행에 없으면 `predict`가 `KeyError`를 낸다(결측 기준선을 내지 않는다. 결측 기준선은 `binary_verdict`에서 판정 불가가 아니라 Brier 탈락으로 조용히 바뀐다). 노트북은 이 두 경우를 `check_folds`로 학습 전에 막는다.
- `p_single`은 모든 평가 행에 대해 내지만 노트북은 KC 행의 값만 쓴다.

```python
# coffee/validation.py
def date_block_verdict(dates, up, prob_up, base_rate, block: int) -> dict:
    """binary_verdict와 같은 키를 돌려준다. AUC의 bootstrap만 다르다:
    서로 다른 날짜를 오름차순으로 놓고 길이 block의 연속한 날짜 구간을 원형으로 뽑아
    (evaluate._block_samples(날짜 수, block, N_RESAMPLE, SEED)), 뽑힌 날짜마다 그 날짜의 모든 행을
    입력에 놓인 순서대로 싣는다. auc_q05, auc_valid, undetermined, pass_auc, passed는 이 표본으로 정한다
    (binary_verdict와 같은 규칙: 두 클래스가 있는 표본의 비율이 0.5 미만이면 판정 불가).
    auc, f1_*, brier, base_brier, pass_f1, pass_brier는 같은 입력의 binary_verdict와 같다.
    행이 없거나 한 클래스뿐이면 판정 불가이고 예외를 내지 않는다. 행의 순서는 날짜순이 아니어도 된다."""
```

#### 노트북 17의 함수 계약

노트북의 자료는 `build_pooled`의 결과(또는 같은 열을 가진 합성 표) 하나다. 탐색과 합성 확인이 같은 함수를 부른다.

- **`score(table, h)`.** `table`은 `walk_forward(data, folds, PooledPairModel, config, f"z_{h}")`의 결과다. 돌려주는 값은 JSON으로 쓸 수 있는 dict(결측은 `None`).
  - 행이 0개면(`walk_forward`의 빈 표에는 `asset`, `p_single`, `p_pooled`, `base` 열이 없다) 확률 열을 읽지 않고 주 판정 둘과 보조 판정을 판정 불가, 쌍 비교를 값 없음, 자산별 평가 행 수를 0으로 돌려준다.
  - **주 판정 둘.** KC 행만 골라 `binary_verdict(y > 0, p, base, block=h)`를 `p_single`("커피만")과 `p_pooled`("묶음")에 한 번씩. KC 행이 0개여도 예외 없이 판정 불가다.
  - **쌍 비교.** KC 행의 행별 Brier 손실로 `block_bootstrap_mean_diff(loss_pooled, loss_single, block=h)`(음수면 묶음이 낫다). KC 행이 0개면 값 없음.
  - **보조 판정.** 모든 행으로 `date_block_verdict(table.index, y > 0, p_pooled, base, block=h)`.
- **`check_folds(data, folds, h)`.** `explore`가 `walk_forward`를 부르기 전에 부른다. fold마다 (가) 학습 행에 KC 행이 있고 그 타깃(`z_h > 0`)에 두 클래스가 모두 있으며, (나) 모든 학습 행의 타깃에 두 클래스가 모두 있고, (다) 평가 행의 자산이 모두 학습 행에도 있어야 한다. 아니면 `AssertionError`로 멈춘다(조용히 건너뛰면 후보마다 평가 행이 달라진다. Run 3·4와 같은 결정). fold가 없으면 그냥 지난다.
- **`explore(data)`.** 주기 2 × 모델 2마다 `explore_folds` → `check_folds` → `walk_forward` → `score`. 결과 dict의 목록과, 학습·평가에 쓴 행의 기준일·목표일 최댓값을 돌려준다.
- **`check_range(입력 관측일 최댓값, 기준일 최댓값, 목표일 최댓값)`.** 모두 2019-12-31 이하가 아니면 `AssertionError`. 쓴 행이 없어 최댓값이 없으면(fold 없음) 그 값은 지난다.
- **`hypotheses(results)`.** P1·P2·P3, 종료 규칙("종료"/"계속"), 리허설에 올릴 후보(없으면 `None`)를 등록한 규칙대로 낸다.
- **`save_explore(결과, save=common.save_result)`.** 저장할 함수를 인자로 받는다. 합성 확인은 받은 값을 담아 두기만 하는 대역을 넘긴다.
- **`synthetic_run()`.** 합성 확인 전체를 부르는 함수 하나. `assert`가 있는 함수와 저장을 부르는 함수는 모두 여기서 닿는다. 실제 자료의 계산 셀보다 앞의 셀에서 부른다.
- 루프 1의 노트북에는 `open_period`를 부르는 코드가 없다. 리허설의 함수는 아래 "루프 2의 계약"이고 P1이 채택일 때만 쓴다.

#### 결과 JSON (`notebooks/results/pooled_softs_direction.json`)

키: `"자료 구간"`, `"예측 주기"`, `"자산"`, `"공통 피처"`, `"시험한 후보 수"`(8), `"후보"`(8개의 목록. 항목마다 `"모델"`, `"주기"`, `"학습"`("커피만"/"묶음"), `"평가 행 수"`, `binary_verdict`의 키들), `"쌍"`(4개. `"모델"`, `"주기"`, `"diff"`, `"low"`, `"high"`), `"보조 판정"`(4개. `"모델"`, `"주기"`, `"평가 행 수"`, `"자산별 평가 행 수"`, `date_block_verdict`의 키들), `"판정별 통과 수"`(`"주 판정(커피만)"`, `"주 판정(묶음)"`, `"보조 판정"`), `"가설"`(`"P1"`, `"P2"`, `"P3"`), `"종료 규칙"`, `"리허설에 올릴 후보"`, `"최소 AUC(사전 계산)"`, `"입력 관측일 최댓값"`, `"기준일 최댓값"`, `"목표일 최댓값"`.

### 데이터 흐름

```text
수집(Task 1-5, 한 번): update_all(date(2019, 12, 31), jobs=softs_jobs()) → data/sources/soft_*.parquet (git 밖)
load_sources(jobs=source_jobs + candidate_jobs + softs_jobs) → 관측일 ≤ 2019-12-31로 자름 → sources
build_pooled(sources, horizons=(5, 20)) → data   (날짜 × 자산, COMMON_FEATURES, z_h, target_date_h)
주기 h, 모델 m마다:
  folds = explore_folds(data, COMMON_FEATURES, z_h, target_date_h)        # 모든 자산의 행에 같은 시점 규칙
  check_folds(data, folds, h)                                             # KC 학습 행·두 클래스·자산 포함을 학습 전에 확인
  table = walk_forward(data, folds, PooledPairModel, {features, base: m, params}, z_h)
  score(table, h) → 주 판정 둘(KC 행), 쌍 비교(KC 행), 보조 판정(모든 행)
hypotheses(results) → P1·P2·P3, 종료 규칙, 리허설 후보 → save_explore → pooled_softs_direction.json
```

### 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 다섯 자산을 (날짜, 자산)이 한 행인 긴 표 하나로 만든다 | `explore_folds`와 `walk_forward`가 행 위치와 인덱스의 날짜만 써서, 고치지 않고도 모든 자산에 같은 시점 규칙이 적용된다. 통과 후보가 나오면 `open_period`도 그대로 쓴다 | 자산별 표의 dict와 묶음용 fold 함수(아래 형태 B) |
| 두 학습 방식을 `PooledPairModel` 하나로 학습한다 | 한 번의 `walk_forward`가 같은 fold·같은 평가 행의 두 예측을 준다. `open_period`는 Run마다 한 번이라 리허설에서 두 방식을 비교하려면 한 클래스여야 한다(Run 4의 `BundlePairModel`과 같은 이유) | KC 행만 자른 표로 `walk_forward`를 한 번 더 부른다(평가 행이 같은지 따로 맞춰야 하고 리허설에서 비교할 수 없다) |
| 자산별 기준선을 모델이 `base` 열로 낸다 | `walk_forward`의 `train_up_rate`는 모든 자산의 학습 행의 비율이다. 주 판정의 기준선은 커피의 학습 구간 상승 비율이어야 하고(명세 Q1), 그 fold의 학습 행을 아는 것은 모델뿐이다 | 노트북이 fold마다 다시 계산(fold 규칙을 노트북이 다시 구현하게 된다) |
| KC도 `roll_adjusted`와 `softs` 설정의 규칙으로 보정한다 | 교체일을 정하는 방법이 다섯 자산에 하나다. KC의 결과가 `adjusted_prices`와 같다는 것은 테스트가 지킨다 | KC만 `adjusted_prices`, 나머지는 새 함수(같은 일의 방법이 둘) |
| `adjusted_prices`가 `roll_adjusted`를 부르게 고친다 | 보정 가격을 만드는 코드가 한 벌이 된다. 기존 테스트(`tests/test_rollover.py`)가 결과를 지킨다 | `adjusted_prices`를 그대로 두고 본문을 복사(두 벌이 따로 변한다) |
| 다른 자산의 COT·달러 피처는 `candidate_features`를 소스 dict만 바꿔 부른다 | 식, 공개 지연 표, 만료 규칙이 글자 그대로 같아진다. 새 코드가 없다 | COT 피처 함수를 자산 인자를 받게 고친다(`coffee/features.py`를 건드린다) |
| 표준화는 그 행까지의 값으로(expanding), 250개부터 | 사용자 지시("그 행까지의 과거 값만"). 250은 1년치 거래일이고 `ret_250`이 처음 값을 갖는 때와 비슷하다. 바꿔 보지 않는다 | 학습 구간의 통계로 표준화(fold마다 값이 달라져 표가 하나가 아니게 된다), 고정 창 |
| 보조 판정은 날짜를 블록으로 뽑고 그 날짜의 모든 행을 싣는다 | 같은 날의 자산 사이 상관(사전 계산 0.15–0.20)과 겹치는 타깃의 시간 상관을 함께 지킨다(사용자 지시) | 행 단위 블록(같은 날의 자산이 갈라져 표본이 부풀려진다) |
| 리허설 코드는 루프 1에 쓰지 않는다 | 통과 후보가 없으면 열지 않기로 했다(Q7). 부르지 않을 코드와 그 합성 확인을 미리 쓰지 않는다. 계약은 "루프 2의 계약"에 미리 적어 두고 코드는 필요해질 때 쓴다 | Run 4처럼 개봉 함수를 미리 쓰고 조건으로 막는다 |
| 다른 시장의 COT 정정 셋은 그 집계분을 쓰지 않는다(`cot_skip`) | `candidate_features`는 지연 표를 설정의 한 곳(`candidates.cot.delayed`)에서 읽는다. 그 표에 다른 시장의 줄을 더하면 커피의 피처와 지난 노트북의 결과가 바뀐다. 행을 빼는 것은 `coffee/features.py`를 고치지 않고 미래 값을 막는다 | 커피의 표에 더한다(지난 실험이 바뀐다), `candidate_features`가 표를 인자로 받게 고친다(운영 모듈을 건드린다), 조사하지 않고 한계로만 적는다(계획 리뷰가 근거 없음을 짚었다) |
| 네 자산의 수집 목록은 `candidate_jobs`에 넣지 않고 `softs_jobs`로 따로 둔다 | `candidate_jobs`에 넣으면 노트북 12–16의 `load_sources`가 새 파일 8개를 요구하게 되고 기존 계약 테스트의 목록이 바뀐다. `AGENTS.md`의 "후보 소스는 `candidate_jobs()`로만"은 커피의 후보 소스(COT, 달러 인덱스, VIX)를 가리키므로 그 옆에 새 경로를 한 문장 더한다 | `candidate_jobs`에 8개를 더한다 |
| 다른 자산의 수집은 2019-12-31까지만 | 리허설·봉인 구간의 값을 디스크에도 두지 않는다. 노트북도 관측일로 한 번 더 자른다 | 전 기간을 받고 노트북에서만 자른다 |

### [Hard] 형태 비교

- **형태 A (고름).** 긴 표 하나(`build_pooled`) + 모델 클래스 하나(`PooledPairModel`). fold와 걷기는 기존 `explore_folds`·`walk_forward` 그대로.
- **형태 B.** 자산별 표의 dict(`{"KC": frame, …}`)와 새 함수 `pooled_walk_forward(frames, features, target, model_class, config)`. 이 함수가 자산마다 fold를 만들어 학습 행렬을 이어 붙이고, 커피만 학습은 `walk_forward`를 따로 부른다.
- 고른 이유: B는 fold의 시점 규칙을 새 함수가 다시 구현해 "일마다 방법이 하나"를 깬다(`_period_folds`와 따로 변할 수 있다). 통과 후보가 나오면 `open_period`를 쓸 수 없어 리허설용 걷기도 새로 써야 한다. 호출하는 쪽(노트북)이 dict의 자산 순서와 두 번의 걷기 결과를 맞추는 일을 알아야 한다. A는 상태(자산별 규칙)의 주인이 설정 한 곳이고, 노트북은 표 하나와 클래스 하나만 안다. A의 대가는 `PooledPairModel.predict`가 `asset`·`base` 열까지 내는 것(판정에 필요한 정보를 `walk_forward`의 표에 싣는 유일한 길이다)이다.
- 대안 설계를 따로 받지 않았다(두 형태가 비등하지 않다).

## 계산 전 등록

노트북 17의 첫 셀(markdown)에 아래 구분선 사이의 글을 글자 그대로 옮긴다.

<!-- 등록 시작 -->
# 17. 여러 원자재를 묶은 방향 예측

**질문.** 소프트 원자재 선물 다섯을 함께 학습해 표본을 늘리면, 커피의 5·20거래일 방향 예측이 기준선(커피의 학습 구간 상승 비율)을 유의하게 넘는가.

**출발점.** 커피 하나로 학습한 2분류(Run 2, 통과 0/24), 3분류·선택적 예측(Run 3, 0/24), 극단치 피처(Run 4, 판정 A 0/12)가 모두 기준선을 넘지 못했다. 지난 후보(Run 2·4의 주기별 8개)의 `AUC − 5% 분위`의 중앙값으로 어림하면, 커피 평가 행에서 AUC가 5거래일 0.535, 20거래일 0.564쯤은 돼야 AUC 조건을 넘는다(`docs/orca-dev/runs/05-pooled-softs-direction/research/00-precheck-result.md`). 이 값은 참고 추정치이고 통과 기준이 아니다. bootstrap의 폭은 예측에 따라 달라지므로 통과 여부는 후보마다 그 후보의 `auc_q05`로 가린다. 평가 행은 이번에도 같은 커피 행이라, 묶어서 학습해도 평가 표본이 늘지는 않는다.

**자산 다섯.** 커피 KC=F, 설탕 SB=F, 코코아 CC=F, 면화 CT=F, 오렌지주스 OJ=F(Yahoo Finance의 근월물 연속 시세).

**자료.** 다섯 자산의 원자료를 2019-12-31 이하로 자른 뒤 `coffee.pooled.build_pooled`로 만든 표. (날짜, 자산)이 한 행이다. 타깃은 `z_h > 0`(보정 가격의 h거래일 뒤 상승 여부), 예측 주기는 5·20거래일이다. 평가는 `coffee.validation.explore_folds`의 탐색 구간(평가 연도 2012–2019, 해마다 그 전해까지로 다시 학습)이고, 학습 행과 평가 행의 시점 규칙은 다섯 자산에 같다.

**월물 교체일.** 자산마다 달력 규칙으로 마지막 거래일(LTD)을 정하고, LTD 다음에 처음 종가가 있는 날의 하루 수익률을 누적에서 뺀다(커피의 기존 보정과 같은 방식).

| 자산 | 인도월 | LTD |
|---|---|---|
| KC=F | 3·5·7·9·12 | 인도월 끝에서 9번째 거래일 |
| SB=F | 3·5·7·10 | 인도월 전달의 마지막 거래일 |
| CC=F | 3·5·7·9·12 | 인도월 끝에서 12번째 거래일 |
| CT=F | 3·5·7·10·12 | 인도월 끝에서 17번째 거래일 |
| OJ=F | 1·3·5·7·9·11 | 인도월 끝에서 15번째 거래일 |

**공통 피처 22개(`coffee.pooled.COMMON_FEATURES`).** 다섯 자산에서 같은 식으로 계산한다.

| 묶음 | 피처 |
|---|---|
| 수익률·추세 6 | `ret_1`, `ret_5`, `ret_20`, `ret_60`, `ret_250`(12개월), `ma_gap_60` |
| 변동성 5 | `vol_5`, `vol_20`, `vol_60`, `vol_ratio_5_60`, `vol_ratio_20_60` |
| 거래량 변화율 1 | `volume_chg` = log(최근 5거래일 평균 거래량 / 최근 60거래일 평균 거래량) |
| COT 2 | `cot_net_oi`, `cot_net_oi_chg_4w`(자산마다 자기 시장의 CFTC 보고서) |
| 달러 지수 2 | `dollar_chg_20`, `dollar_chg_60`(다섯 자산에 같은 값) |
| 계절 2 | `month_sin`, `month_cos` |
| 요일 4 | `dow_1`–`dow_4`(화–금. 월요일은 넷 다 0) |

계절과 요일을 뺀 16개는 자산마다 그 행까지의 값(그 행 포함)의 평균과 표준편차로 표준화한다. 값이 250개 미만이면 결측이다. 전체 기간의 통계는 쓰지 않는다. 기후, 산지 통화 환율, 뉴스 감성, 자산 구분 피처는 넣지 않는다.

**후보 8개.** 모델 2 × 예측 주기 2 × 학습 방식 2. 설정은 아래로 고정하고 탐색하지 않는다.

- 모델: `LogisticModel`(C=0.1), `LightGBMClassifier`(기본값: 나무 200개, 학습률 0.03, 잎 7개, 잎의 최소 표본 80, seed 42).
- 예측 주기: 5·20거래일.
- 학습 방식: "커피만"(그 fold의 학습 행 가운데 KC 행만으로 학습)과 "묶음"(다섯 자산의 학습 행 모두로 학습). 두 방식은 같은 fold에서 학습하고 같은 평가 행을 예측한다(`coffee.models.PooledPairModel`).
- 같은 모델·같은 주기의 "커피만" 후보와 "묶음" 후보를 "쌍"이라 부른다. 쌍은 4개, 묶음 후보는 4개다.

**주 판정.** 후보마다 KC 평가 행만으로 `coffee.validation.binary_verdict`(블록 길이 h)를 낸다. 기준선은 그 fold의 KC 학습 행의 상승 비율이다. 세 조건(블록 bootstrap AUC의 5% 분위 > 0.5, macro-F1이 항상 상승·항상 하락·무작위 기준선보다 큼, Brier가 기준선보다 작음)을 모두 만족해야 통과다.

**보조 판정.** 묶음 후보마다 다섯 자산의 모든 평가 행으로 `coffee.validation.date_block_verdict`(블록 길이 h)를 낸다. 같은 날짜의 행을 통째로 뽑는 블록 bootstrap이고, 기준선은 행마다 그 자산의 학습 구간 상승 비율이다. 보조 판정만 통과하면 통과로 치지 않는다.

**쌍 비교.** 쌍마다 KC 평가 행의 행별 Brier 손실의 평균 차(묶음 − 커피만)와 블록 bootstrap(블록 길이 h, 1000번) 95% 구간을 낸다.

**가설.**

- **P1 (주).** 묶음 후보 4개 가운데 주 판정을 통과한 것이 하나 이상이면 채택, 아니면 기각.
- **P2 (묶으면 나아진다).** 쌍 4개 가운데 Brier 차의 95% 구간 위 끝이 0보다 작은 쌍이 2개 이상이면 채택, 아니면 기각.
- **P3 (보조).** 묶음 후보 4개 가운데 보조 판정을 통과한 것이 하나 이상이면 채택, 아니면 기각. P3만 채택돼도 결론은 바뀌지 않는다.

**종료 규칙.** P1이 기각이면 방향 예측 실험을 여기서 끝내고 범위·변동성 예측을 이 프로젝트의 최종 산출물로 확정한다("종료"). P1이 채택이면 "계속"이다. 커피만 학습한 후보가 주 판정을 통과했더라도 묶음 후보의 통과가 없으면 "종료"이고, 그 사실을 따로 적는다.

**리허설 규칙.** P1이 채택이면 주 판정을 통과한 묶음 후보 가운데 `auc_q05`가 가장 큰 것 하나(같으면 아래 "후보의 순서"에서 앞선 것)로 리허설 구간(2020–2021)을 한 번 연다. 이미 세 번 본 구간이라 독립 검증이 아니라 확인으로만 읽는다. P1이 기각이면 리허설을 열지 않는다. 봉인 구간(2022–2026)은 이 Run에서 열지 않는다.

**후보의 순서.** 주기 5 → 20, 그 안에서 `LogisticModel` → `LightGBMClassifier`, 그 안에서 커피만 → 묶음.

**계산 전에 아는 한계.**

- 묶음 후보 4개를 각각 5% 한쪽 검정으로 본다. 신호가 없어도 하나 이상이 AUC 조건을 넘을 확률이 최대 19%쯤이다. 규칙은 Run 2–4와 비교할 수 있게 그대로 둔다.
- 커피를 뺀 네 자산의 교체일 달력은 거래소 문서와 대조하지 않았다. 달력의 LTD와 Yahoo 거래량이 뛰는 날이 같은 비율은 61–63%였다(커피 83%). 달력이 틀린 교체에서는 평소의 하루 수익률을 지우고 교체 점프를 남긴다. 주 판정의 타깃(커피)은 기존의 커피 보정을 쓴다.
- COT의 공개 지연·정정 표는 커피 보고서로 조사한 것을 다섯 시장에 같이 쓴다(쓸 수 있는 날을 늦추기만 한다). CFTC 공지에서 찾은 다른 시장의 정정(설탕 2017-03-28, 코코아 2010-04-20, 오렌지주스 2013-03-19–2013-04-09의 네 집계분)은 쓰지 않는다. 공지 목록은 2008-07-18부터라 그 앞의 정정은 확인하지 못했다. 2013-07-19 주부터 코코아의 포지션 분류가 바뀌어 코코아의 `cot_net_oi`에 수준 변화가 있을 수 있다.
- 가격의 오류 시세는 어느 자산도 정리하지 않는다(커피의 기존 연구 경로와 같다).
- 네 자산의 교체일 달력은 계산 전에 정한 기준(거래량 일치 비율이 커피와 15%p 안)으로는 "확인하지 못했다"였다.
- Yahoo의 거래량은 교체 직전에 줄고 LTD에 뛴다. `volume_chg`는 교체 달력의 정보를 일부 담는다.
- 커피만 학습한 후보는 Run 2–4의 커피 모델(기후·거시 피처를 포함한 45개)과 피처가 다르다. 이 실험의 "커피만"은 공통 피처 22개로 학습한 커피 모델이다.
<!-- 등록 끝 -->

## 루프 계획

계획한 루프 수: 1 (P1이 채택이면 2. 루프 2의 Task와 계약은 아래에 미리 적었다)

모든 Worker Task는 계획 리뷰가 PASS한 뒤에 시작한다. 리뷰 한도를 다 쓰고도 FAIL이면 Worker를 띄우지 않고 사용자에게 올린다(명세).

의존: `1-1 → 1-3`, `1-2 → 1-4`, `{1-3, 1-4} → 1-5 → 1-6`. 1-1과 1-2, 1-3과 1-4는 나란히 돈다.

완료 기준 12(운영 경로와 지난 실험이 바뀌지 않았다)는 따로 Task를 두지 않는다. Task 1-3·1-4의 수락 기준이 자기 파일에서 확인하고, 검증 단계에서 Coordinator가 명세의 명령을 Run 전체에 대해 실행한다. 날짜가 겹친 표에서 `explore_folds`와 `walk_forward`가 그대로 동작한다는 전제는 Coordinator가 계획을 쓰면서 작은 합성 표(자산 둘)로 한 번 돌려 봤다(fold 8개, 평가 표의 날짜가 오름차순).

### 루프 1

#### Task 1-1: 자료 경로의 테스트 (설정·수집 목록, 교체일 규칙, 묶음 표)

- **담당:** Worker 1
- **설명:** 완료 기준 1·2·3을 검증하는 테스트만 쓴다. 지금 코드에서 기능이 없어 실패하는 것을 확인하고 그 상태로 커밋한다. 구현은 하지 않는다. 새 이름(`softs_jobs`, `roll_adjusted`, `coffee.pooled`)은 테스트 함수 안에서 import하거나 모듈 속성으로 읽어, 같은 파일의 기존 테스트가 계속 통과하게 한다.
- **맡은 완료 기준:**
  - 1. `configs/settings.yaml`에 `softs`(자산 다섯의 Yahoo 기호, CFTC 시장 코드, 인도월, LTD 규칙, 쓰지 않는 COT 집계일 `cot_skip`)가 있고, `coffee.sources.softs_jobs()`가 KC를 뺀 네 자산의 가격과 COT 수집 목록(8개, 이름 `soft_<자산 소문자>_prices`, `soft_<자산 소문자>_cot`)을 `source_jobs`와 같은 형식으로 낸다. `fetch_cot(start, end, market_code=None)`은 `market_code`를 주면 그 시장을, 주지 않으면 지금처럼 설정의 Coffee C를 조회한다. `source_jobs()`와 `candidate_jobs()`가 내는 목록은 Run 전과 같다. 테스트가 이를 확인한다(네트워크 없이, 요청을 흉내 내서). `AGENTS.md`의 '데이터와 시점'에 "묶음 학습용 소스(네 자산의 가격·COT)는 `softs_jobs()`로만 받고 일일 배치는 받지 않는다"는 문장이 있다. (확인: `PY -m pytest tests/test_sources.py tests/test_candidates.py`, `AGENTS.md`)
  - 2. `coffee.rollover.roll_adjusted(close, months, month_shift, from_end)`가 있고 테스트가 다음을 확인한다. (a) 기본 인자(KC 규칙)의 결과가 `adjusted_prices(close)`의 `log_price`, `ret`, `roll_day` 열과 같다. (b) `month_shift=-1, from_end=1`이면 LTD가 인도월 전달의 마지막 거래일이고 교체일은 그 다음에 처음 종가가 있는 날이다. (c) `from_end=17`이면 LTD가 인도월 끝에서 17번째 거래일이다. `adjusted_prices`의 기존 테스트는 고치지 않고 통과한다. (확인: `PY -m pytest tests/test_rollover.py`)
  - 3. `coffee.pooled`에 `ASSETS`(다섯), `COMMON_FEATURES`(이름 22개), `build_pooled(sources, horizons=(5, 20))`가 있고 테스트가 다음을 확인한다. (a) 돌려주는 표는 (날짜, 자산)이 한 행이고 날짜 오름차순이며 `asset` 열과 `COMMON_FEATURES`, `y_h`, `z_h`, `target_date_h` 열이 있다. (b) KC 행의 `y_h`, `z_h`, `target_date_h`는 `coffee.dataset.build(sources, horizons)`의 같은 열과 같다. (c) 표준화하는 피처 16개는 그 자산의 그 행까지의 값(그 행 포함)의 평균과 표준편차로 계산되고(손으로 계산한 작은 입력), 그 행까지의 값이 250개 미만이면 결측이다. (d) 어느 행의 피처도 그 뒤 날짜의 입력을 바꿔서는 달라지지 않는다. (e) 자산마다 자기 COT와 자기 교체일 규칙이 쓰인다(한 자산의 COT나 가격을 바꾸면 그 자산의 행만 달라진다. 달러 지수를 바꾸면 모든 자산이 달라진다). (f) `volume_chg`와 요일 열 넷이 `plan.md`의 "공통 피처의 정의"대로다. (g) 설정의 `cot_skip`에 적힌 집계일의 COT 행은 그 자산의 피처에 쓰이지 않는다(그 행의 값을 바꿔도 결과가 같다). (확인: `PY -m pytest tests/test_pooled.py`)
- **수락 기준:**
  - [ ] 완료 기준 1·2·3의 항목마다(3은 (a)–(g)) 그것을 검증하는 테스트가 하나 이상 있고(`AGENTS.md`의 문장은 테스트하지 않는다), 지금 코드에서 새 테스트는 기능이 없어서(`AttributeError`, `ImportError`, `KeyError`) 실패한다.
  - [ ] 새 테스트를 뺀 기존 테스트는 모두 통과한다(`PY -m pytest --deselect`나 `-k`로 확인. 전체 실행에서 실패는 새 테스트뿐).
  - [ ] 테스트는 네트워크를 쓰지 않고(`tests/test_candidates.py`의 `FakeResponse`·`monkeypatch` 방식), 입력은 `tests/conftest.py`의 `make_sources()`에 네 자산의 가격·COT를 더해 만든다. `conftest.py`는 고치지 않는다.
- **검증 명령:** `PY -m pytest tests/test_sources.py tests/test_candidates.py tests/test_rollover.py tests/test_pooled.py` (새 테스트만 실패), `PY -m pytest -q` (실패가 새 테스트뿐)
- **수정 가능한 파일:** `tests/test_pooled.py`(새 파일), `tests/test_rollover.py`, `tests/test_candidates.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** M

#### Task 1-2: 모델과 판정의 테스트 (`PooledPairModel`, `date_block_verdict`)

- **담당:** Worker 2
- **설명:** 완료 기준 4·5를 검증하는 테스트만 쓴다. 지금 코드에서 기능이 없어 실패하는 것을 확인하고 그 상태로 커밋한다. 구현은 하지 않는다. 새 이름은 테스트 함수 안에서 import하거나 모듈 속성으로 읽는다.
- **맡은 완료 기준:**
  - 4. `coffee.models.PooledPairModel`이 있고 테스트가 다음을 확인한다. (a) `predict`가 돌려주는 표의 `p_single`은 같은 분류기를 KC 학습 행만으로 학습한 예측과 같고 `p_pooled`는 모든 학습 행으로 학습한 예측과 같다. (b) `base` 열은 그 행의 자산의 학습 행에서 타깃이 0보다 큰 비율이다. (c) `asset` 열이 있다. (d) `walk_forward`에 그대로 넘길 수 있다. (e) 평가 행의 자산이 학습 행에 없으면 `KeyError`다(결측 기준선을 내지 않는다). (확인: `PY -m pytest tests/test_models.py`)
  - 5. `coffee.validation.date_block_verdict(dates, up, prob_up, base_rate, block)`가 있고 테스트가 다음을 확인한다. (a) 돌려주는 키가 `binary_verdict`와 같다. (b) 날짜마다 같은 행이 k개 겹친 입력에서 `auc_q05`가, 겹치지 않은 입력의 `binary_verdict`의 `auc_q05`와 같다(같은 날짜의 행을 통째로 뽑는다). (c) `f1_macro`, `brier`, `base_brier`는 같은 입력의 `binary_verdict`와 같다. (d) 한 클래스뿐이면 판정 불가다. (확인: `PY -m pytest tests/test_validation.py`)
- **수락 기준:**
  - [ ] 완료 기준 4·5의 항목마다(4(e)의 `KeyError` 포함) 그것을 검증하는 테스트가 하나 이상 있고, 지금 코드에서 새 테스트는 기능이 없어서 실패한다. 4(a)의 입력은 두 예측이 실제로 다른 자료여야 한다(같으면 테스트가 아무것도 가리지 못한다).
  - [ ] 5에 더해 `date_block_verdict`가 행이 0개인 입력에서 예외 없이 판정 불가를 내는지, 행의 순서를 섞어도 `auc_q05`가 같은지를 확인하는 테스트가 있다(`plan.md`의 인터페이스).
  - [ ] 새 테스트를 뺀 기존 테스트는 모두 통과한다.
- **검증 명령:** `PY -m pytest tests/test_models.py tests/test_validation.py` (새 테스트만 실패), `PY -m pytest -q` (실패가 새 테스트뿐)
- **수정 가능한 파일:** `tests/test_models.py`, `tests/test_validation.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-3: 자료 경로의 구현 (설정, 수집 목록, `roll_adjusted`, `coffee.pooled`)

- **담당:** Worker 2
- **설명:** Task 1-1의 테스트가 통과하도록 `softs` 설정, `softs_jobs`, `fetch_cot`의 `market_code`, `roll_adjusted`, `coffee/pooled.py`를 "경계와 인터페이스"대로 구현한다. 테스트 파일은 고치지 않는다.
- **맡은 완료 기준:** 1, 2, 3 (문장은 Task 1-1과 같다. 지시서에 글자 그대로 옮긴다)
- **수락 기준:**
  - [ ] `PY -m pytest tests/test_sources.py tests/test_candidates.py tests/test_rollover.py tests/test_pooled.py tests/test_dataset.py`가 통과한다. 테스트 파일은 바뀌지 않았다.
  - [ ] `git diff --stat 3c8baea -- coffee/features.py coffee/dataset.py coffee/pipeline.py`의 출력이 비어 있다. `source_jobs()`와 `candidate_jobs()`의 목록, `adjusted_prices(close)`와 `fetch_cot(start, end)`의 결과는 그대로다.
  - [ ] 새 코드는 "공통 피처의 정의"의 기존 함수(`_price_features`, `candidate_features`, `cycle_features`, `base_targets`)를 부르고, 같은 계산을 다시 쓰지 않는다.
- **검증 명령:** `PY -m pytest tests/test_sources.py tests/test_candidates.py tests/test_rollover.py tests/test_pooled.py tests/test_dataset.py tests/test_targets.py`
- **수정 가능한 파일:** `configs/settings.yaml`, `coffee/sources.py`, `coffee/rollover.py`, `coffee/pooled.py`(새 파일), `AGENTS.md`('데이터와 시점'의 후보 소스 문장 뒤에 한 문장만 더한다)
- **선행 Task:** 1-1
- **분야:** 인터페이스
- **크기:** M

#### Task 1-4: 모델과 판정의 구현 (`PooledPairModel`, `date_block_verdict`)

- **담당:** Worker 1
- **설명:** Task 1-2의 테스트가 통과하도록 `PooledPairModel`과 `date_block_verdict`를 "경계와 인터페이스"대로 구현한다. 테스트 파일은 고치지 않는다.
- **맡은 완료 기준:** 4, 5 (문장은 Task 1-2와 같다. 지시서에 글자 그대로 옮긴다)
- **수락 기준:**
  - [ ] `PY -m pytest tests/test_models.py tests/test_validation.py`가 통과한다. 테스트 파일은 바뀌지 않았다.
  - [ ] `binary_verdict`, `walk_forward`, `open_period`, 기존 모델 클래스의 줄은 바뀌지 않았다(`git diff 3c8baea -- coffee/models.py coffee/validation.py`가 더한 줄만 보인다).
  - [ ] `date_block_verdict`는 `binary_verdict`의 F1·Brier 계산을 다시 쓰지 않고 그 결과를 쓴다.
- **검증 명령:** `PY -m pytest tests/test_models.py tests/test_validation.py`
- **수정 가능한 파일:** `coffee/models.py`, `coffee/validation.py`
- **선행 Task:** 1-2
- **분야:** 인터페이스
- **크기:** S

#### Task 1-5: 노트북 17 (계산 전 등록, 합성 확인, 탐색, 판정)

- **담당:** Worker 2
- **설명:** 네 자산의 원자료를 2019-12-31까지 받고, 노트북 17을 만든다. 첫 셀(등록)만 담은 커밋을 먼저 하고, 그 뒤에 함수, 합성 확인, 탐색, 가설과 종료 규칙의 판정, 결과 저장을 더한다. 리허설을 여는 코드는 쓰지 않는다.
- **맡은 완료 기준:**
  - 6. 노트북 17의 첫 셀에 가설, 후보, 공통 피처, 판정 규칙, 종료 규칙, 리허설 규칙이 `plan.md`의 "계산 전 등록"과 글자 그대로 적혀 있고, 그 셀만 담은 커밋이 결과를 담은 커밋보다 앞선다. (확인: `git log --oneline -- notebooks/17_*.ipynb`, 첫 셀과 `plan.md`의 대조)
  - 7. 노트북 17의 결과에 후보 8개(모델 2 × 주기 2 × 학습 방식 2)의 주 판정(커피 평가 행의 `binary_verdict`, 기준선은 커피의 학습 구간 상승 비율), 쌍 4개의 Brier 차(묶음 − 커피만)와 95% 구간(커피 평가 행, 블록 길이 h), 묶음 후보 4개의 보조 판정(다섯 자산 전체 평가 행의 `date_block_verdict`), 자산별 평가 행 수가 표로 있다. 시험한 후보의 수(8), 판정별 통과 수, 가설 P1·P2·P3의 판정, 종료 규칙의 판정, 리허설에 올릴 후보(없으면 "없음"), 지난 후보에서 어림한 참고 AUC(5거래일 0.535, 20거래일 0.564. 통과 기준이 아니다)가 계산 결과에서 출력되고 `notebooks/results/pooled_softs_direction.json`에 있다. (확인: 노트북 실행 결과, JSON)
  - 8. 노트북 17의 탐색 부분은 다섯 자산 모두 2019-12-31 이하로 자른 원자료로 만든 표만 쓴다. 입력 관측일의 최댓값과 학습·평가에 쓴 행의 기준일·목표일 최댓값이 출력돼 있고 모두 2019-12-31 이하다. (확인: 노트북의 자료 범위 출력과 검사 함수)
  - 9. 노트북 17의 `assert`, `save_result` 호출, `open_period` 호출은 모두 함수 본문 안에 있고, 그 함수들은 합성 확인(`synthetic_run`)이 부른다. 셀의 최상위에는 `assert`, `if`, `for`, `while`, `try`가 없고, 표를 받아 값을 내는 계산은 한 줄이라도 함수 안에 있다. (확인: `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/17_pooled_softs_direction.ipynb`가 `OK`를 출력하고 종료 코드 0. 이 스크립트는 최상위의 표 계산을 잡지 못하므로 "표를 받아 값을 내는 계산은 함수 안"은 셀의 코드를 읽어 대조한다)
  - 10. 노트북 17의 합성 확인이 실제 자료의 계산보다 앞에 있고, 실제 자료가 지나는 것과 같은 함수를 아래 합성 입력으로 돌려 모두 예외 없이 끝난다. (a) fold가 없는 표(피처 하나가 모두 결측): 주 판정 8개와 보조 판정 4개가 모두 판정 불가, P1 기각, 종료 규칙은 "종료", 리허설 후보 없음, 저장 함수(저장 대역)까지 지난다. (b) 커피 평가 행의 타깃이 한 클래스뿐인 표: 주 판정이 판정 불가다. (c) 다섯 자산 모두에 신호를 심은 표(피처 하나가 타깃의 부호를 담는다): 주 판정을 통과한 묶음 후보가 있고 P1 채택, 종료 규칙은 "계속", 리허설 후보는 통과한 묶음 후보 가운데 `auc_q05`가 가장 큰 것이다. (d) 커피를 뺀 네 자산에만 신호를 심은 표: 보조 판정을 통과한 후보가 있어도 주 판정 통과가 없으면 P1 기각, 종료 규칙은 "종료", 리허설 후보 없음이다. (e) fold는 있는데 어느 fold의 학습 행에 KC 행이 없는 표, 그리고 KC 학습 행의 타깃이 한 클래스뿐인 표: fold 검사 함수가 학습 전에 `AssertionError`로 멈춘다(판정을 내지 않는다). Worker가 (a)–(e)가 확인하는 조건마다 그 조건을 뒤집으면 합성 확인이 실패하는지를 임시 사본에서 변이로 확인하고 출력을 결정 기록에 적는다. (확인: 노트북 실행 결과, 셀의 순서, 결정 기록의 변이 출력)
  - 11. 리허설 구간의 처리가 등록한 규칙과 같다. 주 판정을 통과한 묶음 후보가 없으면: `git diff 3c8baea -- notebooks/period_openings.jsonl`의 출력이 비어 있고 노트북 17에 `open_period`를 부르는 코드가 없다. 통과한 묶음 후보가 있으면: `notebooks/period_openings.jsonl`에 `run`이 `05-pooled-softs-direction`이고 `period`가 `rehearsal`인 줄이 정확히 하나 있고 `sealed`인 줄은 없으며 Run 2·3·4의 줄은 `3c8baea`의 것과 바이트 단위로 같고, 합성 확인이 "기록에 이 Run의 줄이 있으면 `open_period`를 부르지 않는다"를 호출 횟수를 세는 대역으로 확인하며, 노트북 17을 다시 실행해도 줄이 늘지 않고 결과 JSON이 같다. 개봉이 오류로 끝나 기록에 오류 줄이 남았으면 다시 열지 않고 결과에 "리허설 결과가 없다"와 오류 이름을 적는다. (확인: 두 명령의 출력, 기록 파일, 노트북, 재실행 전후 해시) — 이 Task는 "통과한 묶음 후보가 없으면"의 쪽만 맡는다. 통과 후보가 있으면 노트북은 후보를 출력하고 저장하는 데서 멈추고(개봉하지 않는다) 보고한다. 개봉은 루프 2다.
  - 13. `PY -m pytest`가 통과한다. 수집한 테스트 수가 Run 전(258개: 241 passed, 17 skipped)보다 줄지 않았다. 노트북 17은 처음부터 끝까지 오류 없이 다시 실행되고 재실행 전후의 결과 JSON이 같다. 루프가 둘이면 마지막 루프의 끝에서 다시 확인한다. (확인: 명령 출력, `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/17_pooled_softs_direction.ipynb`, 해시)
- **수락 기준:**
  - [ ] 첫 셀만 담은 커밋이 먼저 있고, 첫 셀은 `plan.md`의 "등록 시작"–"등록 끝" 사이의 글과 글자 그대로 같다. 그 뒤의 커밋은 첫 셀을 고치지 않는다.
  - [ ] 완료 기준 7–10이 참이다. 노트북의 함수는 "노트북 17의 함수 계약"의 이름과 계약을 따르고, 결과 JSON의 키는 "결과 JSON"과 같다.
  - [ ] 합성 확인의 변이 실험(조건, 바꾼 줄, 실패 출력)이 `decisions/1-5.md`에 조건마다 적혀 있다. 노트북 14·15·16은 실행하지 않았고 `notebooks/period_openings.jsonl`은 바뀌지 않았다.
- **검증 명령:** `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/17_pooled_softs_direction.ipynb`, `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/17_pooled_softs_direction.ipynb`, `PY -m pytest -q`, `git diff 3c8baea -- notebooks/period_openings.jsonl`
- **수정 가능한 파일:** `notebooks/17_pooled_softs_direction.ipynb`(새 파일), `notebooks/results/pooled_softs_direction.json`(새 파일), `docs/images/17_pooled_softs_direction.png`(그림을 그리면)
- **선행 Task:** 1-3, 1-4
- **분야:** 없음
- **크기:** M

#### Task 1-6: 개발 기록과 구조 문서

- **담당:** Documenter
- **설명:** 결과 JSON과 사전 계산, 리뷰 이력을 바탕으로 `docs/development_log.md`에 새 항목 둘(결과, 누가 무엇을 찾았나)을, `docs/architecture.md`에 "여러 원자재를 묶은 방향 예측 (Run 5)" 절을 쓴다. Coordinator가 수치는 결과 JSON과, 규칙을 설명한 문장은 코드와 대조한 뒤 커밋한다.
- **맡은 완료 기준:**
  - 14. `docs/development_log.md`에 이 Run의 결과(후보 수, 판정별 통과 수, 가설과 종료 규칙의 판정, 리허설의 처리, 사전 계산의 최소 AUC와 교체일 조사)와 "누가 무엇을 찾았나"가 새 항목으로 있다. 다른 자산의 교체일 달력이 거래소 문서와 대조되지 않았고 거래량 급증일과의 일치가 61–63%였다는 점, 후보 여럿을 각각 5% 검정으로 본 한계가 적혀 있다. `docs/architecture.md`에 공통 피처, 자산별 표준화, 묶음 학습, 주 판정과 보조 판정이 적혀 있다. 문서의 수치는 결과 JSON과 같고, 규칙을 설명한 문장은 코드와 같다. (확인: 두 파일의 내용, JSON·코드와의 대조)
- **수락 기준:**
  - [ ] 완료 기준 14가 참이다. 문서의 모든 수치가 결과 JSON이나 `research/00-precheck.txt`에 있다.
  - [ ] 결점과 발견마다 누가 찾았는지(사용자, Coordinator, Worker, 리뷰어)가 Coordinator가 준 자료대로 적혀 있다.
- **검증 명령:** Coordinator의 대조(수치: JSON, 규칙 문장: `coffee/pooled.py`·`coffee/models.py`·`coffee/validation.py`·노트북 17)
- **수정 가능한 파일:** `docs/development_log.md`, `docs/architecture.md`
- **선행 Task:** 1-5 (P1이 채택이면 루프 2 뒤로 미룬다)
- **분야:** 없음
- **크기:** S

### 루프 2 (P1이 채택일 때만)

P1이 기각이면 루프 2는 없다. 채택이면 Coordinator가 사용자에게 알린 뒤 아래 Task를 띄운다. Task 1-6(문서)은 이 뒤로 미룬다.

#### 루프 2의 계약

Run 4의 노트북 16에서 리뷰를 거친 구조를 그대로 따른다.

- **자료.** 네 자산의 원자료를 `update_all(date(2021, 12, 31), jobs=softs_jobs())`로 2021-12-31까지 받는다. 탐색 부분은 지금처럼 관측일 2019-12-31 이하로 자른 `sources`만 쓴다. 리허설 부분은 관측일 2021-12-31 이하로 자른 `sources_r`로 `build_pooled`를 한 번 더 부른다(`data_r`).
- **`check_explore_unchanged(지금의 탐색 결과, 루프 1에서 커밋된 결과 JSON)`.** 2021년까지 다시 받은 자료로 계산한 탐색 결과(결과 JSON에서 `"리허설"`을 뺀 모든 키)가 루프 1에서 커밋된 `notebooks/results/pooled_softs_direction.json`과 같지 않으면 `AssertionError`로 멈춘다. 리허설 후보도 이 키들에 들어 있으므로 후보가 같다는 것도 함께 확인된다.
- **`open_rehearsal(후보, data_r, 기록 경로, opener=open_period)`.** 호출 순서의 제약: `check_explore_unchanged`를 지난 뒤에, 탐색의 `hypotheses`가 낸 리허설 후보가 있을 때만 부른다(없으면 부르지 않고 "리허설을 열지 않았다"를 낸다). 실제 개봉 셀은 `check_explore_unchanged` → `check_rehearsal_train` → `open_rehearsal`의 순서이고, 앞의 둘 가운데 하나라도 멈추면 `open_period`는 불리지 않고 기록에 줄이 생기지 않는다.
  - 기록(`기록 경로`)에 `run`이 `05-pooled-softs-direction`이고 `period`가 `rehearsal`인 줄이 **없으면**: `opener("rehearsal", RUN, 후보 이름, 이유, data_r, COMMON_FEATURES, f"z_{h}", f"target_date_{h}", PooledPairModel, config, score=…, log_path=기록 경로)`를 정확히 한 번 부른다. `opener`가 예외를 올리면(`open_period`는 그때 이미 오류 줄을 기록했다) `Exception`을 잡아 넘어간다.
  - 줄이 **있으면**: `opener`를 부르지 않는다. 그 줄의 `candidate`, `model`, `config`가 지금의 후보와 같지 않으면 `AssertionError`로 멈춘다(저장 전이고 기록은 그대로다. 기록을 고쳐서 맞추지 않는다).
  - 어느 경우든 기록을 다시 읽어 이 Run의 줄을 돌려준다.
- **채점.** `opener`에 넘기는 `score`는 탐색과 같은 `score(table, h)`의 결과에 평가 행의 기준일·목표일의 범위를 더한 dict다. 리허설의 fold는 `open_period` 안의 `_period_folds("rehearsal", …)`가 만든다. 개봉 전에 `check_rehearsal_train(data_r, h)`가 평가 연도 2020의 학습 행(목표일 2019-12-31 이하)으로 `check_folds`의 (가)·(나)와, 다섯 자산이 모두 학습 행에 있는지를 확인한다. 아니면 `AssertionError`로 멈춘다(기록을 쓰기 전이다).
- **`rehearsal_result(기록의 줄, 탐색 판정)`.** 기록의 줄에서 결과와 문장을 만든다. 줄의 `error`가 있으면 결과 없이 "리허설 결과가 없다"와 오류 이름을 낸다(다시 열지 않는다). 평가 기준일·목표일이 2020-01-01–2021-12-31 밖이면 `AssertionError`.
- **재실행.** 노트북을 다시 실행하면 `open_rehearsal`은 기록의 줄을 읽기만 하고, `rehearsal_result`가 그 줄에서 같은 결과를 만든다. 결과 JSON의 `"리허설"` 키는 기록의 줄에서만 나오므로 재실행 전후가 같다. 탐색 부분의 키들은 2019-12-31 이하로 자른 자료에서만 나오므로 2021년까지 받은 뒤에도 같아야 한다. 같은지는 개봉 전에 `check_explore_unchanged`가 확인한다(다르면 열지 않고 멈춘다. 수집이 2019년의 마지막 주를 다시 받아 값이 달라졌다는 뜻이고, Worker는 고치지 않고 보고한다).
- **합성 확인(개봉 전).** 임시 기록 경로와 실제 `open_period`로: (가) 줄이 없으면 한 줄이 생긴다. (나) 같은 임시 기록으로 다시 부르면 호출 횟수를 세는 `opener` 대역이 0번 불리고 줄이 늘지 않는다. (다) 채점이 예외를 내게 한 개봉은 오류 줄 하나를 남기고 `open_rehearsal`은 예외를 올리지 않으며 `rehearsal_result`가 "리허설 결과가 없다"를 낸다. (라) 기록의 줄이 다른 후보의 것이면 `AssertionError`. (마) 탐색 결과가 저장된 것과 한 값이라도 다르면 `check_explore_unchanged`가 `AssertionError`이고, 그 뒤의 개봉 대역은 0번 불린다. Worker가 조건마다 변이로 확인해 결정 기록에 적는다.

#### Task 2-1: 리허설 개봉 (P1이 채택일 때만)

- **담당:** Worker 2
- **설명:** 위 계약대로 노트북 17에 리허설 함수, 개봉 전 합성 확인, 개봉, 리허설 결과와 저장을 더하고 리허설 구간을 한 번 연다. 리허설 함수의 합성 확인(임시 기록)을 담은 커밋이 실제 개봉의 커밋보다 앞선다.
- **맡은 완료 기준:**
  - 11. 리허설 구간의 처리가 등록한 규칙과 같다. 주 판정을 통과한 묶음 후보가 없으면: `git diff 3c8baea -- notebooks/period_openings.jsonl`의 출력이 비어 있고 노트북 17에 `open_period`를 부르는 코드가 없다. 통과한 묶음 후보가 있으면: `notebooks/period_openings.jsonl`에 `run`이 `05-pooled-softs-direction`이고 `period`가 `rehearsal`인 줄이 정확히 하나 있고 `sealed`인 줄은 없으며 Run 2·3·4의 줄은 `3c8baea`의 것과 바이트 단위로 같고, 합성 확인이 "기록에 이 Run의 줄이 있으면 `open_period`를 부르지 않는다"를 호출 횟수를 세는 대역으로 확인하며, 노트북 17을 다시 실행해도 줄이 늘지 않고 결과 JSON이 같다. 개봉이 오류로 끝나 기록에 오류 줄이 남았으면 다시 열지 않고 결과에 "리허설 결과가 없다"와 오류 이름을 적는다. (확인: 두 명령의 출력, 기록 파일, 노트북, 재실행 전후 해시) — 이 Task는 "통과한 묶음 후보가 있으면"의 쪽을 맡는다.
  - 13. `PY -m pytest`가 통과한다. 수집한 테스트 수가 Run 전(258개: 241 passed, 17 skipped)보다 줄지 않았다. 노트북 17은 처음부터 끝까지 오류 없이 다시 실행되고 재실행 전후의 결과 JSON이 같다. 루프가 둘이면 마지막 루프의 끝에서 다시 확인한다. (확인: 명령 출력, `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/17_pooled_softs_direction.ipynb`, 해시)
- **수락 기준:**
  - [ ] `notebooks/period_openings.jsonl`에 이 Run의 `rehearsal` 줄이 정확히 하나 있고 `git diff 3c8baea -- notebooks/period_openings.jsonl`이 줄 하나의 추가만 보인다. `sealed` 줄은 없다.
  - [ ] 노트북 17을 다시 실행한 전후에 기록 파일과 결과 JSON의 해시가 같다. 결과 JSON의 탐색 부분(`"리허설"`을 뺀 키)은 루프 1의 커밋과 같다.
  - [ ] 합성 확인 (가)–(마)의 변이 실험이 `decisions/2-1.md`에 적혀 있고, 완료 기준 9의 검사 명령이 `OK`다.
- **검증 명령:** `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/17_pooled_softs_direction.ipynb`(두 번, 전후 `shasum notebooks/period_openings.jsonl notebooks/results/pooled_softs_direction.json`), `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/17_pooled_softs_direction.ipynb`, `git diff 3c8baea -- notebooks/period_openings.jsonl`, `PY -m pytest -q`
- **수정 가능한 파일:** `notebooks/17_pooled_softs_direction.ipynb`, `notebooks/results/pooled_softs_direction.json`, `notebooks/period_openings.jsonl`(개봉이 한 줄을 더한다. 손으로 고치지 않는다)
- **선행 Task:** 1-5, 루프 1의 코드 리뷰 PASS, 사용자에게 알림
- **분야:** 인터페이스
- **크기:** M

그 뒤에 Task 1-6(문서)을 한다.

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| Worker 1(antigravity)이 셸 명령마다 사용자 승인을 기다린다 | 1-1, 1-4가 멈춘다 | Coordinator가 사용자에게 알린다. 대신 승인하지 않는다. 길어지면 사용자에게 담당을 바꿀지 묻는다 |
| 날짜가 겹친 표에서 `explore_folds`·`walk_forward`가 다르게 동작한다 | 설계의 전제가 깨진다 | 완료 기준 4(d)의 테스트가 겹친 날짜의 표로 `walk_forward`를 지난다. 깨지면 구현 전에 멈추고 계획을 고친다 |
| 네 자산의 수집이 실패한다(Yahoo, CFTC) | 1-5를 시작할 수 없다 | `update_all`의 결과를 보고한다. Coordinator가 사전 계산 때 받은 가격(`data/softs/`, 2019-12-31까지)이 있다. COT가 실패하면 사용자에게 올린다 |
| COT의 14일 만료 때문에 22개가 모두 있는 행이 적다 | 평가 행이 Run 2–4보다 줄어 폭이 넓어진다 | 자산별 평가 행 수를 결과에 싣는다. 규칙은 바꾸지 않는다 |
| 합성 확인이 조건을 뒤집어도 통과한다(Run 4에서 두 번) | 판정 코드의 회귀를 놓친다 | Worker가 조건마다 변이를 돌려 출력을 결정 기록에 적는다(완료 기준 10). 리뷰어가 다시 확인한다 |
| 통과 후보가 나온다 | 루프 2가 생긴다 | 노트북은 후보를 저장하는 데서 멈춘다. Coordinator가 사용자에게 알리고 "루프 2의 계약"대로 Task 2-1을 띄운다 |
| 2021년까지 다시 받을 때 2019년 마지막 주의 값이 바뀐다 | 탐색 결과가 재실행에서 달라진다 | Task 2-1이 탐색 부분의 JSON이 루프 1과 같은지 확인하고, 다르면 멈추고 보고한다 |

## 구현 중 정한 것

- **계획 리뷰(첫 리뷰, `reviews/0-plan.md`, FAIL 차단 6건)를 반영해 고친 것 (2026-12-07).** ① 비교 기준 커밋을 `3c8baea`로 고정. ② 수집 경로(`softs_jobs`, `AGENTS.md`의 문장)와 다른 시장의 COT 정정(`cot_skip`, `research/01-cot-other-markets.md`). ③ 사전 계산의 상관을 2011년까지의 가격만으로 다시 계산(`research/00-precheck-result.md`). ④ 0.535·0.564를 참고 추정치로 고쳐 적음(등록 글의 "출발점"). ⑤ `check_folds`와 `PooledPairModel`의 `KeyError`. ⑥ "루프 2의 계약"과 Task 2-1. 사소한 지적 셋(완료 기준 9의 검사 범위, `clean_sources`의 사실, 교체일 달력의 사전 기준 판정)도 반영했다. `build_pooled`가 `clean_sources`를 부르지 않게 한 것은 사소 2를 반영하며 Coordinator가 정했다(가격을 바꾸지 않는 함수라 부를 이유가 없다).
- **계획 리뷰의 재확인(`reviews/0-plan-2.md`, FAIL 차단 2건) 뒤에 고친 것 (2026-12-07).** 리뷰 한도를 다 써서 사용자에게 올렸고, 사용자가 "추천적용"으로 정했다. ① 오렌지주스의 `cot_skip`을 공지(2013-04-17) 직전 4주의 집계분(2013-03-19, 03-26, 04-02, 04-09)으로 넓혔다. ② 탐색 결과가 루프 1의 JSON과 같은지를 `open_period` 호출 전에 확인한다(`check_explore_unchanged`). 이 두 수정은 계획 리뷰를 다시 받지 않았다(세 번째 리뷰는 한도 밖이다). 루프 1의 코드 리뷰와 PR 리뷰가 본다.
