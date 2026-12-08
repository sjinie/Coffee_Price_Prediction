- **수준:** Hard (사용자 지시로 테스트 전용 Task를 두지 않는다. 이 Task의 "테스트"는 노트북의 합성 확인 `synthetic_run`이다)
- **커밋:** 가능
- **Run:** 04-tail-event-features
- **Task:** 2-1 리허설 개봉 (커밋 메시지에는 `Task: 2-1`)
- **커밋 메시지 형식:** 제목은 Conventional Commits(`feat(notebooks): …`)로 쓴다. `Run:`과 `Task:` 줄은 `Co-Authored-By` 줄과 **같은 마지막 단락**에 둔다(사이에 빈 줄을 넣지 않는다). 빈 줄이 끼면 git의 trailer 조회에 `Task:`가 잡히지 않는다. 예:

  ```text
  feat(notebooks): 노트북 16에 리허설 함수와 개봉 전 합성 확인을 더한다

  (왜 이렇게 했는지 한두 줄)

  Run: 04-tail-event-features
  Task: 2-1
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```

  커밋한 뒤 `git log -1 --format='%(trailers:key=Task,valueonly)'`가 `2-1`을 출력하는지 본다.
- **Task 종류:** 구현하는 Task. **되돌릴 수 없는 호출이 하나 있다**: 리허설 구간의 `open_period`는 이 Run의 이름으로 한 번만 열리고 기록이 남는다.
- **목표:** 노트북 16에 리허설 절이 있고, 리허설 구간(2020–2021)을 Run `04-tail-event-features`의 이름으로 정확히 한 번 열었다. 리허설 함수들은 합성 확인이 임시 기록 경로로 실제 `open_period`를 불러 먼저 확인한다. 결과는 노트북 출력과 `notebooks/results/tail_event_features.json`의 `"리허설"` 키에 있다.
- **맡은 완료 기준 / 수락 기준 / 검증 명령 / 지켜야 할 것 / 수정 가능한 파일:** 아래 "계획의 Task 원문"에 글자 그대로 있다. 검증 명령은 적힌 순서대로 한다.
- **작업 순서:**
  1. 리허설 함수들(리허설 쌍과 설정을 만드는 함수, `check_rehearsal_train`, `open_rehearsal`, `rehearsal_result`, 리허설 결과를 저장하는 함수)을 **합성 확인 셀(지금의 2절)보다 앞**에 둔다(1절의 함수 셀 뒤에 새 셀). `synthetic_run`에 (e)의 나머지와 (f)를 더한다. 계약은 아래 "노트북 16의 함수 계약"이다.
  2. 노트북 끝에 리허설 절을 더한다: 리허설용 자료 만들기, 개봉(함수 호출 한 줄), 결과 출력, 저장(함수 호출).
  3. 여기까지 쓰고 **개봉 전 사본 실행**(검증 명령 2)과 `nb_check.py`(검증 명령 1)가 지나면 그 상태를 커밋한다(노트북의 출력은 아직 개봉 전의 것).
  4. 검증 명령 3–7을 순서대로 한다. 개봉은 검증 명령 4의 실행에서 한 번 일어난다.
  5. 개봉 뒤의 노트북, 결과 JSON, 기록 파일, 그림을 커밋한다.
- **지켜야 할 것(계획의 것에 더해):**
  - **탐색의 계산과 첫 셀은 바꾸지 않는다.** 첫 셀(등록 글), `score`, `explore`, `hypotheses`, `conclude`, 사건의 기준값을 고치지 않는다. 고친 뒤에도 결과 JSON의 탐색 부분(`"리허설"` 키를 뺀 나머지)이 지금과 같아야 한다. 지금 파일의 `shasum`은 `b1935d6d659a2263bf12940f548a495c779ff056`이다. 개봉 전 사본 실행이 다시 쓴 JSON이 이 해시와 같은지 본다.
  - **리허설 쌍.** `conclude(cands)`가 고른 쌍 하나다(지금 결과로는 `LogisticModel`·20거래일, "통과하지 못한 최선 후보"). 손으로 적지 않고 함수가 `conclude`의 결과와 `PARAMS`, `BASIC`, `TAIL_FEATURES`에서 만든다. `open_period`에 넘기는 것: `period="rehearsal"`, `run="04-tail-event-features"`, `candidate`(사람이 읽는 이름. 예: `"LogisticModel · 기본+극단치 묶음(쌍) · 20거래일"`), `reason`(탐색에서 고른 이유. 첫 셀의 표기 그대로), `data`(리허설용 자료), `features=BASIC + TAIL_FEATURES`, `target=f"z_{h}"`, `target_date=f"target_date_{h}"`, `model_class=BundlePairModel`, `config={"features": BASIC, "extra": TAIL_FEATURES, "base": 모델 이름, "params": PARAMS[모델 이름]}`, `score=lambda table: score(table, 리허설용 자료, h)`(탐색과 같은 `score`), `log_path=기록 경로`.
  - **리허설용 자료.** 원자료를 다시 읽은 직후 소스마다 관측일이 2021-12-31 이하인 행만 남긴 사본으로 `build(…, horizons=H)`를 부르고 `tail_features`를 붙인다. 탐색용 `sources`·`data`는 그대로 둔다. 개봉 전에는 이 자료의 2020년 이후 타깃(`y_*`, `z_*`)을 출력하거나 통계 내지 않는다(행 수와 열 수만 출력한다). `check_rehearsal_train`은 목표일이 2019-12-31 이하인 행만 읽는다.
  - **기록을 읽는 법.** `open_rehearsal`은 기록 파일을 직접 읽어 이 Run의 리허설 줄이 있는지 본다(JSON Lines, 한 줄에 `opened_at, period, run, candidate, reason, model, config, result, error`). 줄이 있으면 열지 않고 그 줄을 돌려준다. 그래서 노트북을 다시 실행해도 줄이 늘지 않고 결과가 같다. 결과와 개봉 시각은 늘 기록에서 읽는다.
  - **결과 문장.** 첫 셀의 표(탐색 구간 × 리허설 구간)에서 기본 + 극단치 묶음 후보의 판정 A로 고른다(판정 불가는 탈락). 오류 줄이면 "리허설 결과가 없다"와 오류 이름. 문장을 고르는 함수도 `synthetic_run`이 네 경우와 오류의 경우로 부른다.
  - **저장.** 리허설 저장 함수는 6절이 저장한 결과에 `"리허설"` 키를 더해 다시 저장한다(읽는 함수와 저장할 함수를 인자로 받는다. 실제 실행은 `common.load_result`·`common.save_result`). `"리허설"`에 넣는 것: 쌍(모델, 주기, 고른 이유, 이름), 개봉 시각(기록의 `opened_at`), 입력 관측일 최댓값, 오류, 평가 행 수와 평가 기준일·목표일의 범위, 두 묶음의 판정 A, 묶음 비교(모든 평가 행), 사건별 수치(결론에 쓰지 않는다는 표시와 함께), 탐색과 리허설의 판정 A 통과 여부, 문장, 그리고 "앞서 이 구간을 연 Run"(기록에서 읽은 Run 2와 Run 3의 Run·후보·개봉 시각). 첫 셀의 "리허설 구간은 세 번째 보는 구간이다" 문단의 뜻(독립 검증이 아니라 확인)을 결과 출력에도 한 줄로 적는다.
  - **함수 밖 코드 금지(완료 기준 7).** 리허설 절에도 셀의 최상위에 `assert`, `if`, `for`, `while`, `try`를 두지 않는다. "기록에 줄이 없을 때만 연다"는 분기는 `open_rehearsal` 안에 있다. `nb_check.py`가 `OK`여야 한다.
  - **`synthetic_run`의 (e)(f).** 임시 폴더(`tempfile.TemporaryDirectory`)의 기록 파일을 `open_rehearsal`의 기록 경로로 넘겨 실제 `open_period`를 부른다. `coffee.validation.OPENINGS`(실제 기록)는 합성 확인에서 쓰지 않는다. (e)는 fold가 없는 자료로 정상 줄 하나, (f)는 예외를 내는 채점 함수로 오류 줄 하나, 다시 불러도 줄 수가 그대로임을 `assert`한다. 줄 수를 `assert`하므로 `open_period`를 실제로 부르지 않으면 실패한다.
  - 새 의존성, 억제 주석을 넣지 않는다. 주석·표·그림의 글은 한국어로 쓴다. `coffee/` 아래의 파일은 고치지 않는다.
- **알아둘 것:**
  - 지금의 노트북(커밋 `e06ab96`): 셀 2는 자료와 `event_flags`·`use`, 셀 4는 `score(table, frame, h)`, `check_folds(folds, y)`, `explore(frame, basic, extra, used)`, `hypotheses(cands, cells, pairs)`, `conclude(cands)`, `counts`, `save_explore(cands, cells, pairs, years, used, save)`, `draw(cands, pairs, save)`, 셀 6은 합성 확인(`event_table`, `fold_free_data`, `check_score_cases`, `check_order`, `synthetic_run`)과 `synthetic_run()` 호출, 셀 8–18은 탐색의 실행·표·가설·그림·저장이다. `PARAMS`, `BASE`, `TAIL`, `PROB`은 셀 4의 상수다.
  - 탐색의 결과(JSON에서 읽은 값): 판정 A 통과 0/12, 판정 E 통과 0/30(사건 수 10 이상 10칸), X0–X3 모두 기각, 리허설에 올릴 쌍은 `LogisticModel`·20거래일("통과하지 못한 최선 후보").
  - 개봉 기록 `notebooks/period_openings.jsonl`에는 지금 두 줄이 있다(Run `02-horizon-direction-ic`, `03-three-class-selective`). `shasum`은 `fd983607e1da…`로 `main`과 같다.
  - `open_period`는 채점이 예외로 끝나면 오류 줄을 쓰고 예외를 다시 올린다. `KeyboardInterrupt` 같은 `BaseException`도 줄을 남긴다. `open_rehearsal`이 잡는 것은 `Exception`뿐이다.
  - 참고할 모양: `notebooks/15_three_class_selective.ipynb`의 7절(리허설용 자료, 기록 읽기, 문장 고르기). 다만 그 노트북은 `assert`·분기·저장이 셀의 최상위에 있고 예외를 잡지 않는다. 그 점은 따라 하지 않는다.
  - `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다. `data/sources/`는 이 워크트리에 복사돼 있다.
  - 노트북 13·14·15를 실행하지 않는다(14·15는 자기 Run의 줄이 없으면 리허설을 연다).
- **분야 문서:** 없음
- **결정 기록:** docs/orca-dev/runs/04-tail-event-features/decisions/2-1.md

<!-- 계획의 절: #### 노트북 16의 함수 계약 -->
<!-- 계획의 절: ### 데이터 흐름 -->
<!-- 계획의 등록 글 -->
