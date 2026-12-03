FAIL

**모드와 대상** — Hard code 리뷰, 루프 1의 Task 1-1–1-8, `cec1b5c..060bda89db0926626d907889b2fa0b89385a7ff2`. 차단 6건, 사소 2건.

**실행한 명령과 결과**

- 끝 커밋의 임시 사본에서 `PY -m pytest`를 실행했다. **144 passed, 17 skipped**, 59.23초. `PY`는 지정된 외부 venv의 Python이다.
- 지시서 8개의 완료 기준을 명세와 대조했다. 수락 기준, 검증 명령, 수정 가능 파일은 계획과 일치했다. Task 1-6의 실패 검증은 계획의 구현 중 정정에 따라 회귀 테스트는 통과하고 새 기능 테스트는 실패하는 것으로 읽었다.
- `git diff --check`와 `git ls-files -- data .env`의 출력은 비어 있었다. 작업 트리의 HEAD `77f2007`, staged·unstaged diff, 기존 미추적 `orca.yaml`의 해시는 리뷰 전후 같았다.

**동작**

1. `sources.main`은 23:00 UTC를 기준으로 수집 종료일을 계산하고, 운영 소스와 후보 소스를 갱신한 뒤 가격의 마지막 날짜를 달력과 대조한다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:264)
2. `fetch_cot`은 Coffee C의 CSV를 날짜와 포지션 수치로 변환한다. `update_parquet`은 집계일이 같은 행을 새 행으로 바꾸고 임시 파일을 통해 저장한다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:148)
3. `dataset.build`는 원자료를 거래일 축에 맞추고 보정 가격, 가격·거시·기후·후보 피처, 타깃을 한 표로 묶는다. [dataset.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/dataset.py:16)
4. `adjusted_prices`는 마지막 거래일 이후 첫 종가일을 교체일로 표시하고, 그날의 수익률을 제외한 로그 지수를 누적한다. `base_targets`는 이 지수에서 지평별 수익률, 변동성 정규화 수익률, 월평균 변화를 만든다. [rollover.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/rollover.py:36), [targets.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/targets.py:22)
5. `explore_folds`는 목표일이 학습 또는 평가 구간 끝을 넘는 행을 제외한다. `walk_forward`는 fold마다 같은 설정의 새 모델을 학습하고 평가 행의 예측과 학습 구간 상승 비율을 돌려준다. [validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:20)
6. `open_period`는 개봉 기록을 읽어 재개봉 여부를 확인하고, 평가와 채점이 끝나면 기록을 추가한다. `binary_verdict`는 AUC, macro-F1, Brier 조건을 결합한다. [validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:96)

**차단 지적**

1. **Task 1-4, Worker 1 — 봉인 구간을 두 번 채점하거나 기록 없이 채점할 수 있다.** `PY repro.py opening`에서 같은 기록 경로로 두 호출을 동시에 시작했다. 기대 결과는 한 호출만 채점하고 다른 호출은 `RuntimeError`로 종료하며 기록은 1줄이다. 실제로는 `opening: [{'records': 2}, {'records': 2}] entries: 2`였다. 기록을 생성할 수 없는 경로에서도 채점 함수가 2행을 받은 뒤 `FileExistsError`가 났고 개봉 기록은 없었다. 완료 기준 8(c)의 “열 때마다 기록 파일에 … 한 줄 추가”와 봉인 구간을 한 번만 연다는 명세에 어긋난다. **원인 — Worker 판단.** 지시서는 봉인 구간을 두 번째로 열 때 모델을 만들기 전에 멈추도록 했지만, 구현은 기록 확인과 추가 사이에서 채점을 실행한다. [validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:111), [재현 스크립트](/tmp/coffee-loop1-review.kECdSU/repro.py)

2. **Task 1-7, Worker 2 — 읽을 수 없는 Parquet 하나가 뒤의 수집까지 중단한다.** 두 커밋에서 같은 `repro.py broken`을 실행했다. 손상 파일 다음에 정상 소스를 배치했을 때 기준 커밋은 `broken: failed`, `next: ok`, `next saved: True`를 출력했다. 끝 커밋은 `ArrowInvalid`, `next saved: False`였다. 완료 기준 1의 소스별 수집 상태 출력과 계획의 운영 수집 계약을 깨뜨린다. **원인 — Worker 판단.** 결정 기록은 “실패 경로에만 `_last_valid_date`”를 쓰기로 했지만, 실패 처리에서 같은 파일을 다시 읽으며 두 번째 예외를 처리하는 경로가 없다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:235), [결정 기록](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/decisions/1-7.md:13), [재현 스크립트](/tmp/coffee-loop1-review.kECdSU/repro.py)

3. **Task 1-7, Worker 2 — 불완전한 COT 응답이 정상 저장 행을 덮어쓴다.** `PY repro.py cot`에서 이미 저장된 집계일의 `noncomm_long`을 빈 셀로 돌려줬다. 기대 결과는 `SourceError`와 기존 파일 보존이다. 실제 출력은 `status: ok`, `file unchanged: False`, `noncomm_long: nan`이었다. 응답 본문 전체가 비어 있으면 `SourceError` 대신 `EmptyDataError`가 났다. 이는 완료 기준 12를 구현하는 계획의 “필요한 열이 없거나 숫자가 아니면 `SourceError`를 내고 파일을 쓰지 않는다”는 계약에 어긋난다. **원인 — Worker 판단.** 결정 기록은 숫자 변환으로 조용한 `NaN`을 막는다고 적었지만, CSV 파서가 빈 셀을 숫자 변환 전에 `NaN`으로 바꾼다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:162), [결정 기록](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/decisions/1-7.md:11), [재현 스크립트](/tmp/coffee-loop1-review.kECdSU/repro.py)

4. **Task 1-7, Worker 2 — 마감 전 가격이 파일에 있으면 수집 명령이 정상 종료한다.** `PY repro.py price`에서 실행 시각은 `2019-12-03 22:00 UTC`, 요청 종료일은 `2019-12-02`였다. 저장 파일에 12월 3일 봉이 있자 실제 출력은 `마지막 날짜 2019-12-03, 마감된 최신 거래일 2019-12-02`, 종료 코드 `0`이었다. 완료 기준 1은 “가격의 마지막 날짜는 실행 시점에 마감된 최신 거래일”이라고 정한다. 해당 일치가 성립하지 않으면 성공으로 처리할 수 없다. **원인 — Worker 판단.** 지시서에는 종료 코드 `0`의 조건으로 두 날짜의 일치를 명시했지만, 구현은 가격 날짜가 더 오래된 경우만 검사한다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:274), [재현 스크립트](/tmp/coffee-loop1-review.kECdSU/repro.py)

5. **Task 1-1, Worker 1 — 원자료 가격 파일의 불변성을 확인하는 회귀 테스트가 없다.** 명세 2(d)는 “원자료 가격 파일은 바뀌지 않는다”고 정하고, 지시서는 “2의 (a)–(d) … 각각에 그것만 검사하는 테스트 함수”를 요구한다. 해당 테스트의 docstring은 “입력 종가 시계열은 호출 뒤에도 바뀌지 않는다”이며 실제 단언은 `pd.testing.assert_series_equal(close, original)`이다. 리뷰에서는 실제 자료를 2019년 말까지 잘라 연구용 데이터셋을 만들기 전후로 `prices.parquet`의 SHA-256이 같음을 별도로 확인했다. **원인 — Worker 판단.** 지시서는 파일을 명시했고, 테스트는 메모리 객체를 비교한다. [test_rollover.py](/Users/sj/Workspace/Coffee_Price_Prediction/tests/test_rollover.py:195), [명세](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md:75)

6. **Task 1-7, 계획 — 일일 배치의 콘솔 출력과 실행 기록이 바뀐다. 2단계에서 발견.** 기준·끝 커밋에서 같은 `repro_daily.py`로 `pipeline.daily`를 실행하고 외부 수집과 DB를 fixture로 대체했다. 기대 결과는 명세 65행의 “일일 배치의 출력 … 변경” 제외에 따른 동일 출력이다. 실제로 `macro_oil: ok`에 `(마지막 날짜 2016-12-30)`이 붙었고, 실패한 `macro_brl`의 `steps[0]["results"]`에도 `last_date`가 추가됐다. 이 `steps`는 `db.finish_run`으로 전달된다. **원인 — 계획.** 계획은 “`pipeline.py`는 … 결과에서 `source`와 `status`만 읽”는다고 했지만, 호출자는 결과 전체를 실행 기록에 담는다. 결정 기록에도 일일 배치 로그가 함께 바뀐다고 적혀 있다. [pipeline.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/pipeline.py:210), [기록 저장 호출](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/pipeline.py:314), [계획](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:190), [재현 스크립트](/tmp/coffee-loop1-review.kECdSU/repro_daily.py)

**사소한 지적**

- **Task 1-2, Worker 2.** 임시 사본에서 최종 판정의 `and pass_f1`을 제거하고 `PY -m pytest -q tests/test_validation.py`를 실행해도 **28 passed**였다. `PY repro.py f1`의 AUC·Brier 통과, F1 실패 사례는 원본에서 `passed=False`, 변형본에서 `passed=True`였다. 완료 기준 10의 세 조건 중 F1만 실패하는 경우를 기존 테스트가 놓친다. [test_validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/tests/test_validation.py:324)
- **Task 1-4, Worker 1.** `binary_verdict`에 합성 상승·하락 라벨과 각각 `1.1`, `-0.1`을 넘기니 Brier `0.01`, `passed=True`였다. `prob_up`은 상승 확률을 받는 인터페이스이므로 이 범위 밖의 값은 입력 오류로 드러나는 편이 안전하다. [validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:155)

**영향 범위**

- 후보 파일이 운영 로딩의 필수 조건이 되지 않는다는 사실은 `test_update_all_and_load_sources_default_to_operational_jobs_only`로 확인했다. 기존 운영 피처의 회귀 테스트도 통과했다. 조율 담당의 기계적 검사에는 같은 기준일의 동결 모델 출력 180행에 대한 SHA-256 일치가 기록돼 있다. [기계적 검사](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/evidence/loop1-mechanical.md:5)
- 실제 후보 Parquet 세 개의 날짜 열을 확인했다. COT는 `2005-01-04`–`2026-11-24`, 달러 인덱스는 `2005-01-03`–`2026-12-02`, VIX는 `2005-01-03`–`2026-12-01`이다. 2019년 말까지의 원자료로 연구용 표를 만들었을 때 3,776행 × 92열이었고, 2012–2019년 `vol_60` 결측은 54행이었다.
- 임시 사본에서 σ=0 검사 제거, 가격 지연 비교 반전, COT 유효 기간 15일 변경을 각각 별도로 실행했다. 기존 테스트는 각 변형에서 한 건씩 실패해 해당 회귀를 잡았다.

**확인 못 한 것** — DB URL이 없어 DB 테스트 17개를 실행하지 못했다. 실제 외부 수집은 재실행하지 않았으며 Task 1-7의 수집 출력 기록과 로컬 파일 날짜를 확인했다. 동결 모델 출력 비교는 조율 담당이 남긴 증거를 사용했다.
