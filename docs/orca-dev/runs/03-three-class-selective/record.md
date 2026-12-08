# Run 기록: 03-three-class-selective

- 날짜: 2026-12-05
- 브랜치: Run-3
- PR: https://github.com/sjinie/Coffee_Price_Prediction/pull/22
- 수준: Hard (사용자 지시로 줄인 절차는 `spec.md`의 "사용자 지시로 줄인 것")
- 이어지는 이전 Run: docs/orca-dev/runs/02-horizon-direction-ic/record.md
- 목표: 3분류 타깃(상승 / 보합 / 하락)과 선택적 예측의 판정을 계산 전에 정하고, 탐색 구간에서 후보 12개를 판정하고, 리허설을 한 번 연다.
- 결과: 완료 (PR #22의 리뷰 지적을 루프 3에서 고쳐 푸시했다. 재리뷰와 병합은 Run 밖)
- 마지막으로 끝난 단계: 6. 마무리. PR 리뷰(`reviews/pr-22.md`)의 지적은 루프 3에서 고쳤다

## 한 일

3분류 라벨(`three_class`), 두 학습 방식의 모델 클래스(`ThreeClassModel`, `TrendOnlyModel`), 두 판정 함수(`three_class_verdict`, `call_verdict`)와 `direction_call`을 만들고, 노트북 15에서 가설·후보·판정 규칙을 계산 전에 등록한 뒤 탐색 구간(2012–2019)에서 후보 12개의 판정 24개를 냈다. 통과는 0개이고 가설 T1·S1·N1은 모두 기각이다. 리허설(2020–2021)을 이 Run의 이름으로 한 번 열었고 후보(`LightGBMClassifier`·큰 추세만 학습·5거래일)는 판정 A·B 모두 탈락했다. 완료 기준 1–12를 모두 채웠다. 운영 경로와 봉인 구간은 건드리지 않았다.

## 루프별 기록

### 루프 1

- **한 일:** 1-1 `direction_call`·`three_class_verdict`·`call_verdict`와 `walk_forward`의 DataFrame 분기(Worker 1, claude-opus-5-5), 1-2 `three_class`·`ThreeClassModel`·`TrendOnlyModel`(Worker 2, claude-opus-5-5), 1-3 노트북 15의 계산 전 등록과 탐색 구간의 판정(Worker 1). 테스트는 각 Task 안에서 먼저 썼다(사용자 지시로 테스트 전용 Task를 두지 않았다).
- **채운 완료 기준:** 1, 2, 3, 4, 5, 6, 7. 8은 합성 확인 셀까지(실제 `open_period` 호출보다 앞이라는 순서는 루프 2에서 채운다). 10과 11은 이 시점에 만족한다(마지막에 다시 확인한다).
- **커밋:** `a18169e..ec1da7b`. 되돌린 Task 없음.
- **결과 (탐색 2012–2019):** 후보 12개, 판정 24개 가운데 통과 0(`three_class_verdict` 0/6, `binary_verdict` 0/6, `call_verdict` 0/12). T1 기각, S1 기각, N1 기각(6쌍 중 0쌍. 6쌍 모두 큰 추세만 학습한 쪽의 Brier가 더 나빴고, 5·20거래일의 네 쌍과 `LightGBMClassifier` 60거래일은 95% 구간 전체가 0보다 컸다. 처음 기록은 "5·20거래일의 네 쌍"만 적었는데 문서 담당이 JSON과 대조해 60거래일의 한 쌍(아래 끝 0.0007)을 찾았다). "AUC는 통과, Brier만 탈락"한 후보 0. 리허설에 올릴 후보는 `LightGBMClassifier`·큰 추세만 학습·5거래일("통과하지 못한 최선 후보"). 수치는 `notebooks/results/three_class_selective.json`.
- **리뷰:**
  - 계획: `reviews/0-plan.md`(Codex gpt-6.2-sol, FAIL, 차단 3건) → `reviews/0-plan-2.md`(재확인, FAIL, 차단 1건). 첫 리뷰의 차단은 한 클래스뿐인 합성 표의 기대 결과가 판정마다 다르다는 것, 첫 개봉이 오류로 끝났을 때의 경로, 루프 2의 Task에 수락 기준과 검증 명령이 없다는 것이었다. 재확인에 남은 한 건은 Task 2-1의 실행 순서(사전 점검이 어디서 끝나는지, 오류 뒤 누가 다시 실행하는지)이고, 문장을 고쳐 반영했다(`f7a9090`). 리뷰 한도를 다 써서 세 번째 계획 리뷰는 받지 않았다.
  - 코드: `reviews/1-code.md`(FAIL, 차단 3건) → `reviews/1-code-2.md`(재확인, PASS). 차단 1의 원인은 Worker 판단(Task 1-1의 테스트가 `pass_f1`의 기준선 `max`→`min`, 정밀도 차의 5%→95% 분위 변이를 잡지 못함. 구현은 맞았다). 차단 2의 원인은 Worker 판단(노트북 15의 연도별 표가 화면에서 4개 연도 열을 생략. JSON은 맞았다). 차단 3의 원인은 지시서(아래 시행착오).
- **결정:** `plan.md`의 "결정"과 "구현 중 정한 것", `decisions/1-*.md`. 인터뷰의 열 질문은 사용자가 답 없이 구현 시작을 지시해 Coordinator의 추천 답으로 확정했다. 완료 기준 8은 계획 리뷰 뒤에 Coordinator가 판정별 기대 결과를 적어 고쳤고 사용자의 재승인은 받지 않았다.
- **시행착오:**
  - **Coordinator의 스크립트 결함.** 지시서를 `spec.md`·`plan.md`에서 뽑는 스크립트가 코드 블록 안의 `# coffee/…` 주석을 제목으로 읽어 Task 1-1, 1-2 지시서의 인터페이스 절을 첫 줄에서 잘랐다. 생성 직후 출력에 빈 절이 보였는데 Coordinator가 출력이 잘린 것으로 넘겨짚었다. Worker 2가 완료 보고에서 먼저 알렸고(Worker 1도 같은 보고), 두 Worker는 `plan.md`의 같은 절을 직접 읽어 구현했다. 코드 리뷰어가 결정 기록을 읽는 단계에서 차단 지적으로 다시 짚었다. 스크립트를 고치고(코드 블록 안은 제목으로 읽지 않음, 절이 잘리면 실패) 두 지시서를 다시 만들어 커밋했다(`8f2055f`). 구현에서 빠진 계약은 없었다(리뷰어 확인).
  - Task 1-1, 1-2를 계획 리뷰와 나란히 시작했다(사용자 지시). 계획 리뷰의 지적은 인터페이스를 바꾸지 않아 다시 한 일은 없었다.
  - pandas의 기본 `display.max_columns`(20) 때문에 20열이 넘는 표는 노트북 출력에서 열이 생략된다. JSON만 대조하면 놓친다.
- **다음 루프로 넘기는 것:**
  - 계획 재확인의 남은 차단 지적을 세 번째 리뷰 없이 반영한 것으로 루프 2(리허설 개봉)를 진행해도 되는지 사용자의 확인이 필요하다. 확인 전에는 Task 2-1을 띄우지 않는다. → 사용자가 2026-12-05에 "진행"을 골랐다.
  - Worker의 제안: 평가 행이 0개인 표를 `binary_verdict`에 넣으면 그 함수 안의 `np.mean`이 "Mean of empty slice" 경고를 낸다(Run 2에도 있던 것. 판정은 맞다). 리허설의 채점은 `lambda table: score(table, mode, h)`를 `open_period`의 `score`로 넘기면 된다.

### 루프 2

- **한 일:** 2-1 리허설 개봉(Worker, claude-opus-5-5, 새 세션): 노트북 15에 리허설 절을 더하고 사전 점검 → 개봉 → 재실행. 2-2 개발 기록 40–41번과 구조 문서(Documenter, claude-sonnet-5-5. 커밋은 Coordinator가 했다, `ac5731f`).
- **채운 완료 기준:** 8(합성 확인 셀이 실제 `open_period` 호출보다 앞), 9, 12. 10과 11은 끝에서 다시 확인했다.
- **커밋:** `06c33fd..d84c3bb`. 되돌린 Task 없음.
- **결과 (리허설 2020–2021, 평가 행 500개):** 판정 A(`binary_verdict`) AUC 0.492(5% 분위 0.428), macro-F1 0.472(무작위 기준선 0.498), Brier 0.281(기준 0.252)로 세 조건 모두 탈락. 판정 B(`call_verdict`) 예측을 낸 행 285개(0.57), 상승 예측 94개, 정밀도 0.340 대 상승 비율 0.342(차의 5% 분위 −0.110), 오판율 0.344 대 무작위 0.334로 탈락. 등록한 문장은 "기준선을 이기지 못한다는 결과가 새 구간에서도 같다". 개봉 기록은 `notebooks/period_openings.jsonl`의 둘째 줄(2026-12-05T09:49:09+00:00, 오류 없음).
- **리뷰:** `reviews/2-code.md`(Codex gpt-6.2-sol, PASS, 차단 0건, 사소 2건). 마지막 루프라 완료 기준 1–12를 모두 다시 확인했다. 재확인은 받지 않았다.
- **결정:** `decisions/2-1.md`, `plan.md`의 "구현 중 정한 것" 끝의 세 항목.
- **시행착오:**
  - **계획의 명령이 틀렸다(Coordinator).** Task 2-1에 적은 `--ExecutePreprocessor.cwd=notebooks`는 nbconvert 7.17.1에 없는 옵션이라 경고만 내고 무시된다. Worker가 사전 점검의 첫 셀 오류(`No module named 'common'`)로 찾아 `nbclient`로 바꿔 실행했다. 개봉 기록은 이 실패로 바뀌지 않았다. Run 2의 Task 2-1도 같은 방법(`nbclient`)을 썼는데 Coordinator가 그 결정 기록을 보지 않고 명령을 지어 적었다.
  - **Coordinator가 사용자에게 N1을 틀리게 보고했다.** "5·20거래일의 네 쌍만 구간 전체가 0보다 크다"고 했는데 `LightGBMClassifier` 60거래일도 그렇다(아래 끝 0.0007). Documenter가 JSON과 대조해 찾았다. 기록을 고치고(`d84c3bb`) 사용자에게 알렸다.
  - Documenter의 초안에 계획에 없는 이유("학습 구간의 3분위는 선택 편향을 만든다")가 있어 Coordinator가 계획의 이유로 바꿨다.
  - 커밋 `ac5731f`는 메시지에서 `Run:`/`Task:` 줄 뒤에 `Co-Authored-By` 단락이 와서 git의 trailer 조회에 `Task:`가 잡히지 않는다(Run 2의 `0cfd722`와 같은 실수. 이력은 고쳐 쓰지 않았다). Task 2-1의 커밋 `63693a9`, `79db3de`는 제목에 Conventional Commits의 접두어가 없다.
- **다음 루프로 넘기는 것:** 없음(마지막 루프).

### 루프 3 (PR 리뷰의 지적 수정)

- **한 일:** PR #22의 독립 리뷰(`reviews/pr-22.md`, 사용자 계정, 이 세션 밖)가 병합을 보류했다. 탐색의 모든 fold가 비면 노트북 15의 `save_run` 셀이 함수 밖의 `assert INPUT_END <= END and USED["기준일"]`에서 멈춰 리허설에 닿지 못한다. Task 3-1(Worker, claude-opus-5-5, 새 세션)이 고쳤다. 날짜 검사와 저장할 dict를 `checked_result`로 묶어 `save_run`과 `synthetic_run`이 같은 함수를 부르고, 리허설 절은 `rehearsal_candidate(verdicts)`와 `open_rehearsal(cand, opener)`로 나눠 `rehearsal_synthetic_run`이 `v_syn`과 대역으로 돌린다.
- **채운 완료 기준:** 8, 9, 11을 다시 확인했다(`evidence/loop3.txt`).
- **커밋:** `8d2453f..9f7f067`. 되돌린 Task 없음.
- **리뷰:** Reviewer를 부르지 않았다(사용자 지시로 줄인 검증. PR의 재리뷰에 맡긴다). Coordinator의 확인: 첫 셀과 셀 순서가 그대로, 셀별 소스 diff, 변이 (a)(`checked_result`에 `assert used["기준일"]`을 넣으면 `synthetic_run`이 `AssertionError`), 전체 재실행 오류 0, 개봉 기록·결과 JSON·그림의 해시가 Task 전과 같음, pytest 219 passed / 17 skipped. 변이 (b)는 Worker의 출력(`decisions/3-1.md`)만 봤다.
- **결정:** `decisions/3-1.md`. 회귀 확인을 pytest가 아니라 합성 확인 셀에 둔 이유는 `plan.md`의 "루프 3" 머리말.
- **시행착오:** Worker의 두 커밋도 `Run:`/`Task:` 줄 뒤에 `Co-Authored-By` 단락이 와서 trailer 조회에 `Task:`가 잡히지 않는다(지시서에 "마지막 단락에 둔다"고 적었는데 `Co-Authored-By`와 같은 단락이어야 한다는 말이 빠졌다).
- **확인 못 한 것:** `open_rehearsal(REHEARSAL, open_period)`가 실제 `open_period`에 전과 같은 인자를 넘기는지는 다시 열 수 없어 실행으로 확인하지 못했다. 코드 대조와, 개봉 셀의 `(candidate, model, config)`가 기존 기록과 같다는 `assert`의 통과뿐이다.

## 검토 결과

| 완료 기준 | 확인 | 증거 |
|---|---|---|
| 1. `three_class`와 테스트 | 확인함 | `reviews/2-code.md`(pytest 219 passed), `evidence/run-wide.txt`의 전체 테스트 |
| 2. 두 모델 클래스와 테스트 | 확인함 | 같음 |
| 3. `three_class_verdict`와 테스트 | 확인함 | 같음. 변이 검출은 `reviews/1-code-2.md` |
| 4. `call_verdict`와 테스트 | 확인함 | 같음 |
| 5. 계산 전 등록과 커밋 순서 | 확인함 | `reviews/2-code.md`, `evidence/run-wide.txt`의 "커밋 순서"(`d7edf0d`가 `14fb5f2`보다 앞) |
| 6. 후보 12개의 판정과 집계 | 확인함 | `reviews/2-code.md`(노트북 재실행과 JSON 대조) |
| 7. 탐색은 2019-12-31 이하 | 확인함 | `reviews/2-code.md`(관측일·기준일·목표일의 최댓값) |
| 8. 합성 입력 확인이 개봉보다 앞 | 확인함 | `reviews/2-code.md`. 루프 3 뒤는 `evidence/loop3.txt` |
| 9. 리허설을 한 번 열었다 | 확인함 | `reviews/2-code.md`(재실행 전후 해시), `evidence/run-wide.txt`의 "개봉 기록" |
| 10. 운영 경로와 지난 실험은 그대로 | 확인함 | `evidence/run-wide.txt`의 "완료 기준 10의 diff"(빈 출력) |
| 11. 전체 테스트, 노트북 재실행 | 확인함 | `evidence/run-wide.txt`(219 passed, 17 skipped. 수집 236 ≥ 197), 노트북 재실행은 `reviews/2-code.md` |
| 12. 개발 기록과 구조 문서 | 확인함 | `reviews/2-code.md`(JSON과 대조). 리뷰 뒤에 Coordinator가 40번 제목과 41번의 몇 문장을 고쳤고 이 수정은 리뷰를 받지 않았다 |

- **의도, 구조, 디자인에서 본 것:** 막는 문제 없음.
  - 영향 범위(`evidence/run-wide.txt`): `coffee/models.py`가 모듈 수준에서 `pandas`와 `.targets`를 새로 import한다. 이 모듈을 import하는 곳은 `coffee/pipeline.py`뿐이고 `api.py`·`db.py`는 import하지 않는다(pandas 없는 API 이미지에 영향 없음). `main` 대비 `coffee/`에서 바뀐 기존 줄은 `walk_forward`의 두 줄이고, 예측이 DataFrame이 아닌 기존 호출자는 전과 같은 `pred` 열을 받는다(기존 테스트 통과).
  - 구조: 새 모듈 없음. 새 코드는 `targets.py` 한 함수, `models.py` 두 클래스, `validation.py` 세 함수.
  - 분야(인터페이스): 기존 공개 함수의 시그니처는 바뀌지 않았다. ADR과 용어집은 이 저장소에 없다. 화면 변경 없음.

## 결정

설계 결정과 버린 대안은 `plan.md`의 "결정" 표에 있다. 거기에 없는 것만 적는다.

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 예측 주기는 5·20·60거래일, 경계 `0.5·√h`, 문턱 0.6 / 0.4, 후보 12개, 확률 보정은 범위 밖 | 인터뷰의 열 질문에 사용자가 답하지 않고 구현 시작을 지시해 Coordinator의 추천 답이 확정됐다. 사용자가 하나씩 고른 값이 아니다 | 주기 격자, 경계·문턱 탐색, 보정을 범위에 넣기 |
| 테스트 전용 Task를 두지 않고 같은 Task 안에서 테스트를 먼저 썼다(Hard의 절차를 줄임) | 사용자 지시("과도한 구현 및 검증 방어를 자제") | Hard의 테스트 Task 분리 |
| 계획 재확인의 남은 차단 1건은 세 번째 리뷰 없이 반영하고 리허설을 열었다 | 리뷰 한도. 사용자가 "진행"을 골랐다 | 세 번째 계획 리뷰 |
| 리허설 후보는 등록한 순서의 첫째 하나만 연다 | 개봉은 Run에 한 번이고 구간은 이미 Run 2가 한 번 봤다 | 후보 여럿을 열기 |

## 변경사항

- `coffee/targets.py`: `FLAT_K`, `three_class(z, horizon)`.
- `coffee/models.py`: `BASE_CLASSIFIERS`, `ThreeClassModel`, `TrendOnlyModel`.
- `coffee/validation.py`: `walk_forward`가 DataFrame 예측의 열을 평가 표에 싣는다. `direction_call`, `three_class_verdict`, `call_verdict`.
- `notebooks/15_three_class_selective.ipynb`, `notebooks/results/three_class_selective.json`, `docs/images/15_three_class_selective.png`.
- `notebooks/period_openings.jsonl`: 줄 하나 추가(이 Run의 리허설).
- `docs/development_log.md` 40–41번, `docs/architecture.md`의 "3분류 라벨과 두 판정 (Run 3)".
- 테스트: `tests/test_targets.py`, `tests/test_models.py`, `tests/test_validation.py`(수집 197 → 236).

## 주의점

- **리허설 구간은 두 번 본 구간이다.** Run 2와 Run 3이 한 번씩 열었고 둘 다 탈락했다. 이 구간의 성적은 더는 "미사용 test"가 아니다. 다음 Run이 리허설을 또 열면 세 번째다. 봉인 구간(2022–2026)은 아직 한 번도 열지 않았다.
- `notebooks/period_openings.jsonl`을 지우거나 없는 상태로 노트북 14·15를 실행하면 리허설이 다시 열린다. 노트북 15의 개봉 셀은 이 Run의 줄이 있으면 `open_period`를 부르지 않는다(리뷰어가 대역으로 확인).
- `TrendOnlyModel`과 `ThreeClassModel`은 학습 행에 클래스가 하나뿐일 때의 방어 코드가 없다(`LogisticModel`은 오류, `LightGBMClassifier`는 학습된다). 탐색 구간의 모든 fold에는 세 클래스가 있었다(계획 리뷰가 확인). 경계나 주기를 바꾸면 다시 확인해야 한다.
- 큰 추세만 학습 후보의 방향 예측 문턱(0.6 / 0.4)은 노트북 15의 `calls`에 있고 `coffee/`에는 없다. 서비스로 옮길 때 정해야 한다.
- 평가 행이 0개인 표를 `binary_verdict`에 넣으면 `np.mean`이 "Mean of empty slice" 경고를 낸다(판정은 맞다. Run 2부터 있던 것).
- pandas는 20열이 넘는 표의 열을 노트북 출력에서 생략한다. 표를 JSON으로만 대조하면 놓친다.
- 사본 노트북을 다른 폴더에서 실행할 때 `--ExecutePreprocessor.cwd`는 쓸 수 없다. `nbclient.NotebookClient(nb, resources={"metadata": {"path": "notebooks"}})`를 쓴다.
- 노트북 15의 사본을 개봉 셀 앞까지만 실행해도 `save_run`을 지나 `notebooks/results/three_class_selective.json`을 리허설 키 없이 덮어쓴다. 사본을 실행한 뒤에는 노트북 전체를 다시 실행해 되돌린다(Task 3-1의 Worker가 찾았다).
- `data/sources/`는 git에 없다. 이 워크트리에는 원본 체크아웃에서 복사해 두었다. 새 워크트리에서 노트북을 실행하려면 다시 복사해야 한다.

## 시행착오

- **되풀이된 원인: 합성 확인이 닿지 않는 자리의 코드.** Run 2의 PR 리뷰(노트북 14의 빈 fold)와 이번 PR 리뷰(노트북 15의 저장 셀)가 같은 종류다. 검사와 계산을 함수로 묶어 합성 입력으로 돌려도, 셀 안에 함수 밖의 `assert`나 조립 코드가 한 줄이라도 남으면 그 줄은 실제 자료로만 실행된다. 두 번 모두 Run 안의 리뷰는 놓쳤고 PR 리뷰가 실제 셀에 빈 fold 자료를 넣어 찾았다.
- **되풀이된 원인: Coordinator가 계획과 지시서에 확인하지 않은 것을 적었다.** Run 2에서는 지시서를 손으로 옮기다 세 번 어긋났다. 이번에는 스크립트로 뽑았는데 ① 스크립트 자체의 결함으로 인터페이스 절이 비었고(빈 출력을 보고도 넘겼다), ② 스크립트의 공통 문장이 리허설 Task와 모순됐고(띄우기 전에 찾음), ③ 계획에 없는 nbconvert 옵션을 적었다. 셋 다 "만든 지시서를 한 번 읽고, 적은 명령을 한 번 실행해 보면" 잡히는 것이다.
- 계획 리뷰의 차단 지적은 이번에도 등록 문구의 빈 경우(한 클래스뿐인 표, 첫 개봉의 오류)와 Task의 실행 순서였다. "통과 0개, 판정 불가, 동률, 값 없음, 평가 행 0개"를 먼저 적었어도 "판정마다 기대 결과가 다른 입력"은 빠졌다.
- Worker가 쓴 테스트는 통과했지만 변이 둘을 잡지 못했다(구현은 맞았다). 리뷰어가 구현을 바꿔 보고 찾았다.
- 사용자에게 올리는 요약 수치를 JSON에서 다시 읽지 않고 기억으로 적어 N1을 틀리게 보고했다.

## 남은 일

- **이번에 하지 않은 것:** 확률 보정, 설정 탐색, 경계와 문턱의 탐색, 피처 선택, 비정상 피처의 변환. 큰 추세만 학습한 쪽의 Brier가 왜 더 나쁜지. 40거래일 이상 주기의 AUC가 0.5보다 낮은 원인, `enso_state`·`biennial_sin`의 판정(Run 2에서 넘어온 것. 이번 범위에 넣지 않았다). 봉인 구간.
- **넘긴 리뷰 지적:** `reviews/2-code.md`의 사소 2(계획 300행과 `briefs/2-1-worker.md` 147행에 남은 nbconvert 옵션). 이미 읽힌 문서라 고치지 않고 `plan.md`의 "구현 중 정한 것"에 적었다. 사소 1(개발 기록 40번의 제목)은 고쳤다. 같은 리뷰의 "확인 못 한 것": 최초 개봉의 실패는 재현하지 않았다(합성 입력으로 오류 기록을 읽는 분기만 확인).
- **다음 Run 후보:**
  1. 사용자에게 올리는 질문: 2분류(Run 2, 0/24)와 3분류·선택적 예측(Run 3, 0/24)이 같은 피처 묶음과 같은 두 모델로 모두 기준선을 이기지 못했다. Run 4 이후의 범위(Run 1의 `spec.md` "배경")를 그대로 갈지, 타깃이 아닌 쪽(피처, 변환, 설정)을 먼저 볼지 사용자가 정한다.
  2. 리허설 구간을 몇 번까지 다시 열지의 규칙. 지금은 Run마다 한 번이라는 규칙만 있고 Run을 거듭하면 횟수가 쌓인다.
  3. 지시서와 계획의 검사: 지시서를 만든 뒤 절마다 줄 수를 출력해 빈 절이 없는지 보고(스크립트의 `assert`는 넣었다), 계획에 적는 검증 명령은 적기 전에 한 번 실행한다. 커밋 메시지의 `Run:`/`Task:` 줄은 마지막 단락에 `Co-Authored-By`와 함께 둔다.
  4. 실험 노트북을 쓰는 Task의 수락 기준에 "`assert`와 저장·개봉 호출은 합성 확인이 부르는 함수 안에만 둔다"와 "fold가 없는 자료를 탐색 셀부터 개봉 호출의 대역까지 실제 셀로 돌린다"를 넣는다(위 시행착오의 첫 항목).
  5. `docs/orca-dev/roles.md`가 아직 저장소 안에 있다(예전 방식). 이번 Run은 사용자 지시로 그 파일을 그대로 썼다. git 공용 폴더로 옮길지는 사용자가 정한다.

## 다음 Run이 먼저 읽을 것

- `docs/development_log.md` 40–41번: 결과와 수치, 누가 무엇을 찾았는지.
- `plan.md`의 "계산 전 등록"과 "구현 중 정한 것": 판정 규칙의 원문과 그렇게 정한 이유.
- `docs/architecture.md`의 "3분류 라벨과 두 판정 (Run 3)": 두 판정의 통과 조건.
