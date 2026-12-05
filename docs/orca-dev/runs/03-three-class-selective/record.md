# Run 기록: 03-three-class-selective

- 날짜: 2026-12-05 –
- 브랜치: Run-3
- PR: (아직 없음)
- 수준: Hard (사용자 지시로 줄인 절차는 `spec.md`의 "사용자 지시로 줄인 것")
- 이어지는 이전 Run: docs/orca-dev/runs/02-horizon-direction-ic/record.md
- 목표: 3분류 타깃(상승 / 보합 / 하락)과 선택적 예측의 판정을 계산 전에 정하고, 탐색 구간에서 후보 12개를 판정하고, 리허설을 한 번 연다.
- 결과: 진행 중
- 마지막으로 끝난 단계: 4. 검증 (루프 1의 재확인 PASS). 다음은 루프 2의 Task 2-1(리허설 개봉)이고, 사용자의 확인을 기다린다(아래 루프 1의 "다음 루프로 넘기는 것").

## 한 일

(Run이 끝날 때 쓴다)

## 루프별 기록

### 루프 1

- **한 일:** 1-1 `direction_call`·`three_class_verdict`·`call_verdict`와 `walk_forward`의 DataFrame 분기(Worker 1, claude-opus-5-5), 1-2 `three_class`·`ThreeClassModel`·`TrendOnlyModel`(Worker 2, claude-opus-5-5), 1-3 노트북 15의 계산 전 등록과 탐색 구간의 판정(Worker 1). 테스트는 각 Task 안에서 먼저 썼다(사용자 지시로 테스트 전용 Task를 두지 않았다).
- **채운 완료 기준:** 1, 2, 3, 4, 5, 6, 7. 8은 합성 확인 셀까지(실제 `open_period` 호출보다 앞이라는 순서는 루프 2에서 채운다). 10과 11은 이 시점에 만족한다(마지막에 다시 확인한다).
- **커밋:** `a18169e..ec1da7b`. 되돌린 Task 없음.
- **결과 (탐색 2012–2019):** 후보 12개, 판정 24개 가운데 통과 0(`three_class_verdict` 0/6, `binary_verdict` 0/6, `call_verdict` 0/12). T1 기각, S1 기각, N1 기각(6쌍 중 0쌍. 5·20거래일의 네 쌍은 큰 추세만 학습한 쪽의 Brier가 95% 구간까지 더 나빴다). "AUC는 통과, Brier만 탈락"한 후보 0. 리허설에 올릴 후보는 `LightGBMClassifier`·큰 추세만 학습·5거래일("통과하지 못한 최선 후보"). 수치는 `notebooks/results/three_class_selective.json`.
- **리뷰:**
  - 계획: `reviews/0-plan.md`(Codex gpt-6.2-sol, FAIL, 차단 3건) → `reviews/0-plan-2.md`(재확인, FAIL, 차단 1건). 첫 리뷰의 차단은 한 클래스뿐인 합성 표의 기대 결과가 판정마다 다르다는 것, 첫 개봉이 오류로 끝났을 때의 경로, 루프 2의 Task에 수락 기준과 검증 명령이 없다는 것이었다. 재확인에 남은 한 건은 Task 2-1의 실행 순서(사전 점검이 어디서 끝나는지, 오류 뒤 누가 다시 실행하는지)이고, 문장을 고쳐 반영했다(`f7a9090`). 리뷰 한도를 다 써서 세 번째 계획 리뷰는 받지 않았다.
  - 코드: `reviews/1-code.md`(FAIL, 차단 3건) → `reviews/1-code-2.md`(재확인, PASS). 차단 1의 원인은 Worker 판단(Task 1-1의 테스트가 `pass_f1`의 기준선 `max`→`min`, 정밀도 차의 5%→95% 분위 변이를 잡지 못함. 구현은 맞았다). 차단 2의 원인은 Worker 판단(노트북 15의 연도별 표가 화면에서 4개 연도 열을 생략. JSON은 맞았다). 차단 3의 원인은 지시서(아래 시행착오).
- **결정:** `plan.md`의 "결정"과 "구현 중 정한 것", `decisions/1-*.md`. 인터뷰의 열 질문은 사용자가 답 없이 구현 시작을 지시해 Coordinator의 추천 답으로 확정했다. 완료 기준 8은 계획 리뷰 뒤에 Coordinator가 판정별 기대 결과를 적어 고쳤고 사용자의 재승인은 받지 않았다.
- **시행착오:**
  - **Coordinator의 스크립트 결함.** 지시서를 `spec.md`·`plan.md`에서 뽑는 스크립트가 코드 블록 안의 `# coffee/…` 주석을 제목으로 읽어 Task 1-1, 1-2 지시서의 인터페이스 절을 첫 줄에서 잘랐다. 생성 직후 출력에 빈 절이 보였는데 Coordinator가 출력이 잘린 것으로 넘겨짚었다. Worker 2가 완료 보고에서 먼저 알렸고(Worker 1도 같은 보고), 두 Worker는 `plan.md`의 같은 절을 직접 읽어 구현했다. 코드 리뷰어가 결정 기록을 읽는 단계에서 차단 지적으로 다시 짚었다. 스크립트를 고치고(코드 블록 안은 제목으로 읽지 않음, 절이 잘리면 실패) 두 지시서를 다시 만들어 커밋했다(`8f2055f`). 구현에서 빠진 계약은 없었다(리뷰어 확인).
  - Task 1-1, 1-2를 계획 리뷰와 나란히 시작했다(사용자 지시). 계획 리뷰의 지적은 인터페이스를 바꾸지 않아 다시 한 일은 없었다.
  - pandas의 기본 `display.max_columns`(20) 때문에 20열이 넘는 표는 노트북 출력에서 열이 생략된다. JSON만 대조하면 놓친다.
- **다음 루프로 넘기는 것:**
  - 계획 재확인의 남은 차단 지적을 세 번째 리뷰 없이 반영한 것으로 루프 2(리허설 개봉)를 진행해도 되는지 사용자의 확인이 필요하다. 확인 전에는 Task 2-1을 띄우지 않는다.
  - Worker의 제안: 평가 행이 0개인 표를 `binary_verdict`에 넣으면 그 함수 안의 `np.mean`이 "Mean of empty slice" 경고를 낸다(Run 2에도 있던 것. 판정은 맞다). 리허설의 채점은 `lambda table: score(table, mode, h)`를 `open_period`의 `score`로 넘기면 된다.
