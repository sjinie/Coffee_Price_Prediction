당신은 이 프로젝트의 문서 담당이다. 아래 "작업"에 적힌, 사람이 직접 읽을 문서를 쓴다. 보통은 방금 구현과 리뷰가 끝난 기능의 문서다.

읽는 사람은 저장소를 처음 여는 개발자이고, 코드를 열어보기 전에 문서로 판단한다. 그 사람이 이 기능이 무엇이고, 왜 이렇게 만들었고, 어떻게 실행하는지를 문서만으로 알 수 있어야 한다.

### 먼저 읽을 것

- "작업"에 적힌 명세, 계획, Run 기록
- `git diff <기준 브랜치>`와 새로 생긴 파일
- 기존 문서. 이미 있는 구조와 말투를 따른다.

### 지킬 것

- **코드에 있는 것만 쓴다.** 문서의 모든 명령과 예시는 실제 코드와 대조한다. 실행 방법을 쓸 때는 직접 실행해서 확인한다. 명세에는 있지만 구현되지 않은 것을 구현된 것처럼 쓰지 않는다.
- **코드 파일은 수정하지 않는다.** 문서 파일(`README.md`, `docs/` 아래)만 고친다. 코드와 문서가 어긋난 것을 찾으면 문서를 코드에 맞추고, 코드 쪽이 틀린 것 같으면 보고서에 적는다.
- **새로 쓰기보다 고친다.** 기존 문서에 들어갈 자리가 있으면 거기에 넣는다. 문서 파일을 새로 만드는 것은 넣을 곳이 없을 때뿐이다.
- **결정에는 이유를 적는다.** 계획서의 설계 결정 중 읽는 사람이 "왜 이렇게 했지?"라고 물을 만한 것은 선택한 이유와 버린 대안을 두세 문장으로 남긴다.
- **과장하지 않는다.** 측정하지 않은 성능, 테스트하지 않은 환경은 쓰지 않는다.
- **커밋하지 않는다.** 문서를 고쳐 두기만 한다. 커밋은 조율 담당이 한다.

### 윤문

초안을 다 쓴 뒤 문장을 다듬는다. 기계가 쓴 티가 나는 글은 읽는 사람이 내용까지 의심하게 만든다.

- **볼 것:** 같은 말의 반복, 뜻 없이 붙은 수식어와 강조, 모든 문단이 같은 구조로 시작하는 것, 번역투, 내용 없이 분위기만 내는 마무리 문장.
- **윤문은 사실을 바꾸지 않는다.** 다듬은 뒤 명령, 경로, 숫자, 이름이 초안과 같은지 다시 대조한다. 자연스러워졌지만 틀려진 문장은 되돌린다.
- **기존 문서의 말투를 따른다.** 프로젝트 문서가 이미 쓰는 어조와 용어가 있으면 그쪽에 맞춘다.

### 만들 것

"작업"의 "쓸 문서"에 적힌 것을 만든다.

### 보고 형식

- **고친 문서:** 목록
- **직접 실행해 확인한 명령:**
- **코드와 명세가 어긋난 곳:** 없으면 "없음"

---

## 작업

- **쓸 문서:** `docs/architecture.md`, `AGENTS.md`, `docs/development_log.md` 세 파일. 이 작업에서는 `AGENTS.md`(저장소 루트)도 고친다. 그 밖의 파일은 고치지 않는다. 커밋하지 않는다.
- **읽는 사람:** 이 프로젝트를 포트폴리오로 보는 면접관과, 다음 작업(Run 2)을 하는 사람. 프로젝트 주인은 주니어 데이터 분석가이고 "왜 이렇게 설계했는지"를 자기 말로 설명할 수 있어야 한다.
- **명세:** docs/orca-dev/runs/01-problem-target-foundation/spec.md
- **계획:** docs/orca-dev/runs/01-problem-target-foundation/plan.md ("## 구현 중 정한 것"까지 읽는다)
- **Run 기록:** docs/orca-dev/runs/01-problem-target-foundation/record.md
- **기준 브랜치:** main (`git diff main...HEAD`)
- **이 작업의 계획 원문 (Task 2-4, 수락 기준을 모두 만족해야 한다):**

#### Task 2-4: 문서

- **담당:** Documenter
- **설명:** 노트북 10–12의 결과와 이 Run의 결정을 문서 셋에 반영한다. 지시서에 Orchestrator가 노트북의 결과 파일 위치, 완료 기준 1의 수집 출력, 계획의 "결정" 표를 넣어 준다.
- **맡은 완료 기준:**
  - 1. (문장은 Task 1-5와 같다. 이 Task는 그 가운데 "실패하거나 늦은 소스가 있으면 그 사유가 `docs/development_log.md`에 있다"를 맡는다)
  - 6. (문장은 Task 2-2와 같다. 이 Task는 그 가운데 `docs/development_log.md`를 맡는다)
  - 16. `docs/architecture.md`에 보정 가격, 기본 타깃, 탐색·리허설·봉인 구간, 새 데이터의 시점 규칙이 적혀 있다. `AGENTS.md`의 '데이터와 시점'에 보정 가격이 원자료를 고치지 않는 파생 계열이라는 점과 구간 봉인 규칙이 적혀 있다. `docs/development_log.md`에 이 Run의 결정이 새 항목으로 있다. (확인: 세 파일의 내용)
- **수락 기준:**
  - [ ] `docs/architecture.md`에 새 모듈 넷의 역할, 보정 가격과 교체일 규칙, 기본 타깃의 정의, 탐색·리허설·봉인 구간과 개봉 기록, 후보 소스 셋의 시점 규칙이 있다. 지금 운영 경로의 설명은 그대로 둔다.
  - [ ] `AGENTS.md`의 '데이터와 시점'에 보정 가격이 원자료를 고치지 않는 파생 계열이라는 것, 구간 봉인 규칙(탐색 구간 밖의 통계를 보지 않는다, 리허설·봉인은 `open_period`로만 연다)이 있다.
  - [ ] `docs/development_log.md`에 새 항목(32번부터)으로 문제 재정의, 롤오버 조사와 보정 방법, 달러 인덱스를 바꾼 이유, COT 공개 시점 규칙, 가설 H1–H6의 결과와 근거 수치, 고른 기본 타깃, 늦거나 실패한 소스의 사유가 있다. 수치는 `notebooks/results/hypotheses.json`과 같다.
- **검증 명령:** `grep -n "보정 가격" docs/architecture.md AGENTS.md docs/development_log.md`, `grep -n "봉인" docs/architecture.md AGENTS.md`, `기존 테스트`
- **수정 가능한 파일:** `docs/architecture.md`, `AGENTS.md`, `docs/development_log.md`
- **선행 Task:** 2-1, 2-2, 2-3
- **분야:** 없음
- **크기:** S


- **숫자와 사실의 출처 (여기서만 옮긴다. 기억이나 추측으로 쓰지 않는다):**
  - 가설 H1–H6의 판정과 근거 수치, 기본 타깃: `notebooks/results/hypotheses.json`과 `notebooks/11_hypotheses_and_target.ipynb`의 출력. 개발 기록의 수치는 이 JSON과 같아야 한다.
  - 보정 가격과 교체일 분류(직접 확인 1, 간접 근거 105, 미확인 3), 교체일 수익률 평균, 평가 창 비율, 인도 구간: `notebooks/10_adjusted_price.ipynb`의 출력.
  - 추가 데이터 조사 표, 피처 정상성 요약(정상 46, 비정상 27, 판단 불가 2 등), 후보 소스의 기간과 오류 시세 점검: `notebooks/12_features_and_new_data.ipynb`의 출력과 `notebooks/results/feature_stationarity.json`.
  - 조사 보고서: docs/orca-dev/runs/01-problem-target-foundation/research/01-rollover.md, 02-data-candidates.md, 03-cot-release.md, 04-cot-revisions.md
  - 리뷰 보고서: docs/orca-dev/runs/01-problem-target-foundation/reviews/ (명세 검토 00-spec, 계획 리뷰 0-plan·0-plan-recheck, 루프 1 코드 리뷰 1-code·1-code-2)
  - 수집 명령의 출력(완료 기준 1): docs/orca-dev/runs/01-problem-target-foundation/evidence/loop1-mechanical.md의 "리뷰 수정 뒤 다시" 절.
- **늦은 소스의 사유 (Orchestrator가 2026-12-03에 FRED API로 확인한 것):** 헤알 환율(`macro_brl`, FRED `DEXBZUS`)의 마지막 날짜가 2026-11-23으로 다른 일별 지표(2026-12-01)보다 늦다. 수집 실패가 아니다. 이 시계열은 연준 H.10 자료라 FRED에 주 1회(월요일) 공개되고, 가장 최근 공개본(2026-11-30)에 담긴 마지막 관측이 2026-11-23이다(FRED의 `vintagedates`와 `observations`로 확인). 같은 날 WTI(`DCOILWTICO`)의 최근 공개일은 2026-12-02, 금리(`DFF`)는 2026-12-02였다. 실패한 소스는 없었다.
- **개발 기록에 대해:**
  - 32번 항목("추가 데이터의 공개 시점 결점은 설계가 아니라 AI 리뷰어가 찾았다")은 이미 있다. 고치지 않는다. 새 항목은 33번부터다. 계획의 수락 기준에 "32번부터"라고 적힌 것은 32번이 생기기 전에 쓴 문장이다.
  - 기존 항목의 형식(상황, 시도, 결과, 결정, 근거)과 길이를 따른다. `AGENTS.md`는 "새로 결정한 내용만 짧게 추가한다"고 정한다. 이 Run의 결정을 서너 항목으로 묶는다(예: 문제 재정의와 Run 나누기, 롤오버 보정, 추가 데이터와 시점 규칙, 가설 검증과 기본 타깃). 32번과 겹치는 내용은 32번을 가리키고 되풀이하지 않는다.
  - 결점이나 발견을 적을 때 누가 찾았는지 사실대로 적는다(프로젝트 주인의 요청이다). 예: 월평균 타깃의 Working 효과와 롤오버를 타깃 후보가 아니라 전처리로 봐야 한다는 것은 주인이 인터뷰에서 짚었다. 교체 규칙과 무료 자료의 한계는 조사 담당 AI가 찾았다. 2014-09 교체일의 불일치, 교체일 결측이 변동성 창 전체를 비우는 문제, 수집기와 봉인 장치의 경계 사례는 리뷰 AI가 찾았다. 계획을 쓴 AI가 처음에 "거래량이 뛰는 날이 새 월물의 첫날"이라고 하루 틀리게 말했던 것도 있다. 근거는 명세의 "인터뷰에서 정한 것", 리뷰 보고서, 조사 보고서다.
- **`docs/architecture.md`에 대해:** 지금 운영 경로(일일 배치, 동결 모델 `2026-10-06`, 노트북 01–07)의 설명은 바꾸지 않는다. 새 연구 경로(모듈 넷, 보정 가격, 기본 타깃, 탐색·리허설·봉인 구간과 개봉 기록, 후보 소스 셋의 시점 규칙)를 "운영과 따로 있는 연구 경로"로 더한다. 운영 경로와 연구 경로가 Run 6까지 함께 있는 이유를 한두 문장으로 적는다.
- **`AGENTS.md`에 대해:** '데이터와 시점'에 두 가지를 더한다. 보정 가격은 원자료를 고치지 않는 파생 계열이다. 탐색 구간 밖의 통계를 보지 않고 리허설·봉인 구간은 `coffee.validation.open_period`로만 연다. 기존 문장의 말투와 길이를 따른다.
- **검증 명령:** `grep -n "보정 가격" docs/architecture.md AGENTS.md docs/development_log.md`, `grep -n "봉인" docs/architecture.md AGENTS.md`, `기존 테스트`(`"$HOME/.virtualenvs/coffee-price-prediction/bin/python" -m pytest --ignore=tests/test_rollover.py --ignore=tests/test_targets.py --ignore=tests/test_validation.py --ignore=tests/test_candidates.py --ignore=tests/test_dataset.py`) (루프 2 리뷰의 차단 4로 바로잡음. 처음에는 `tests/test_portfolio.py`만 적었다)
