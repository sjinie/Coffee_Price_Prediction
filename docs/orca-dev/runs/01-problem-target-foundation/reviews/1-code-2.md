FAIL

**모드와 대상** — Hard code 재확인, 루프 1의 Task 1-1–1-8. 이전 끝 커밋 `060bda8`, 이번 끝 커밋 `d99fc7c`. 차단 3건.

**실행한 명령과 결과**

- 끝 커밋의 임시 사본에서 `PY -m pytest`를 실행했다. **158 passed, 17 skipped** (59.02초). 변경과 관련된 7개 테스트 파일을 별도로 실행해 **110 passed**를 확인했다. `PY`는 지정된 외부 venv의 Python이다.
- `git diff --check 060bda8..d99fc7c`에서 결정 기록을 제외한 결과와 `git ls-files -- data .env`의 출력은 모두 비어 있었다. 작업 트리 HEAD `e5e2f2e`, staged·unstaged diff, 기존 미추적 `orca.yaml`의 해시는 리뷰 전후 같았다.

**동작**

1. `sources.main`은 23:00 UTC를 기준으로 수집 종료일을 정하고 운영·후보 소스를 차례로 갱신한다. 소스별 상태와 마지막 날짜를 출력한 뒤 가격 날짜를 거래 달력과 대조한다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:273)
2. `fetch_cot`은 CSV의 필수 열을 확인하고 집계일과 포지션을 변환한다. `update_parquet`은 같은 날짜의 행을 새 값으로 바꾸고 임시 파일을 통해 저장한다. [sources.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:148)
3. `dataset.build`는 원자료를 거래일에 맞추고 보정 가격, 피처, 기본 타깃을 한 표에 모은다. [dataset.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/dataset.py:16)
4. 검증 분할은 학습과 평가 양쪽에서 목표일이 해당 경계를 넘는 행을 뺀다. `walk_forward`는 fold마다 같은 설정으로 새 모델을 학습한다. [validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:21)
5. `open_period`는 기록 파일을 잠근 상태에서 재개봉 여부를 확인하고, 채점 함수에 평가 표를 넘긴 뒤 결과를 기록한다. `binary_verdict`는 AUC·macro-F1·Brier 조건을 모두 적용한다. [validation.py](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:96)

**차단 지적**

1. **Worker 1, Task 1-4 — 채점이 중단되거나 결과 직렬화가 실패하면 봉인 구간을 다시 채점할 수 있다.** 끝 커밋의 임시 사본에서 `PYTHONPATH=. PY /tmp/coffee-loop1-recheck.V7aE44/recheck.py interrupt serialization`을 실행했다. 첫 채점은 각각 `KeyboardInterrupt`와 `TypeError`로 끝났고 두 경우 모두 `score calls: [2] log rows: 0`이었다. 같은 기록 경로로 재호출하자 두 경우 모두 `{'records': 2}`를 반환했고 `score calls: [2, 2] log rows: 1`이었다. 기대 결과는 첫 시도의 기록 1줄과 재호출의 `RuntimeError`, 채점 호출 1회다. 완료 기준 8(c)는 “열 때마다 기록 파일에 … 한 줄 추가”를 요구하고, 지시서는 “실패한 시도도 한 번으로 센다”고 명시한다. **원인 — Worker 판단.** 결정 기록은 “확인·평가·기록·`flush`”를 잠금 안에 두었지만, `KeyboardInterrupt`는 `except Exception`을 지나고 결과 직렬화는 그 예외 처리 밖에서 일어난다. [코드](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/validation.py:135) · [지시서](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/briefs/1-4-worker.md:164) · [결정 기록](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/decisions/1-4.md:12)

2. **Worker 2, Task 1-7 — 집계일이 `NaT`인 COT 응답이 정상으로 저장된다.** `PYTHONPATH=. PY /tmp/coffee-loop1-recheck.V7aE44/recheck.py cot`에 정상 행과 집계일 문자열이 `NaT`인 행을 함께 넣었다. 실제 출력은 `nat_date result: ok same bytes: False dates: [Timestamp('2019-03-19 00:00:00'), NaT]`였다. 기대 결과는 `SourceError`, `same bytes: True`, 정상 집계일만 남는 것이다. 완료 기준 12의 공개 시점 규칙에는 유효한 집계일이 필요하며, 수정 방침은 “필요한 열의 값이 비었거나 본문이 비었으면 `SourceError`를 내고 파일을 쓰지 않는다”고 정한다. **원인 — Worker 판단.** 결정 기록은 “필요한 열에 NaN이 하나라도 있으면 숫자 변환 전에 `SourceError`”라고 적었다. 원본 문자열에 적용한 결측 검사를 통과한 뒤 `pd.to_datetime`이 `NaT`를 만든다. [코드](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:164) · [수정 방침](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:594) · [결정 기록](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/decisions/1-7.md:77)

3. **Worker 2, Task 1-7 — 읽을 수 있지만 날짜가 잘못된 Parquet이 수집 결과 보고를 중단한다.** `PYTHONPATH=. PY /tmp/coffee-loop1-recheck.V7aE44/recheck.py store`에서 정상 가격, 날짜가 `not-a-date`인 Parquet, 정상 후속 소스를 순서대로 넣었다. 후속 파일은 저장됐지만(`next saved: True`), `main`이 `DateParseError`를 내면서 실패 소스와 후속 소스의 마지막 날짜, 최종 가격 대조를 출력하지 못했다. 기대 결과는 실패 소스의 마지막 날짜 `None`, 후속 소스의 마지막 날짜와 가격 대조 출력, 종료 코드 `1`이다. 완료 기준 1은 “소스마다 … 수집 상태와 마지막 날짜”의 출력을 요구한다. **원인 — Worker 판단.** 결정 기록은 `_last_valid_date`에서 읽기 예외를 `None`으로 바꾸기로 했다. 실제 예외를 내는 날짜 변환은 `try` 밖에 있다. [코드](/Users/sj/Workspace/Coffee_Price_Prediction/coffee/sources.py:223) · [명세](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md:74) · [결정 기록](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/decisions/1-7.md:75)

**이전 지적의 해결 여부**

| 번호 | 재확인 결과 |
|---|---|
| 1 | **미해결.** 동시 호출은 채점 1회, `RuntimeError` 1회, 기록 1줄이었다. 기록을 열 수 없는 경로도 채점 전에 거부됐다. 채점 중단과 직렬화 실패 뒤 재개봉은 차단 1에 남았다. |
| 2 | **해결.** 기존 `broken` 재현에서 손상 파일은 `failed`, 다음 소스는 `ok`, `next saved: True`였다. 읽을 수 있는 파일의 잘못된 날짜는 차단 3에 해당한다. |
| 3 | **미해결.** 기존 빈 숫자 셀과 빈 본문 재현은 `SourceError`를 냈고 파일이 보존됐다. 날짜 변환이 만든 결측은 차단 2에 남았다. |
| 4 | **해결.** 기존 `price` 재현에서 요청 종료일은 `2019-12-02`였고, 파일에 마감 전 `2019-12-03` 봉이 있으면 이유를 출력하고 `1`을 반환했다. |
| 5 | **해결.** `test_build_leaves_the_raw_price_file_unchanged`가 통과했다. 합성 Parquet을 `load_sources`와 `dataset.build`로 처리하기 전후에 SHA-256을 비교한다. |
| 6 | **해결.** 같은 fixture로 `cec1b5c`와 `d99fc7c`의 `pipeline.daily`를 실행했다. 콘솔 출력과 `steps[0]`이 같았고 실패한 소스 결과의 키도 `source`, `status`, `error`로 같았다. |

**사소한 지적** — 새 지적 없음. 기존 F1 단독 실패와 확률 범위 밖 입력에는 회귀 테스트가 추가됐고 통과했다.

**영향 범위** — 운영 호출이 후보 Parquet을 요구하지 않는다는 사실을 `test_update_all_and_load_sources_default_to_operational_jobs_only`로 확인했다. 기존 운영 데이터셋 회귀 테스트와 `pipeline.daily`의 콘솔·실행 기록 비교도 통과했다. 동결 모델 출력은 조율 담당이 같은 기준일의 180행을 비교해 SHA-256 일치를 확인했다. [기계적 검사](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/evidence/loop1-mechanical.md:18)

**확인 못 한 것** — `COFFEE_TEST_DATABASE_URL`이 없어 DB 테스트 17개는 건너뛰었다. 실제 외부 수집과 동결 모델 비교는 재실행하지 않았다. 로컬 Parquet의 날짜 열만 읽어 후보 3개가 모두 2005년 1월에 시작하고 2026년 11월 24일(COT), 12월 1일(VIX), 12월 2일(달러 인덱스)까지 있음을 확인했다.

**참고** — 재현은 저장소 바깥에서 합성 fixture로 실행했다. [재현 스크립트](/tmp/coffee-loop1-recheck.V7aE44/recheck.py)
