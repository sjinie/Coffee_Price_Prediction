# Run 기록: 05-pooled-softs-direction

- 날짜: 2026-12-07 –
- 브랜치: Run-5 (PR #23 병합 커밋 `3c8baea`에서 갈라짐)
- PR: (아직 없음)
- 수준: Hard (Reviewer의 Effort는 사용자 지정으로 medium)
- 이어지는 이전 Run: docs/orca-dev/runs/04-tail-event-features/record.md
- 목표: 커피의 5·20거래일 방향 예측이 기준선을 유의하게 넘는지를, 소프트 원자재 선물 다섯을 함께 학습한 설계로 시험한다.
- 결과: 진행 중
- 마지막으로 끝난 단계: 2. 설계 (계획 리뷰는 두 번 다 FAIL, 사용자 결정으로 진행). 3. 구현이 진행 중
- 기준 커밋: (첫 Worker를 띄우기 직전의 커밋. 아래 "루프 1"에 적는다)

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

- **기계적 검사 (Coordinator):** 전체 테스트 268 passed, 17 skipped. `nb_check.py` OK. 완료 기준 11·12의 두 diff 모두 비어 있음. 커밋마다 파일이 그 Task의 범위 안. 노트북 첫 셀은 `plan.md`의 등록 문구와 글자까지 같고(4,277자), 등록 커밋 `f64dee9`의 노트북에는 그 셀 하나만 있다. 더해진 줄에 억제 주석·skip 표시 없음. `ruff`는 가상환경에 없어 돌리지 못했다(확인 못 함).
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
- **재확인:** 끝 커밋 `bc3582f`, 이전 끝 커밋 `bc0af7e`. 지시서 `briefs/1-code-reviewer-2.md`.

## 남은 일

(Run이 끝날 때 채운다)
