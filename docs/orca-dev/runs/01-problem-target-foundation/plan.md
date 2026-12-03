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

def explore_folds(data, features: list[str], target: str, target_date: str) -> list[tuple[int, np.ndarray, np.ndarray]]:
    """탐색 구간의 (평가 연도, 학습 행 번호, 평가 행 번호) 목록. 구간을 고르는 인자가 없다."""

def open_period(period: str, candidate: str, reason: str, data, features, target, target_date,
                evaluate, log_path=OPENINGS) -> dict:
    """리허설·봉인 구간을 연다. period는 "rehearsal" 또는 "sealed"만 받는다.
    그 구간의 fold로 evaluate(folds)를 부르고, 돌려받은 결과(dict)와 함께
    {"opened_at", "period", "candidate", "reason", "result"} 한 줄을 log_path에 덧붙인 뒤 결과를 돌려준다.
    evaluate가 예외를 내면 기록하지 않고 예외를 그대로 올린다."""

def walk_forward(data, folds, make_model, target: str) -> pd.Series:
    """fold마다 make_model()로 새 모델을 만들어 학습 행으로 fit하고 평가 행을 예측한다(행 번호 → 예측).
    make_model은 인자가 없는 함수다. 설정은 make_model 안에 고정돼 있어 fold 사이에 바뀌지 않는다.
    모델은 기존 모델들과 같은 fit(data, rows, y) / predict(data, rows)를 가진다."""

def binary_verdict(up, prob_up, base_rate, block: int, n_boot: int = 1000, seed: int = 42) -> dict:
    """2분류 판정. up: 실제 상승 여부(0/1), prob_up: 상승 확률, base_rate: 행마다 그 fold 학습 구간의 상승 비율.
    돌려주는 값: auc, auc_q05(원형 블록 bootstrap의 5% 분위), f1_macro, f1_always_up, f1_always_down,
    f1_random(base_rate로 뽑은 무작위 예측 n_boot회의 macro-F1 평균), brier, base_brier,
    pass_auc(auc_q05 > 0.5), pass_f1(f1_macro > 세 기준선의 최댓값), pass_brier(brier < base_brier),
    passed(셋 모두)."""
```

- fold 규칙(모든 구간 공통): 평가 연도 Y의 학습 행은 기준일이 `TRAIN_START`(2006-01-01) 이후이고 목표일이 Y−1년 12월 31일 이하다. 평가 행은 기준일이 Y년이고 목표일이 그 구간의 마지막 해 12월 31일 이하다. 두 쪽 모두 `features`와 `target`에 결측이 없는 행만 쓴다.
- 예측 클래스는 `prob_up ≥ 0.5`면 상승이다.
- 블록 bootstrap은 기존 `evaluate._block_samples`를 쓴다(같은 일을 하는 구현을 둘 두지 않는다).
- 리허설·봉인 구간의 fold를 내는 함수는 모듈 밖에 공개하지 않는다(`_period_folds`). 밖에서는 `open_period`로만 닿는다.
- 오류: `open_period`에 "explore"나 모르는 이름을 주면 `ValueError`. `candidate`나 `reason`이 빈 문자열이면 `ValueError`.

#### `coffee/sources.py`, `configs/settings.yaml`

```yaml
# 후보 소스. 예측에 쓸지는 Run 2에서 정한다. 일일 배치(source_jobs)는 이 목록을 읽지 않는다.
candidates:
  macro:
    dollar: {series: DTWEXBGS, assumed_lag_days: 7}   # 연준 광의 달러 지수. 헤알(DEXBZUS)과 같은 H.10 자료
    vix: {series: VIXCLS, assumed_lag_days: 1}        # CBOE 변동성 지수
  cot:
    url: "https://publicreporting.cftc.gov/resource/6dca-aqww.csv"   # CFTC COT Legacy (선물만)
    market_code: "083731"                              # Coffee C
    availability_lag_days: 6                           # 화요일 집계 + 6일(다음 월요일)부터 쓴다
```

```python
def fetch_cot(start: date, end: date) -> pd.DataFrame:
    """CFTC COT Legacy의 Coffee C 주간 포지션. 열: date(집계 화요일), noncomm_long, noncomm_short,
    comm_long, comm_short, open_interest. 필요한 열이 없거나 숫자로 바꿀 수 없으면 SourceError."""

def candidate_jobs():
    """source_jobs와 같은 형식의 후보 소스 목록: candidate_dollar, candidate_vix, candidate_cot."""

def update_all(end, directory=SOURCES_DIR, jobs=None) -> list[dict]:   # jobs 기본값은 source_jobs()
def load_sources(directory=SOURCES_DIR, jobs=None) -> dict:            # jobs 기본값은 source_jobs()
```

- `python -m coffee.sources`는 운영 목록과 후보 목록을 차례로 받는다. `pipeline.py`는 인자 없이 부르므로 운영 목록만 받는다.
- 달러 인덱스와 VIX는 기존 `fetch_macro`를 그대로 쓴다(ALFRED 최초 공개값과 공개일, 기록 이전은 가정 지연).

#### `coffee/features.py`

```python
def _price_features(level: pd.Series, daily: pd.Series) -> pd.DataFrame:
    """가격 수준(결측 없이 이어진 값)과 일간 로그수익률에서 ret_*, vol_*, log_vol_*, ma_gap_60, vol_ratio_*를 만든다."""

def price_features(prices, sessions) -> pd.DataFrame:      # 기존 시그니처와 출력 그대로. 안에서 _price_features를 부른다

CANDIDATE_FEATURES = ["cot_net_oi", "cot_net_oi_chg_4w", "dollar_chg_20", "dollar_chg_60", "log_vix", "vix_chg_20"]

def candidate_features(sources: dict, sessions) -> pd.DataFrame:
    """후보 소스 피처.
    - cot_net_oi: (noncomm_long − noncomm_short) / open_interest. 집계일 + 6일부터 쓴다. 14일보다 오래된 값은 결측.
    - cot_net_oi_chg_4w: cot_net_oi의 20거래일 변화.
    - dollar_chg_20, dollar_chg_60: 달러 인덱스의 로그 변화. 공개일 다음 날부터 쓴다(기존 거시 지표와 같은 규칙).
    - log_vix, vix_chg_20: VIX의 로그와 그 20거래일 변화. 공개일 다음 날부터 쓴다.
    """
```

- 운영 경로의 `price_features`는 지금과 같은 값을 내야 한다(완료 기준 13). 가격 수준을 그대로 넘겨 계산 순서를 바꾸지 않는다.
- 달러 인덱스의 "최소 1영업일 지연"은 두 겹으로 지킨다. 수집 단계의 공개일(ALFRED, 기록 이전은 관측일 + 7일)과, 피처 단계의 "공개일 + 1일 이후 첫 거래일".

#### `coffee/dataset.py`

```python
def build(sources: dict) -> pd.DataFrame:
    """거래일 하나가 한 행인 연구용 표. sources는 운영 소스와 후보 소스를 모두 담는다.
    열: close(원자료 종가), log_price, ret, roll_day, delivery_window(rollover.adjusted_prices),
    보정 가격으로 계산한 가격 피처(_price_features(exp(log_price), ret)),
    기존 거시·기후·기후 요약·주기 피처, CANDIDATE_FEATURES, base_targets의 열."""
```

- 오류 시세 정리(`features.clean_sources`)는 운영 경로와 같이 먼저 적용한다. 후보 소스는 정리 대상에 넣지 않는다(달러 인덱스와 VIX는 공식 통계이고, 넣을지는 노트북 12의 점검 결과로 판단한다).
- 뉴스 점수는 이 표에 넣지 않는다(Run 5).

### 데이터 흐름

```
수집: python -m coffee.sources ─→ data/sources/*.parquet (운영 13개 + candidate_* 3개)
                                         │
load_sources(jobs=운영+후보) ─→ dataset.build
   ├─ rollover.adjusted_prices(close) ─→ log_price, ret, roll_day, delivery_window
   ├─ features._price_features(exp(log_price), ret)   가격 피처(보정 가격 기준)
   ├─ features.macro_features / climate_features / climate_summary / cycle_features   (기존 그대로)
   ├─ features.candidate_features                      후보 소스 피처
   └─ targets.base_targets                             y_h, z_h, m_1, 목표일, sigma
                                         │
validation.explore_folds ─→ 노트북 10–12 (2019-12-31까지의 통계만)
validation.open_period   ─→ notebooks/period_openings.jsonl (이 Run에서는 열지 않는다)

운영(바뀌지 않음): pipeline.daily ─→ update_all() ─→ load_sources() ─→ features.build_dataset ─→ 동결 모델
```

### 가설과 규칙 (노트북 11의 첫 셀에 글자 그대로 옮긴다)

자료는 2006-01-01부터 2019-12-31까지다. 목표일이 2019-12-31을 넘는 행은 쓰지 않는다. 예측 주기는 5·20·60거래일이다. 겹치는 표본의 검정은 겹치지 않는 표본(h번째 행마다 하나)으로 한다.

| 가설 | 검증 방법 | 판정 규칙 |
|---|---|---|
| H1. 보정 로그 가격은 비정상이고 타깃(y_h, z_h, m_1)은 정상이다 | ADF(귀무가설: 단위근), KPSS(귀무가설: 정상) | ADF p < 0.05이고 KPSS p > 0.05이면 정상. 보정 로그 가격이 정상이 아니고 타깃이 모두 정상이면 지지 |
| H2. 월물 교체는 수익률을 왜곡한다 | 교체일 수익률의 평균과 절댓값 평균을 평소 날과 비교(원자료 기준) | 교체일 수익률 평균의 95% bootstrap 구간이 0을 넘으면 지지. 설계 단계에서 이미 본 결과(평균 +1.04%)라서 재현 항목으로 표시한다 |
| H3. 수익률의 방향은 이어지지 않고 크기는 이어진다 | 보정 일간 수익률과 그 절댓값의 Ljung-Box 검정(시차 20) | 수익률은 p > 0.05, 절댓값은 p < 0.05이면 지지. 원자료로는 기존 노트북 01에서 본 결과다 |
| H4. 변동성으로 나누면 시기별 분산이 고르게 된다 | 연도별 표준편차의 최댓값/최솟값 비와 초과 첨도를 y_h와 z_h에서 비교 | 세 예측 주기 모두에서 z_h의 비가 y_h보다 작으면 지지 |
| H5. 달력월 평균끼리의 변화에는 Working 효과가 있고 m_1에는 없다 | ln(A_{m+1}/A_m)과 m_1 각각의 1차 자기상관, "월말 종가가 월평균보다 높으면 상승" 규칙의 방향 적중률. 랜덤워크 시뮬레이션과 실제 자료 | 실제 자료에서 달력월 평균끼리의 변화는 자기상관의 95% 구간이 0을 넘고 적중률이 60%를 넘으며, m_1은 자기상관의 95% 구간이 0을 포함하고 적중률의 95% 구간이 50%를 포함하면 지지 |
| H6. 상승 비율은 해마다 크게 달라서 기준선은 학습 구간의 비율이어야 한다 | 연도별 상승 비율(y_20), 원자료와 보정 가격의 전체 상승 비율 비교 | 연도별 상승 비율의 최댓값과 최솟값의 차가 20%p 이상이면 지지 |

기본 타깃 선택 규칙: 변동성 정규화 수익률(z_h)이 1순위다. z_h가 세 예측 주기 모두에서 H1의 정상 판정을 받으면 고른다. 받지 못한 주기가 있으면 로그수익률(y_h)이 같은 조건을 만족하는지 보고 그것을 고른다. 둘 다 아니면 고르지 않고 사용자에게 올린다. 월평균 변화(m_1)는 겹치지 않는 표본의 수와 함께 보조 후보로 보고한다. 결과가 "판단 불가"인 가설은 그대로 적는다.

피처 정상성 규칙(노트북 12): 같은 판정(ADF p < 0.05이고 KPSS p > 0.05)을 2006–2019년의 피처마다 적용한다. 정상이 아닌 피처는 셋 중 하나로 처리를 적는다. 수준값이면 변화량으로 바꿀 것을 제안, 만든 방식 때문에 범위가 정해진 값(주기의 sin·cos, 비율)이면 그대로 두는 이유, 그 밖이면 제외 제안. 이 Run은 표와 처리 방침까지만 만들고, 피처 목록을 바꾸는 것은 Run 2의 일이다.

### 위협 모델 (보안 분야)

- **신뢰 경계:** CFTC 공개 API의 CSV 응답, FRED/ALFRED의 JSON 응답(기존 경로를 새 시리즈에 씀). 둘 다 남이 쓴 값이다.
- **자산:** `.env`의 `FRED_API_KEY`. 개인정보는 없다.
- **위협과 대응:**
  - 변조·깨진 응답: 필요한 열이 없거나 숫자가 아니면 `SourceError`를 내고 파일을 쓰지 않는다(기존 `update_parquet`은 임시 파일에 쓴 뒤 바꾼다). 응답 내용을 코드로 실행하거나 파일 경로로 쓰지 않는다. 파일 이름은 설정에서만 온다.
  - 정보 노출: `SourceError` 메시지에 URL, 요청 매개변수, API 키를 넣지 않는다(기존 `_get`의 규칙). COT 요청에는 키가 없다.
  - 서비스 거부: 기존 `_get`의 시간 제한과 재시도 3회를 쓴다.
  - 위장·부인·권한 상승: 해당 없음(공개 자료를 읽기만 하고, 쓰는 곳은 로컬 Parquet뿐이다).
- **악용 사례 → 테스트:** 열이 빠진 COT 응답, 숫자 자리에 문자가 든 응답을 주면 `SourceError`가 나고 기존 파일이 그대로다.
- **새 외부 서비스 연동의 승인:** CFTC COT Legacy, FRED `DTWEXBGS`, FRED `VIXCLS`를 사용자가 2026-12-03에 승인했다.

### 옮기는 방식 (마이그레이션 분야)

- 확장만 한다. 새 모듈과 새 노트북을 옛 경로 옆에 더하고, 옛 경로(`features.targets`, `features.build_dataset`, `evaluate.py`, 노트북 01–07, `settings.yaml`의 `periods`)는 그대로 둔다.
- 이 Run이 대체해서 지우는 노트북과 코드는 없다. 노트북 01–07은 운영 모델 `2026-10-06`의 근거이고 `coffee.portfolio`와 `tests/test_portfolio.py`가 그 결과와 `periods`를 읽는다. 축소(옛 경로 삭제)는 서비스를 바꾸는 Run 6–8에서 한다.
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
| COT는 집계일 + 6일부터 쓴다 | 공개는 금요일 15:30 ET이고 연방 공휴일 주에는 다음 월요일로 밀린다. 행마다의 실제 공개일은 API에 없다. + 6일(다음 월요일)이면 두 경우 모두 공개 뒤다 | 금요일(+3일)부터 쓴다: 공휴일 주에 아직 공개되지 않은 값을 쓰게 된다 |
| 달러 인덱스의 기록 이전 가정 지연은 7일 | 같은 H.10 자료인 헤알(`DEXBZUS`)의 기존 설정과 같다. 사용자가 요구한 최소 1영업일보다 보수적이다 | 1일 |
| 새 노트북은 10번대로 두고 01–07은 고치지 않는다 | 01–07의 번호와 결과 파일을 README와 화면 자료가 가리킨다. 번호를 다시 매기는 것은 01–07을 지우는 Run 8에서 한다 | 01을 고쳐 쓴다: 01은 2025년까지의 통계를 담고 있어 다시 실행하면 봉인 규칙과 부딪히고, 일부만 지우면 실행 결과와 본문이 어긋난다 |
| 추가 데이터 조사 표는 노트북 12의 본문에 둔다 | 문서 역할(README, architecture, development_log)에 새 문서를 더하지 않는다 | `docs/`에 새 파일 |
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

### 루프 1: 토대 코드

물결 A(1-1, 1-2) → 물결 B(1-3, 1-4) → 물결 C(1-5, 1-6) → 물결 D(1-7, 1-8). 같은 물결의 두 Task는 동시에 돈다.

테스트 Task가 끝난 직후에는 새 테스트 파일이 import 오류로 실패한다. 구현 Task가 끝나면 통과한다. 그 사이에도 기존 테스트는 계속 통과해야 한다.

#### Task 1-1: 보정 가격과 기본 타깃의 테스트

- **담당:** Worker 1
- **설명:** 위 "경계와 인터페이스"의 `coffee/rollover.py`, `coffee/targets.py` 계약을 검증하는 테스트를 쓴다. 구현은 하지 않는다. 합성 가격 계열을 테스트 안에서 만든다.
- **맡은 완료 기준:**
  - 2. `coffee` 패키지에 보정 가격을 만드는 함수가 있고, 테스트가 다음을 확인한다. (a) 지정한 교체일의 월물 사이 가격 차이가 보정 수익률에 들어가지 않는다. 개별 월물로 보정한 경우에는 교체일의 보정 수익률이 같은 월물끼리의 수익률과 같고, 교체일 추정으로 대신한 경우에는 지정한 교체일의 하루 수익률이 누적에서 빠진다. 교체일을 아는 합성 자료로 확인한다. (b) 교체일 때문에 h거래일 수익률이 결측이 되지 않는다. (c) 기준일 t까지의 보정 수익률은 t 이후의 원자료를 바꿔도 같다. (d) 원자료 가격 파일은 바뀌지 않는다. (확인: `PY -m pytest`의 해당 테스트)
  - 4. `coffee` 패키지에 기본 타깃 세 가지(로그수익률, 변동성 정규화 수익률, 월평균 변화)를 만드는 함수가 있고, 테스트가 다음을 확인한다. (a) σ_t는 t 이후의 가격을 바꿔도 같다. (b) 로그수익률과 변동성 정규화 수익률의 상승/하락 라벨이 두 타깃이 모두 유효한 모든 행에서 같다. (c) 목표일이 자료 끝을 넘는 행의 타깃은 결측이다. (d) σ_t가 0이거나 결측이면 변동성 정규화 수익률은 무한대가 아니라 결측이다. (확인: `PY -m pytest`의 해당 테스트)
- **수락 기준:**
  - [ ] 완료 기준 2의 (a)–(d), 4의 (a)–(d) 각각에 그것만 검사하는 테스트 함수가 하나 이상 있다. 2(a)는 교체일 추정 방식(교체일의 하루 수익률이 누적에서 빠진다)으로 검사한다.
  - [ ] LTD가 인도월의 끝에서 9번째 거래일인지, 교체일에 종가가 없으면 그 뒤 처음 종가가 있는 날이 교체일이 되는지, `delivery_window`가 FND부터 LTD까지인지, m_1이 `ln(mean exp(L)) − L_t`와 같고 월말 기준일에만 값이 있는지 검사하는 테스트가 있다.
  - [ ] 모듈이 아직 없어 새 테스트는 import 오류로 실패하고, 기존 테스트는 모두 통과한다.
- **검증 명령:** `PY -m pytest tests/test_rollover.py tests/test_targets.py` (import 오류로 실패해야 한다), `PY -m pytest --ignore=tests/test_rollover.py --ignore=tests/test_targets.py` (통과해야 한다)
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
  - [ ] 완료 기준 8의 (a)–(d), 10의 판정(무작위 탈락, 신호 통과, 같은 seed면 같은 결과) 각각에 테스트 함수가 있다. 8(a)의 경계 행(기준일 2021-12-30, 목표일 2022-01-03)을 직접 만든다.
  - [ ] `open_period`가 "explore"·모르는 구간·빈 후보·빈 사유에 `ValueError`를 내는지, `evaluate`가 예외를 내면 기록이 남지 않는지 검사한다.
  - [ ] 모듈이 아직 없어 새 테스트는 import 오류로 실패하고, 기존 테스트는 모두 통과한다.
- **검증 명령:** `PY -m pytest tests/test_validation.py` (import 오류로 실패해야 한다), `PY -m pytest --ignore=tests/test_validation.py --ignore=tests/test_rollover.py --ignore=tests/test_targets.py` (통과해야 한다)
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
  - [ ] 실제 `data/sources/prices.parquet`으로 `adjusted_prices`를 돌려 교체일 수와 2005–2019년 교체일 수익률의 평균을 결정 기록에 적는다(설계 단계의 값: LTD 109개, 평균 +1.04%).
- **검증 명령:** `PY -m pytest tests/test_rollover.py tests/test_targets.py`, `PY -m pytest --ignore=tests/test_validation.py`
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
- **검증 명령:** `PY -m pytest tests/test_validation.py`, `PY -m pytest --ignore=tests/test_rollover.py --ignore=tests/test_targets.py`
- **수정 가능한 파일:** `coffee/validation.py`
- **선행 Task:** 1-2
- **분야:** 인터페이스
- **크기:** S

#### Task 1-5: 후보 소스 수집의 테스트

- **담당:** Worker 1
- **설명:** `fetch_cot`, `candidate_jobs`, `update_all`·`load_sources`의 `jobs` 인자를 검증하는 테스트를 쓴다. 후보 피처의 시점 규칙은 Task 1-6이 맡는다(구현을 맡는 Worker와 테스트를 쓰는 Worker를 엇갈리게 하기 위해서다). 외부 요청은 기존 `tests/test_sources.py`처럼 monkeypatch로 대체한다. 구현은 하지 않는다.
- **맡은 완료 기준:**
  - 12. 조건(무료, 2005년 무렵부터 지금까지, 공개 시점을 알 수 있음)을 통과한 후보 중 최대 3개에 대해 수집기, 시점 규칙, 테스트가 있다. 테스트는 fixture로 "기준일 이후의 원자료를 바꿔도 기준일까지의 값이 같다"를 확인한다. 실제로 수집한 파일이 `data/sources/`에 있고 기간이 조사 표와 맞는다. 통과한 후보가 없으면 그 사실과 이유가 `docs/development_log.md`에 있다. (확인: `PY -m pytest`의 해당 테스트, 수집 파일의 날짜 범위 출력)
- **수락 기준:**
  - [ ] COT 응답 파싱(열 이름, 미결제약정 포함), 열이 빠지거나 숫자가 아닌 응답에서 `SourceError`가 나고 기존 파일이 그대로인 것, `candidate_jobs`가 `source_jobs`와 겹치지 않고 `update_all()`·`load_sources()`의 기본 동작이 운영 목록만 다루는 것을 검사한다.
  - [ ] `python -m coffee.sources`의 진입점이 운영 목록과 후보 목록을 모두 받는 것을 검사한다(수집 함수는 monkeypatch).
  - [ ] 새 테스트는 실패하고(함수가 없다), 기존 테스트는 모두 통과한다.
- **검증 명령:** `PY -m pytest tests/test_candidates.py` (실패해야 한다), `PY -m pytest --ignore=tests/test_candidates.py --ignore=tests/test_dataset.py` (통과해야 한다)
- **수정 가능한 파일:** `tests/test_candidates.py`
- **선행 Task:** 없음 (물결 C에 둔 것은 Worker의 순서 때문이다)
- **분야:** 보안, 인터페이스
- **크기:** S

#### Task 1-6: 연구용 데이터셋의 테스트

- **담당:** Worker 2
- **설명:** `coffee/dataset.build`, `features._price_features`, `features.candidate_features`의 계약을 검증하는 테스트를 쓴다. `tests/conftest.py`의 `make_sources`에 후보 소스의 합성 자료를 더해 fixture로 쓴다. 구현은 하지 않는다.
- **맡은 완료 기준:**
  - 12. (문장은 Task 1-5와 같다. 이 Task는 그 가운데 "기준일 이후의 원자료를 바꿔도 기준일까지의 값이 같다"를 데이터셋 전체에 대해 맡는다)
  - 13. 운영 모델의 출력이 바뀌지 않았다. 같은 자료와 같은 기준일로 동결 모델 `2026-10-06`의 예측을 `main`의 코드와 이 브랜치의 코드로 각각 계산하면 값이 같다. (확인: 두 결과를 비교하는 명령)
- **수락 기준:**
  - [ ] `dataset.build`의 결과에 계약의 열이 모두 있고, 기준일 이후의 모든 원자료(운영 소스와 후보 소스)를 바꿔도 기준일까지의 피처·`log_price`·`sigma`가 같은 것을 검사한다. `candidate_features`가 COT를 집계일 + 6일부터, 달러 인덱스와 VIX를 공개일 다음 날부터 쓰는 것을 검사한다.
  - [ ] `dataset.build`의 가격 피처가 보정 가격으로 계산된 것(교체일의 점프가 `ret_*`에 들어가지 않는다)과, 기존 `features.build_dataset`의 출력이 `make_sources` 자료에서 이 Task 전과 같은 것(값을 고정한 회귀 테스트)을 검사한다.
  - [ ] 새 테스트 가운데 `dataset`을 쓰는 것은 실패하고, 기존 테스트는 모두 통과한다.
- **검증 명령:** `PY -m pytest tests/test_dataset.py` (import 오류로 실패해야 한다), `PY -m pytest --ignore=tests/test_dataset.py --ignore=tests/test_candidates.py` (통과해야 한다)
- **수정 가능한 파일:** `tests/test_dataset.py`, `tests/conftest.py`
- **선행 Task:** 1-3
- **분야:** 인터페이스
- **크기:** S

#### Task 1-7: 후보 소스 수집 구현

- **담당:** Worker 2
- **설명:** `coffee/sources.py`에 `fetch_cot`, `candidate_jobs`, `jobs` 인자를 더하고 `configs/settings.yaml`에 `candidates`를 더해 Task 1-5의 테스트를 통과시킨다. `python -m coffee.sources`로 후보 소스를 실제로 받아 기간을 확인한다. 실제 API의 열 이름이 계약과 다르면 계약의 열 이름으로 바꿔 저장하고 결정 기록에 적는다.
- **맡은 완료 기준:** 12 (문장은 Task 1-5와 같다)
- **수락 기준:**
  - [ ] `tests/test_candidates.py`가 모두 통과한다.
  - [ ] `data/sources/candidate_cot.parquet`, `candidate_dollar.parquet`, `candidate_vix.parquet`이 생겼고 각각의 첫 날짜와 마지막 날짜를 결정 기록에 적었다. `git ls-files -- data`의 출력이 비어 있다.
  - [ ] `pipeline.py`를 고치지 않았고 `update_all()`·`load_sources()`를 인자 없이 부르면 운영 목록만 다룬다.
- **검증 명령:** `PY -m pytest tests/test_candidates.py tests/test_sources.py tests/test_pipeline.py`, `PY -m coffee.sources`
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
  - [ ] 실제 자료로 `dataset.build(load_sources(jobs=운영+후보))`가 오류 없이 돌고, 행 수와 열 수, 피처별 첫 유효 날짜를 결정 기록에 적었다.
  - [ ] 전체 테스트가 통과한다.
- **검증 명령:** `PY -m pytest`
- **수정 가능한 파일:** `coffee/features.py`, `coffee/dataset.py`
- **선행 Task:** 1-3, 1-6, 1-7
- **분야:** 인터페이스, 마이그레이션
- **크기:** M

물결 D에서 1-7과 1-8은 차례로 돈다(1-8이 1-7의 수집 파일과 `jobs` 인자를 쓴다).

### 루프 2: 분석 노트북과 문서 (윤곽)

루프 1의 리뷰를 통과한 코드 위에서 한다. Task는 루프 1이 끝난 뒤 확정한다.

- **Task 2-1 (Worker 1): `notebooks/10_adjusted_price.ipynb`.** 보정 방법과 한계, 교체일 목록, 교체일 전후 수익률, 규칙으로 계산한 LTD와 거래량 급증일의 대조, 어긋난 교체일의 수, 교체일을 포함한 평가 창의 비율(예측 주기별). 완료 기준 3.
- **Task 2-2 (Worker 2): `notebooks/11_hypotheses_and_target.ipynb`.** 첫 커밋은 문제 정의와 위 "가설과 규칙"을 글자 그대로 옮긴 셀만 담는다. 둘째 커밋에서 검증과 타깃 비교 표, 선택을 더한다. 완료 기준 5, 6, 9.
- **Task 2-3 (Worker 1): `notebooks/12_features_and_new_data.ipynb`.** 추가 데이터 조사 표(다섯 후보와 통과 여부), 수집 자료의 기간과 결측, 피처 정상성 표와 처리. 완료 기준 7, 11, 12(수집 파일의 기간 대조).
- **Task 2-4 (Documenter): 문서.** `docs/architecture.md`, `AGENTS.md`, `docs/development_log.md`. 완료 기준 6(개발 기록), 16. 노트북의 결과가 확정된 뒤에 한다.
- 완료 기준 1(소스별 수집 상태와 마지막 날짜), 13, 14, 15는 Orchestrator가 검증·검토 단계에서 명령으로 확인한다. 완료 기준 1의 헤알 환율처럼 늦은 소스의 사유는 Task 2-4가 개발 기록에 적는다.

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 규칙으로 계산한 LTD가 실제 교체와 어긋난 날이 3개 있다(2005-07-19, 2005-09-20, 2014-09-18). 2014-09는 탐색 구간 안이고 그날 종가가 없다 | 그 교체의 점프가 보정 가격에 남거나 엉뚱한 날의 수익률이 빠진다 | 계약의 "교체일에 종가가 없으면 그 뒤 처음 종가가 있는 날" 규칙이 2014-09를 다루는지 Task 2-1에서 확인한다. 세 교체의 전후 수익률을 노트북 10에 표로 내고, 규칙이 틀린 것이 분명하면 사용자에게 올린다 |
| LTD 당일 가격이 옛 월물이라는 것은 2026-09 한 번만 직접 대조했다 | 과거에 교체 방식이 달랐다면 빼는 날이 틀린다 | 2005–2019년 통계(LTD 다음 날만 평균 +1.04%, 절댓값 평균 2.19%)가 같은 모양이다. 노트북 10에서 연도별로 나눠 본다 |
| `_price_features`로 떼는 과정에서 운영 피처의 값이 미세하게 달라진다 | 동결 모델의 예측이 바뀐다 | Task 1-6의 회귀 테스트와 "운영 출력 불변의 확인"(SHA-256 비교)을 루프 1 검증에서 실행한다 |
| Worker 1(antigravity)은 명령마다 사용자 승인이 필요하고 커밋이 되는지 확인되지 않았다 | 루프가 승인 대기로 멈추거나 커밋이 막힌다 | 승인 대기는 사용자에게 알린다. 커밋이 막히면 Role 명세대로 Orchestrator가 Task마다 커밋한다 |
| CFTC API의 열 이름이나 형식이 조사 때와 다르다 | 수집기가 실패한다 | Task 1-7이 실제 응답으로 확인하고 계약의 열 이름으로 맞춘다. 실패하면 `SourceError`로 드러난다 |
| 월평균 타깃의 표본이 약 96개뿐이다 | 가설 검정의 검정력이 낮다 | 결과가 불확실하면 "판단 불가"로 적는다(가설과 규칙에 명시) |

## 구현 중 정한 것

(구현과 검증 단계에서 덧붙인다)
