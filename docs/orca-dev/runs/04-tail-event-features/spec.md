# 명세: 극단치(Tail-event) 피처 (Run 4)

- 수준: Hard
- 수준의 근거: 되돌릴 수 없는 호출이 있다(리허설 구간의 `open_period`는 Run마다 한 번이고 기록이 남는다). 새로 정할 설계 결정이 둘 이상이다(극단치 피처 7개의 정의, 사건과 사건 수의 정의, 사건 조건부 판정). 루프가 둘 필요하다(탐색 → 리허설). 운영 경로와 같은 모듈 `coffee/features.py`에 함수를 더한다.
- 사용자 지시로 줄인 것 (2026-12-06, 인터뷰 Q6의 추천 답을 "추천안대로 구현 시작"으로 승인):
  - Hard의 "테스트를 별도 Task로 구현보다 앞에 둔다"를 쓰지 않는다. 테스트는 구현하는 Task 안에서 먼저 쓴다.
  - 형태 비교는 계획에 짧게 적고, 대안 설계를 따로 받지 않는다.
  - 함수와 클래스를 더하는 Task(1-1, 1-2)는 계획 리뷰와 나란히 시작한다(Run 3과 같다. 사용자의 "구현 시작" 지시). 계산 전 등록을 옮기는 노트북 Task(1-3)는 계획 리뷰가 PASS한 뒤에 시작한다.
  - PR 수정 루프가 생기면 노트북의 함수를 고친 경우에만 Reviewer 재확인을 한 번 붙인다.

## 영향 분야

| 분야 | 문서 | 근거 |
|---|---|---|
| 인터페이스 | references/domains/interfaces.md | `coffee.features`, `coffee.models`, `coffee.validation`에 함수와 클래스를 더한다. Run 5가 이 위에서 일한다 |

## 목표

이 Run이 끝나면 극단치 피처 7개를 만드는 함수가 `coffee` 패키지에 있고, 탐색 구간(2012–2019)에서 기본 묶음(45개)과 기본 + 극단치 묶음(52개)을 같은 학습 행·평가 행에서 비교한 결과, 사건이 켜진 행에서의 판정(사건 조건부 판정), 리허설 구간(2020–2021)을 한 번 연 결과가 노트북 16과 개발 기록에 있다. 사건 수가 모자라 판정할 수 없는 사건은 "판정 불가"로 기록돼 있다.

## 하지 않을 것

- 극단치의 기준값(2σ, 3일, 250거래일, 756거래일, 95%·5%, z −2, z −1.5)과 창 길이(20·21·63거래일)를 바꿔 보는 것. 사건 수의 기준(10번)을 바꾸는 것.
- 모델 설정 탐색, 확률 보정, 피처 선택, 3분류 타깃.
- Run 2에서 넘어온 것: 40거래일 이상 주기의 AUC가 0.5보다 낮은 원인, `enso_state`·`biennial_sin`의 판정, "변환 제안" 피처 19개의 변환.
- Run 3에서 넘어온 것: 큰 추세만 학습한 쪽의 Brier가 더 나쁜 이유, 확률 보정.
- 고점 대비 낙폭을 사건으로 쓰는 것(탐색 구간의 77%에서 켜져 있어 드문 사건이 아니다. 피처로만 쓴다). 사건을 하나로 합친 판정(합치면 48%의 날에 켜진다).
- 봉인 구간(2022–2026)의 개봉. 리허설 구간을 이 Run에서 두 번 이상 여는 것.
- 운영 모델 `2026-10-06`, 일일 배치의 출력, DB, API, 화면의 변경. `coffee/dataset.py`, 노트북 01–15와 그 결과 파일의 변경.
- 새 의존성.

## 완료 기준

번호를 붙인다. 계획과 지시서는 이 문장을 글자 그대로 옮긴다.

1. `coffee.features`에 `TAIL_FEATURES`(이름 7개)와 `tail_features(frame)`가 있고 테스트가 다음을 확인한다. (a) 일곱 피처가 `plan.md`의 "극단치 피처의 정의"대로 계산된다(손으로 계산한 작은 입력). (b) 어느 행의 값도 그 뒤 행의 입력을 바꿔서는 달라지지 않는다. (c) 입력이 결측일 때의 값이 정의와 같다. (확인: `PY -m pytest tests/test_tail_features.py`)
2. `coffee.validation.count_events(positions, gap)`가 있고 테스트가 다음을 확인한다. (a) 빈 입력은 0이다. (b) 켜진 위치 사이에 꺼진 날이 `gap`개보다 적으면 한 사건으로, `gap`개 이상이면 다른 사건으로 센다. (확인: `PY -m pytest tests/test_validation.py`)
3. `coffee.models.BundlePairModel`이 있고 테스트가 다음을 확인한다. (a) `predict`가 돌려주는 표의 `p_base`는 같은 분류기를 `features`만으로 학습한 예측과 같고 `p_tail`은 `features + extra`로 학습한 예측과 같다. (b) `walk_forward`에 그대로 넘길 수 있고 평가 표에 `p_base`, `p_tail` 열이 있다. (확인: `PY -m pytest tests/test_models.py tests/test_validation.py`)
4. 노트북 16의 첫 셀에 가설, 후보, 극단치의 기준값, 사건, 판정 규칙이 `plan.md`의 "계산 전 등록"과 글자 그대로 적혀 있고, 그 셀만 담은 커밋이 결과를 담은 커밋보다 앞선다. (확인: `git log --oneline -- notebooks/16_*.ipynb`, 첫 셀과 `plan.md`의 대조)
5. 노트북 16의 결과에 후보 12개의 판정 A(`binary_verdict`), 기본 + 극단치 후보 6개 × 사건 5개의 판정 E 30칸(사건 수, 켜진 평가 행 수, 판정 불가 여부, `call_verdict`의 값), 묶음 비교 6쌍의 Brier 차와 95% 구간(모든 평가 행, 사건이 켜진 행)이 표로 있다. 시험한 후보의 수(12), 판정 A의 수(12), 판정 E의 수(30)와 그 가운데 사건 수가 10 이상인 수, 판정별 통과 수, 가설 X0·X1·X2·X3의 판정, 리허설에 올릴 후보가 계산 결과에서 출력되고 `notebooks/results/tail_event_features.json`에 있다. (확인: 노트북 실행 결과, JSON)
6. 노트북 16의 탐색 부분은 2019-12-31 이하로 자른 원자료로 만든 데이터셋만 쓴다. 입력 관측일의 최댓값과 학습·평가에 쓴 행의 기준일·목표일 최댓값이 출력돼 있고 모두 2019-12-31 이하다. (확인: 노트북의 자료 범위 출력과 검사 함수)
7. 노트북 16의 `assert`, `save_result` 호출, `open_period` 호출은 모두 함수 본문 안에 있고, 그 함수들은 합성 확인이 부른다. 셀의 최상위에는 `assert`, `if`, `for`, `while`, `try`가 없다. (확인: `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`가 `OK`를 출력하고 종료 코드 0)
8. 노트북 16의 합성 확인이 실제 `open_period` 호출보다 앞에 있고, 실제 자료가 지나는 것과 같은 함수를 아래 합성 입력으로 돌려 모두 예외 없이 끝난다. (a) 평가 행이 0개인 표: 판정 A와 판정 E가 모두 판정 불가다. (b) 한 클래스뿐인 표(모든 행의 `z_h`가 `2·√h`, 두 확률이 모두 0.8)에서 사건이 10번 이상 켜지고 켜진 행이 `max(30, 2h)`개 이상이면: 판정 A는 판정 불가, 판정 E는 계산되고 탈락이다. (c) 같은 표에서 사건이 9번만 켜지면: 판정 E는 판정 불가다. (d) 사건이 한 번도 켜지지 않는 표: 사건 수 0, 판정 E는 판정 불가다. (e) fold가 없는 자료(피처 하나가 모두 결측): 탐색 함수부터 가설, 후보 고르기, 결과 저장 함수(저장 대역), 리허설 후보, 개봉 함수(`open_period` 대역), 리허설 결과 함수까지 지나고, 후보 12개의 판정이 모두 판정 불가이며, 가설 X0·X1은 기각, X2·X3은 판정 불가, 고른 후보는 등록한 순서의 첫 후보다. 어느 입력에서도 통과(`passed`가 참)인 판정이 없다. (확인: 노트북 실행 결과, 셀의 순서)
9. 리허설 구간을 이 Run의 이름으로 한 번 열었다. `notebooks/period_openings.jsonl`에 `run`이 `04-tail-event-features`이고 `period`가 `rehearsal`인 줄이 정확히 하나 있고, `sealed`인 줄은 없고, Run 2와 Run 3의 줄은 `main`의 것과 바이트 단위로 같다. 노트북 16을 다시 실행해도 줄이 늘지 않고 결과 JSON이 같다. (확인: 기록 파일, `git diff main -- notebooks/period_openings.jsonl`이 줄 하나의 추가만 보인다, 재실행 전후 해시)
10. 운영 경로와 지난 실험이 바뀌지 않았다. `git diff --stat main -- model_artifacts coffee/pipeline.py coffee/api.py coffee/db.py coffee/dataset.py coffee/sources.py frontend 'notebooks/0*.ipynb' 'notebooks/1[0-5]*.ipynb' notebooks/results/direction_by_horizon.json notebooks/results/ic_by_horizon.json notebooks/results/three_class_selective.json`의 출력이 비어 있다. `git diff --numstat main -- coffee/features.py`의 지운 줄 수가 0이다(더하기만 했다). (확인: 두 명령의 출력)
11. `PY -m pytest`가 통과한다. 수집한 테스트 수가 Run 전(236개: 219 passed, 17 skipped)보다 줄지 않았다. 노트북 16은 처음부터 끝까지 오류 없이 다시 실행된다. (확인: 명령 출력, `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/16_tail_event_features.ipynb`)
12. `docs/development_log.md`에 이 Run의 결과(사건 수, 후보 수, 판정별 통과 수, 판정 불가인 칸의 수, 가설 판정, 리허설 결과)와 "누가 무엇을 찾았나"가 새 항목으로 있다. 리허설 구간을 세 번째로 열었고 서리 피처가 2021년 7월 서리의 결과를 아는 상태에서 고른 것이라는 점이 적혀 있다. `docs/architecture.md`에 극단치 피처, 사건과 사건 수, 판정 E가 적혀 있다. 문서의 수치는 결과 JSON과 같다. (확인: 두 파일의 내용, JSON과의 대조)

## 제약

- **자료 범위.** 탐색은 평가 기준일 2012–2019에서만 한다. 리허설(2020–2021)은 Run 끝에서 `open_period`로 한 번만 열고 run 이름은 `04-tail-event-features`다. 봉인(2022–2026)은 열지 않는다.
- **개봉 기록.** `notebooks/period_openings.jsonl`을 지우거나 없는 상태로 노트북 14·15를 실행하지 않는다(리허설이 다시 열린다). 노트북 13·14·15의 첫 셀은 고치지 않는다.
- **계산 전 등록.** 가설, 후보, 판정 규칙, 극단치의 기준값은 계산 전에 노트북 16의 첫 셀에 적고 먼저 커밋한다. 결과를 본 뒤 규칙을 바꾸면 그 사실과 이유를 새 셀과 개발 기록에 적는다(첫 셀은 고치지 않는다).
- **후보 수.** 후보는 12개, 사건은 5개로 고정한다. 시험한 후보의 수와 판정의 수를 결과에 적는다.
- **기존 코드.** `binary_verdict`, `call_verdict`, `walk_forward`, `open_period`, `dataset.build`는 고치지 않는다. `coffee/features.py`에는 더하기만 한다. 운영 경로(`build_dataset`, `pipeline`)의 출력은 그대로다.
- **리허설 구간은 세 번째 보는 구간이다.** Run 2와 Run 3이 한 번씩 열었다. 2021년 7월 브라질 서리가 이 구간에 있고, 서리 피처는 그 결과를 아는 상태에서 고른 것이다. 이번 리허설은 독립 검증이 아니라 탐색과 같은 방향인지 보는 확인이라고 기록한다.
- **합성 확인과 테스트.** "수정을 되돌리면 실패하는가"로 확인한다.
- **기록.** 결점이나 발견을 개발 기록에 적을 때는 누가 찾았는지 사실대로 적는다. 사용자에게 올리는 수치는 결과 JSON에서 다시 읽는다.
- **단순함.** 주니어 포트폴리오다. 사용자가 왜 이렇게 했는지 설명할 수 있는 구조만 둔다.

## 인터뷰에서 정한 것

Q1–Q7은 Coordinator가 추천 답과 함께 물었고 사용자가 "추천안대로 구현 시작"으로 모두 승인했다(2026-12-06). 사건 수는 승인 전에 보여 줬다(`research/00-event-count.txt`).

| 질문 | 정한 답 |
|---|---|
| Q1 타깃과 주기 | 2분류 `z_h > 0`, 5·20·60거래일 |
| Q2 극단치 피처 | 7개: 큰 움직임의 횟수, 250거래일 고점 대비 낙폭, COT 순포지션의 3년 분위, 서리철 한파의 강도와 경과일, 가뭄의 강도와 경과일. 기준값은 고정하고 바꿔 보지 않는다. `coffee/features.py`의 새 함수로 두고 운영 경로는 건드리지 않는다 |
| Q3 사건 조건부 판정의 범위 | 사건별로 따로 판정한다. 그 주기의 사건 수가 10번 미만이면 판정 불가로 두고 수만 적는다. 낙폭은 사건에서 빼고 피처로만 쓴다. 사건을 합친 판정은 하지 않는다 |
| Q4 후보와 비교 | `LogisticModel`(C=0.1)·`LightGBMClassifier`(기본값) × 주기 3 × 묶음 2 = 12개. 설정은 탐색하지 않는다. 묶음 비교는 같은 학습 행·평가 행에서 행별 Brier 손실 차의 블록 bootstrap 95% 구간(모든 평가 행, 사건이 켜진 행). 전체 판정은 `binary_verdict`, 사건 조건부 판정은 기본 + 극단치 후보에 `call_verdict` |
| Q5 리허설 | 한 번 연다. "세 번째 본 구간이고 서리 결과를 알고 정의한 피처라 독립 검증이 아니다"라고 기록한다. 결론은 전체 행의 `binary_verdict`와 묶음 비교로만 내고 사건 조건부 수치는 결론에 쓰지 않는다. 후보는 등록한 순서의 첫째 하나 |
| Q6 수준과 검증 절차 | Hard. 위 "사용자 지시로 줄인 것" |
| Q7 넘어온 것 | 모두 범위에 넣지 않고 "남은 일"로 넘긴다 |
| 승인 뒤 Coordinator가 설계에서 정한 것 (사용자에게 보고한다) | ① 기후 극단치 피처의 창은 달력일 30·90일이 아니라 거래일 21·63일로 센다(이미 시점 규칙이 적용된 거래일 축의 열에서 계산하면 운영 경로의 `climate_summary`를 건드리지 않는다). 이름도 `br_cold_excess_21`, `br_drought_excess_63`이다. 경과일은 거래일로 세고 250에서 자른다. ② 사건 E5·E6은 새 피처로 정한다(`br_cold_since ≤ 20`, `br_drought_since ≤ 62`). 세어 본 정의와 창이 조금 달라 사건 수가 며칠 단위로 다를 수 있다. 판정 불가는 노트북이 평가 행에서 센 수로 정한다. ③ `tail_features`는 `dataset.build` 안에서 부르지 않고 노트북이 `build`의 결과에 붙인다(`build`의 열 목록을 고정한 회귀 테스트가 있다) |
| 역할 | Worker는 claude-opus-5-5 medium, Reviewer는 codex gpt-6.2-sol medium(사용자 지정). Role 명세는 저장소 안 `docs/orca-dev/roles.md`를 쓴다. Gemini quota가 없어 Researcher·Utility가 필요하면 codex gpt-6-luna, Documenter는 claude-sonnet-5-5 |
