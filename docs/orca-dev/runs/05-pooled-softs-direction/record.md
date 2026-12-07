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
- **시행착오 (모두 Coordinator의 것이고 계획 리뷰어가 찾았다).**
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

## 남은 일

(Run이 끝날 때 채운다)
