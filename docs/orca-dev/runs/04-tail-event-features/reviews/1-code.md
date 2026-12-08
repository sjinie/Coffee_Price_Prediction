FAIL

**모드와 대상**

Hard code 리뷰. Run 4 루프 1의 Task 1-1·1-2·1-3, `e95bcc0..c405d4a`. 실제 워크트리 HEAD `6c92ad6`에는 리뷰 지시서 커밋 한 건이 더 있어, 실행은 `c405d4a`의 임시 사본에서 했다. 리뷰 전후 HEAD는 같았고 `git status --porcelain` 출력은 비어 있었다.

**실행한 명령과 결과**

- 지정 venv의 `PY -m pytest -p no:cacheprovider`는 **241 passed, 17 skipped**였다. `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`는 `OK`, `tail_counts.py`의 켜진 날 수는 사건 순서대로 225·139·433·173·425였다.
- 임시 사본에서 `PY -m jupyter nbconvert --to notebook --execute notebooks/16_tail_event_features.ipynb --output-dir /private/tmp/tailreview.DkMLhQ/out`는 종료 코드 0이었다. 결과 JSON과 PNG의 SHA-1은 각각 `b1935d6d659a2263bf12940f548a495c779ff056`, `fc9381edcf92eb234435185e32ee02fa419fd30a`로 실행 전후가 같았다. 커널 종료 중 `psutil`의 `sysctl` 권한 오류가 로그에 있었고 실행본은 저장됐다.
- 등록문 7,278자는 계획과 일치했다. `99d0d16`의 노트북에는 markdown 셀 하나만 있었고 채점·결과 커밋보다 앞섰다. `PY verify.py`로 커밋본·재실행본의 출력과 JSON을 대조했다. 후보 12×18, 묶음 비교 6×7, 판정 E 30×30, 연도별 12×16 표가 일치했고 열 생략은 없었다. A·E 통과는 0, 사건 수 10 이상인 E는 10칸, X0–X3은 모두 기각, 후보는 LogisticModel·20거래일이었다. 입력 관측일·사용 기준일·사용 목표일의 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이었다.
- 완료 기준 10의 운영 경로·이전 실험 diff는 비어 있었고 `coffee/features.py`의 numstat은 `55  0`이었다. `git diff --stat main -- notebooks/period_openings.jsonl` 출력도 비어 있었다.

**동작**

- 노트북 16:165에서 원자료를 관측일로 제한하고 `build`한 거래일 표에 피처 일곱 개를 붙인다. 각 피처는 현재·과거 값으로 계산한다. `coffee/features.py:502`
- `explore`는 주기별로 52개 피처가 완전한 행의 fold를 만들고 학습 라벨이 양쪽에 있는지 확인한다. 노트북 16:310
- `walk_forward`는 같은 fold에서 기본·확장 묶음 두 분류기를 학습하고 평가 표에 두 상승 확률을 싣는다. `coffee/validation.py:53`, `coffee/models.py:307`
- `score`는 기준일을 거래일 위치로 바꿔 사건을 세고, 부호 라벨과 확률 0.5 문턱으로 E를 계산한다. X2용 구간은 켜진 행의 손실만 받는다. 노트북 16:250, `coffee/validation.py:443`
- `hypotheses`는 X2·X3의 근거를 사건·주기로 묶는다. `conclude`는 확장 묶음 A 통과, AUC 5% 분위, 짧은 주기, LogisticModel 순으로 한 쌍을 고른다. 노트북 16:341, 359
- 노트북은 표와 그림을 출력한 뒤 날짜를 검증하고 JSON을 저장한다. 그림에 실패하면 저장 셀에 닿지 않는다. 노트북 16:2901, 2965, 390

**차단 지적**

1. **Worker 1, Task 1-3. 사건이 전혀 없는 정상 평가 자료에서 그림 셀이 결과 저장을 막는다.** 임시 사본에서 `PYTHONPATH="$PWD" MPLBACKEND=Agg PY plot-full-probe.py`를 실행했다. 평가 행 60개, 사건 다섯 종류 모두 0회인 합성 입력이 실제 탐색·모델·채점 셀을 지났다. LogisticModel 60거래일 쌍에서 Brier 차는 `-0.060312097428457855`, 95% 구간은 `[-0.06031209742845785, -0.06031209742845782]`였다. 점추정값이 부동소수점 반올림으로 아래 끝보다 작아 노트북 16:2911의 `diff - low`가 음수가 됐다. 실제 그림 셀은 `ValueError: 'yerr' must not contain negative values`로 종료 코드 1을 냈고 저장 대역은 호출되지 않았다. 기대 결과는 완료 기준 8의 “실제 자료가 지나는 것과 같은 함수를 아래 합성 입력으로 돌려 모두 예외 없이 끝난다”에 따라, 8(d)의 사건 0회 자료에서도 E 30칸이 판정 불가로 출력되고 JSON 저장까지 끝나는 것이다. **원인은 Worker 판단.** 지시서는 “실제 자료와 합성 입력이 같은 함수”를 지나야 한다고 했고, 결정 기록 1-3에는 “합성 (b)(c)는 E1만 켜는 표”를 구성하고 채점 조건을 변이시킨 근거가 있다. 그림 셀이 요구하는 점추정값과 구간 끝의 순서는 그 검증에서 확인되지 않았다.
2. **계획·조율. Task 1-3이 계획 리뷰 통과 전에 등록과 계산을 진행했다.** 명세 8행은 “계산 전 등록을 옮기는 노트북 Task(1-3)는 계획 리뷰가 PASS한 뒤에 시작한다”고 정하고, `1-3-worker.md:210`은 “선행 Task: 1-1, 1-2, 계획 리뷰 PASS”라고 옮겼다. 두 계획 리뷰 원문의 첫 줄은 모두 “FAIL”이다. `plan.md:359`는 “리뷰 한도(두 번)를 다 써서 세 번째 리뷰는 받지 않았다”고 기록한다. 그 뒤 `99d0d16`에서 등록하고 `c405d4a`에서 계산 결과를 저장했다. **원인은 계획.** 조율 기록에는 재확인 지적을 반영한 결정이 있고, Task 1-3을 시작하기 전에 PASS를 받거나 명세의 선행 조건을 바꾼 근거는 제공된 기록에서 확인되지 않았다. 등록문이 결과 계산보다 앞섰다는 완료 기준 4는 충족한다.

**사소한 지적**

- **Worker 1, Task 1-3. 기존 합성 확인이 X2의 사건 행 선택 회귀를 놓친다.** 완료 기준 5는 “사건이 켜진 평가 행만의 Brier 평균 차와 95% 구간”을 요구한다. 임시 사본에서 `PY probe-x2.py score-x2`로 `loss[TAIL][on], loss[BASE][on]`을 전체 행으로 바꿔도 기존 셀은 “합성 확인 통과”를 출력했다. 이후 같은 스크립트의 독립 검사는 기대 평균 `−0.0375` 대신 `+0.4111111111111112`를 받아 실패했다. 원본 채점은 독립 검사를 통과했다. 두 묶음에 같은 확률을 주는 현재 합성 입력은 행 집합을 바꿔도 손실 차가 0이다.
- **Worker 1, Task 1-3. 판정 E 표에 내부 필드명이 노출된다.** 프로젝트 기준은 “주석·문서·표·그래프는 한국어로 쓴다”라고 하고, 지시서는 “주석·표·그림의 글은 한국어로 쓴다”라고 한다. 커밋된 노트북의 판정 E HTML 표에는 `<th>cv_n_calls</th>`, `<th>cv_precision_up</th>` 등 내부 영문 열 이름 15개가 보인다.

**영향 범위**

- 확인하고 넘긴 것. 두 묶음의 확률이 기존 `walk_forward`에서 같은 평가 행에 실리는 것은 `predict`의 반환 인덱스와 무관하다. `walk_forward`가 두 열을 배열로 꺼내 평가 기준일로 재구성한다. 두 실제 분류기의 독립 예측과 비교한 테스트가 통과했고, 임시 사본의 `PY ../mutate.py`에서 확장 fit에서 `extra`를 빼면 두 분류기 비교가 모두 실패했다. 동일 스크립트로 `2σ` 경계를 `>`에서 `>=`로 바꾸면 극단치 피처 테스트 한 건이, 사건 간격에서 `>=`를 `>`로 바꾸면 사건 테스트 두 건이 실패했다.
- `PY probe.py time`에서 다섯 절단점 뒤의 입력을 바꿔도 앞의 일곱 피처가 모두 같았다. `PY probe.py score-gate`와 `score-direction`은 각각 사건 수 문턱과 확률 방향을 뒤집었고 합성 확인의 `AssertionError`로 끝났다.
- `PY probe.py foldless`는 실제 탐색 셀부터 저장 대역까지 완료했다. A 12개 모두 판정 불가, X0·X1 기각, X2·X3 판정 불가, 첫 후보 LogisticModel·5거래일이었다. `PY probe.py noevents`도 평가 행 2,027–2,082개에서 E 30칸 모두 사건 수 0과 판정 불가를 저장했다. 평가 행이 60개인 별도 입력에서 그림 실패를 재현했다.

**확인 못 한 것**

- 자료 범위의 “읽지 않는다”는 탐색 계산에 쓰지 않는다는 뜻과 원자료 파일에서 행을 역직렬화하지 않는다는 뜻으로 읽힌다. 구현은 전자다. `load_sources`가 Parquet을 읽은 직후 관측일을 잘라 `build`에 넘긴다. 리허설·봉인 타깃과 개봉 경로는 사용하지 않았고 노트북 13–15는 실행하지 않았다. 루프 2의 완료 기준은 이번 판정에 포함하지 않았다.
- 재현 스크립트와 로그는 `/private/tmp/tailreview.DkMLhQ`에 있다.

**reportPath**

`/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee-Price-Prediction-Run-4/1eeb359a-1ef4-48da-8a92-5d9112b9ea4f/scratchpad/1-code-review.md`
