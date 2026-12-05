- **수준:** Hard (사용자 지시로 테스트 전용 Task를 두지 않는다. 이 Task에서는 아래 "테스트 규칙"을 따른다)
- **테스트 규칙:** 시스템 프롬프트의 "Medium" 규칙을 쓴다. 이 Task 안에서 테스트를 먼저 쓰고, 실패를 확인한 뒤 구현한다. 테스트 파일은 "수정 가능한 파일"에 있다.
- **커밋:** 가능
- **Run:** 04-tail-event-features
- **Task:** 1-2 사건 수 세기와 묶음 쌍 모델 (커밋 메시지에는 `Task: 1-2`)
- **커밋 메시지 형식:** 제목은 Conventional Commits(`feat(validation): …`, `feat(models): …`)로 쓴다. `Run:`과 `Task:` 줄은 `Co-Authored-By` 줄과 **같은 마지막 단락**에 둔다(사이에 빈 줄을 넣지 않는다). 빈 줄이 끼면 git의 trailer 조회에 `Task:`가 잡히지 않는다. 예:

  ```text
  feat(validation): 서로 떨어진 사건의 수를 세는 count_events를 더한다

  (왜 이렇게 했는지 한두 줄)

  Run: 04-tail-event-features
  Task: 1-2
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```

  커밋한 뒤 `git log -1 --format='%(trailers:key=Task,valueonly)'`가 `1-2`을 출력하는지 본다.
- **Task 종류:** 구현하는 Task (테스트도 이 Task에서 쓴다)
- **목표:** `coffee/validation.py`에 켜진 날의 위치에서 서로 떨어진 사건의 수를 세는 `count_events(positions, gap)`가 있고, `coffee/models.py`에 같은 분류기를 기본 묶음과 기본 + 극단치 묶음으로 한 번씩 학습해 두 상승 확률(`p_base`, `p_tail`)을 한 표로 내는 `BundlePairModel`이 있다. 시그니처와 동작은 아래 "계획에서 옮긴 절"의 인터페이스 그대로다.
- **맡은 완료 기준 / 수락 기준 / 검증 명령 / 수정 가능한 파일:** 아래 "계획의 Task 원문"에 글자 그대로 있다.
- **지켜야 할 것:**
  - `coffee/models.py`와 `coffee/validation.py`에는 더하기만 한다. 기존 함수와 클래스(`binary_verdict`, `call_verdict`, `walk_forward`, `open_period`, `ThreeClassModel` 등)를 고치지 않는다(`git diff --numstat main -- coffee/models.py coffee/validation.py`의 지운 줄 수 0).
  - `BundlePairModel`은 `ThreeClassModel`과 같은 모양이다. `base`는 `BASE_CLASSIFIERS`의 이름 문자열이고, `fit(data, rows, y)`는 self를 돌려주고, `predict(data, rows)`는 열 `p_base`, `p_tail`을 가진 `pd.DataFrame`(행 순서는 `rows`와 같다)을 돌려준다. `y`는 `z_h` 값이고 두 분류기는 `y > 0`을 배운다(기존 분류기가 이미 그렇게 한다).
  - `count_events`는 정수 하나를 돌려주는 순수 함수다. 이웃한 두 위치의 차이 − 1(그 사이의 꺼진 날 수)이 `gap` 이상이면 다른 사건이다. 순서가 섞인 입력은 정렬해서 센다. 그 밖의 방어 코드는 넣지 않는다.
  - 새 의존성, 억제 주석, 요청받지 않은 옵션을 넣지 않는다. 주석과 docstring은 한국어로 쓴다.
- **알아둘 것:**
  - `walk_forward(data, folds, model_class, config, target)`는 `predict`가 DataFrame을 돌려주면 그 열들을 평가 표에 싣는다(`coffee/validation.py`). `tests/test_validation.py`에 `ThreeClassModel`을 `walk_forward`에 넘기는 기존 테스트가 있으니 같은 방식으로 쓴다.
  - `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.
  - 같은 워크트리에서 다른 Worker가 `coffee/features.py`, `tests/test_tail_features.py`를 고치고 있다. 그 파일은 건드리지 않는다.
  - 노트북 14·15를 실행하지 않는다. `notebooks/period_openings.jsonl`을 지우거나 옮기지 않는다.
- **분야 문서:** `/Users/sj/Library/Application Support/orca/claude-profiles/0e4b7583-767f-413a-aa3e-58eb8594e86e/home/skills/orca-dev/references/domains/interfaces.md` (`## 구현할 때` 절만)
- **결정 기록:** docs/orca-dev/runs/04-tail-event-features/decisions/1-2.md

<!-- 계획의 절: ### 경계와 인터페이스 -->
