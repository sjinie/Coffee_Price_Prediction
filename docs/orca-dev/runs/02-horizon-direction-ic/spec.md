# 명세: 예측 주기·방향 예측·정보 계수 (Run 2)

- 상태: **사용자 승인 (2026-12-04).** Q1–Q6은 Orchestrator의 추천을 사용자가 그대로 확정했다.
- 수준: Hard
- 수준의 근거: 루프가 둘 필요하다(탐색 실험 → 리뷰 → 리허설 개봉). 리허설 구간은 Run마다 한 번만 열 수 있어 되돌릴 수 없다. 모듈 인터페이스(`dataset.build`의 인자, 새 IC 함수)를 바꾼다.

## 영향 분야

| 분야 | 문서 | 근거 |
|---|---|---|
| 인터페이스 | references/domains/interfaces.md | `coffee.dataset.build`에 인자를 더하고 `coffee.validation`에 IC 함수를 새로 만든다. Run 3–5가 이 위에서 일한다 |

보안(새 외부 입력 없음), 마이그레이션(스키마·삭제 없음), 화면(운영 모델을 바꾸지 않아 화면 자료가 그대로다)은 고르지 않았다.

## 배경

사용자가 정한 8개 Run 중 두 번째다(`../01-problem-target-foundation/spec.md` "배경"). Run 1이 보정 가격, 기본 타깃 `z_h`, 탐색·리허설·봉인 분할, 2분류 판정, 후보 소스 셋(COT, 달러 인덱스, VIX)의 수집을 만들었다. 예측 성능은 아직 한 번도 재지 않았다.

## 용어

| 용어 | 뜻 |
|---|---|
| 예측 주기 | 기준일에서 목표일까지의 거래일 수 h |
| 정보 계수(IC) | 기준일 t의 피처 값과 `z_h`의 Spearman 순위 상관. 피처 하나가 h거래일 뒤의 방향·크기와 같은 순서로 움직이는 정도다 |
| 후보 | 방향 예측 실험에서 판정을 받는 (모델, 피처 묶음, 예측 주기)의 조합 하나 |
| 기본 묶음 | 노트북 12의 처리 방침이 "유지" 또는 "그대로 둠"인 피처 가운데 후보 소스가 아닌 것(45개) |
| 확장 묶음 | 기본 묶음 + 처리 방침이 "유지" 또는 "그대로 둠"인 후보 소스 피처(5개: `cot_net_oi`, `cot_net_oi_chg_4w`, `dollar_chg_20`, `dollar_chg_60`, `vix_chg_20`) |

## 목표

이 Run이 끝나면 세 질문의 답이 계산 전에 적은 규칙에 따라 노트북과 개발 기록에 있다. ① 피처마다, 예측 주기마다 IC가 있는가, 특히 새 후보 소스에 있는가. ② 어느 예측 주기에서 방향 예측이 기준선을 이기는가. ③ 탐색에서 고른 후보 하나가 리허설 구간(2020–2021)에서도 같은 판정을 받는가. 답이 "없다"여도 그 결과를 그대로 남긴다.

## 하지 않을 것

- 3분류, 선택적 예측, 큰 추세만 학습(Run 3). 극단치 피처(Run 4). Regime 분리와 뉴스(Run 5).
- 하이퍼파라미터 탐색, 확률 축소(`ShrunkProbability`) 조정, IC로 피처를 골라 다시 학습하기. 후보 수를 늘리지 않기 위해서다.
- 비정상 피처의 변환("변환 제안" 19개)과 그 IC 측정. 이번에는 재지 않고 남은 일로 넘긴다(Q3).
- 봉인 구간(2022–2026)의 개봉. 리허설 구간을 두 번 이상 여는 것.
- 운영 모델 `2026-10-06`, 일일 배치의 출력, DB, API, 화면(`frontend/`, `research.js`, `research-data.json`)의 변경(Run 6–8).
- 기존 노트북 01–12의 수정.
- 새 의존성.

## 완료 기준

번호를 붙인다. 계획과 지시서는 이 문장을 글자 그대로 옮긴다.

1. `coffee.dataset.build`가 예측 주기 목록을 인자로 받는다. 인자를 주지 않으면 출력이 이 Run 전과 같고, 주면 그 주기마다 `y_{h}`, `z_{h}`, `target_date_{h}` 열이 있다. 테스트가 둘을 확인한다. (확인: `PY -m pytest tests/test_dataset.py`)
2. `coffee.validation`에 IC 함수가 있고, 테스트가 다음을 확인한다. (a) 순서가 같은 합성 자료는 IC가 양수이고 구간이 0을 포함하지 않는다. (b) 서로 무관한 합성 자료는 구간이 0을 포함한다. (c) 피처나 타깃이 결측인 행은 빠지고 쓴 행 수가 결과에 있다. (d) 같은 입력이면 결과가 같다. (확인: `PY -m pytest tests/test_validation.py`)
3. 노트북 13(IC)과 노트북 14(방향 예측)의 첫 셀에 가설, 후보, 판정 규칙이 `plan.md`의 "계산 전 등록"과 글자 그대로 적혀 있고, 그 셀만 담은 커밋이 결과를 담은 커밋보다 앞선다. (확인: `git log --oneline -- notebooks/13_*.ipynb notebooks/14_*.ipynb`, 첫 셀과 `plan.md`의 대조)
4. 노트북 13의 결과에 피처 50개 × 예측 주기 6개의 IC, 95% 구간, 쓴 행 수, 연도별 부호 일치 비율이 표로 있고, 시험한 쌍의 수와 우연히 걸릴 기대 수가 함께 적혀 있다. 후보 소스 셋 각각의 판정(IC가 있다/없다)과 가설 I1·I2의 판정이 계산 결과에서 출력되고 `notebooks/results/ic_by_horizon.json`에 있다. (확인: 노트북 실행 결과, JSON)
5. 노트북 14의 결과에 후보 24개 각각의 `binary_verdict` 결과(AUC, AUC 5% 분위, macro-F1과 세 기준선, Brier와 기준선, 통과 여부)와 평가 행 수가 표로 있다. 판정은 `coffee.validation.binary_verdict`를 그대로 부른 결과다. 시험한 후보의 수(24)와 통과한 수가 적혀 있다. 가설 D1·D2의 판정, 예측 주기 결론, 리허설에 올릴 후보가 계산 결과에서 출력되고 `notebooks/results/direction_by_horizon.json`에 있다. (확인: 노트북 실행 결과, JSON, `grep binary_verdict`)
6. 노트북 13과 14의 탐색 부분은 2019-12-31 이하로 자른 원자료로 만든 데이터셋만 쓴다. 노트북마다 입력 관측일의 최댓값과 통계·평가에 쓴 행의 기준일·목표일 최댓값이 출력돼 있고 모두 2019-12-31 이하다. (확인: 노트북의 자료 범위 출력과 `assert`)
7. 리허설 구간을 `coffee.validation.open_period`로 한 번 열었다. `notebooks/period_openings.jsonl`에 `period`가 `rehearsal`이고 `run`이 `02-horizon-direction-ic`인 줄이 정확히 하나 있고, `sealed`인 줄은 없다. 연 후보는 노트북 14가 탐색 결과에서 규칙대로 출력한 후보와 같다. 리허설의 입력은 2021-12-31 이하로 자른 원자료다. (확인: 기록 파일, 노트북 14의 출력)
8. 노트북 13과 14는 처음부터 끝까지 오류 없이 다시 실행된다. 다시 실행해도 리허설을 또 열지 않고 기록 파일의 줄 수가 그대로다. (확인: nbconvert 실행 전후의 `wc -l notebooks/period_openings.jsonl`)
9. 운영 경로의 코드가 바뀌지 않았다. `git diff --stat main -- frontend model_artifacts configs coffee/pipeline.py coffee/api.py coffee/db.py coffee/models.py coffee/features.py coffee/evaluate.py coffee/portfolio.py coffee/sources.py coffee/news.py coffee/jev.py`의 출력이 비어 있고, 운영 경로(`pipeline.py`, `api.py`, `portfolio.py`)는 이 Run이 고친 `coffee.dataset`과 `coffee.validation`을 import하지 않는다. (확인: diff, `grep -n "coffee\.dataset\|\.dataset \|coffee\.validation\|\.validation " coffee/pipeline.py coffee/api.py coffee/portfolio.py`의 빈 출력)
10. `PY -m pytest`가 통과하고 테스트 수가 줄지 않았다(지금 179개 수집). `git diff --stat main -- notebooks/0*.ipynb notebooks/1[0-2]*.ipynb`의 출력이 비어 있다. (확인: 명령 출력)
11. `docs/development_log.md`에 이 Run의 결과와 결정이 새 항목으로 있다. 가설마다 판정과 근거 수치, 시험한 후보 수, 리허설 결과가 있고, 결점이나 발견은 누가 찾았는지(사용자, Orchestrator, Worker, 리뷰 AI) 사실대로 적혀 있다. `docs/architecture.md`의 연구 경로 절에 IC 함수, `build`의 인자, 노트북 13·14가 적혀 있다. (확인: 두 파일의 내용)

## 제약

- **자료 범위.** 탐색은 2012–2019에서만 한다. 통계는 기준일과 목표일이 모두 2019-12-31 이하인 행으로만 계산한다. 리허설은 Run 끝에서 `open_period`로 한 번만 연다. 봉인은 열지 않는다.
- **계산 전 등록.** 가설, 후보, 판정 규칙은 계산 전에 노트북 첫 셀에 적고 먼저 커밋한다. 결과를 본 뒤 규칙을 바꾸면 새 셀과 개발 기록에 사실과 이유를 적는다.
- **판정.** "기준선을 이긴다"는 `coffee.validation.binary_verdict`를 그대로 쓴다. 이 함수를 고치지 않는다. 시험한 후보의 수를 기록한다.
- **운영.** 운영 모델 `2026-10-06`과 일일 배치의 출력을 바꾸지 않는다.
- **규모.** 주니어 포트폴리오다. 새 모듈을 만들지 않고 있는 함수를 쓴다(`explore_folds`, `walk_forward`, `binary_verdict`, `block_bootstrap_mean_diff`, `LogisticModel`, `LightGBMClassifier`).
- **기록.** 결점이나 발견을 개발 기록에 적을 때는 누가 찾았는지 사실대로 적는다.
- **리뷰.** 리뷰어 지시서에는 처음부터 "보고서 원문을 저장소 밖 파일에도 써라"를 넣는다.
- **데이터.** 이 워크트리에는 `data/`가 없다. 구현 전에 `/Users/sj/Workspace/Coffee_Price_Prediction/data/sources`를 이 워크트리의 `data/sources`로 복사한다(Q5). 새로 수집하지 않는다(Run 1의 수치와 같은 자료로 잰다).

## 인터뷰에서 정한 것

| 질문 | 정한 답 |
|---|---|
| 범위 | 예측 주기 탐색, 방향성 예측 실험, 주기별 IC. 새 후보 소스의 효과를 IC로 잰다 (사용자, 2026-12-04) |
| 출발점 | 기본 타깃 `z_h`, `coffee.dataset.build`, `coffee.validation`, 노트북 12의 처리 방침 (사용자) |
| 구간 | 탐색 2012–2019만. 리허설은 끝에서 한 번. 봉인은 열지 않는다 (사용자) |
| 판정 | `binary_verdict` 그대로. 후보 수 기록 (사용자) |
| 계산 전 등록 | 노트북 첫 셀에 적고 먼저 커밋 (사용자) |
| 계획 리뷰 | Reviewer(Codex) 사용량이 없어 지금은 리뷰 없이 계획만 쓴다 (사용자). 구현 전에 받을지는 Q6 |
| Q1 예측 주기 후보 | **확정 (사용자, 2026-12-04):** 5, 10, 20, 40, 60, 120거래일. 1주에서 6개월까지이고 미개봉 원두의 보관 기간(1년) 안이다. 120일은 탐색 구간의 겹치지 않는 표본이 약 16개라 구간이 넓다는 점을 표에 적는다. 리허설 구간(2년)에서는 겹치지 않는 표본이 3개쯤이라 120일 후보가 리허설에 올라가면 판정의 힘이 거의 없다(리뷰 AI의 지적) |
| Q2 방향 예측의 후보 | **확정 (사용자, 2026-12-04):** 모델 2(`LogisticModel` C=0.1, `LightGBMClassifier` 기본값) × 피처 묶음 2(기본, 확장) × 주기 6 = 24개. 설정 탐색 없음. 알아 둘 전례: 이전 설계의 노트북 03(`return_direction_results.json`)에서 축소하지 않은 Logistic·LightGBM 분류 9개 조합이 모두 Brier에서 기본 비율에 졌다. 타깃과 가격 보정이 달라졌지만 이번에도 24개가 모두 Brier 조건에서 탈락할 수 있다(리뷰 AI의 지적) |
| Q3 비정상 피처 | **확정 (사용자, 2026-12-04):** "유지"와 "그대로 둠" 50개만 쓴다. "변환 제안" 19개 가운데 `log_vix`와 `enso`는 변화량 피처(`vix_chg_20`, `enso_chg_3m`)가 이미 있고, 나머지 기후 17개의 변환은 남은 일로 넘긴다. "제외 제안" 6개는 뺀다 |
| Q4 통과한 후보가 없을 때의 리허설 | **확정 (사용자, 2026-12-04):** 그래도 한 번 연다. AUC 5% 분위가 가장 큰 후보를 "통과하지 못한 최선 후보"라고 사유에 적어 연다. 탐색의 부정 결과가 리허설에서도 같은지 확인하는 용도다 |
| Q5 데이터 준비 | **확정 (사용자, 2026-12-04):** 원래 저장소의 `data/sources`를 복사한다. `.env`는 복사하지 않는다(새로 수집하지 않으므로 필요 없다) |
| Q6 계획 리뷰 시점 | **확정 (사용자, 2026-12-04):** 첫 리뷰는 사용자 지시로 gemini-4-neon-high가 했다. Codex 한도가 돌아와 재확인은 Codex가 구현 전에 한다. 리허설을 여는 규칙이 틀리면 되돌릴 수 없기 때문이다 |
