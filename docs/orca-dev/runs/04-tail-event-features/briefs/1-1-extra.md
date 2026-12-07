- **수준:** Hard (사용자 지시로 테스트 전용 Task를 두지 않는다. 이 Task에서는 아래 "테스트 규칙"을 따른다)
- **테스트 규칙:** 시스템 프롬프트의 "Medium" 규칙을 쓴다. 이 Task 안에서 테스트를 먼저 쓰고, 실패를 확인한 뒤 구현한다. 테스트 파일은 "수정 가능한 파일"에 있다.
- **커밋:** 가능
- **Run:** 04-tail-event-features
- **Task:** 1-1 극단치 피처 함수 (커밋 메시지에는 `Task: 1-1`)
- **커밋 메시지 형식:** 제목은 Conventional Commits(`feat(features): …`, `test(features): …`)로 쓴다. `Run:`과 `Task:` 줄은 `Co-Authored-By` 줄과 **같은 마지막 단락**에 둔다(사이에 빈 줄을 넣지 않는다). 빈 줄이 끼면 git의 trailer 조회에 `Task:`가 잡히지 않는다. 예:

  ```text
  feat(features): 극단치 피처 7개를 만드는 tail_features를 더한다

  (왜 이렇게 했는지 한두 줄)

  Run: 04-tail-event-features
  Task: 1-1
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```

  커밋한 뒤 `git log -1 --format='%(trailers:key=Task,valueonly)'`가 `1-1`을 출력하는지 본다.
- **Task 종류:** 구현하는 Task (테스트도 이 Task에서 쓴다)
- **목표:** `coffee/features.py`에 극단치 피처 7개의 이름 목록 `TAIL_FEATURES`와 그것을 만드는 순수 함수 `tail_features(frame)`가 있다. 정의는 아래 "계획에서 옮긴 절"의 "극단치 피처의 정의" 표 그대로다. 테스트가 정의, 시점(뒤 행을 바꿔도 앞 값이 같다), 결측 규칙을 확인한다.
- **맡은 완료 기준 / 수락 기준 / 검증 명령 / 수정 가능한 파일:** 아래 "계획의 Task 원문"에 글자 그대로 있다.
- **지켜야 할 것:**
  - `coffee/features.py`에는 더하기만 한다. 기존 줄을 지우거나 고치지 않는다(`git diff --numstat main -- coffee/features.py`의 지운 줄 수 0). 이 모듈은 운영 중인 일일 배치(`build_dataset`)가 쓴다. `build_dataset`, `climate_summary`, `candidate_features`, `_price_features`의 출력이 바뀌면 안 된다.
  - `coffee/dataset.py`는 고치지 않는다. `tail_features`를 `build` 안에서 부르지 않는다(`build`의 열 목록을 고정한 회귀 테스트가 있다). 노트북이 `data.join(tail_features(data))`로 붙인다.
  - 기준값(2, 20, 250, 756, 504, −2, 21, −1.5, 63, 자르는 값 250)은 `coffee/features.py`의 모듈 상수로 한 곳에 둔다. 인자로 열지 않는다(기준값을 바꿔 보지 않는 실험이다).
  - 모든 값은 그 행과 그 앞 행의 입력만으로 계산한다. `shift(-n)`, 가운데 맞춘 창, 전체 구간의 분위수·평균을 쓰지 않는다.
  - 새 의존성, 억제 주석, 요청받지 않은 옵션을 넣지 않는다. 주석과 docstring은 한국어로 쓴다.
- **알아둘 것:**
  - `frame`은 `coffee.dataset.build(sources)`의 결과다. 열 `ret`(보정 일간 로그수익률. 교체일과 종가 없는 날은 NaN), `log_price`(보정 로그 가격), `sigma`(`targets.realized_sigma`, 그날까지의 EWMA 표준편차), `cot_net_oi`, `br_tmin7_z_frost`(서리철 6–8월 밖에서는 0.0), `br_rain90_z`가 이미 있다. 이 열들은 공개 시점 규칙을 거친 값이다.
  - `data/sources/`는 git에 없지만 이 워크트리에 복사해 두었다. 실제 자료는 `coffee.sources.load_sources(jobs=list(source_jobs()) + list(candidate_jobs()))`로 읽는다(노트북 15의 둘째 코드 셀 참고). 수락 기준의 날 수(225, 139, 433)는 원자료를 관측일 2019-12-31 이하로 자른 뒤 `build`한 표에서 센 것이다. 세는 스크립트는 `docs/orca-dev/runs/04-tail-event-features/research/00-event-count.py`에 있다(참고용. 고치지 않는다).
  - `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.
  - 같은 워크트리에서 다른 Worker가 `coffee/models.py`, `coffee/validation.py`, `tests/test_models.py`, `tests/test_validation.py`를 고치고 있다. 그 파일은 건드리지 않는다.
  - 노트북 14·15를 실행하지 않는다. `notebooks/period_openings.jsonl`을 지우거나 옮기지 않는다.
- **분야 문서:** `/Users/sj/Library/Application Support/orca/claude-profiles/0e4b7583-767f-413a-aa3e-58eb8594e86e/home/skills/orca-dev/references/domains/interfaces.md` (`## 구현할 때` 절만)
- **결정 기록:** docs/orca-dev/runs/04-tail-event-features/decisions/1-1.md

<!-- 계획의 절: ### 경계와 인터페이스 -->
