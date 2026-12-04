# 계획: 문제 정의·타깃·검증 토대 (Run 1)

명세: `spec.md`. 조사 보고서: `research/01-rollover.md`, `research/02-data-candidates.md`.

## 설계

### 구성 요소와 책임

새로 만드는 것은 모듈 넷과 노트북 셋이다. 운영이 쓰는 경로(`features.build_dataset`, `evaluate.py`, `models.py`, `pipeline.py`, `source_jobs`)는 동작을 바꾸지 않는다.

| 구성 요소 | 책임 | 새로 만듦 / 바꿈 |
|---|---|---|
| `coffee/rollover.py` | 거래소 규칙으로 교체일과 인도 구간을 계산하고, 보정 가격(로그 지수)과 보정 일간 수익률을 만든다 | 새로 만듦 |
| `coffee/targets.py` | 보정 가격에서 기본 타깃 셋(로그수익률, 변동성 정규화 수익률, 월평균 변화)과 목표일을 만든다 | 새로 만듦 |
| `coffee/validation.py` | 탐색·리허설·봉인 구간의 fold, 개봉 기록, 고정 설정 walk-forward, 2분류 판정 | 새로 만듦 |
| `coffee/dataset.py` | 연구용 데이터셋 한 장을 만든다: 거래일 축, 보정 가격, 피처(보정 가격 기준 가격 피처, 기존 거시·기후·주기 피처, 후보 소스 피처), 기본 타깃 | 새로 만듦 |
| `coffee/sources.py` | 후보 소스(COT, 달러 인덱스, VIX)의 수집. 운영 수집 목록과 분리한다 | 바꿈 (더하기만) |
| `coffee/features.py` | 가격 피처 계산을 가격 수준을 받는 함수로 떼어 운영 경로와 연구 경로가 같이 쓴다. 후보 소스 피처를 더한다 | 바꿈 (운영 출력 불변) |
| `configs/settings.yaml` | 후보 소스 설정(`candidates`) | 바꿈 (더하기만) |
| `notebooks/10_adjusted_price.ipynb` | 보정 방법, 한계, 교체일 목록, 교체일 전후 수익률, 규칙과 거래량의 대조 | 새로 만듦 |
| `notebooks/11_hypotheses_and_target.ipynb` | 문제 정의, 가설과 선택 규칙의 사전 등록, 검증 결과, 기본 타깃 선택 | 새로 만듦 |
| `notebooks/12_features_and_new_data.ipynb` | 추가 데이터 조사 표, 수집 자료 점검, 피처 정상성 표와 처리 | 새로 만듦 |

### 경계와 인터페이스

모든 함수는 pandas 객체를 받고 돌려준다. 거래일 축은 기존 `features.trading_sessions`를 쓴다. 인덱스는 거래일(`DatetimeIndex`, 이름 `date`)이다.

#### `coffee/rollover.py`

```python
DELIVERY_MONTHS = (3, 5, 7, 9, 12)

def last_trading_days(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """인도월마다 그달의 끝에서 9번째 거래일(LTD). sessions에 그달의 거래일이 모두 있어야 한다."""

def first_notice_days(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """인도월 첫 거래일의 7거래일 전(FND)."""

def adjusted_prices(close: pd.Series) -> pd.DataFrame:
    """close: 거래일 축 위의 종가(가격이 없는 날은 NaN). 돌려주는 열:
    - log_price: 보정 가격 L. 보정 일간 로그수익률의 누적합(첫 종가가 있는 날의 값은 그날 로그 종가).
    - ret: 보정 일간 로그수익률. 교체일과 종가가 없는 날은 NaN.
    - roll_day: 교체일(bool). LTD 다음에 처음으로 종가가 있는 거래일.
    - delivery_window: 인도 구간(bool). FND부터 LTD까지.
    """
```

- 일간 수익률은 직전에 알려진 종가 대비로 계산한다(기존 `price_features`와 같다). 종가가 없는 날은 수익률이 NaN이고 L은 직전 값을 유지한다.
- 교체일의 일간 수익률은 누적에서 뺀다(0을 더한다). `ret`에서는 NaN이다.
- LTD는 `trading_sessions`로 계산하므로 아직 오지 않은 달의 LTD도 미리 안다. `close.index`가 인도월 도중에 끝나면 그달의 LTD는 달력(`trading_sessions`를 그달 끝까지 늘린 것)으로 계산한다.
- 불변 조건: `log_price`와 `ret`의 t까지의 값은 t 이후의 종가를 바꿔도 같다.
- 원자료 `prices.parquet`은 읽기만 한다.

#### `coffee/targets.py`

```python
SIGMA_SPAN = 20   # EWMA span(거래일)
SIGMA_MIN = 20    # σ_t를 내는 데 필요한 최소 관측 수

def realized_sigma(ret: pd.Series) -> pd.Series:
    """σ_t = t까지의 보정 일간 수익률의 EWMA 표준편차(span 20, 관측 20개 이상). NaN(교체일, 종가 없는 날)은 건너뛴다."""

def base_targets(adjusted: pd.DataFrame, close: pd.Series, horizons=HORIZONS) -> pd.DataFrame:
    """돌려주는 열 (h는 horizons의 값마다):
    - y_{h}: L[t+h] − L[t]. 기준일이나 목표일에 종가가 없으면 NaN.
    - z_{h}: y_{h} / σ_t. σ_t가 0이거나 NaN이면 NaN(무한대를 내지 않는다).
    - target_date_{h}: h번째 다음 거래일. 축을 넘으면 NaT.
    - sigma: σ_t.
    - m_1: ln(mean_{s ∈ 다음 달} exp(L_s)) − L_t. 기준일 t가 그달의 마지막 거래일일 때만 값이 있다.
      다음 달의 거래일이 축에 모두 있어야 하고, 평균은 종가가 있는 날의 L로 낸다. 기준일에 종가가 없으면 NaN.
    - target_date_m: 다음 달의 마지막 거래일(m_1이 NaN이면 NaT).
    """
```

- 상승 라벨은 타깃이 0보다 크다는 것이다. y와 z가 모두 유효한 행에서 두 라벨은 같다.
- "다음 달이 축에 모두 있다"는 것은 축의 마지막 날이 다음 달의 마지막 거래일 이후라는 뜻이다. 그렇지 않으면 m_1은 NaN이다(완료 기준 4c).

#### `coffee/validation.py`

```python
PERIODS = {"explore": (2012, 2019), "rehearsal": (2020, 2021), "sealed": (2022, 2026)}
OPENINGS = ROOT / "notebooks" / "period_openings.jsonl"   # 개봉 기록(JSON Lines). 처음 열 때 생긴다
N_RESAMPLE = 1000   # 블록 bootstrap 횟수이자 무작위 기준선의 시행 횟수. 인자로 바꿀 수 없다
SEED = 42

def explore_folds(data, features: list[str], target: str, target_date: str) -> list[tuple[int, np.ndarray, np.ndarray]]:
    """탐색 구간의 (평가 연도, 학습 행 번호, 평가 행 번호) 목록. 구간을 고르는 인자가 없다."""

def walk_forward(data, folds, model_class, config: dict, target: str) -> pd.DataFrame:
    """fold마다 model_class(**config)로 새 모델을 만들어 학습 행으로 fit하고 평가 행을 예측한다.
    모델을 만드는 것은 이 함수이고 config는 모든 fold에 같은 값이 넘어간다(fold마다 깊은 복사본).
    모델은 기존 모델들과 같은 fit(data, rows, y) / predict(data, rows)를 가진다.
    돌려주는 표(평가 행마다 한 줄, 인덱스는 기준일): y(타깃의 실제 값), pred(예측),
    year(평가 연도), train_up_rate(그 fold 학습 행에서 타깃이 0보다 큰 비율)."""

def open_period(period: str, run: str, candidate: str, reason: str, data, features, target, target_date,
                model_class, config: dict, score, log_path=OPENINGS) -> dict:
    """리허설·봉인 구간을 연다. period는 "rehearsal" 또는 "sealed"만 받는다. run은 Run의 이름이다(예: "run-2").
    그 구간의 fold로 walk_forward를 실행하고 score(평가 표)의 결과(dict)를 돌려준다.
    score가 받는 것은 walk_forward가 돌려준 표뿐이다. 그 구간 평가 행의 값만 들어 있다.
    기록 파일에는 열 때마다 한 줄을 덧붙인다:
    {"opened_at", "period", "run", "candidate", "reason", "model", "config", "result", "error"}.
    walk_forward나 score가 예외를 내도 기록은 남는다(result는 null, error는 예외의 종류). 그 뒤 예외를 그대로 올린다.
    열 수 있는 횟수: 봉인 구간은 기록에 "sealed" 항목이 하나라도 있으면, 리허설 구간은 같은 run의
    "rehearsal" 항목이 있으면 RuntimeError를 내고 시작하지 않는다(실패한 시도도 한 번으로 센다)."""

def binary_verdict(up, prob_up, base_rate, block: int) -> dict:
    """2분류 판정. up: 실제 상승 여부(0/1), prob_up: 상승 확률, base_rate: 행마다 그 fold 학습 구간의 상승 비율.
    block은 블록 bootstrap의 블록 길이(예측 주기 h).
    돌려주는 값: auc, auc_q05(원형 블록 bootstrap N_RESAMPLE회의 5% 분위), auc_valid(AUC를 계산할 수 있던
    bootstrap 표본의 비율), f1_macro, f1_always_up, f1_always_down,
    f1_random(base_rate로 뽑은 무작위 예측 N_RESAMPLE회의 macro-F1 평균, seed 고정), brier, base_brier,
    pass_auc, pass_f1(f1_macro > 세 기준선의 최댓값), pass_brier(brier < base_brier),
    undetermined, passed."""
```

- fold 규칙(모든 구간 공통): 평가 연도 Y의 학습 행은 기준일이 `TRAIN_START`(2006-01-01) 이후이고 목표일이 Y−1년 12월 31일 이하다. 평가 행은 기준일이 Y년이고 목표일이 그 구간의 마지막 해 12월 31일 이하다. 두 쪽 모두 `features`와 `target`에 결측이 없는 행만 쓴다.
- 예측 클래스는 `prob_up ≥ 0.5`면 상승이다.
- 판정 불가: 실제 값에 한 클래스만 있거나, 한 클래스만 든 bootstrap 표본을 빼고 남은 표본이 절반(`auc_valid < 0.5`)이 안 되면 `undetermined`는 True, `auc_q05`는 NaN, `pass_auc`와 `passed`는 False다. 그 밖에는 한 클래스만 든 표본을 빼고 남은 표본으로 5% 분위를 낸다. `pass_auc`는 `auc_q05 > 0.5`다.
- 블록 bootstrap은 기존 `evaluate._block_samples`를 쓴다(같은 일을 하는 구현을 둘 두지 않는다).
- 리허설·봉인 구간의 fold를 내는 함수는 모듈 밖에 공개하지 않는다(`_period_folds`). 밖에서는 `open_period`로만 닿고, `open_period`는 fold와 표 전체를 호출자의 코드에 넘기지 않는다. 호출자가 넘기는 것은 모델 클래스, 고정된 설정, 채점 함수뿐이고 채점 함수는 그 구간의 평가 표만 받는다.
- 탐색 구간의 실험도 같은 `walk_forward(data, explore_folds(...), model_class, config, target)`를 쓴다. 평가를 돌리는 방법은 하나다.
- 이 장치의 한계: 실수로 봉인 자료를 보거나 설정을 바꾸는 것을 막는다. 고의로 우회하는 것(모듈의 내부 함수를 직접 부르기, 기록 파일을 지우기, 모델 클래스 안에서 설정을 무시하기)까지는 막지 않는다. 그것은 개봉 기록을 git에 남기고 리뷰에서 보는 것으로 다룬다(사용자 결정, 2026-12-03).
- 오류: `open_period`에 "explore"나 모르는 이름을 주면 `ValueError`. `candidate`나 `reason`이 빈 문자열이면 `ValueError`.

#### `coffee/sources.py`, `configs/settings.yaml`

```yaml
# 후보 소스. 예측에 쓸지는 Run 2에서 정한다. 일일 배치(source_jobs)는 이 목록을 읽지 않는다.
candidates:
  dollar_symbol: "DX-Y.NYB"                            # ICE 달러 인덱스 (Yahoo Finance). 관측 다음 날부터 쓴다
  macro:
    vix: {series: VIXCLS, assumed_lag_days: 1}         # CBOE 변동성 지수 (FRED)
  cot:
    url: "https://publicreporting.cftc.gov/resource/6dca-aqww.csv"   # CFTC COT Legacy (선물만)
    market_code: "083731"                              # Coffee C
    availability_lag_days: 7                           # 평소: 집계일 + 7일(다음 주 같은 요일)부터 쓴다
    # 공개가 늦어진 집계분. 집계일이 from–to인 행은 available부터 쓴다(근거: research/03-cot-release.md).
    delayed:
      # 2013년 셧다운. 10-08–10-29 집계분은 개별 공개일을 확인하지 못해 정상 일정으로 돌아온 날을 쓴다
      - {from: "2013-10-01", to: "2013-10-01", available: "2013-10-25"}
      - {from: "2013-10-08", to: "2013-10-29", available: "2013-11-08"}
      # 2018–2019년 셧다운. 첫 집계분만 공개일이 공지됐다. 나머지는 정상 일정으로 돌아온 날을 쓴다
      - {from: "2018-12-24", to: "2018-12-24", available: "2019-02-01"}
      - {from: "2018-12-31", to: "2019-02-26", available: "2019-03-08"}
      # 2023년 ION 사이버 사고. 집계분마다 공개일이 공지됐다
      - {from: "2023-01-31", to: "2023-01-31", available: "2023-02-24"}
      - {from: "2023-02-07", to: "2023-02-07", available: "2023-03-03"}
      - {from: "2023-02-14", to: "2023-02-14", available: "2023-03-08"}
      - {from: "2023-02-21", to: "2023-02-21", available: "2023-03-10"}
      - {from: "2023-02-28", to: "2023-02-28", available: "2023-03-14"}
      - {from: "2023-03-07", to: "2023-03-07", available: "2023-03-16"}
      - {from: "2023-03-14", to: "2023-03-14", available: "2023-03-21"}
      # 2025년 셧다운. 집계분마다 공개일이 공지됐다(CFTC 보도자료 9147-25)
      - {from: "2025-09-30", to: "2025-09-30", available: "2025-11-19"}
      - {from: "2025-10-07", to: "2025-10-07", available: "2025-11-21"}
      - {from: "2025-10-14", to: "2025-10-14", available: "2025-11-25"}
      - {from: "2025-10-21", to: "2025-10-21", available: "2025-12-02"}
      - {from: "2025-10-28", to: "2025-10-28", available: "2025-12-05"}
      - {from: "2025-11-04", to: "2025-11-04", available: "2025-12-09"}
      - {from: "2025-11-10", to: "2025-11-10", available: "2025-12-10"}
      - {from: "2025-11-18", to: "2025-11-18", available: "2025-12-12"}
      - {from: "2025-11-25", to: "2025-11-25", available: "2025-12-15"}
      - {from: "2025-12-02", to: "2025-12-02", available: "2025-12-17"}
      - {from: "2025-12-09", to: "2025-12-09", available: "2025-12-19"}
      - {from: "2025-12-16", to: "2025-12-16", available: "2025-12-23"}
      # 정정된 집계분. 정정 공지일부터 쓴다(근거: research/04-cot-revisions.md)
      - {from: "2010-05-18", to: "2010-05-18", available: "2010-05-27"}   # Coffee C를 이름으로 밝힌 정정
      - {from: "2012-11-27", to: "2012-11-27", available: "2012-12-05"}   # 계약을 밝히지 않은 정정. 포함된 것으로 본다
      - {from: "2019-03-26", to: "2019-03-26", available: "2019-04-03"}   # Coffee C를 이름으로 밝힌 정정
```

```python
def fetch_cot(start: date, end: date) -> pd.DataFrame:
    """CFTC COT Legacy의 Coffee C 주간 포지션. 열: date(집계일), noncomm_long, noncomm_short,
    comm_long, comm_short, open_interest. 필요한 열이 없거나 숫자로 바꿀 수 없으면 SourceError."""

def candidate_jobs():
    """source_jobs와 같은 형식의 후보 소스 목록: candidate_dollar(fetch_yahoo), candidate_vix(fetch_macro), candidate_cot."""

def update_all(end, directory=SOURCES_DIR, jobs=None) -> list[dict]:   # jobs 기본값은 source_jobs()
def load_sources(directory=SOURCES_DIR, jobs=None) -> dict:            # jobs 기본값은 source_jobs()

def latest_closed_day(now: datetime) -> date:
    """23:00 UTC 마감이 지난 가장 최근 날짜. (now를 UTC로 바꾼 시각 − 23시간)의 날짜다."""
```

- `python -m coffee.sources`는 운영 목록과 후보 목록을 차례로 받는다. 수집 끝 날짜는 `latest_closed_day(지금)`이다(지금은 `date.today() − 1`이라 아직 마감하지 않은 거래일의 가격을 받을 수 있다). 소스마다 이름, 상태, 마지막 유효 날짜를 한 줄씩 출력한다.
- 수집 명령은 끝에서 가격의 마지막 유효 날짜를 "마감된 최신 거래일"과 대조한다. 마감된 최신 거래일은 `features.trading_sessions`의 거래일 가운데 `latest_closed_day(지금)` 이하인 마지막 날이다. 둘을 한 줄로 출력하고(`prices: 마지막 날짜 …, 마감된 최신 거래일 …`), 가격이 더 오래됐으면 "가격이 늦다"고 출력하고 종료 코드 1로 끝난다. 수집에 실패한 소스가 있어도 종료 코드 1이다.
- `update_all`은 실패한 소스의 결과에도 기존 파일의 마지막 유효 날짜를 `last_date`로 담는다(파일이 없으면 None). 성공한 소스의 결과는 지금과 같다. `pipeline.py`는 `update_all`을 인자 없이 부르고 결과에서 `source`와 `status`만 읽으므로 동작이 바뀌지 않는다.
- 달러 인덱스는 기존 `fetch_yahoo`를, VIX는 기존 `fetch_macro`를 그대로 쓴다. VIX의 ALFRED 첫 공개 기록은 2010-11-22이고, 그 전은 관측일 + 1일로 가정한다. VIX 종가는 그날 장 마감에 공개되고 수정되지 않는 값이다.
- COT의 기본 지연은 7일이다. 공개는 보통 금요일 15:30 ET(집계일 + 3일)이고, 공휴일 주에는 월요일(+ 6일), 휴일이 겹친 주에는 화요일(+ 7일, 예: 2014-12-23 집계분은 12-30 공개)까지 밀렸다. 집계일이 월요일인 주(2005–2026년에 13번)도 공개는 늦어도 다음 주 월요일(+ 7일)이었다. 공개 시각 15:30 ET는 이 프로젝트의 기준 시각(거래일 23:00 UTC)보다 앞이라, 공개된 날의 기준일부터 쓸 수 있다.
- CFTC가 나중에 정정한 집계분은 정정 공지일부터 쓴다. API가 주는 값은 정정된 값이라, 정정 공지 전에 쓰면 그때 알 수 없던 값을 쓰게 된다. 정정된 집계분도 `delayed` 표에 넣는다(`available`은 정정 공지일). 조사 보고서 `research/04-cot-revisions.md`가 CFTC의 공지 목록(2008-07-18–2025-12-09)을 모두 훑어 찾은 것은 셋이다: 2010-05-18 집계분(2010-05-27 정정)과 2019-03-26 집계분(2019-04-03 정정)은 Coffee C를 이름으로 밝혔고, 2012-11-27 집계분(2012-12-05 정정)은 계약을 밝히지 않아 포함된 것으로 본다. 2018-09-18 집계분의 정정은 집중도 비율만 고친 것이라 넣지 않는다(이 프로젝트는 포지션 수와 미결제약정만 쓴다). 2008-11의 정정은 옵션을 합친 보고서에만 해당한다.
- COT의 `delayed` 표는 조사 보고서 `research/03-cot-release.md`에서 옮겼다. CFTC가 공개일을 공지한 집계분은 그 공개일을, 확인하지 못했거나 추정뿐인 집계분은 그 지연 기간이 끝나 정상 일정으로 돌아온 날을 `available`로 적었다.
- 남는 한계 둘은 노트북 12와 개발 기록에 적는다. CFTC의 지연·정정 공지 목록은 2008-07부터만 있어 2005-01–2008-06의 지연과 정정은 확인하지 못했다(학습 구간에만 해당한다). 처음 공개된 값은 구할 수 없어서, 정정된 집계분은 정정 공지일까지 비워 둘 뿐 정정 전의 값으로 채우지 못한다.

#### `coffee/features.py`

```python
def _price_features(level: pd.Series, daily: pd.Series, min_obs: dict[int, int] | None = None) -> pd.DataFrame:
    """가격 수준(결측 없이 이어진 값)과 일간 로그수익률에서 ret_*, vol_*, log_vol_*, ma_gap_60, vol_ratio_*를 만든다.
    min_obs는 변동성 창(5·20·60거래일)마다 필요한 최소 관측 수다. None이면 창 길이와 같다(지금의 운영 동작)."""

RESEARCH_MIN_OBS = {5: 4, 20: 19, 60: 58}   # 연구 경로: 교체일·종가 없는 날의 결측을 건너뛰고 계산한다

def price_features(prices, sessions) -> pd.DataFrame:      # 기존 시그니처와 출력 그대로. 안에서 _price_features를 부른다

CANDIDATE_FEATURES = ["cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60", "log_vix", "vix_chg_20"]

def candidate_features(sources: dict, sessions) -> pd.DataFrame:
    """후보 소스 피처.
    - cot_net_oi: (noncomm_long − noncomm_short) / open_interest. 쓸 수 있는 날은 집계일 + 7일과
      설정의 delayed 표가 정한 날 가운데 늦은 쪽이다. 쓸 수 있게 된 날부터 14일이 지난 값은 결측이다.
    - cot_net_oi_chg_4w: cot_net_oi의 20거래일 변화.
    - dollar_chg_20, dollar_chg_60: 달러 인덱스 종가의 로그 변화. 관측 다음 날부터 쓴다(페소 환율과 같은 규칙).
    - log_vix, vix_chg_20: VIX의 로그와 그 20거래일 변화. 공개일 다음 날부터 쓴다(기존 거시 지표와 같은 규칙).
    """
```

- 운영 경로의 `price_features`는 `min_obs=None`으로 부르고 지금과 같은 값을 내야 한다(완료 기준 13). 가격 수준을 그대로 넘겨 계산 순서를 바꾸지 않는다.
- 연구 경로(`dataset.build`)는 `min_obs=RESEARCH_MIN_OBS`로 부른다. 보정 일간 수익률은 교체일이 NaN이라, 창 길이만큼의 관측을 요구하면 교체일이 든 창의 변동성이 모두 결측이 된다(60거래일 창에는 교체가 한두 번 들어간다). pandas의 `rolling(...).std()`는 NaN을 빼고 계산하므로 최소 관측 수만 낮추면 교체일을 건너뛴 변동성이 나온다.
- 달러 인덱스는 사용자가 요구한 "최소 1영업일 지연"을 "관측일 + 1일 이후 첫 거래일부터 쓴다"로 지킨다. 기준일의 값은 전 거래일 이전의 종가다.

#### `coffee/dataset.py`

```python
def build(sources: dict) -> pd.DataFrame:
    """거래일 하나가 한 행인 연구용 표. sources는 운영 소스와 후보 소스를 모두 담는다.
    열: close(원자료 종가), log_price, ret, roll_day, delivery_window(rollover.adjusted_prices),
    보정 가격으로 계산한 가격 피처(_price_features(exp(log_price), ret, RESEARCH_MIN_OBS)),
    기존 거시·기후·기후 요약·주기 피처, CANDIDATE_FEATURES, base_targets의 열."""
```

- 오류 시세 정리(`features.clean_sources`)는 운영 경로와 같이 먼저 적용한다. 후보 소스는 이 Run에서 정리 대상에 넣지 않는다. 달러 인덱스는 페소 환율처럼 Yahoo 자료라서 오류 시세가 있을 수 있다. 노트북 12에서 기존 규칙(일간 변화의 IQR 울타리 20배)에 걸리는 값의 수를 세어 보고하고, 정리 대상에 넣을지는 그 결과를 사용자에게 올려 정한다.
- 뉴스 점수는 이 표에 넣지 않는다(Run 5).

### 데이터 흐름

```
수집: python -m coffee.sources ─→ data/sources/*.parquet (운영 13개 + candidate_dollar, candidate_vix, candidate_cot)
                                         │
load_sources(jobs=운영+후보) ─→ dataset.build
   ├─ rollover.adjusted_prices(close) ─→ log_price, ret, roll_day, delivery_window
   ├─ features._price_features(exp(log_price), ret, RESEARCH_MIN_OBS)   가격 피처(보정 가격 기준)
   ├─ features.macro_features / climate_features / climate_summary / cycle_features   (기존 그대로)
   ├─ features.candidate_features                      후보 소스 피처
   └─ targets.base_targets                             y_h, z_h, m_1, 목표일, sigma
                                         │
validation.explore_folds ─→ 노트북 10–12 (2019-12-31까지의 통계만)
validation.open_period   ─→ notebooks/period_openings.jsonl (이 Run에서는 열지 않는다. 기록 파일은 git에 올린다)

운영(바뀌지 않음): pipeline.daily ─→ update_all() ─→ load_sources() ─→ features.build_dataset ─→ 동결 모델
```

### 가설과 규칙 (노트북 11의 첫 셀에 글자 그대로 옮긴다)

자료는 2006-01-01부터 2019-12-31까지다. 목표일이 2019-12-31을 넘는 행은 쓰지 않는다. 예측 주기는 5·20·60거래일이다. 겹치는 표본의 검정은 겹치지 않는 표본(h번째 행마다 하나)으로 한다.

| 가설 | 검증 방법 | 판정 규칙 |
|---|---|---|
| H1. 보정 로그 가격은 비정상이고 타깃(y_h, z_h, m_1)은 정상이다 | ADF(귀무가설: 단위근), KPSS(귀무가설: 정상) | ADF p < 0.05이고 KPSS p > 0.05이면 정상. 보정 로그 가격이 정상이 아니고 타깃이 모두 정상이면 지지 |
| H2. 월물 교체는 수익률을 왜곡한다 | 교체일 수익률의 평균과 절댓값 평균을 평소 날과 비교(원자료 기준) | 교체일 수익률 평균의 95% bootstrap 구간이 0을 넘으면 지지. 설계 단계에서 이미 본 결과(평균 +1.04%)라서 재현 항목으로 표시한다 |
| H3. 수익률의 방향은 이어지지 않고 크기는 이어진다 | 보정 일간 수익률, 그 부호(+1, −1, 0인 날은 뺀다), 그 절댓값 각각의 Ljung-Box 검정(시차 20) | 수익률과 부호가 모두 p > 0.05이고 절댓값이 p < 0.05이면 지지. 원자료의 수익률과 절댓값은 기존 노트북 01에서 본 결과다 |
| H4. 변동성으로 나누면 시기별 분산이 고르게 된다 | 연도별 표준편차의 최댓값/최솟값 비와 초과 첨도를 y_h와 z_h에서 비교. m_1은 표본이 해마다 12개 이하라서 연도 대신 두 시기(2006–2012, 2013–2019)의 표준편차 비를 함께 적는다 | 세 예측 주기 모두에서 z_h의 비가 y_h보다 작으면 지지. m_1의 값은 판정에 넣지 않고 표에만 적는다 |
| H5. 달력월 평균끼리의 변화에는 Working 효과가 있고 m_1에는 없다 | ln(A_{m+1}/A_m)과 m_1 각각의 1차 자기상관, "월말 종가가 월평균보다 높으면 상승" 규칙의 방향 적중률. 랜덤워크 시뮬레이션과 실제 자료 | 실제 자료에서 달력월 평균끼리의 변화는 자기상관의 95% 구간이 0을 넘고 적중률이 60%를 넘으며, m_1은 자기상관의 95% 구간이 0을 포함하고 적중률의 95% 구간이 50%를 포함하면 지지 |
| H6. 상승 비율은 해마다 크게 달라서 기준선은 학습 구간의 비율이어야 한다 | 연도별 상승 비율(y_20), 원자료와 보정 가격의 전체 상승 비율 비교 | 연도별 상승 비율의 최댓값과 최솟값의 차가 20%p 이상이면 지지 |

기본 타깃 선택 규칙: 후보마다 명세의 세 조건을 판정한다.

1. 정상성 검정을 통과한다: H1의 판정에서 정상이다. y_h와 z_h는 세 예측 주기 모두에서, m_1은 그 하나에서.
2. 알려진 가격 왜곡이 없다. 아래 셋을 모두 만족해야 한다.
   - 보정 가격으로 계산했다(세 후보 모두 해당).
   - 타깃을 만드는 방식이 자기상관을 만들어 내지 않는다: 겹치지 않는 표본의 1차 자기상관의 95% bootstrap 구간이 0을 포함한다. y_h와 z_h는 세 예측 주기 모두에서, m_1은 그 하나에서.
   - 타깃의 바탕인 보정 일간 수익률에 오류 시세로 보이는 날이 없다: 기존 오류 시세 규칙(`features.replace_spikes`와 같은 기준. 일간 변화가 그 전까지의 변화로 만든 IQR 울타리 20배 밖)에 걸리는 날이 2006–2019년에 없다. 걸리는 날이 있으면 날짜와 값을 표로 내고, 세 후보 모두 이 조건을 "왜곡 있음"으로 판정한다. 커피 가격은 고치지 않는다는 규칙이 있으므로(`AGENTS.md`) 어떻게 할지는 사용자에게 올린다.
3. 구매 결정으로 설명할 수 있다: 계산 전에 적어 둔 아래 설명이 타깃의 정의와 맞는다. y_h는 "h거래일 뒤에 사면 지금보다 싼가 비싼가", z_h는 "그 변화가 요즘의 하루 변동 폭에 비해 큰가", m_1은 "다음 달 평균 가격에 사면 지금보다 싼가 비싼가". 세 후보 모두 이 조건을 만족하는 것으로 본다.

우선순위는 z_h, y_h, m_1이다. 세 조건을 모두 만족하는 첫 후보를 기본 타깃으로 고른다. 아무 후보도 만족하지 않으면 고르지 않고 사용자에게 올린다. 탐색 구간에 미확인 교체일(노트북 10의 분류)이 있으면 그 수와 그 교체일을 포함하는 평가 행의 비율을 예측 주기별로 함께 적는다. 고르지 않은 후보도 표에 조건별 판정과 겹치지 않는 표본의 수를 적는다. 결과가 "판단 불가"인 가설은 그대로 적는다.

피처 정상성 규칙(노트북 12): 같은 판정(ADF p < 0.05이고 KPSS p > 0.05)을 2006–2019년의 피처마다 적용한다. 정상이 아닌 피처는 셋 중 하나로 처리를 적는다. 수준값이면 변화량으로 바꿀 것을 제안, 만든 방식 때문에 범위가 정해진 값(주기의 sin·cos, 비율)이면 그대로 두는 이유, 그 밖이면 제외 제안. 이 Run은 표와 처리 방침까지만 만들고, 피처 목록을 바꾸는 것은 Run 2의 일이다.

### 위협 모델 (보안 분야)

- **신뢰 경계:** CFTC 공개 API의 CSV 응답, Yahoo Finance의 응답(기존 `fetch_yahoo`를 새 기호에 씀), FRED/ALFRED의 JSON 응답(기존 `fetch_macro`를 새 시리즈에 씀). 모두 남이 쓴 값이다.
- **자산:** `.env`의 `FRED_API_KEY`. 개인정보는 없다.
- **위협과 대응:**
  - 변조·깨진 응답: 필요한 열이 없거나 숫자가 아니면 `SourceError`를 내고 파일을 쓰지 않는다(기존 `update_parquet`은 임시 파일에 쓴 뒤 바꾼다). 응답 내용을 코드로 실행하거나 파일 경로로 쓰지 않는다. 파일 이름은 설정에서만 온다.
  - 정보 노출: `SourceError` 메시지에 URL, 요청 매개변수, API 키를 넣지 않는다(기존 `_get`의 규칙). COT 요청에는 키가 없다.
  - 서비스 거부: 기존 `_get`의 시간 제한과 재시도 3회를 쓴다.
  - 위장·부인·권한 상승: 해당 없음(공개 자료를 읽기만 하고, 쓰는 곳은 로컬 Parquet뿐이다).
- **악용 사례 → 테스트:** 열이 빠진 COT 응답, 숫자 자리에 문자가 든 응답을 주면 `SourceError`가 나고 기존 파일이 그대로다.
- **새 외부 서비스 연동의 승인:** CFTC COT Legacy, Yahoo `DX-Y.NYB`, FRED `VIXCLS`를 사용자가 2026-12-03에 승인했다(달러 인덱스는 계획 리뷰 뒤 FRED `DTWEXBGS`에서 바꿨다).

### 옮기는 방식 (마이그레이션 분야)

- 확장만 한다. 새 모듈과 새 노트북을 옛 경로 옆에 더하고, 옛 경로(`features.targets`, `features.build_dataset`, `evaluate.py`, 노트북 01–07, `settings.yaml`의 `periods`)는 그대로 둔다.
- 이 Run은 노트북과 코드를 지우지 않는다(명세의 완료 기준 15와 제약 "기존 노트북"). 기존 코드에는 동작을 바꾸지 않는 리팩터링만 한다(`price_features`에서 `_price_features`를 떼는 것 하나). 노트북 01–07은 운영 모델 `2026-10-06`의 근거이고 `coffee.portfolio`와 `tests/test_portfolio.py`가 그 결과와 `periods`를 읽는다. 축소(옛 경로 삭제)는 서비스를 바꾸는 Run 6–8에서 한다.
- 데이터를 지우는 단계와 되돌릴 수 없는 단계가 없다. 되돌릴 때는 이 Run의 커밋을 revert한다. `data/sources/candidate_*.parquet`은 git 밖의 파일이라 지우면 끝이다.

### 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 교체일은 거래소 규칙(인도월의 끝에서 9번째 거래일의 다음 거래일)으로 계산한다 | 사용자 승인(2026-12-03). 규칙이라 예측 시점에도 미리 안다. 프로젝트 달력으로 계산한 LTD가 거래량 급증일과 109회 중 106회 일치한다 | 거래량 급증을 교체일로 쓴다: 그날이 지나야 알 수 있고, 급증일의 가격은 아직 옛 월물이다(`research/01-rollover.md` Q1) |
| 교체일의 하루 수익률을 누적에서 뺀다 | 개별 월물 가격을 무료로 구할 수 없다(`research/01-rollover.md` Q3). 로그 지수로 누적하면 h일 수익률의 표본이 줄지 않는다 | 교체일을 결측으로 두고 h일 수익률을 합으로 계산: 표본이 연쇄로 사라진다(사용자 지적) |
| 인도 구간은 고치지 않고 `delivery_window` 열로 표시한다 | 사용자 승인. 2005–2019년에 이 구간의 하루 변동 폭은 평소와 비슷했다(절댓값 평균 1.48% 대 1.47%) | 인도 구간의 행을 뺀다: 거래일의 약 38%를 잃는다 |
| 새 코드는 옛 경로 옆에 새 모듈로 둔다 | 운영 출력을 바꾸지 않는다는 명세의 제약. 아래 형태 비교 | 옛 함수에 플래그를 더한다 |
| 구간(`PERIODS`)은 `validation.py`의 상수로 둔다 | 명세가 정한 연구 규칙이고 실행 환경에 따라 바뀌는 값이 아니다. `settings.yaml`의 `periods`(옛 구간)와 섞이지 않는다 | `settings.yaml`에 넣는다: 옛 `periods`와 이름이 겹치고 `test_portfolio`가 읽는 값 옆에 둘째 구간 정의가 생긴다 |
| 후보 소스는 `candidate_jobs()`로 따로 둔다 | `pipeline.daily`는 `load_sources()`가 목록의 파일이 하나라도 없으면 멈춘다(`sources.py`의 `FileNotFoundError`). 같은 목록에 넣으면 새 소스의 첫 수집 실패가 운영 예측을 멈춘다 | `source_jobs()`에 넣는다 |
| COT는 집계일 + 7일부터 쓰고, 공개가 늦어진 집계분은 예외 표의 날짜부터 쓴다 | 행마다의 실제 공개일은 API에 없다. 평소의 공개는 늦어도 집계일 + 7일이었고(`research/03-cot-release.md` 질문 3), 정부 셧다운과 2023년 사이버 사고 때는 몇 주씩 늦었다(2018-12-24 집계분은 2019-02-01 공개). 예외 표를 두는 것은 사용자 승인(2026-12-03) | + 6일: 사용자가 처음 승인한 값이지만 2014-12-23 집계분(12-30 공개)과 집계일이 월요일인 주에 공개 전의 값을 쓰게 된다. 고정 지연만 쓴다: 지연 기간에 공개 전의 값을 쓰게 된다 |
| 달러 인덱스는 Yahoo `DX-Y.NYB`를 쓴다 | 사용자 승인(2026-12-03, 계획 리뷰 뒤). 실제로 거래되던 지수라 그날 알려진 값이고 2004년부터 있다(2004–2019년 4,038일, 결측 없음) | FRED `DTWEXBGS`: 2019-02-04에 처음 공개되면서 2006년까지 소급된 값이다(FRED의 첫 공개 기록으로 확인). 그 전의 값을 쓰면 미래 참조다 |
| 새 노트북은 10번대로 두고 01–07은 고치지 않는다 | 01–07의 번호와 결과 파일을 README와 화면 자료가 가리킨다. 번호를 다시 매기는 것은 01–07을 지우는 Run 8에서 한다 | 01을 고쳐 쓴다: 01은 2025년까지의 통계를 담고 있어 다시 실행하면 봉인 규칙과 부딪히고, 일부만 지우면 실행 결과와 본문이 어긋난다 |
| 추가 데이터 조사 표는 노트북 12의 본문에 둔다 | 문서 역할(README, architecture, development_log)에 새 문서를 더하지 않는다 | `docs/`에 새 파일 |
| 연구 경로의 변동성 창은 결측을 건너뛴다(최소 관측 수 4·19·58) | 교체일의 수익률이 NaN이라 창 길이만큼 요구하면 교체일이 든 창이 모두 결측이 된다. 5·20거래일 창에는 교체가 많아야 한 번, 60거래일 창에는 두 번까지 든다 | 교체일 수익률을 0으로 넣는다: 변동성이 낮게 나온다. 창 길이만큼 요구한다: 60거래일 변동성이 거의 모든 행에서 결측이 된다 |
| 완료 기준 13번은 저장소에 스크립트를 두지 않고 검증 절차로 확인한다 | 한 번 쓰는 비교에 코드를 남기지 않는다. 절차는 아래 "운영 출력 불변의 확인"에 있다 | 비교 스크립트를 저장소에 넣는다 |

### [Hard] 형태 비교

**형태 A (고름): 옛 경로 옆에 새 모듈.** `rollover.py`, `targets.py`, `validation.py`, `dataset.py`를 새로 만든다. `features.build_dataset`과 `evaluate.fold_rows`는 건드리지 않고, 가격 피처 계산만 `_price_features`로 떼어 두 경로가 같이 쓴다. 후보 소스는 `candidate_jobs()`로 따로 둔다.

**형태 B (버림): 옛 함수를 제자리에서 넓힌다.** `build_dataset(sources, adjusted=False)`, `targets(close, adjusted=None)`, `fold_rows(..., period=None)`처럼 인자를 더하고 `settings.yaml`의 `periods`를 새 구간으로 바꾼다. 후보 소스는 `source_jobs()`에 넣는다.

| 기준 | 형태 A | 형태 B |
|---|---|---|
| 상태마다 주인이 하나인가 | 옛 타깃은 `features.targets`, 새 타깃은 `targets.py`. 구간은 옛것이 `settings.periods`, 새것이 `validation.PERIODS`. 주인이 겹치지 않는다 | 한 함수가 플래그에 따라 두 정의를 낸다. `periods`를 바꾸면 `test_portfolio`와 화면 자료가 가리키는 옛 구간의 주인이 사라진다 |
| 일마다 방법이 하나인가 | Run 6까지 "데이터셋을 만드는 방법"이 둘이다(운영용, 연구용). 가격 피처 계산은 하나로 합쳤다 | 함수는 하나지만 안에서 갈라진다. 실질은 같다 |
| 호출하는 쪽이 알아야 할 것이 적은가 | 노트북은 `dataset.build`와 `validation`만 알면 된다. 운영은 아무것도 바뀌지 않는다 | 호출마다 플래그를 맞게 넘겨야 한다. 빠뜨리면 조용히 옛 타깃으로 계산한다 |

형태 A를 고른다. 형태 B는 운영 함수의 본문을 바꾸므로 완료 기준 13번(운영 출력 불변)이 위험해지고, 플래그를 빠뜨렸을 때 오류 없이 틀린 결과가 나온다. 형태 A에서 Run 6까지 방법이 둘인 것은 확장 뒤 축소의 중간 상태이고, 지울 곳이 파일 단위로 뚜렷하다. 두 형태가 비등하지 않아 대안 설계 비교는 하지 않았다.

### 운영 출력 불변의 확인 (완료 기준 13)

검증 단계와 검토 단계에서 Orchestrator가 실행한다. 명세 검토에서 실행 가능함을 확인한 절차다.

1. `git archive main`으로 `main`의 코드를 저장소 밖 임시 폴더에 푼다.
2. 임시 폴더와 이 브랜치 각각에서 같은 `data/sources`를 읽어 `load_sources() → build_dataset → add_news(빈 뉴스) → 동결 모델 2026-10-06의 예측`을 계산한다. 기준일은 자료의 마지막 거래일이다.
3. 세 예측 주기의 출력 전체를 JSON으로 만들어 SHA-256을 비교한다. 같아야 한다.

## 루프 계획

계획한 루프 수: 2

담당 표기: Worker 1은 antigravity `gemini-4-neon-high`, Worker 2는 claude `claude-opus-5-5`. 테스트를 쓴 Worker와 그 구현을 맡는 Worker를 엇갈리게 둔다. 구현 Task의 수정 가능한 파일에는 테스트 파일이 없다.

검증 명령에서 쓰는 이름:

- `PY`: `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`
- `기존 테스트`: `PY -m pytest --ignore=tests/test_rollover.py --ignore=tests/test_targets.py --ignore=tests/test_validation.py --ignore=tests/test_candidates.py --ignore=tests/test_dataset.py`. 이 Run이 더하는 테스트 파일 다섯을 모두 뺀 것이다. 다른 Task가 같은 때에 새 테스트 파일을 더해도 결과가 달라지지 않는다.
- `노트북 실행 <파일>`: `PY -m nbconvert --to notebook --execute --inplace <파일>`

### 루프 1: 토대 코드

물결 A(1-1, 1-2) → 물결 B(1-3, 1-4) → 물결 C(1-5, 1-6) → 물결 D(1-7 다음에 1-8). 물결 A, B, C의 두 Task는 동시에 돈다.

테스트 Task가 끝난 직후에는 새 테스트 파일이 실패한다(모듈이나 함수가 아직 없다). 구현 Task가 끝나면 통과한다. 그 사이에도 `기존 테스트`는 계속 통과해야 한다.

#### Task 1-1: 보정 가격과 기본 타깃의 테스트

- **담당:** Worker 1
- **설명:** 위 "경계와 인터페이스"의 `coffee/rollover.py`, `coffee/targets.py` 계약을 검증하는 테스트를 쓴다. 구현은 하지 않는다. 합성 가격 계열을 테스트 안에서 만든다.
- **맡은 완료 기준:**
  - 2. `coffee` 패키지에 보정 가격을 만드는 함수가 있고, 테스트가 다음을 확인한다. (a) 지정한 교체일의 월물 사이 가격 차이가 보정 수익률에 들어가지 않는다. 개별 월물로 보정한 경우에는 교체일의 보정 수익률이 같은 월물끼리의 수익률과 같고, 교체일 추정으로 대신한 경우에는 지정한 교체일의 하루 수익률이 누적에서 빠진다. 교체일을 아는 합성 자료로 확인한다. (b) 교체일 때문에 h거래일 수익률이 결측이 되지 않는다. (c) 기준일 t까지의 보정 수익률은 t 이후의 원자료를 바꿔도 같다. (d) 원자료 가격 파일은 바뀌지 않는다. (확인: `PY -m pytest`의 해당 테스트)
  - 4. `coffee` 패키지에 기본 타깃 세 가지(로그수익률, 변동성 정규화 수익률, 월평균 변화)를 만드는 함수가 있고, 테스트가 다음을 확인한다. (a) σ_t는 t 이후의 가격을 바꿔도 같다. (b) 로그수익률과 변동성 정규화 수익률의 상승/하락 라벨이 두 타깃이 모두 유효한 모든 행에서 같다. (c) 목표일이 자료 끝을 넘는 행의 타깃은 결측이다. (d) σ_t가 0이거나 결측이면 변동성 정규화 수익률은 무한대가 아니라 결측이다. (확인: `PY -m pytest`의 해당 테스트)
- **수락 기준:**
  - [ ] 완료 기준 2의 (a)–(d), 4의 (a)–(d) 각각에 그것만 검사하는 테스트 함수가 하나 이상 있다. 2(a)는 교체일 추정 방식(교체일의 하루 수익률이 누적에서 빠진다)으로 검사한다.
  - [ ] LTD가 인도월의 끝에서 9번째 거래일인지, 교체일에 종가가 없으면 그 뒤 처음 종가가 있는 날이 교체일이 되는지, `delivery_window`가 FND부터 LTD까지인지, m_1이 `ln(mean exp(L)) − L_t`와 같고 월말 기준일에만 값이 있는지 검사하는 테스트가 있다.
  - [ ] 새 테스트는 import 오류로 실패하고, `기존 테스트`는 통과한다.
- **검증 명령:** `PY -m pytest tests/test_rollover.py tests/test_targets.py` (import 오류로 실패해야 한다), `기존 테스트` (통과해야 한다)
- **수정 가능한 파일:** `tests/test_rollover.py`, `tests/test_targets.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-2: 검증 분할과 판정의 테스트

- **담당:** Worker 2
- **설명:** `coffee/validation.py` 계약을 검증하는 테스트를 쓴다. 구현은 하지 않는다. 작은 합성 표(거래일 축, 피처 하나, 타깃과 목표일)를 테스트 안에서 만든다. 개봉 기록은 `tmp_path`에 쓴다.
- **맡은 완료 기준:**
  - 8. `coffee` 패키지에 탐색·리허설·봉인 분할이 있고, 테스트가 다음을 확인한다. (a) 탐색용 분할은 인자를 주지 않으면 평가 기준일이나 목표일이 2019-12-31을 넘는 행을 돌려주지 않는다. 리허설 구간의 평가 행도 목표일이 2021-12-31을 넘으면 빠진다(예: 기준일 2021-12-30, 목표일 2022-01-03인 행). (b) 각 fold의 학습 행에는 목표일이 그 fold의 학습 구간 끝을 넘는 행이 없다. (c) 리허설 구간과 봉인 구간은 명시적으로 요청해야만 열리고, 열 때마다 기록 파일에 날짜, 구간, 후보, 사유, 평가 결과가 한 줄 추가된다. (d) 봉인 구간 평가는 고정된 설정을 받아 해마다 가중치와 스케일러만 다시 맞추고, 설정은 fold 사이에 바뀌지 않는다. (확인: `PY -m pytest`의 해당 테스트)
  - 10. `coffee` 패키지에 2분류 판정 함수가 있다. 판정 대상은 평가 구간의 모든 행에 상승 또는 하락을 내는 예측이다. 판정은 세 조건을 모두 만족하는 것이다: ① ROC-AUC의 블록 bootstrap 5% 분위가 0.5보다 크다(단측 5% 검정). ② macro-F1이 "늘 상승", "늘 하락", "기본 비율로 무작위" 세 기준선 중 가장 높은 것보다 높다. "기본 비율로 무작위"는 학습 구간의 상승 비율로 뽑은 무작위 예측 1,000회(seed 고정)의 macro-F1 평균이다. ③ 확률의 Brier 점수가 "학습 구간의 상승 비율" 기준선보다 낮다. 테스트가 무작위 점수는 탈락하고 신호를 심은 합성 자료는 통과함을 확인한다. (확인: `PY -m pytest`의 해당 테스트)
- **수락 기준:**
  - [ ] 완료 기준 8의 (a)–(d)에 각각 테스트가 있다. 8(a)는 경계 행(기준일 2021-12-30, 목표일 2022-01-03)을 직접 만든다. 8(c)는 모델이나 채점 함수가 예외를 내도 기록 한 줄이 남는 것(result는 null, error가 있다), 채점 함수가 받는 표에 그 구간 밖의 행이 없는 것, 봉인 구간을 두 번째로 열거나 같은 run에서 리허설을 두 번째로 열면 `RuntimeError`가 나고 모델이 만들어지지 않는 것을 검사한다. 8(d)는 fold마다 `model_class(**config)`로 새 모델이 만들어지는 것, 한 fold의 모델이 받은 설정을 고쳐도 다음 fold가 원래 설정을 받는 것, 설정이 기록에 남는 것을 검사한다.
  - [ ] 완료 기준 10에 테스트가 있다: 무작위 점수는 탈락, 신호를 심은 자료는 통과, 두 번 불러도 같은 결과, 무작위 기준선의 시행 횟수가 1,000인 것, 실제 값에 한 클래스만 있거나 유효한 bootstrap 표본이 절반이 안 되면 `undetermined`인 것.
  - [ ] `open_period`가 "explore"·모르는 구간·빈 후보·빈 사유에 `ValueError`를 낸다. 새 테스트는 import 오류로 실패하고, `기존 테스트`는 통과한다.
- **검증 명령:** `PY -m pytest tests/test_validation.py` (import 오류로 실패해야 한다), `기존 테스트` (통과해야 한다)
- **수정 가능한 파일:** `tests/test_validation.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-3: 보정 가격과 기본 타깃 구현

- **담당:** Worker 2
- **설명:** `coffee/rollover.py`와 `coffee/targets.py`를 계약대로 구현해 Task 1-1의 테스트를 통과시킨다. 테스트 파일은 고치지 않는다. 테스트가 계약과 어긋난다고 판단하면 고치지 말고 질문한다.
- **맡은 완료 기준:** 2, 4 (문장은 Task 1-1과 같다)
- **수락 기준:**
  - [ ] `tests/test_rollover.py`, `tests/test_targets.py`가 모두 통과한다.
  - [ ] 실제 `data/sources/prices.parquet`으로 `adjusted_prices`를 돌려 교체일 수와 2005–2019년 교체일 수익률(원자료 기준)의 평균을 결정 기록에 적는다(설계 단계의 값: LTD 109개, 평균 +1.04%).
  - [ ] `기존 테스트`가 통과한다.
- **검증 명령:** `PY -m pytest tests/test_rollover.py tests/test_targets.py`, `기존 테스트`
- **수정 가능한 파일:** `coffee/rollover.py`, `coffee/targets.py`
- **선행 Task:** 1-1
- **분야:** 인터페이스
- **크기:** S

#### Task 1-4: 검증 분할과 판정 구현

- **담당:** Worker 1
- **설명:** `coffee/validation.py`를 계약대로 구현해 Task 1-2의 테스트를 통과시킨다. 테스트 파일은 고치지 않는다.
- **맡은 완료 기준:** 8, 10 (문장은 Task 1-2와 같다)
- **수락 기준:**
  - [ ] `tests/test_validation.py`가 모두 통과한다.
  - [ ] 블록 bootstrap은 `coffee.evaluate._block_samples`를 쓴다. 저장소에 `notebooks/period_openings.jsonl`이 생기지 않았다.
  - [ ] `기존 테스트`가 통과한다.
- **검증 명령:** `PY -m pytest tests/test_validation.py`, `기존 테스트`
- **수정 가능한 파일:** `coffee/validation.py`
- **선행 Task:** 1-2
- **분야:** 인터페이스
- **크기:** S

#### Task 1-5: 후보 소스 수집의 테스트

- **담당:** Worker 1
- **설명:** `fetch_cot`, `candidate_jobs`, `update_all`·`load_sources`의 `jobs` 인자, `latest_closed_day`, 수집 명령의 출력을 검증하는 테스트를 쓴다. 후보 피처의 시점 규칙은 Task 1-6이 맡는다(구현을 맡는 Worker와 테스트를 쓰는 Worker를 엇갈리게 하기 위해서다). 외부 요청은 기존 `tests/test_sources.py`처럼 monkeypatch로 대체한다. 구현은 하지 않는다.
- **맡은 완료 기준:**
  - 1. `python -m coffee.sources`를 다시 실행한 결과가 소스마다(가격, 환율, 거시 4종, ENSO, 기상 6곳) 수집 상태와 마지막 날짜로 출력돼 있다. 가격의 마지막 날짜는 실행 시점에 마감된 최신 거래일이다. 실패하거나 늦은 소스가 있으면 그 사유가 `docs/development_log.md`에 있다. `data/`와 `.env`는 git에 올라가지 않았다. (확인: 소스별 상태와 마지막 날짜를 출력하는 명령, `git ls-files -- data .env`의 빈 출력)
  - 12. 조건(무료, 2005년 무렵부터 지금까지, 공개 시점을 알 수 있음)을 통과한 후보 중 최대 3개에 대해 수집기, 시점 규칙, 테스트가 있다. 테스트는 fixture로 "기준일 이후의 원자료를 바꿔도 기준일까지의 값이 같다"를 확인한다. 실제로 수집한 파일이 `data/sources/`에 있고 기간이 조사 표와 맞는다. 통과한 후보가 없으면 그 사실과 이유가 `docs/development_log.md`에 있다. (확인: `PY -m pytest`의 해당 테스트, 수집 파일의 날짜 범위 출력)
- **수락 기준:**
  - [ ] COT 응답 파싱(계약의 열 이름, 미결제약정 포함), 열이 빠지거나 숫자가 아닌 응답에서 `SourceError`가 나고 기존 파일이 그대로인 것, `candidate_jobs`가 `source_jobs`와 겹치지 않고 `update_all()`·`load_sources()`를 인자 없이 부르면 운영 목록만 다루는 것을 검사한다.
  - [ ] `latest_closed_day`가 23:00 UTC 직전과 직후에 하루 차이로 바뀌는 것, 수집이 실패한 소스의 결과에 기존 파일의 마지막 유효 날짜가 담기는 것, 수집 명령이 운영 목록과 후보 목록의 소스마다 상태와 마지막 날짜를 출력하는 것을 검사한다. 주말을 낀 시각(예: 2026-12-06 12:00 UTC)에서 마감된 최신 거래일이 금요일(2026-12-04)로 계산되는 것, 가격의 마지막 날짜가 그보다 오래되면 수집 명령이 "가격이 늦다"고 출력하고 종료 코드 1로 끝나는 것을 검사한다.
  - [ ] 새 테스트는 실패하고(함수가 없다), `기존 테스트`는 통과한다.
- **검증 명령:** `PY -m pytest tests/test_candidates.py` (실패해야 한다), `기존 테스트` (통과해야 한다)
- **수정 가능한 파일:** `tests/test_candidates.py`
- **선행 Task:** 없음 (물결 C에 둔 것은 Worker의 순서 때문이다)
- **분야:** 보안, 인터페이스
- **크기:** S

#### Task 1-6: 후보 피처와 연구용 데이터셋의 테스트

- **담당:** Worker 2
- **설명:** `coffee/dataset.build`, `features._price_features`, `features.candidate_features`의 계약을 검증하는 테스트를 쓴다. `tests/conftest.py`의 `make_sources`에 후보 소스의 합성 자료를 더해 fixture로 쓴다. 구현은 하지 않는다.
- **맡은 완료 기준:**
  - 12. (문장은 Task 1-5와 같다. 이 Task는 그 가운데 시점 규칙과 "기준일 이후의 원자료를 바꿔도 기준일까지의 값이 같다"를 맡는다)
  - 13. 운영 모델의 출력이 바뀌지 않았다. 같은 자료와 같은 기준일로 동결 모델 `2026-10-06`의 예측을 `main`의 코드와 이 브랜치의 코드로 각각 계산하면 값이 같다. (확인: 두 결과를 비교하는 명령)
- **수락 기준:**
  - [ ] `dataset.build`의 결과에 계약의 열이 모두 있고, 기준일 이후의 모든 원자료(운영 소스와 후보 소스)를 바꿔도 기준일까지의 피처·`log_price`·`sigma`가 같은 것을 검사한다.
  - [ ] `candidate_features`의 시점 규칙을 검사한다: COT는 집계일 + 7일부터 붙고(집계일 + 6일에는 붙지 않는다), `delayed` 표에 든 집계분(예: 집계일 2018-12-24는 2019-02-01, 정정된 집계일 2019-03-26은 2019-04-03)은 그 날짜 전에는 붙지 않는다. 달러 인덱스는 관측 다음 날부터, VIX는 공개일 다음 날부터 붙는다.
  - [ ] `dataset.build`의 가격 피처가 보정 가격으로 계산된 것(교체일의 점프가 `ret_*`에 들어가지 않는다), 교체일이 든 창에서도 `vol_5`·`vol_20`·`vol_60`에 값이 있는 것, 기존 `features.build_dataset`의 출력이 `make_sources` 자료에서 이 Task 전과 같은 것(값을 고정한 회귀 테스트)을 검사한다. 새 테스트는 실패하고 `기존 테스트`는 통과한다.
- **검증 명령:** `PY -m pytest tests/test_dataset.py` (import 오류로 실패해야 한다), `기존 테스트` (통과해야 한다)
- **수정 가능한 파일:** `tests/test_dataset.py`, `tests/conftest.py`
- **선행 Task:** 1-3
- **분야:** 인터페이스
- **크기:** S

#### Task 1-7: 후보 소스 수집 구현

- **담당:** Worker 2
- **설명:** `coffee/sources.py`에 `fetch_cot`, `candidate_jobs`, `jobs` 인자, `latest_closed_day`, 소스별 출력을 더하고 `configs/settings.yaml`에 `candidates`를 더해 Task 1-5의 테스트를 통과시킨다. `delayed` 표는 계획의 설정 예시(지연 23줄, 정정 3줄)를 그대로 옮긴다. `python -m coffee.sources`로 운영 소스와 후보 소스를 실제로 받는다. 실제 API의 열 이름이 계약과 다르면 계약의 열 이름으로 바꿔 저장하고 결정 기록에 적는다.
- **맡은 완료 기준:** 1, 12 (문장은 Task 1-5와 같다)
- **수락 기준:**
  - [ ] `tests/test_candidates.py`, `tests/test_sources.py`, `tests/test_pipeline.py`가 모두 통과한다.
  - [ ] `python -m coffee.sources`가 종료 코드 0으로 끝났고(가격의 마지막 날짜가 마감된 최신 거래일과 같다), 그 출력(소스 16개의 상태와 마지막 날짜, 가격과 달력의 대조 줄)을 결정 기록에 그대로 옮겼다. 종료 코드가 1이면 이유를 적고 멈춰 보고한다. `candidate_cot.parquet`, `candidate_dollar.parquet`, `candidate_vix.parquet`의 첫 날짜가 2005-01 이전이거나 그 무렵이다. `git ls-files -- data .env`의 출력이 비어 있다.
  - [ ] `pipeline.py`를 고치지 않았다. `SourceError` 메시지에 URL, 요청 매개변수, API 키가 들어가지 않는다.
- **검증 명령:** `PY -m pytest tests/test_candidates.py tests/test_sources.py tests/test_pipeline.py`, `PY -m coffee.sources`, `git ls-files -- data .env`
- **수정 가능한 파일:** `coffee/sources.py`, `configs/settings.yaml`
- **선행 Task:** 1-5
- **분야:** 보안, 인터페이스
- **크기:** S

#### Task 1-8: 후보 피처와 연구용 데이터셋 구현

- **담당:** Worker 1
- **설명:** `coffee/features.py`에서 가격 피처 계산을 `_price_features`로 떼고 `candidate_features`를 더한다. `coffee/dataset.py`를 만들어 Task 1-6의 테스트를 통과시킨다. 운영 경로의 `price_features` 출력은 값이 하나도 바뀌면 안 된다.
- **맡은 완료 기준:** 12, 13 (문장은 Task 1-6과 같다)
- **수락 기준:**
  - [ ] `tests/test_dataset.py`, `tests/test_features.py`가 모두 통과한다.
  - [ ] 실제 자료로 `dataset.build(load_sources(jobs=운영+후보))`가 오류 없이 돌고, 행 수와 열 수, 피처별 첫 유효 날짜, 2012–2019년에 `vol_60`이 결측인 행의 수를 결정 기록에 적었다.
  - [ ] `PY -m pytest` 전체가 통과한다.
- **검증 명령:** `PY -m pytest`
- **수정 가능한 파일:** `coffee/features.py`, `coffee/dataset.py`
- **선행 Task:** 1-3, 1-6, 1-7
- **분야:** 인터페이스, 마이그레이션
- **크기:** M

루프 1의 검증에서 Orchestrator는 "운영 출력 불변의 확인"(완료 기준 13)을 실행한다.

### 루프 2: 분석 노트북과 문서

루프 1의 리뷰를 통과한 코드 위에서 한다. 물결 A(2-1, 2-2) → 물결 B(2-3) → 물결 C(2-4).

노트북 공통 규칙: 자료는 `dataset.build`와 `data/sources`의 파일에서만 읽는다(외부 요청을 하지 않는다). 타깃·피처·수익률을 계산하거나 표와 그림으로 내는 것은 기준일과 목표일이 모두 2019-12-31 이하인 행으로만 한다. 2020년 이후에 대해서는 자료의 기간과 결측, 교체일의 날짜와 분류, 거래량만 본다. 이 규칙은 Task의 수락 기준보다 앞선다. 마지막 셀은 통계에 쓴 행의 기준일 최댓값과 목표일 최댓값을 출력하고, 둘 중 하나라도 2019-12-31을 넘으면 `assert`로 실패한다. 표와 그래프는 한국어로 표시한다.

#### Task 2-1: 노트북 10, 보정 가격

- **담당:** Worker 1
- **설명:** `notebooks/10_adjusted_price.ipynb`를 쓴다. 보정 방법과 그 한계, 교체일의 검증, 보정 전후의 차이를 보인다.
- **맡은 완료 기준:**
  - 3. 보정 방법(개별 월물로 보정했는지, 교체일 추정으로 대신했는지)과 그 한계, 교체일 목록, 교체일 전후 수익률의 비교가 노트북에 있다. 교체일 추정으로 대신한 경우에는 추정한 교체일이 Yahoo의 실제 교체일과 맞는지 확인한 방법과 결과, 확인하지 못한 교체일의 수, 교체일을 포함한 평가 창의 비율(예측 주기별)이 표에 있다. (확인: 노트북 실행 결과)
  - 9. 이 Run에서 리허설 구간과 봉인 구간을 열지 않았다. 개봉 기록 파일에 항목이 없고, 이 Run이 만들거나 고친 노트북의 타깃·피처 통계는 2019-12-31까지의 자료로만 계산했다. 노트북마다 통계에 쓴 행의 기준일과 목표일의 최댓값이 출력돼 있고 둘 다 2019-12-31 이하다. (확인: 기록 파일, 노트북의 자료 범위 출력)
- **수락 기준:**
  - [ ] 전체 기간의 교체일 목록(`rollover.last_trading_days`와 `adjusted_prices`로 계산)과, 교체마다의 분류가 표로 있다: 직접 확인(개별 월물과 대조한 것. 조사 보고서의 2026-09 한 건), 간접 근거(규칙의 LTD가 거래량 급증일과 같다), 미확인(둘이 다르거나 거래량·종가가 없다). 분류에는 날짜, 종가가 있는지, 거래량만 쓴다. 분류별 건수가 있다. 교체일이 2019-12-31 이하인 미확인 교체는 앞뒤 5거래일의 종가·거래량·수익률을 표로 낸다. 2020년 이후의 미확인 교체는 날짜와 분류만 적는다.
  - [ ] 2019-12-31까지의 자료로 LTD, 교체일, 평소 날의 수익률 평균·절댓값 평균을 비교한 표, 예측 주기(5·20·60)별로 교체일을 포함한 평가 창의 비율, 인도 구간의 비중과 거래량 중앙값, 원자료와 보정 가격의 누적 그림이 있다. 방법의 한계(빼는 날의 실제 시장 움직임을 잃는다, 근월물을 만기까지 드는 가격이다, 직접 확인은 한 건이다)가 본문에 있다.
  - [ ] `노트북 실행`이 오류 없이 끝나고 마지막 셀의 자료 범위 출력이 2019-12-31 이하다.
- **검증 명령:** `노트북 실행 notebooks/10_adjusted_price.ipynb`, `PY -m pytest tests/test_rollover.py`
- **수정 가능한 파일:** `notebooks/10_adjusted_price.ipynb`
- **선행 Task:** 루프 1
- **분야:** 없음
- **크기:** S

#### Task 2-2: 노트북 11, 가설과 기본 타깃

- **담당:** Worker 2
- **설명:** `notebooks/11_hypotheses_and_target.ipynb`를 두 번에 나눠 커밋한다. 첫 커밋은 문제 정의(명세의 "문제 정의")와 계획의 "가설과 규칙"을 글자 그대로 옮긴 마크다운 셀만 담는다. 둘째 커밋에서 검증 코드와 결과, 타깃 비교 표, 선택을 더한다. 결과를 본 뒤 규칙을 바꾸지 않는다. 바꿔야 한다고 판단하면 멈추고 질문한다.
- **맡은 완료 기준:**
  - 5. 타깃 비교 노트북의 첫 셀에 선택 규칙이 계산 전에 적혀 있고, 그 셀을 담은 커밋이 결과를 담은 커밋보다 앞선다. 결과에는 타깃과 예측 주기별로 정상성 검정(ADF, KPSS), 자기상관, 시기별 분산의 안정성이 표로 있다. 월평균 변화에는 겹치지 않는 표본의 수가 있다. 타깃 후보가 아닌 "달력월 평균끼리의 변화" ln(A_{m+1} / A_m)에 대해서는 랜덤워크 시뮬레이션과 실제 자료로 Working 효과(연속한 값의 자기상관, "월말 종가가 월평균보다 높으면 상승" 규칙의 방향 적중률)를 계산해, 이 정의를 타깃으로 쓰지 않는 이유를 보인다. 규칙에 따라 고른 기본 타깃이 적혀 있다. (확인: `git log`의 커밋 순서, 노트북 실행 결과)
  - 6. 가설 목록이 가설마다 검증 방법, 판정 규칙과 함께 계산 전에 노트북에 적혀 있고, 가설마다 결과(지지, 기각, 판단 불가)와 근거 수치가 노트북과 `docs/development_log.md`에 있다. (확인: `git log`의 커밋 순서, 두 파일의 내용)
  - 9. (문장은 Task 2-1과 같다)
- **수락 기준:**
  - [ ] 첫 커밋의 노트북에는 코드 셀의 출력이 없고, "가설과 규칙"의 표와 선택 규칙이 계획의 문장과 같다. 둘째 커밋은 그 셀을 고치지 않는다.
  - [ ] 가설 H1–H6마다 판정(지지, 기각, 판단 불가)과 근거 수치가 표로 있다. 타깃(y_h, z_h, m_1)과 예측 주기별로 ADF p, KPSS p, 겹치지 않는 표본의 1차 자기상관과 95% 구간, 분산 안정성, 표본 수가 표로 있고, 세 조건의 후보별 판정과 고른 기본 타깃이 적혀 있다. 같은 내용을 `notebooks/results/hypotheses.json`에 저장한다.
  - [ ] `노트북 실행`이 오류 없이 끝나고 마지막 셀의 자료 범위 출력이 2019-12-31 이하다.
- **검증 명령:** `노트북 실행 notebooks/11_hypotheses_and_target.ipynb`, `git log --oneline -- notebooks/11_hypotheses_and_target.ipynb`(커밋이 둘 이상이고 첫 커밋에 출력이 없다), `PY -m pytest tests/test_targets.py`
- **수정 가능한 파일:** `notebooks/11_hypotheses_and_target.ipynb`, `notebooks/results/hypotheses.json`
- **선행 Task:** 루프 1
- **분야:** 없음
- **크기:** M

#### Task 2-3: 노트북 12, 피처 정상성과 새 데이터

- **담당:** Worker 1
- **설명:** `notebooks/12_features_and_new_data.ipynb`를 쓴다. 추가 데이터를 어떻게 골랐는지, 받은 자료가 어떤 상태인지, 피처가 정상인지 보인다.
- **맡은 완료 기준:**
  - 7. 기존 피처와 새 데이터 피처의 정상성 검정 결과가 표로 있고, 비정상으로 판정한 피처마다 처리(변환, 제외, 그대로 두는 이유)가 적혀 있다. (확인: 노트북 실행 결과)
  - 11. 추가 데이터 조사 표에 인터뷰에서 제시한 다섯 후보(투기 포지션, 달러 인덱스, 원월물 가격, 브라질 수출량, 거래소 인증 재고)가 모두 있고, 후보마다 기간, 주기, 공개 시점, 무료 여부, 가설, 통과 여부와 이유가 적혀 있다. (확인: 표가 든 파일)
  - 12. (문장은 Task 1-5와 같다. 이 Task는 그 가운데 "실제로 수집한 파일이 `data/sources/`에 있고 기간이 조사 표와 맞는다"를 맡는다)
  - 9. (문장은 Task 2-1과 같다)
- **수락 기준:**
  - [ ] 본문에 다섯 후보와 VIX의 조사 표(기간, 주기, 공개 시점, 무료 여부, 가설, 통과 여부와 이유)가 있다. 달러 인덱스를 `DTWEXBGS`에서 `DX-Y.NYB`로 바꾼 이유와 브라질 수출량을 뺀 이유가 적혀 있다. 출처는 `research/02-data-candidates.md`다.
  - [ ] 후보 소스 파일 셋의 첫 날짜, 마지막 날짜, 행 수, 주기, 결측이 표로 있고 조사 표의 기간과 맞는지 적혀 있다. 달러 인덱스와 VIX에서 기존 오류 시세 규칙(일간 변화의 IQR 울타리 20배)에 걸리는 값의 수(2019-12-31까지), COT의 `delayed` 표가 적용된 예(집계일과 처음 쓰인 거래일)가 있다.
  - [ ] `dataset.build`의 모든 피처에 계획의 "피처 정상성 규칙"을 적용한 표(ADF p, KPSS p, 판정, 처리)가 있고 `notebooks/results/feature_stationarity.json`에 저장된다. `노트북 실행`이 오류 없이 끝나고 마지막 셀의 자료 범위 출력이 2019-12-31 이하다.
- **검증 명령:** `노트북 실행 notebooks/12_features_and_new_data.ipynb`, `PY -m pytest tests/test_dataset.py tests/test_candidates.py`
- **수정 가능한 파일:** `notebooks/12_features_and_new_data.ipynb`, `notebooks/results/feature_stationarity.json`
- **선행 Task:** 루프 1
- **분야:** 없음
- **크기:** M

#### Task 2-4: 문서

- **담당:** Documenter
- **설명:** 노트북 10–12의 결과와 이 Run의 결정을 문서 셋에 반영한다. 지시서에 Orchestrator가 노트북의 결과 파일 위치, 완료 기준 1의 수집 출력, 계획의 "결정" 표를 넣어 준다.
- **맡은 완료 기준:**
  - 1. (문장은 Task 1-5와 같다. 이 Task는 그 가운데 "실패하거나 늦은 소스가 있으면 그 사유가 `docs/development_log.md`에 있다"를 맡는다)
  - 6. (문장은 Task 2-2와 같다. 이 Task는 그 가운데 `docs/development_log.md`를 맡는다)
  - 16. `docs/architecture.md`에 보정 가격, 기본 타깃, 탐색·리허설·봉인 구간, 새 데이터의 시점 규칙이 적혀 있다. `AGENTS.md`의 '데이터와 시점'에 보정 가격이 원자료를 고치지 않는 파생 계열이라는 점과 구간 봉인 규칙이 적혀 있다. `docs/development_log.md`에 이 Run의 결정이 새 항목으로 있다. (확인: 세 파일의 내용)
- **수락 기준:**
  - [ ] `docs/architecture.md`에 새 모듈 넷의 역할, 보정 가격과 교체일 규칙, 기본 타깃의 정의, 탐색·리허설·봉인 구간과 개봉 기록, 후보 소스 셋의 시점 규칙이 있다. 지금 운영 경로의 설명은 그대로 둔다.
  - [ ] `AGENTS.md`의 '데이터와 시점'에 보정 가격이 원자료를 고치지 않는 파생 계열이라는 것, 구간 봉인 규칙(탐색 구간 밖의 통계를 보지 않는다, 리허설·봉인은 `open_period`로만 연다)이 있다.
  - [ ] `docs/development_log.md`에 새 항목(32번부터)으로 문제 재정의, 롤오버 조사와 보정 방법, 달러 인덱스를 바꾼 이유, COT 공개 시점 규칙, 가설 H1–H6의 결과와 근거 수치, 고른 기본 타깃, 늦거나 실패한 소스의 사유가 있다. 수치는 `notebooks/results/hypotheses.json`과 같다.
- **검증 명령:** `grep -n "보정 가격" docs/architecture.md AGENTS.md docs/development_log.md`, `grep -n "봉인" docs/architecture.md AGENTS.md`, `기존 테스트`
- **수정 가능한 파일:** `docs/architecture.md`, `AGENTS.md`, `docs/development_log.md`
- **선행 Task:** 2-1, 2-2, 2-3
- **분야:** 없음
- **크기:** S

#### Orchestrator가 명령으로 확인하는 완료 기준

- 1: Task 1-7의 수집 출력과 `git ls-files -- data .env`.
- 9: `notebooks/period_openings.jsonl`이 없다. 노트북 셋의 마지막 셀 출력.
- 13: "운영 출력 불변의 확인".
- 14. `PY -m pytest`, `cd frontend && npm test && npm run build`가 통과한다. pytest 테스트 수를 보고한다(지금 값은 89개, DB 없이 72개이고 `project.md`가 줄지 않게 재는 지표다). (확인: 명령 출력)
- 15. 이 Run이 새로 쓰거나 고친 노트북은 처음부터 끝까지 오류 없이 다시 실행된다. 새 함수마다 정의 밖에서 부르는 곳이 있다. 이 Run은 기존 노트북 01–07을 고치지 않고, 그것이 쓰는 코드를 지우지 않는다. (확인: nbconvert 실행, 새 함수 이름을 `grep`해 호출 위치를 본다, `git diff --stat main -- notebooks/0*.ipynb`의 빈 출력)

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 프로젝트 달력으로 계산한 LTD가 거래량 급증일과 다른 교체가 3개 있다(2005-07-19, 2005-09-20, 2014-09-18). 2014-09는 탐색 구간 안이다. 거래소가 공시한 LTD는 규칙과 같은 2014-09-18인데 그날 Yahoo에 종가가 없고, 거래량은 하루 앞인 09-17에 뛰었다 | 그 교체의 점프가 보정 가격에 남거나 엉뚱한 날의 수익률이 빠진다 | 거래량 일치는 간접 근거로만 센다. Task 2-1이 교체마다 직접 확인·간접 근거·미확인으로 나눠 세고, 미확인 교체의 앞뒤 5거래일을 표로 낸다. 규칙이 틀린 것이 분명한 교체가 있으면 사용자에게 올린다 |
| LTD 당일 가격이 옛 월물이라는 것은 2026-09 한 번만 직접 대조했다 | 과거에 교체 방식이 달랐다면 빼는 날이 틀린다 | 2005–2019년 통계(LTD 다음 날만 평균 +1.04%, 절댓값 평균 2.19%)가 같은 모양이다. 노트북 10에서 연도별로 나눠 본다 |
| `_price_features`로 떼는 과정에서 운영 피처의 값이 미세하게 달라진다 | 동결 모델의 예측이 바뀐다 | Task 1-6의 회귀 테스트와 "운영 출력 불변의 확인"(SHA-256 비교)을 루프 1 검증에서 실행한다 |
| COT의 지연 공개일을 일부만 확인한다 | 확인하지 못한 집계분을 공개 전에 쓰게 된다 | 확인하지 못한 집계분은 그 지연 기간이 끝나 정상 일정으로 돌아온 날부터 쓴다. 표와 근거는 `research/03-cot-release.md`에 둔다 |
| Worker 1(antigravity)은 명령마다 사용자 승인이 필요하고 커밋이 되는지 확인되지 않았다 | 루프가 승인 대기로 멈추거나 커밋이 막힌다 | 승인 대기는 사용자에게 알린다. 커밋이 막히면 Role 명세대로 Orchestrator가 Task마다 커밋한다 |
| CFTC API의 열 이름이나 형식이 조사 때와 다르다 | 수집기가 실패한다 | Task 1-7이 실제 응답으로 확인하고 계약의 열 이름으로 맞춘다. 실패하면 `SourceError`로 드러난다 |
| 월평균 타깃의 표본이 약 96개뿐이다 | 가설 검정의 검정력이 낮다 | 결과가 불확실하면 "판단 불가"로 적는다(가설과 규칙에 명시) |

## 구현 중 정한 것

- **Task 1-6의 검증 명령 (2026-12-03, Orchestrator).** 계획의 "`PY -m pytest tests/test_dataset.py` (import 오류로 실패해야 한다)"는 같은 파일에 지금 통과해야 하는 회귀 테스트(기존 `build_dataset`의 출력 고정)가 있어 그대로는 맞지 않는다. 아직 없는 모듈과 함수는 테스트 함수 안에서 import하게 해서, 회귀 테스트는 지금 통과하고 새 기능의 테스트만 실패하는 것으로 읽는다. Worker에게 메시지로 알렸다.
- **수집 명령의 진입점 (2026-12-03, Orchestrator).** 테스트가 수집 명령을 부를 수 있게 `coffee/sources.py`에 `main(now: datetime | None = None) -> int`를 둔다. 종료 코드를 돌려주고, `if __name__ == "__main__":`은 `.env`를 읽은 뒤 `sys.exit(main())`만 한다. `now`가 None이면 지금 시각(UTC)을 쓴다. 계획의 계약(소스별 출력, 가격과 달력의 대조, 종료 코드)을 담는 자리를 정한 것이고 동작은 바꾸지 않는다.
- **COT 예외 표의 줄 수 (2026-12-03, Orchestrator).** 지시서에 "27줄(지연 24줄, 정정 3줄)"이라고 적었지만 계획의 yaml은 26줄(지연 23줄, 정정 3줄)이고 yaml이 맞다(2013년 2줄, 2018–2019년 2줄, 2023년 7줄, 2025년 12줄). Task 1-7의 Worker가 찾았다. 조사 보고서의 단발 지연 셋(2014-12-23, 2020-12-21, 2025-01-07 집계분)은 공개가 집계일 + 7일 이내라 표에 넣지 않았다.
- **Task 1-3의 교체일 수익률 평균 (2026-12-03).** 구현으로 계산한 2005–2019년 교체일 75개의 원자료 수익률 평균은 +1.06%다. 설계 단계의 +1.04%는 가격이 있는 날만으로 센 LTD의 다음 가격일을 쓴 값이고, 구현은 프로젝트 달력의 LTD와 "그 뒤 처음 종가가 있는 날"을 쓴다. 두 계산이 다른 날을 고르는 교체가 있어 생긴 차이로 보고, 노트북 10에서 교체마다 확인한다.

- **루프 1 리뷰 뒤의 수정 방침 (2026-12-03, Orchestrator).** 리뷰 보고서 `reviews/1-code.md`의 차단 6건과 사소 2건을 이렇게 고친다. 테스트는 그 파일을 쓴 Worker가, 구현은 그 파일을 구현한 Worker가 고친다(물결 X: 테스트, 물결 Y: 구현).
  - 차단 6(계획의 잘못): 계획의 "`update_all`은 실패한 소스의 결과에도 `last_date`를 담는다"를 버린다. `pipeline.daily`는 `update_all`의 결과 전체를 실행 기록(`pipeline_runs.steps`)에 저장하고 콘솔에도 찍으므로, 일일 배치의 출력을 바꾸지 않으려면 `update_all`의 출력과 결과 모양이 이 Run 전과 같아야 한다(`print(f"  {name}: {status}")`, 실패한 결과는 `source`·`status`·`error`). 실패한 소스의 마지막 유효 날짜를 읽어 출력하는 일은 `main`이 한다. 바뀌는 것은 두 함수 사이의 일의 위치뿐이고 구성 요소와 수집 명령의 계약은 같다.
  - 차단 2: 위 변경으로 `update_all`의 실패 경로가 파일을 다시 읽지 않는다. `main`이 실패한 소스의 파일을 읽을 때도 읽기 실패는 마지막 날짜 None으로 둔다. 손상된 파일 하나가 뒤의 소스를 멈추지 않는다.
  - 차단 3: COT 응답에서 필요한 열의 값이 비었거나 본문이 비었으면 `SourceError`를 내고 파일을 쓰지 않는다.
  - 차단 4: 수집 명령은 가격의 마지막 날짜가 마감된 최신 거래일과 "같을 때만" 종료 코드 0이다. 더 늦거나(미래 날짜, 마감 전 봉) 더 이르면 이유를 출력하고 1이다.
  - 차단 1: `open_period`는 기록 파일을 열고 배타 잠금(`fcntl.flock`)을 건 상태에서 기존 기록 확인 → 평가와 채점 → 기록 추가를 한다. 기록 파일을 열 수 없으면 모델을 만들기 전에 예외를 낸다. 동시에 연 두 번째 호출은 잠금을 기다린 뒤 기존 기록을 보고 `RuntimeError`로 끝난다. 표준 라이브러리만 쓴다(macOS·Linux).
  - 차단 5(지시서의 잘못): Task 1-1 지시서가 완료 기준 2(d)를 "넘긴 `close` 계열이 그대로인 것"으로 좁혀 적었다. 파일 수준의 테스트(합성 원자료를 임시 폴더의 Parquet로 쓰고 `load_sources`와 `dataset.build`를 거친 뒤 `prices.parquet`의 SHA-256이 같다)를 `tests/test_dataset.py`에 더한다.
  - 사소 1: F1 조건만 실패하는 사례를 판정 테스트에 더한다. 사소 2: `binary_verdict`는 `prob_up`이 [0, 1] 밖이면 `ValueError`를 낸다.
- **루프 1 재확인 뒤의 결정 (2026-12-03, 사용자).** 재확인(`reviews/1-code-2.md`)에서 차단 3건이 남았다. 리뷰 한도를 다 써서 사용자에게 올렸고, 사용자는 세 번째 리뷰 없이 고치기로 했다. 고치는 순서는 지난번과 같다(테스트를 쓴 Worker가 회귀 테스트, 구현한 Worker가 수정). 검증은 Orchestrator가 리뷰어의 재현 스크립트 `evidence/loop1-recheck-repro.py`, 전체 테스트, 운영 출력 불변 비교로 하고 결과를 `evidence/loop1-mechanical.md`에 남긴다.
  - 차단 1: `open_period`는 채점이 `Exception`이 아닌 예외(예: `KeyboardInterrupt`)로 끝나거나 결과를 기록에 쓸 수 없어도(직렬화 실패) 개봉 기록 한 줄을 남긴다. 결과를 쓸 수 없으면 `result`는 null, `error`는 그 예외의 종류다. 다음 호출은 `RuntimeError`다.
  - 차단 2: COT 응답의 집계일이 날짜로 바뀌지 않으면(`NaT`) `SourceError`를 내고 파일을 쓰지 않는다.
  - 차단 3: `main`이 실패한 소스의 마지막 날짜를 읽다가 어떤 예외가 나도(날짜 변환 포함) 그 소스의 날짜는 None이고, 나머지 소스의 출력과 가격 대조는 끝까지 한다.

- **루프 2 리뷰 뒤의 수정 방침 (2026-12-03, Orchestrator).** 리뷰 보고서 `reviews/2-code.md`의 차단 4건과 사소 3건을 이렇게 고친다.
  - 차단 1(지시서의 잘못): 노트북 10–12는 원자료를 읽은 직후 소스마다 관측일(`date`)이 2019-12-31 이하인 행만 남긴 사본을 만들고, 수익률·피처·타깃·월평균은 그 사본으로 만든 `build` 결과로만 계산한다. 전체 기간의 파일은 2020년 이후에 대해 허용된 것(파일의 기간과 결측, 교체일의 날짜와 분류, 종가가 있는지, 거래량)을 볼 때만 쓴다. 지시서의 "`data = build(load_sources(...))`" 예시가 이 순서를 보여 주지 않았다. 리뷰어가 입력을 이렇게 제한해 다시 돌렸을 때 결과 JSON 둘은 바이트 단위로 같았다.
  - 차단 2: 노트북 11의 "탐색 구간의 미확인 교체" 비율은 탐색 구간의 평가 행(기준일 2012–2019년, 목표일 2019-12-31 이하)을 분모로 한다. 2006–2019년 값을 남기려면 그 기간이라고 밝힌다. 문서의 같은 수치도 바꾼다.
  - 차단 3: 노트북 11의 결론(오류 시세가 있는지, 고른 기본 타깃)은 고정된 마크다운이 아니라 계산 결과에서 출력한다. 오류 시세가 있으면 날짜와 값의 표를 출력한다. 선택 규칙은 함수 하나로 두고, 합성 오류 시세를 넣었을 때 "고르지 않음"과 표가 나오는지 `assert`로 확인하는 셀을 둔다(사소 3도 이것으로 다룬다).
  - 차단 4(지시서의 잘못): Task 2-4 지시서의 마지막 검증 명령을 계획의 `기존 테스트`로 바로잡는다. 문서 수정 뒤 Orchestrator가 전체 테스트를 다시 돌린다.
  - 사소 1: `docs/architecture.md`의 VIX 설명을 "ALFRED 기록이 없는 2010-11-22 이전"으로 고친다. 사소 2: 노트북 10의 미확인 교체 도입부에 세 날짜가 LTD이고 교체일은 각각 그다음 날임을 밝힌다.
- **루프 2 재확인 뒤의 결정 (2026-12-04, 사용자).** 재확인(`reviews/2-code-2.md`)에서 차단 1건이 남았다. 리뷰 한도를 다 써서 사용자에게 올렸고, 사용자는 세 번째 리뷰 없이 고치기로 했다. 노트북 11의 오류 시세 자체 검증은 분석 자료를 복사하지 않고, 따로 만든 합성 가격 계열로 `find_spikes`와 `select_target`을 시험한다(분석 자료에 이미 있는 오류 시세와 무관하게 통과해야 한다). 검증은 Orchestrator가 실행으로 한다. 리뷰어의 재현(분석 자료의 2018-11-20에 합성 오류 시세를 넣은 사본)이 끝까지 실행돼 날짜·값 표, `"기본 타깃": null`이 든 JSON, "고르지 않음" 결론을 내는지, 원래 자료로 다시 돌린 결과 JSON이 지금과 같은지 본다.
