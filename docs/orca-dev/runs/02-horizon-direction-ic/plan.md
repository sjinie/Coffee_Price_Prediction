# 계획: 예측 주기·방향 예측·정보 계수 (Run 2)

- 상태: **초안.** 명세가 승인 전이고 계획 리뷰(2-1)를 받지 않았다(2026-12-04, Reviewer인 Codex의 사용량이 없음). 명세의 Q1–Q6이 정해지면 고친다.
- 리뷰어 지시서에 처음부터 넣을 문장(계획·코드 리뷰 모두): "보고서 원문을 응답으로 돌려주는 것과 함께, 같은 원문을 저장소 밖 파일 `<Orchestrator가 정한 scratchpad 경로>/<보고서 이름>.md`에도 써라. 두 원문은 글자 그대로 같아야 한다."

## 설계

### 구성 요소와 책임

| 구성 요소 | 새로 생기나 | 책임 |
|---|---|---|
| `coffee.dataset.build` | 인자 하나 추가 | 예측 주기 목록을 받아 `base_targets`에 넘긴다. 주지 않으면 지금과 같다 |
| `coffee.validation.information_coefficient` | 새 함수 | 피처 하나와 타깃 하나의 IC와 블록 bootstrap 구간 |
| `notebooks/13_ic_by_horizon.ipynb` | 새 노트북 | 피처 50개 × 주기 6개의 IC, 후보 소스의 판정 |
| `notebooks/14_direction_by_horizon.ipynb` | 새 노트북 | 후보 24개의 방향 예측 판정, 예측 주기 결론, (루프 2) 리허설 개봉과 종합 |
| `notebooks/period_openings.jsonl` | 루프 2에서 처음 생김 | 리허설 개봉 기록 한 줄. git에 올린다 |

새 모듈은 없다. 탐색과 평가의 계산은 있는 함수(`explore_folds`, `walk_forward`, `binary_verdict`, `evaluate.block_bootstrap_mean_diff`, `LogisticModel`, `LightGBMClassifier`)를 노트북에서 부른다.

### 경계와 인터페이스

```python
# coffee/dataset.py
def build(sources: dict, horizons=HORIZONS) -> pd.DataFrame:
    """... horizons의 값마다 y_{h}, z_{h}, target_date_{h} 열이 있다(base_targets(adjusted, close, horizons))."""
```

- 불변 조건: `horizons`를 주지 않으면 열과 값이 이 Run 전과 같다(`tests/test_dataset.py`의 기존 테스트가 지킨다). 가격 피처의 창(5·20·60)은 `horizons`와 무관하게 그대로다.
- 호출자: 노트북 10–12(인자 없이 부른다. 고치지 않는다), 노트북 13·14(`horizons=H`).

```python
# coffee/validation.py
def information_coefficient(feature, target, block: int) -> dict:
    """피처와 타깃의 Spearman 순위 상관(IC)과 원형 블록 bootstrap 95% 구간.

    feature, target: 같은 길이의 1차원 값. 행의 순서가 시간 순서다. 둘 중 하나라도 NaN인 행은 뺀다.
    block: 블록 길이(예측 주기 h). 1보다 작으면 ValueError.
    돌려주는 값: ic, low, high(2.5%·97.5% 백분위), n(쓴 행 수), significant(구간이 0을 포함하지 않음).
    남은 행이 30개보다 적거나 한쪽이 상수면 ic·low·high는 NaN, significant는 False다.
    """
```

- bootstrap은 `evaluate._block_samples(n, block, N_RESAMPLE, SEED)`를 쓴다(`binary_verdict`와 같은 횟수 1,000, seed 42). 표본마다 순위를 다시 매긴다. 표본이 상수라 상관이 NaN이면 그 표본은 백분위 계산에서 뺀다.
- 길이가 다르면 `ValueError`.
- 비용: 쌍 하나에 순위 계산 1,000번(행 3,500개 안팎). 300쌍 전체가 몇 분 안이다.
- 순수 계산이라 테스트에서 그대로 쓴다.

노트북 13·14가 공통으로 따르는 것(Run 1의 주의점):

- 첫 코드 셀에서 원자료를 읽은 직후 소스마다 `date <= 2019-12-31`인 행만 남긴 사본을 만들고, `build(사본, horizons=H)`만 쓴다. 입력 관측일의 최댓값을 출력한다.
- 통계·평가에 쓴 행의 기준일·목표일 최댓값을 모아 마지막 셀에서 2019-12-31 이하인지 `assert`한다.
- 피처 목록은 손으로 적지 않고 `common.load_result("feature_stationarity")["피처"]`에서 처리가 "유지" 또는 "그대로 둠"인 이름으로 만든다. `coffee.features.CANDIDATE_FEATURES`에 든 것이 후보 소스 피처다. 전체 50, 기본 묶음 45, 후보 소스 5를 `assert`한다.
- 결론(가설 판정, 주기 결론, 리허설 후보)은 고정 문장이 아니라 계산 결과에서 출력한다.
- 표와 그림은 한국어다. 결과는 `common.save_result`, 그림은 `common.save_fig`로 저장한다.

### 데이터 흐름

```text
data/sources/*.parquet ─ load_sources(운영 + 후보 소스)
   └ 소스마다 date ≤ 2019-12-31로 자름 ─ dataset.build(horizons=H) ─ data (거래일 한 행)
        ├ 노트북 13: 피처 f, 주기 h마다 information_coefficient(data[f], data[z_h], block=h)
        │            (기준일 ≥ 2006-01-01, target_date_h ≤ 2019-12-31) → results/ic_by_horizon.json
        └ 노트북 14: 후보마다 explore_folds → walk_forward → binary_verdict(block=h)
                     → results/direction_by_horizon.json (판정 표, 주기 결론, 리허설 후보)
(루프 2) 소스마다 date ≤ 2021-12-31로 자름 ─ build(horizons=H) ─ open_period("rehearsal", …) 한 번
                     → notebooks/period_openings.jsonl
```

### 계산 전 등록

아래 두 절을 Worker가 각 노트북의 첫 셀(마크다운)에 글자 그대로 옮기고, 그 셀만 든 노트북을 먼저 커밋한다.

#### 노트북 13의 첫 셀

> **질문.** 어떤 피처가, 어느 예측 주기에서 앞으로의 가격 변화와 같은 순서로 움직이는가. 새 후보 소스(COT, 달러 인덱스, VIX)는 예측에 쓸 만한가.
>
> **자료.** 원자료를 2019-12-31 이하로 자른 뒤 만든 연구용 데이터셋. 기준일이 2006-01-01 이후이고 목표일이 2019-12-31 이하인 행만 쓴다. 예측 주기는 5·10·20·40·60·120거래일이다. 피처는 노트북 12의 처리 방침이 "유지" 또는 "그대로 둠"인 50개다("변환 제안" 19개와 "제외 제안" 6개는 재지 않는다).
>
> **정보 계수(IC).** 기준일 t의 피처 값과 `z_h`의 Spearman 순위 상관이다. 구간은 원형 블록 bootstrap(블록 길이 h, 1,000회, seed 42)의 95% 백분위 구간이다. **"IC가 있다"는 이 구간이 0을 포함하지 않는다는 뜻이다.**
>
> **다중 비교.** 50개 × 6주기 = 300쌍을 시험한다. 예측력이 전혀 없어도 5%인 15쌍쯤은 우연히 "IC가 있다"로 나온다. 결과 표에 걸린 쌍의 수와 이 기대 수를 나란히 적는다. 한 쌍이 걸린 것만으로는 결론을 내지 않는다.
>
> | 가설 | 검증 방법 | 판정 규칙 |
> |---|---|---|
> | I1. 새 후보 소스는 IC가 있다 | 후보 소스 피처 5개(`cot_net_oi`, `cot_net_oi_chg_4w`, `dollar_chg_20`, `dollar_chg_60`, `vix_chg_20`) × 6주기의 IC | 소스 하나는 "IC가 있다": 그 소스의 피처 가운데 하나가 이웃한 두 주기(5–10, 10–20, 20–40, 40–60, 60–120) 이상에서 같은 부호로 IC가 있다. 세 소스 중 하나라도 그러면 I1 지지, 아니면 기각 |
> | I2. 지난 수익률은 IC가 없다(노트북 11의 H3 "방향은 이어지지 않는다"와 같은 내용) | `ret_5`, `ret_20`, `ret_60` × 6주기 = 18쌍의 IC | IC가 있는 쌍이 1개 이하이면 지지, 2개 이상이면 기각 |
>
> **판정에 쓰지 않고 표에만 적는 것.** 기준일의 연도별 IC(2006–2019, 그해의 행이 30개 이상일 때) 가운데 전체 IC와 부호가 같은 해의 비율. 주기마다 IC가 있는 피처의 수와 IC 절댓값의 중앙값. 피처 묶음별 요약.
>
> **이 결과로 하지 않는 것.** 이 표로 피처를 골라 같은 구간에서 모델을 다시 평가하지 않는다(같은 자료로 고르고 평가하면 성적이 부풀려진다). 피처를 고르는 일은 다음 Run에서 학습 구간 안에서만 한다.

#### 노트북 14의 첫 셀

> **질문.** 방향(오를지 내릴지) 예측이 어느 예측 주기에서 기준선을 이기는가. 새 후보 소스를 더하면 나아지는가.
>
> **자료.** 원자료를 2019-12-31 이하로 자른 뒤 만든 연구용 데이터셋. 타깃은 `z_h`이고 방향은 `z_h > 0`(상승)이다. 평가는 `coffee.validation.explore_folds`의 탐색 구간(평가 연도 2012–2019, 해마다 그 전해까지로 다시 학습)이다.
>
> **후보 24개.** 모델 2 × 피처 묶음 2 × 예측 주기 6. 설정은 아래로 고정하고 탐색하지 않는다.
>
> - 모델: `LogisticModel`(C=0.1), `LightGBMClassifier`(기본값: 나무 200개, 학습률 0.03, 잎 7개, 잎의 최소 표본 80, seed 42).
> - 피처 묶음: 기본(노트북 12의 처리 방침이 "유지" 또는 "그대로 둠"인 기존 피처 45개), 확장(기본 + 후보 소스 피처 5개).
> - 예측 주기: 5·10·20·40·60·120거래일.
>
> **판정.** 후보마다 `coffee.validation.binary_verdict(실제 상승 여부, 상승 확률, 그 fold 학습 구간의 상승 비율, block=h)`를 그대로 쓴다. 세 조건(AUC의 블록 bootstrap 5% 분위 > 0.5, macro-F1 > 세 기준선, Brier < 기본 비율 기준선)을 모두 만족하면 "기준선을 이긴다"이다. 판정 불가(`undetermined`)는 탈락으로 센다.
>
> **다중 비교.** 후보 24개를 시험한다. 조건 하나의 우연 통과율이 5%이므로 예측력이 없어도 많아야 1.2개쯤 통과할 수 있다. 통과한 수와 함께 적는다.
>
> | 가설 | 검증 방법 | 판정 규칙 |
> |---|---|---|
> | D1. 기준선을 이기는 후보가 있다 | 후보 24개의 `binary_verdict` | 통과한 후보가 2개 이상이면 지지. 1개면 "우연과 구별할 수 없음", 0개면 기각 |
> | D2. 새 후보 소스를 더하면 나아진다 | 같은 모델·같은 주기의 확장 묶음과 기본 묶음 12쌍. 두 예측에 모두 있는 평가 행에서 행별 Brier 손실 (확률 − 실제)²의 평균 차(확장 − 기본)를 `evaluate.block_bootstrap_mean_diff(block=h)`로 계산 | 95% 구간의 위 끝이 0보다 작은 쌍이 2개 이상이면 지지, 아니면 기각 |
>
> **예측 주기의 결론.** 통과한 후보가 하나라도 있는 주기를 "기준선을 이기는 주기"로 적는다. 다음 Run으로 넘길 주기는 통과한 후보 가운데 AUC 5% 분위가 가장 큰 후보의 주기다. 통과한 후보가 없으면 주기를 고르지 않고 "탐색 구간에서 기준선을 이기는 주기가 없다"고 적어 사용자에게 올린다.
>
> **리허설에 올릴 후보(하나).** 통과한 후보 가운데 AUC 5% 분위가 가장 큰 것. 같으면 주기가 짧은 쪽, 그래도 같으면 `LogisticModel`. 통과한 후보가 없으면 24개 가운데 AUC 5% 분위가 가장 큰 것을 "통과하지 못한 최선 후보"로 올린다. 리허설 구간(2020–2021)은 이 후보 하나로 `open_period`를 한 번만 부르고, 같은 `binary_verdict`로 판정한다. 리허설에서 통과하면 "탐색의 결과가 새 구간에서 한 번 더 확인됐다", 탈락하면 "탐색의 결과는 그 구간에 맞춰진 것일 수 있다"로 적는다. 결과가 어느 쪽이든 후보를 바꿔 다시 열지 않는다.
>
> **이 실험이 하지 않는 것.** 설정 탐색, 확률 보정, 3분류, 피처 선택. 여기서 탈락한 것이 "이 설정으로는 못 이겼다"이지 "예측할 수 없다"는 아니다.

### 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 예측 주기 후보는 5·10·20·40·60·120 (Q1, 미확정) | 1주–6개월. 구매 결정(개봉 후 1개월, 미개봉 1년)의 범위 안이고 기존 5·20·60을 포함한다 | 1일(구매 결정에 쓸 수 없다), 250일(탐색 구간의 겹치지 않는 표본 8개) |
| IC는 2006–2019, 방향 평가는 2012–2019 | IC는 학습이 없는 측정이라 쓸 수 있는 행을 다 쓴다(노트북 11·12와 같은 구간). 방향 평가는 그 전 자료로 학습해야 한다 | IC도 2012–2019만(표본이 준다) |
| IC의 판정은 블록 bootstrap 구간 하나 | `binary_verdict`와 같은 표본 추출을 쓰고, 겹치는 타깃의 상관을 블록으로 다룬다. 규칙이 하나라 설명하기 쉽다 | t통계량(겹치는 표본에서 부풀려진다), 연도별 부호 조건을 판정에 더하기(120일은 해마다 독립 표본이 2개) |
| 소스의 판정은 "이웃한 두 주기 이상에서 같은 부호" | 30쌍에서 우연히 걸리는 1.5쌍을 결론으로 삼지 않기 위해서다. 진짜 신호는 이웃한 주기에서 이어진다 | 한 쌍만 걸려도 인정 |
| 피처 묶음은 IC로 고르지 않고 미리 정한 두 개 | 같은 구간에서 IC로 고르고 평가하면 선택 편향이다. 후보 수도 24개로 묶인다 | IC 상위 k개 묶음, 소스별 묶음(후보 48개) |
| 모델 설정은 기존 기본값으로 고정 | 탐색하면 후보 수가 늘어 단측 5% 판정의 뜻이 흐려진다. 조정은 주기와 타깃 형태가 정해진 뒤(Run 3)에 한다 | C·잎 수 격자 탐색, `ShrunkProbability` |
| 비정상 피처("변환 제안")는 이번에 재지 않는다 (Q3, 미확정) | 변환 방법(차분 창)을 정하면 그것도 후보가 된다. `log_vix`·`enso`는 변화량 피처가 이미 있다 | 20일 차분 피처 17개를 `features.py`에 추가 |
| `information_coefficient`는 `coffee/validation.py`에 둔다 | 연구 경로의 판정 도구가 모인 곳이고 `_block_samples`·`N_RESAMPLE`·`SEED`를 같이 쓴다 | `evaluate.py`(운영 경로가 쓰는 모듈), 새 모듈 |
| 리허설 셀은 기록이 있으면 읽고 없을 때만 연다 | `open_period`는 같은 Run에서 두 번째 호출에 `RuntimeError`를 낸다. 노트북을 다시 실행할 수 있어야 한다(완료 기준 8) | 리허설을 스크립트로 분리(파일이 하나 더 생긴다) |
| 리허설의 `run` 인자는 `02-horizon-direction-ic` | Run 1 기록: `run`은 Run 이름이다 | – |

### [Hard] 형태 비교

- **형태 A (고름): 있는 모듈에 더하고 실험은 노트북에서.** `build`에 인자 하나, `validation`에 함수 하나. 후보를 도는 반복문과 표는 노트북 13·14에 있다.
- **형태 B: 실험 모듈.** `coffee/experiments.py`에 `ic_table(data, features, horizons) -> DataFrame`과 `direction_grid(data, candidates) -> DataFrame`을 두고 노트북은 표만 그린다.
- **비교.** 일마다 방법이 하나인가: 둘 다 같은 함수(`walk_forward`, `binary_verdict`)를 부르므로 같다. 호출자가 알아야 할 것: B가 적지만 호출자가 노트북 하나씩뿐이다(지우기 시험: B의 모듈을 지우면 복잡도가 한 곳으로 돌아갈 뿐이다). A는 새 모듈이 없어 "과한 구조를 넣지 않는다"는 제약에 맞는다. A의 약점은 노트북의 반복문에 테스트가 없다는 것이고, 노트북 안의 `assert`(후보 수 24, 자료 범위, 같은 행 비교)와 코드 리뷰로 다룬다. Run 3에서 같은 반복문이 또 필요해지면 그때 함수로 뗀다.

## 루프 계획

계획한 루프 수: 2

**준비 (Orchestrator, Task 아님).** `data/sources`를 복사한다(Q5 승인 뒤). `PY -m pytest`의 지금 결과와 `git ls-files -- data .env`의 빈 출력을 `evidence/`에 적는다.

```text
1-1 테스트(W2) ─→ 1-2 구현(W1) ─┬→ 1-3 노트북 13 IC(W1)
                               └→ 1-4 노트북 14 방향(W2)
──────────── 루프 1 리뷰 ────────────
2-1 리허설 개봉과 종합(W2) ─→ 2-2 문서(Documenter)
```

### 루프 1: 탐색 구간의 실험

#### Task 1-1: `build`의 주기 인자와 IC 함수의 테스트

- **담당:** Worker 2
- **설명:** 아직 없는 동작의 테스트를 먼저 쓴다. 새 테스트는 지금 실패하고 기존 테스트는 계속 통과한다.
- **맡은 완료 기준:**
  - 1. `coffee.dataset.build`가 예측 주기 목록을 인자로 받는다. 인자를 주지 않으면 출력이 이 Run 전과 같고, 주면 그 주기마다 `y_{h}`, `z_{h}`, `target_date_{h}` 열이 있다. 테스트가 둘을 확인한다. (확인: `PY -m pytest tests/test_dataset.py`)
  - 2. `coffee.validation`에 IC 함수가 있고, 테스트가 다음을 확인한다. (a) 순서가 같은 합성 자료는 IC가 양수이고 구간이 0을 포함하지 않는다. (b) 서로 무관한 합성 자료는 구간이 0을 포함한다. (c) 피처나 타깃이 결측인 행은 빠지고 쓴 행 수가 결과에 있다. (d) 같은 입력이면 결과가 같다. (확인: `PY -m pytest tests/test_validation.py`)
- **수락 기준:**
  - [ ] `build(sources, horizons=(10, 40))`의 열에 `y_10`, `z_10`, `target_date_10`, `y_40`, `z_40`, `target_date_40`이 있고 `z_10 == y_10 / sigma`임을 확인하는 테스트가 있다. `build(sources)`와 `build(sources, horizons=HORIZONS)`가 같음을 확인한다.
  - [ ] IC 테스트가 (a)–(d)와 계약의 경계(행 30개 미만과 상수 입력은 NaN·`significant=False`, `block < 1`과 길이 불일치는 `ValueError`)를 확인한다.
  - [ ] 새 테스트는 구현 전에 실패하고, 새로 import하는 이름은 테스트 함수 안에서 import해 기존 테스트 수집이 깨지지 않는다.
- **검증 명령:** `PY -m pytest tests/test_dataset.py tests/test_validation.py` (새 테스트만 실패, 기존 테스트 통과)
- **수정 가능한 파일:** `tests/test_dataset.py`, `tests/test_validation.py`
- **선행 Task:** 없음
- **분야:** 인터페이스
- **크기:** S

#### Task 1-2: `build`의 주기 인자와 `information_coefficient` 구현

- **담당:** Worker 1
- **설명:** "경계와 인터페이스"의 두 계약을 구현한다. 테스트 파일은 고치지 않는다.
- **맡은 완료 기준:** 1, 2 (문장은 Task 1-1과 같다. 지시서에 글자 그대로 옮긴다)
- **수락 기준:**
  - [ ] Task 1-1의 테스트가 모두 통과하고 `PY -m pytest` 전체가 통과한다.
  - [ ] `binary_verdict`, `open_period`, `explore_folds`, `walk_forward`의 코드는 바뀌지 않았다(`git diff`에 그 함수의 줄이 없다).
  - [ ] 더한 줄이 50줄 이하다.
- **검증 명령:** `PY -m pytest`
- **수정 가능한 파일:** `coffee/dataset.py`, `coffee/validation.py`
- **선행 Task:** 1-1
- **분야:** 인터페이스
- **크기:** XS

#### Task 1-3: 노트북 13, 주기별 IC

- **담당:** Worker 1
- **설명:** "노트북 13의 첫 셀"을 글자 그대로 옮긴 셀만 든 노트북을 먼저 커밋한 뒤, IC 표와 가설 판정을 계산한다.
- **맡은 완료 기준:**
  - 3. 노트북 13(IC)과 노트북 14(방향 예측)의 첫 셀에 가설, 후보, 판정 규칙이 `plan.md`의 "계산 전 등록"과 글자 그대로 적혀 있고, 그 셀만 담은 커밋이 결과를 담은 커밋보다 앞선다. (확인: `git log --oneline -- notebooks/13_*.ipynb notebooks/14_*.ipynb`, 첫 셀과 `plan.md`의 대조)
  - 4. 노트북 13의 결과에 피처 50개 × 예측 주기 6개의 IC, 95% 구간, 쓴 행 수, 연도별 부호 일치 비율이 표로 있고, 시험한 쌍의 수와 우연히 걸릴 기대 수가 함께 적혀 있다. 후보 소스 셋 각각의 판정(IC가 있다/없다)과 가설 I1·I2의 판정이 계산 결과에서 출력되고 `notebooks/results/ic_by_horizon.json`에 있다. (확인: 노트북 실행 결과, JSON)
  - 6. 노트북 13과 14의 탐색 부분은 2019-12-31 이하로 자른 원자료로 만든 데이터셋만 쓴다. 노트북마다 입력 관측일의 최댓값과 통계·평가에 쓴 행의 기준일·목표일 최댓값이 출력돼 있고 모두 2019-12-31 이하다. (확인: 노트북의 자료 범위 출력과 `assert`)
- **수락 기준:**
  - [ ] 첫 셀만 든 커밋이 계산 셀을 담은 커밋보다 앞선다. 첫 셀의 글이 계획과 같다.
  - [ ] IC는 `coffee.validation.information_coefficient`로만 계산한다. 쌍의 수 300, 피처 수 50을 `assert`한다. 주기별 IC 그림 하나(한국어)가 있다.
  - [ ] `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/13_ic_by_horizon.ipynb`가 오류 없이 끝나고, 두 번 실행한 JSON이 같다.
- **검증 명령:** 위 nbconvert 명령, `PY -m pytest`
- **수정 가능한 파일:** `notebooks/13_ic_by_horizon.ipynb`, `notebooks/results/ic_by_horizon.json`, `docs/images/13_*.png`
- **선행 Task:** 1-2
- **분야:** 없음
- **크기:** M

#### Task 1-4: 노트북 14, 주기별 방향 예측 (탐색 구간)

- **담당:** Worker 2
- **설명:** "노트북 14의 첫 셀"을 글자 그대로 옮긴 셀만 든 노트북을 먼저 커밋한 뒤, 후보 24개를 탐색 구간에서 판정한다. 리허설 구간은 이 Task에서 열지 않는다.
- **맡은 완료 기준:**
  - 3. (Task 1-3과 같은 문장)
  - 5. 노트북 14의 결과에 후보 24개 각각의 `binary_verdict` 결과(AUC, AUC 5% 분위, macro-F1과 세 기준선, Brier와 기준선, 통과 여부)와 평가 행 수가 표로 있다. 판정은 `coffee.validation.binary_verdict`를 그대로 부른 결과다. 시험한 후보의 수(24)와 통과한 수가 적혀 있다. 가설 D1·D2의 판정, 예측 주기 결론, 리허설에 올릴 후보가 계산 결과에서 출력되고 `notebooks/results/direction_by_horizon.json`에 있다. (확인: 노트북 실행 결과, JSON, `grep binary_verdict`)
  - 6. (Task 1-3과 같은 문장)
- **수락 기준:**
  - [ ] 첫 셀만 든 커밋이 계산 셀을 담은 커밋보다 앞선다. 첫 셀의 글이 계획과 같다.
  - [ ] 후보마다 `explore_folds(data, 피처, f"z_{h}", f"target_date_{h}")` → `walk_forward` → `binary_verdict(table.y > 0, table.pred, table.train_up_rate, block=h)`의 순서로만 계산한다. 후보 수 24를 `assert`한다. 노트북에 `open_period` 호출이 없다.
  - [ ] D2는 두 예측에 모두 있는 행으로 비교하고 그 행 수를 표에 적는다. 주기 결론과 리허설 후보를 고르는 규칙은 함수 하나이고, 통과 후보가 있을 때와 없을 때를 합성 판정 표로 `assert`하는 셀이 있다.
- **검증 명령:** `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/14_direction_by_horizon.ipynb` (오류 없음, 두 번 실행한 JSON이 같다), `PY -m pytest`, `test ! -e notebooks/period_openings.jsonl`
- **수정 가능한 파일:** `notebooks/14_direction_by_horizon.ipynb`, `notebooks/results/direction_by_horizon.json`, `docs/images/14_*.png`
- **선행 Task:** 1-2
- **분야:** 없음
- **크기:** M

### 루프 2: 리허설 개봉과 문서 (윤곽)

루프 1의 리뷰가 PASS(또는 한도에 따른 사용자 결정)이고 `direction_by_horizon.json`의 리허설 후보가 커밋된 뒤에 시작한다.

- **Task 2-1 (Worker 2): 리허설 개봉과 종합.** 노트북 14 끝에 절 둘을 더한다. ① 리허설: 원자료를 2021-12-31 이하로 자른 사본으로 `build`하고, 기록 파일에 이 Run의 리허설 줄이 있으면 그 결과를 읽고 없으면 JSON의 후보로 `open_period("rehearsal", "02-horizon-direction-ic", …)`를 부른다. `score`는 `binary_verdict` 결과에 평가 행 수를 더한 dict다. 진짜 호출 전에 같은 `score` 함수를 탐색 구간의 평가 표에 적용해 오류가 없는지 본다(리허설 자료로 예행연습하지 않는다). 호출이 예외로 끝나면 다시 시도하지 않고 Orchestrator에게 보고한다. ② 종합: `ic_by_horizon.json`의 소스별 판정과 D2를 나란히 놓고, 둘 다 지지면 "도움이 된다", 하나만이면 "근거가 약하다", 둘 다 아니면 "도움이 된다는 근거가 없다"를 출력한다. 채우는 완료 기준: 7, 8. 수정 가능한 파일: `notebooks/14_direction_by_horizon.ipynb`, `notebooks/results/direction_by_horizon.json`, `notebooks/period_openings.jsonl`.
- **Task 2-2 (Documenter, 커밋은 Orchestrator): 문서.** `docs/development_log.md`의 새 항목(37번부터: 가설 I1·I2·D1·D2의 판정과 수치, 시험한 수, 주기 결론, 리허설 결과, 누가 무엇을 찾았는지), `docs/architecture.md`의 연구 경로 절. 채우는 완료 기준: 11. Task 2-1 뒤에 한다.
- **Orchestrator의 확인:** 완료 기준 9, 10.

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 리허설 셀의 실수로 한 번뿐인 개봉을 오류로 쓴다 | 이 Run의 리허설 결과가 없다 | 루프를 나눠 탐색 결과와 후보를 먼저 리뷰받는다. `score`는 탐색 표로 먼저 돌린다. 오류가 나면 기록이 남고 사용자가 정한다 |
| 노트북이 2020년 이후 자료를 계산에 쓴다(Run 1 루프 2의 차단 지적) | 봉인 규칙 위반 | 첫 셀에서 원자료를 자른다. 입력 최댓값 출력과 `assert`. 리뷰어가 입력을 감싸 확인하도록 지시서에 Run 1의 방법을 적는다 |
| 후보 24개가 모두 탈락한다(노트북 03에서 원래 확률의 Brier가 기본 비율보다 나빴다) | D1 기각 | 그대로 결과다. 조건별 탈락 수를 표로 내서 무엇 때문에 졌는지(AUC인지 Brier인지) 남긴다. 확률 보정은 Run 3의 후보로 넘긴다 |
| 확장 묶음은 COT 결측(14일 지난 값) 때문에 평가 행이 기본 묶음보다 적다 | D2의 비교가 다른 행끼리 된다 | 두 예측에 모두 있는 행으로만 비교하고 행 수를 적는다 |
| 120일 주기는 독립 표본이 16개쯤이다 | 구간이 넓어 거의 판정 불가 | 주기마다 겹치지 않는 표본 수를 표에 적는다. 판정 규칙은 주기마다 같다 |
| Worker 1(antigravity)은 명령마다 사용자 승인이 필요하다 | 노트북 Task가 느려진다 | 사용자에게 승인 대기를 알린다. 늦어지면 Task 1-3을 Worker 2에게 1-4 뒤에 맡긴다(파일이 겹치지 않는다) |
| Orchestrator가 지시서의 예시 코드에서 계획의 규칙을 어긴다(Run 1에서 반복) | 워커가 예시를 따른다 | 지시서의 예시는 노트북 11의 첫 코드 셀(자른 사본으로 `build`)을 그대로 가리키고, 지시서를 보내기 전에 호출자를 직접 열어 대조한다 |

## 구현 중 정한 것

(없음)
