# Run 기록: 05-pooled-softs-direction

- 날짜: 2026-12-07
- 브랜치: Run-5 (PR #23 병합 커밋 `3c8baea`에서 갈라짐)
- PR: https://github.com/sjinie/Coffee_Price_Prediction/pull/24 (병합은 사용자가 한다. PR 리뷰는 별도 세션에서)
- 수준: Hard (Reviewer의 Effort는 사용자 지정으로 medium)
- 이어지는 이전 Run: docs/orca-dev/runs/04-tail-event-features/record.md
- 목표: 커피의 5·20거래일 방향 예측이 기준선을 유의하게 넘는지를, 소프트 원자재 선물 다섯을 함께 학습한 설계로 시험한다.
- 결과: 완료 (실험의 답은 부정이다. 묶음 후보 4개가 모두 주 판정에서 탈락했고, 등록한 종료 규칙에 따라 방향 예측 실험을 끝낸다)
- 마지막으로 끝난 단계: 6. 마무리 (PR 생성). PR 리뷰와 병합은 Run 밖의 일이다
- 기준 커밋: `9e8d945` (첫 Worker를 띄우기 직전). 코드의 마지막 커밋은 `bc3582f`

## 한 일

다섯 자산의 공통 피처 22개와 타깃을 긴 표로 만드는 `coffee/pooled.py`, 자산별 교체일 규칙을 받는 `roll_adjusted`, 커피만·묶음을 한 번에 학습하는 `PooledPairModel`, 날짜 단위로 다시 뽑는 `date_block_verdict`, 수집 목록 `softs_jobs`를 만들고, 노트북 17에서 탐색 구간(2012–2019)의 후보 8개를 계산 전에 등록한 규칙으로 판정했다. 명세의 완료 기준 14개가 모두 채워졌다. 주 판정 통과는 커피만 0/4, 묶음 0/4라 P1을 기각했고 종료 규칙의 판정은 "종료"다. 리허설과 봉인 구간은 열지 않았다.

## 루프별 기록

### 정의와 계획

- **브랜치.** 세션을 시작했을 때 Run-5는 Run 4 병합 전의 `276baf3`에 있었고 Run 4의 기록이 워크트리에 없었다. PR #23이 이미 병합돼 있어 `origin/main`(`3c8baea`)으로 빨리감기했다. 로컬 `main`은 `276baf3`에 그대로다(이 Run은 건드리지 않는다). 그래서 비교 기준은 `main`이 아니라 `3c8baea`다.
- **사전 계산.** 규칙을 먼저 커밋하고(`9ab5da0`) 계산했다(`4584b95`, `research/00-precheck.txt`). 스크립트는 Coordinator가 직접 썼고 리뷰 없이 실행했다. 지난 후보에서 어림한 참고 AUC는 5거래일 0.535, 20거래일 0.564. 네 자산의 교체일 달력은 미리 정한 기준으로 모두 "확인하지 못했다"(`research/00-precheck-result.md`).
- **인터뷰.** Q1–Q9를 추천 답과 함께 물었다. 사용자가 Q3을 "다른 자산도 COT·환율을 넣자, 기후만 뺀다"로 바꾸고 나머지를 추천안대로 승인했다. Coordinator의 처음 추천("공통 피처만, COT·환율 제외")은 "다른 자산에는 그 값이 없다"는 틀린 전제였고 사용자가 짚었다.
- **Role 명세.** 저장소의 `docs/orca-dev/roles.md`를 git 공용 폴더로 옮기고 지웠다(`d60ebec`). 옮길 때 저장소 파일에 커밋되지 않은 수정이 있었고 그대로 옮겼다.
- **계획 리뷰:** `reviews/0-plan.md`(Codex gpt-6.2-sol medium, FAIL, 차단 6건) → `reviews/0-plan-2.md`(재확인, FAIL, 차단 2건). 리뷰 한도를 다 써서 명세대로 Worker를 띄우지 않고 사용자에게 올렸다. 사용자가 "추천적용"으로 두 건을 고친 뒤 세 번째 리뷰 없이 진행하기로 정했다(`4e22fe7`). 반영한 내용은 `plan.md`의 "구현 중 정한 것".
- **시행착오 (모두 Coordinator의 것이다. 마지막 항목은 Coordinator가 명세를 쓰며 다시 세다 찾았고, 나머지는 계획 리뷰어가 찾았다. 처음에는 일곱 항목 모두 리뷰어가 찾았다고 적었는데 문서 담당이 리뷰 파일과 대조해 틀린 것을 짚었다).**
  - 완료 기준의 비교 기준을 `main`으로 적었는데 로컬 `main`이 낡아 시작 상태에서 이미 실패했다.
  - 커피로 조사한 COT 정정 표를 근거 없이 다른 시장에 쓰려 했다. CFTC 공지를 읽으니 커피 표에 없는 정정이 설탕·코코아·오렌지주스에 하나씩 있었다(`research/01-cot-other-markets.md`).
  - 사전 계산의 상관에 2012년의 목표일이 섞였다(규칙은 2011년까지). 고쳐 다시 계산했다.
  - 0.535·0.564를 "통과에 필요한 AUC"라고 단정했다. bootstrap의 폭은 예측에 따라 달라진다. 참고 추정치로 고쳐 적었다.
  - KC 학습 행이 없는 fold와 학습에 없는 자산의 기준선(결측이 Brier 탈락으로 조용히 바뀜)을 계약에 두지 않았다.
  - `clean_sources`가 커피 가격을 정리한다고 적었다. 이 함수는 가격을 바꾸지 않는다.
  - 공통 피처를 17개라고 잘못 셌다(18개, COT·달러를 더해 22개).

### 루프 1

- **기준 커밋:** `9e8d945` (첫 Worker를 띄우기 직전).
- **Task 1-2 (Worker 2, claude-opus-5-5 medium): 모델과 판정의 테스트.** 커밋 `5c69000`. `tests/test_models.py`에 `PooledPairModel` 테스트 6개, `tests/test_validation.py`에 `date_block_verdict` 테스트 8개. 지금 코드에서 14개가 기능이 없어 실패한다(`ImportError`/`AttributeError`). Worker가 임시 참조 구현을 꽂아 14개가 통과하는 것을 확인했다(참조 구현은 커밋하지 않았다). 지시와 다르게 한 것 없음. 결정은 `decisions/1-2.md`. 제안: 빈 입력에서 `binary_verdict`가 `Mean of empty slice` 경고를 낸다(Task 1-4의 지시서에 전했다).
- **Task 1-1 (Worker 1, antigravity gemini-4-neon medium): 자료 경로의 테스트.** 커밋 `17b8fc7`, `56ff6ef`, `43710bb`. `tests/test_candidates.py` 3개, `tests/test_rollover.py` 3개, `tests/test_pooled.py` 7개. 지금 코드에서 13개가 기능이 없어 실패한다. Coordinator가 전체 실행으로 확인했다(13 failed, 255 passed, 17 skipped. 실패는 이 13개뿐). 결정은 `decisions/1-1.md`. 완료 보고의 전송이 승인 대기로 멈췄고 사용자가 Orca 화면에서 허용했다.
- **Task 1-3 (Worker 2, claude-opus-5-5 medium): 자료 경로의 구현.** 커밋 `e25d712`(설정 `softs`, `fetch_cot`의 `market_code`, `softs_jobs`, `AGENTS.md` 한 항목), `4b908a5`(`roll_adjusted`, `adjusted_prices`가 이를 부름), `cdec6b9`(`coffee/pooled.py`), `79b9272`(결정 기록). Task 1-1의 13개가 통과한다. 테스트 파일은 고치지 않았다. 지시와 다르게 한 것 없음. 실제 수집과 실제 자료의 `build_pooled`는 하지 않았다(Task 1-5의 일). 결정은 `decisions/1-3.md`.
- **Task 1-4 (Worker 1, antigravity gemini-4-neon medium): 모델과 판정의 구현.** 커밋 `dbedd96`(`PooledPairModel`), `da70afd`(`date_block_verdict`). Task 1-2의 14개가 통과한다. `git diff 3c8baea -- coffee/models.py coffee/validation.py`에 지운 줄이 없다(Coordinator가 확인). 결정은 `decisions/1-4.md`. 완료 보고의 전송은 승인 대기로 멈춰 있었고, Coordinator는 커밋과 전체 테스트(268 passed, 17 skipped)를 직접 확인한 뒤 Task 1-5를 띄웠다.
- **Task 1-5 (Worker 2, claude-opus-5-5 medium): 노트북 17.** 커밋 `f64dee9`(첫 셀만), `4bf2a2f`(함수, 합성 확인, 탐색, 결과 JSON), `8405b04`(결정 기록과 변이 확인). 네 자산의 원자료 8개를 2019-12-31까지 받았다(모두 ok). `open_period` 호출 없음, `notebooks/period_openings.jsonl`은 `3c8baea`와 같다. 재실행 전후 결과 JSON의 해시가 같다. 변이 19개 가운데 18개에서 합성 확인이 실패했고, `check_folds`의 (나)(모든 학습 행에 두 클래스)는 (가)(KC 학습 행에 두 클래스)가 성립하면 늘 성립해 잡을 수 없다. 작업 폴더 밖의 저장된 출력 파일을 읽겠다는 승인 요청이 한 번 있었고 Coordinator가 거절하고 다른 방법을 알려 줬다.
- **결과 (탐색 2012–2019, `notebooks/results/pooled_softs_direction.json`에서 읽음):** 후보 8개. 주 판정 통과는 커피만 0/4, 묶음 0/4. 보조 판정 통과 1/4(`LogisticModel`·20거래일, 다섯 자산 9,113행, AUC 0.541, 5% 분위 0.513). P1 기각, P2 채택(위 끝이 0보다 작은 쌍 2/4: `LogisticModel`·5거래일 −0.0080 [−0.0125, −0.0031], `LightGBMClassifier`·5거래일 −0.0172 [−0.0257, −0.0090]), P3 채택. **종료 규칙의 판정은 "종료"**, 리허설에 올릴 후보 없음. 묶음 후보의 커피 행 AUC는 0.486–0.527, 5% 분위는 0.427–0.491로 모두 0.5 아래다. 가장 가까운 것은 `LightGBMClassifier`·5거래일·묶음(AUC 0.523, 5% 분위 0.491, F1 조건만 통과). 쓴 행의 기준일 최댓값 2019-12-23, 목표일 최댓값 2019-12-31.
- **루프 2는 없다**(P1 기각). 리허설 코드는 쓰지 않았다.
- **Task 1-6 (Documenter, claude-sonnet-5-5 medium): 개발 기록 44–45번, 구조 문서의 Run 5 절.** Coordinator가 커밋 전에 대조했다. 수치: 후보 8개·쌍 4개·보조 판정 4개의 표, 기준선 값, 평가 행 수, 표의 행 수(18,880 = 5 × 3,776, 노트북 출력)를 결과 JSON·사전 계산과 맞춰 봤고 모두 같았다. 규칙 문장: 표준화, 거래량 변화율, 교체일, `cot_skip`, `PooledPairModel`, `date_block_verdict`, `check_folds`, `save_explore`의 날짜 검사를 코드와 맞춰 봤고 다른 곳을 찾지 못했다. 고친 것 하나: "17개로 잘못 센 것을 누가 찾았는지"(위 시행착오).

### 검증 1

- **기계적 검사 (Coordinator):** 전체 테스트 268 passed, 17 skipped. `nb_check.py` OK. 완료 기준 11·12의 두 diff 모두 비어 있음. 커밋마다 파일이 그 Task의 범위 안. 노트북 첫 셀은 `plan.md`의 등록 문구와 글자까지 같고(4,277자), 등록 커밋 `f64dee9`의 노트북에는 그 셀 하나만 있다. 더해진 줄에 억제 주석·skip 표시 없음.
- **커밋 범위:** `9e8d945..bc0af7e`. 리뷰 직전 HEAD는 지시서 커밋 `7d80a19`.
- **코드 리뷰:** `reviews/1-code.md` (Codex gpt-6.2-sol medium, **FAIL**, 차단 3건, 사소 1건). 리뷰 뒤 HEAD와 작업 폴더는 그대로였다.
  - 차단 1 (Task 1-3, 원인: Worker 판단): 종가가 없는 날의 양수 거래량이 `volume_chg`의 평균에서 빠진다. 지금의 탐색 캐시에는 해당 행이 0개라 결과 수치에는 영향이 없다(리뷰어의 확인).
  - 차단 2 (Task 1-1, 원인: Worker 판단): 교체일 규칙 대조가 SB만 본다. OJ의 규칙을 15→9로 바꿔도 자료 경로 테스트 77개가 통과한다.
  - 차단 3 (Task 1-5, 원인: Worker 판단): 노트북 표시 셀의 `.round(...)` 세 개가 함수 밖에 있다(완료 기준 9). `nb_check.py`는 이를 잡지 못한다(계획 리뷰 때 알려진 한계).
  - 사소: 구조 문서가 "`dataset.build`는 이 코드를 부르지 않는다"고 적었는데 `adjusted_prices`가 새 `roll_adjusted`를 부른다. Coordinator가 문장을 고쳤다.
- **처리:** 세 건 모두 Worker 판단이라 해당 Task의 Worker에게 지적 원문을 보낸다. Hard라 테스트를 먼저 쓴다: Worker 1이 차단 2의 테스트(네 자산)와 차단 1을 잡는 테스트를 더하고(`briefs/1-1-worker-fix.md`), 그 뒤 Worker 2가 `coffee/pooled.py`와 노트북을 고친다(`briefs/1-3-1-5-worker-fix.md`). 재실행한 결과 JSON이 바이트 단위로 같지 않으면 Worker는 멈추고 묻는다.
- **수정 (새 커밋, 이미 들어간 커밋은 고쳐 쓰지 않았다):**
  - Worker 1 (Task 1-1): `be5037a`(교체일 대조를 SB·CC·CT·OJ 네 자산으로 넓힘), `4bda320`(종가가 없는 날의 양수 거래량 테스트. 구현 전이라 실패하는 채로 커밋). Worker의 보고: 작업 폴더 밖 사본에서 네 자산 각각의 틀린 규칙 변이가 모두 실패. Coordinator가 확인한 것: 바뀐 파일이 `tests/test_pooled.py`와 결정 기록뿐, 전체 실행 1 failed(새 테스트) · 268 passed · 17 skipped. 변이는 Coordinator가 다시 돌리지 않았다.
  - Worker 2 (Task 1-3): `80bf6e7`. `coffee/pooled.py`의 한 줄(거래량을 종가 결측 행을 빼기 전의 표에서 읽는다).
  - Worker 2 (Task 1-5): `bc3582f`. 반올림을 정의 셀의 `rounded()`로 옮기고 노트북을 다시 실행했다. 첫 셀은 그대로다. 결과 JSON은 재실행 전후 같다(`git diff bc0af7e..bc3582f -- notebooks/results`가 비어 있음, shasum `b2a6c1e0…`). 따라서 위 "결과"의 수치와 판정은 그대로다.
- **수정 뒤의 기계적 검사 (Coordinator):** 전체 테스트 269 passed, 17 skipped. `nb_check.py` OK, 오류 출력 0. 함수 밖에 남은 식은 경로 조합 하나와 출력용 dict 읽기뿐이다. 완료 기준 11·12의 diff 비어 있음. 구현 커밋은 테스트 파일을 건드리지 않았다.
- **재확인:** `reviews/1-code-2.md` (Codex gpt-6.2-sol medium, **PASS**, 차단·사소 지적 없음). 끝 커밋 `bc3582f`, 이전 끝 커밋 `bc0af7e`. 이전 차단 3건 모두 해결. 리뷰어가 임시 사본에서 거래량 수정을 되돌리자 새 테스트가 실패했고, 자산 하나씩 LTD 인자를 틀리게 바꾼 네 변이 모두 교체일 테스트가 실패했다. 리뷰 전후 HEAD(`0cbbff9`)와 작업 폴더는 그대로였다.
- **되돌린 Task:** 없음.

## 검토 결과

Coordinator의 검토. 코드는 재확인의 끝 커밋 `bc3582f` 뒤로 바뀌지 않았으므로 리뷰어가 그 커밋에서 실행한 것은 다시 돌리지 않았다.

| 완료 기준 | 확인 | 증거 |
|---|---|---|
| 1. `softs` 설정, `softs_jobs`, `fetch_cot(market_code)`, `AGENTS.md`의 문장 | 확인함 | `reviews/1-code.md`(자료 경로 테스트, 동작 1), `AGENTS.md` |
| 2. `roll_adjusted` | 확인함 | `reviews/1-code.md`(영향 범위: 커피 3,776행에서 Run 전과 같음), `evidence/rollover_equal.txt`(전체 5,516행에서 같음) |
| 3. `coffee.pooled` (a)–(f) | 확인함 | `reviews/1-code-2.md`(이전 지적 1·2 해결, 자료 경로 78 passed) |
| 4. `PooledPairModel` | 확인함 | `reviews/1-code.md`(모델·판정 120 passed, KC 학습 마스크 반전 변이에서 테스트 2개 실패) |
| 5. `date_block_verdict` | 확인함 | `reviews/1-code.md`(행 단위로 되돌린 변이에서 테스트 2개 실패) |
| 6. 첫 셀의 등록과 커밋 순서 | 확인함 | `reviews/1-code.md`, 이 문서의 "검증 1"(4,277자가 같음, `f64dee9`에는 그 셀 하나) |
| 7. 결과 표와 JSON | 확인함 | `reviews/1-code-2.md`(재실행 결과: 후보 8, 쌍 4, 보조 4), `notebooks/results/pooled_softs_direction.json` |
| 8. 2019-12-31 이하의 자료만 | 확인함 | `reviews/1-code.md`(동작 7: 최댓값 2019-12-31, 2019-12-23, 2019-12-31) |
| 9. assert·저장·개봉과 표 계산이 함수 안 | 확인함 | `reviews/1-code-2.md`(이전 지적 3 해결, `nb_check.py` OK) |
| 10. 합성 확인 | 확인함 | `reviews/1-code.md`(P1 조건 반전에서 `AssertionError`), `decisions/1-5.md`(변이 19개 중 18개 포착. 남은 하나는 다른 조건의 부분이라 잡을 수 없다) |
| 11. 리허설 구간의 처리 | 확인함 | `reviews/1-code-2.md`(`period_openings.jsonl`의 diff 없음, `open_period` 호출 없음) |
| 12. 운영 경로와 지난 실험이 그대로 | 확인함 | `reviews/1-code-2.md`(보호 경로의 diff 없음) |
| 13. 전체 테스트, 노트북 재실행 | 확인함 | `reviews/1-code-2.md`(269 passed, 17 skipped. 사본 재실행의 JSON이 바이트 단위로 같음) |
| 14. 개발 기록과 구조 문서 | 확인함 (리뷰 뒤에 고친 문장은 리뷰를 받지 않았다) | `reviews/1-code.md`(결과 표를 JSON과 대조), 이 문서의 Task 1-6. 리뷰 뒤에 Coordinator가 구조 문서의 한 문장과 개발 기록 45번의 코드 리뷰 항목을 썼다 |

- **확인 못 한 것:** DB 테스트 17개(로컬에 DB가 없어 건너뜀. CI가 돌린다). `softs_jobs`의 실제 재수집(네트워크). 리허설을 여는 경로(P1이 기각돼 코드를 쓰지 않았다).
- **의도, 구조에서 본 것:** 막는 문제 없음. 명세의 "하지 않을 것"에 든 것이 들어오지 않았다(`dataset.py`·`features.py`·노트북 01–16·운영 모델의 diff 없음). 새 코드는 기존 함수(`_price_features`, `candidate_features`, `cycle_features`, `base_targets`, `binary_verdict`, `_block_samples`)를 부르고 계산을 다시 쓰지 않았다. 더해진 코드는 `coffee/` 다섯 파일에 약 190줄이다.
- **Run 전체의 영향 범위:** 이 변경이 운영에 안전한 근거는 "기본 인자의 `roll_adjusted`를 부르게 된 `adjusted_prices`가 Run 전과 같은 값을 낸다"는 사실 하나다(일일 배치는 `dataset.build` → `adjusted_prices`를 지난다. 나머지 새 코드는 노트북 17만 부른다). `evidence/rollover_equal.py`가 `3c8baea`의 함수와 지금의 함수를 전체 커피 가격(5,516행, 2005-01-03–2026-12-02)에 돌려 네 열이 정확히 같음을 확인했다. 가격 보정의 출력만 비교했고 타깃·예측·판정은 계산하지 않았다.

## 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 다른 자산도 자기 COT와 달러 지수 피처를 쓴다(기후만 뺀다) | 사용자의 결정. 다른 자산의 COT는 CFTC에 있다 | Coordinator의 처음 추천(공통 피처만, COT·환율 제외. 전제가 틀렸다) |
| 주 판정은 커피 평가 행만, 보조 판정만 통과한 것은 성공으로 세지 않는다 | 질문이 "커피의 방향 예측"이다. 다섯 자산 전체 행은 서로 상관돼 있어 표본이 부풀려진다 | 다섯 자산 전체 행으로 판정 |
| 다른 자산의 교체일은 달력 규칙으로 보정하고 한계로 적는다 | 사전 계산의 판정이 "확인하지 못했다"였고 사용자가 이 결과를 보고 정했다(Q5) | 거래량 급증일로 옮기는 보정(명세의 "하지 않을 것") |
| 커피의 COT 지연 표를 다른 시장에도 쓰고, 표에 없는 정정 집계분은 `cot_skip`으로 뺀다 | 표는 쓸 수 있는 날을 늦추기만 한다. 정정 전 값은 API에서 얻을 수 없다(`research/01-cot-other-markets.md`) | 시장마다 지연 표를 따로 두기 |
| 오렌지주스는 공지 직전 4주의 집계분을 뺀다 | 공지가 집계일을 밝히지 않았다. 사용자의 결정 | 직전 보고서 하나만 빼기(계획 재확인이 모자랄 수 있다고 짚었다) |
| 계획 리뷰가 두 번 FAIL인 뒤 세 번째 없이 진행 | 리뷰 한도. 명세에 적어 둔 대로 사용자에게 올렸고 사용자가 남은 두 건을 정했다 | – |
| `build_pooled`는 `clean_sources`를 부르지 않는다 | 그 함수는 가격을 바꾸지 않고, 어느 자산의 가격도 고치지 않기로 했다 | – |
| 리뷰 뒤의 수정도 테스트를 먼저, 다른 Worker가 썼다 | Hard의 규칙. 구현 Worker는 테스트 파일을 고칠 수 없다 | 구현 Worker가 테스트까지 고치기 |

그 밖의 결정은 `plan.md`의 "결정"과 "구현 중 정한 것", `decisions/1-*.md`에 있다.

## 변경사항

- `configs/settings.yaml`의 `softs`: 자산별 값(기호, CFTC 코드, 인도월, LTD 규칙, `cot_skip`)의 주인.
- `coffee/sources.py`: `fetch_cot(…, market_code=None)`, `softs_jobs()`(일일 배치는 부르지 않는다. `python -m coffee.sources`의 `main`도 부르지 않는다).
- `coffee/rollover.py`: `roll_adjusted`. `adjusted_prices`가 이를 기본 인자로 부른다.
- `coffee/pooled.py`(새 파일): `ASSETS`, `COMMON_FEATURES`, `build_pooled`.
- `coffee/models.py`의 `PooledPairModel`, `coffee/validation.py`의 `date_block_verdict`.
- `notebooks/17_pooled_softs_direction.ipynb`, `notebooks/results/pooled_softs_direction.json`.
- `AGENTS.md` '데이터와 시점'에 항목 하나. `docs/development_log.md` 44–45번, `docs/architecture.md`의 "여러 원자재를 묶은 방향 예측 (Run 5)".
- git 밖: `data/sources/soft_*.parquet` 8개(2019-12-31까지만 받았다), `data/softs/`(사전 계산의 캐시).

## 주의점

- **`data/sources/soft_*.parquet`은 2019-12-31까지만 있다.** 노트북 17은 다시 한 번 2019-12-31로 자르므로 더 받아도 결과는 같아야 하지만, CFTC API는 정정된 지금의 값을 주므로 다시 받으면 과거 값이 달라질 수 있다(확인하지 않았다).
- **다른 네 자산의 교체일 달력은 거래소 문서와 대조되지 않았다.** 거래량 급증일과의 일치는 61–63%(커피 83%)다. 이 표를 다른 실험에 쓰면 같은 한계를 안고 간다.
- **`cot_skip`은 2008-07-18 이후의 공지만 보고 만들었다.** CFTC 공지 페이지는 Coordinator 혼자 읽었고 다시 확인되지 않았다.
- **`build_pooled`는 입력의 날짜가 겹치지 않는다고 가정한다**(거래량을 `set_index("date")`로 읽는다). 노트북의 `load_sources`가 중복을 거부한다. 다른 경로로 부르면 이 검사가 없다.
- **보조 판정 하나(`LogisticModel`·20거래일)가 통과했다.** Brier 차는 0.0002다. 등록한 규칙에서 이것은 성공이 아니다. "다섯 자산에서는 된다"로 읽지 않는다.
- **로컬 `main`은 `276baf3`에 멈춰 있다.** 비교 기준은 `refs/remotes/origin/main`을 쓴다(`origin/main`이라는 로컬 브랜치가 따로 있어 이름이 모호하다).
- **병합하면 다음 일일 배치가 바뀐 `rollover.py`로 돈다.** 결과가 같다는 증거는 "검토 결과"의 영향 범위.

## 시행착오

- **셀의 최상위에 남은 표 계산이 이번에도 리뷰에서 걸렸다.** Run 4의 루프 3(`idxmin()`)과 같은 원인이다. `nb_check.py`는 `assert`·`if`·`for`·저장·개봉만 막고, 표시 호출의 인자에서 실행되는 `.round()` 같은 계산은 보지 못한다. 지시서에 문장으로 적는 것만으로는 두 번 다 막지 못했다. 검사로 막는 방법을 "다음 Run 후보"에 적었다.
- **"테스트가 있다"와 "테스트가 그 인자를 잡는다"는 다르다.** 교체일 대조가 자산 하나만 봐서, 다른 자산의 규칙이 잘못 전달돼도 통과했다. Worker 1은 자기 테스트의 변이 확인을 하지 않았다(첫 지시서가 요구하지 않았다. 수정 지시서에는 자산별 변이를 요구했다). 자산·설정마다 값이 다른 인자는 테스트 지시서에 "항목마다 변이로 확인"을 적는다.
- **Coordinator가 문서 담당의 글을 코드와 대조하고도 한 문장을 놓쳤다.** "`dataset.build`는 새 코드를 부르지 않는다"를 `pooled.py` 기준으로만 보고 `adjusted_prices` → `roll_adjusted`를 보지 않았다. "부르지 않는다"는 문장은 grep으로 호출 관계를 확인한다.
- **Coordinator가 결점의 출처를 묶어 적었다가 틀렸다.** 일곱 항목을 "모두 계획 리뷰어가 찾았다"로 적었는데 하나는 자기가 찾은 것이었다. 문서 담당이 리뷰 파일과 대조해 짚었다. 출처는 항목마다 적는다.
- **Coordinator가 사용자에게 "린트(`ruff`)를 돌리지 못했다"고 보고했는데 이 프로젝트에는 린트가 없다**(`project.md`). 빠진 검사가 아니었다.
- **리뷰어의 `worker_done`은 최종 보고서보다 먼저 온다.** `worker-read`는 보고서를 잘라 보여 주고, 원문은 Codex 세션 파일(`~/.codex/sessions/<날짜>/*.jsonl`에서 task id로 찾는다)의 마지막 assistant 메시지에 있는데, 완료 알림 뒤 1분쯤 지나야 적힌다.
- **antigravity Worker는 커밋과 완료 보고마다 사용자의 승인이 필요하다.** Coordinator는 대신 승인하지 않고 커밋과 테스트를 git에서 직접 확인한 뒤 다음 Task를 띄웠다.
- 계획 단계의 시행착오는 위 "정의와 계획"에 있다.

## 남은 일

- **이번에 하지 않은 것:** 리허설과 봉인 구간의 개봉(P1 기각). 다른 자산의 교체일을 거래소 문서와 대조하는 일. 2008-07-18 이전의 COT 정정 조사. 묶음 학습이 5거래일의 Brier를 낮춘 이유(P2 채택: 두 쌍에서 구간의 위 끝이 0보다 작다. 그래도 기준선은 넘지 못했다). 설정 탐색, 확률 보정, 피처 선택.
- **넘긴 리뷰 지적:** 없음(차단 3건과 사소 1건을 모두 고쳤다). 리뷰어의 "확인 못 한 것": DB 테스트 17개, 원자료 재수집, 커널 종료 중 하위 프로세스 조회.
- **다음 Run 후보:**
  1. 종료 규칙의 판정대로 방향 예측 실험을 끝내고, 범위·변동성 예측을 최종 산출물로 확정하는 일(화면과 문서의 정리). 무엇을 할지는 사용자가 정한다.
  2. `nb_check.py`가 함수 밖의 표 계산을 잡게 넓히는 일. 코드 리뷰어가 쓴 방법(코드 셀을 `ast.parse`해 함수 정의 밖의 노드에서 속성 호출을 찾는다)을 검사에 넣으면 같은 지적이 세 번째로 나오지 않는다. 노트북 실험을 더 하지 않으면 필요 없다.

## 다음 Run이 먼저 읽을 것

- `docs/development_log.md` 44–45번: 이 Run의 결과와 한계를 사람이 읽는 글로 적었다.
- `plan.md`의 "계산 전 등록": 종료 규칙의 원문.
- `research/01-cot-other-markets.md`: 다른 시장의 COT를 다시 쓸 때.
