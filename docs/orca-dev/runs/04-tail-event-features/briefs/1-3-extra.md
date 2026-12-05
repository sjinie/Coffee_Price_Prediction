- **수준:** Hard (사용자 지시로 테스트 전용 Task를 두지 않는다. 이 Task의 "테스트"는 노트북의 합성 확인 `synthetic_run`이다)
- **커밋:** 가능
- **Run:** 04-tail-event-features
- **Task:** 1-3 노트북 16의 계산 전 등록과 탐색 구간의 판정 (커밋 메시지에는 `Task: 1-3`)
- **커밋 메시지 형식:** 제목은 Conventional Commits(`docs(notebooks): …`, `feat(notebooks): …`)로 쓴다. `Run:`과 `Task:` 줄은 `Co-Authored-By` 줄과 **같은 마지막 단락**에 둔다(사이에 빈 줄을 넣지 않는다). 빈 줄이 끼면 git의 trailer 조회에 `Task:`가 잡히지 않는다. 예:

  ```text
  docs(notebooks): 노트북 16의 가설·후보·판정 규칙을 계산 전에 등록한다

  (왜 이렇게 했는지 한두 줄)

  Run: 04-tail-event-features
  Task: 1-3
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```

  커밋한 뒤 `git log -1 --format='%(trailers:key=Task,valueonly)'`가 `1-3`을 출력하는지 본다.
- **Task 종류:** 구현하는 Task
- **목표:** `notebooks/16_tail_event_features.ipynb`가 있다. 첫 셀은 아래 "계획의 등록 글"을 글자 그대로 옮긴 markdown 셀이고 그 셀만 담은 커밋이 가장 먼저다. 그 뒤에 자료, 사건, 채점 함수, 탐색, 가설과 후보 고르기, 결과 저장, 합성 확인이 있고, 탐색 구간(2012–2019)의 결과가 노트북 출력과 `notebooks/results/tail_event_features.json`에 있다. 리허설 구간은 이 Task에서 열지 않는다(`open_period`를 부르는 코드를 넣지 않는다).
- **맡은 완료 기준 / 수락 기준 / 검증 명령 / 수정 가능한 파일:** 아래 "계획의 Task 원문"에 글자 그대로 있다.
- **작업 순서:**
  1. 첫 셀 하나만 있는 노트북을 만들어 커밋한다. 첫 셀의 글은 손으로 옮기지 말고 `docs/orca-dev/runs/04-tail-event-features/plan.md`의 `<!-- 등록 시작 -->` 다음 줄부터 `<!-- 등록 끝 -->` 앞 줄까지를 스크립트로 읽어 넣는다(이 지시서의 "계획의 등록 글" 블록과 같은 글이다). 커밋 전에 첫 셀의 글과 그 구간이 글자 그대로 같은지 스크립트로 비교해 출력을 결정 기록에 적는다.
  2. 함수들과 `synthetic_run`을 쓰고, 합성 확인이 지나는 것을 본 뒤에 실제 자료의 탐색을 실행한다.
  3. 결과를 본 뒤에는 첫 셀, 기준값, 판정 규칙을 고치지 않는다. 규칙에 빈 곳이 보이면 고치지 말고 조율 담당에게 묻는다.
- **지켜야 할 것:**
  - **자료 범위.** 원자료는 읽은 직후 소스마다 관측일(`date`)이 2019-12-31 이하인 행만 남기고, 그 사본으로만 `build(sources, horizons=(5, 20, 60))`를 부른다. 그다음 `data = frame.join(tail_features(frame))`. 2020년 이후의 자료는 이 Task에서 읽지 않는다.
  - **함수 밖 코드 금지(완료 기준 7).** `assert`, `save_result` 호출, `open_period` 호출은 함수 본문 안에만 둔다. 셀의 최상위에는 `assert`, `if`, `for`, `while`, `try`를 두지 않는다(그림과 표의 반복문도 함수 안에 둔다). 셀에는 import, 상수 대입, 함수 정의, 함수 호출, `print`/`display`만 남긴다. `assert`가 있는 함수와 저장을 부르는 함수는 모두 `synthetic_run`에서 닿아야 한다. `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/16_tail_event_features.ipynb`가 `OK`여야 한다. Run 2와 Run 3의 PR 리뷰가 둘 다 "합성 확인이 닿지 않는 셀의 코드"로 병합을 보류했다.
  - **계산 경로는 하나.** 실제 자료와 합성 입력이 같은 함수(`score`, 탐색 함수, 가설, 후보 고르기, 저장 함수)를 지난다. 합성 확인용으로 판정 로직을 다시 쓰지 않는다.
  - **기존 함수를 그대로 쓴다.** `binary_verdict`, `call_verdict`, `count_events`, `explore_folds`, `walk_forward`, `BundlePairModel`, `coffee.evaluate.block_bootstrap_mean_diff`. `coffee/` 아래의 파일은 고치지 않는다. 필요한 것이 없으면 묻는다.
  - **후보 수.** 후보 12개, 판정 A 12개, 판정 E 30칸. 설정은 `LogisticModel` `{"C": 0.1}`, `LightGBMClassifier` `{}`(기본값)이고 바꿔 보지 않는다. 사건의 기준값(3, 0.95, 0.05, 20, 62)과 사건 수의 기준(10)은 노트북의 한 곳에 상수로 둔다.
  - **수치는 계산 결과에서 출력한다.** 통과 수, 가설 판정, 고른 후보를 markdown 셀에 손으로 적지 않는다.
  - 20열이 넘는 표는 `pd.option_context("display.max_columns", None)`으로 열을 생략하지 않고 보인다(pandas의 기본값은 20열에서 자른다).
  - `notebooks/period_openings.jsonl`을 지우거나 옮기거나 고치지 않는다. 노트북 13·14·15를 실행하지 않는다(14·15는 기록이 없으면 리허설을 다시 연다). 노트북 15와 그 결과 파일을 고치지 않는다.
  - 새 의존성, 억제 주석을 넣지 않는다. 주석·표·그림의 글은 한국어로 쓴다.
- **알아둘 것:**
  - 선행 Task가 만든 것: `coffee.features.TAIL_FEATURES`, `coffee.features.tail_features(frame)`(커밋 `5eb6fb2`), `coffee.validation.count_events(positions, gap)`(`b6f0a96`), `coffee.models.BundlePairModel(features, extra, base, params=None)`(`f96623a`). `predict`는 열 `p_base`, `p_tail`을 돌려주고 `walk_forward`는 그 열들을 평가 표에 싣는다(평가 표의 다른 열: `y`(= `z_h`), `year`, `train_up_rate`. 인덱스는 기준일).
  - 참고할 모양: `notebooks/15_three_class_selective.ipynb`(자료 읽기, `BASIC`을 만드는 법, `use`로 쓴 행의 날짜를 모으는 법, 표와 그림). 다만 노트북 15는 `assert`와 저장이 셀의 최상위에 있다. 그 점은 따라 하지 않는다.
  - 기본 묶음: `common.load_result("feature_stationarity")["피처"]`에서 처리가 "유지" 또는 "그대로 둠"이고 `coffee.features.CANDIDATE_FEATURES`에 없는 이름. 45개다.
  - `binary_verdict(up, prob_up, base_rate, block)`의 `base_rate`는 평가 표의 `train_up_rate`다. 평가 행이 0개인 배열을 넣으면 판정 불가를 돌려주지만 `np.mean`이 "Mean of empty slice" 경고를 낸다(기존 동작).
  - `call_verdict(label, call, block)`: `label`은 −1/0/1, `call`은 1(상승)/−1(하락)/0(예측을 내지 않음).
  - `block_bootstrap_mean_diff(loss_a, loss_b, block)`는 `{"diff", "low", "high"}`를 돌려준다. 빈 배열은 넣지 않는다(평가 행 0개면 계산하지 않고 값 없음).
  - 사건이 켜진 평가 행의 "거래일 축 위치"는 `data.index.get_indexer(평가 표의 인덱스)`로 얻는다.
  - 타깃을 보지 않고 미리 센 켜진 날 수(2012–2019의 모든 거래일): E1 225, E3 139, E4 433, E5 173, E6 425. 평가 행에서는 목표일이 2019-12-31을 넘는 끝의 행이 빠져 조금 적다. 맞추려고 고치지 않는다.
  - 노트북 실행은 저장소 루트에서 `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/16_tail_event_features.ipynb`(노트북의 폴더가 작업 폴더가 되어 `import common`이 된다). `--ExecutePreprocessor.cwd` 옵션은 nbconvert에 없다. 사본을 다른 폴더에서 실행해야 하면 `nbclient.NotebookClient(nb, timeout=None, resources={"metadata": {"path": "notebooks"}}).execute()`를 쓴다. 사본이 저장 셀을 지나면 결과 JSON을 덮어쓰므로 사본을 실행한 뒤에는 노트북 전체를 다시 실행한다.
  - `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다. `data/sources/`는 이 워크트리에 복사돼 있다.
- **분야 문서:** 없음
- **결정 기록:** docs/orca-dev/runs/04-tail-event-features/decisions/1-3.md

<!-- 계획의 절: ### 경계와 인터페이스 -->
<!-- 계획의 절: ### 데이터 흐름 -->
<!-- 계획의 등록 글 -->
