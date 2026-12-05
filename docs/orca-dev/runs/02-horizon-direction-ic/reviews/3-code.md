FAIL

**모드와 대상** — Hard code, Run `02-horizon-direction-ic` 루프 3의 Task 3-1. 비교 범위는 `6f48ff6..c5951ee`다. PR #21의 빈 fold 중단은 해결됐다. 합성 검증의 누락 두 건과 지시서의 완료 기준 누락 한 건이 남았다.

**실행한 명령과 결과**

- `git archive c5951ee`로 만든 저장소 밖 사본에서 `PY -m pytest`를 실행했다. 197개 수집, 180 passed, 17 skipped, 종료 코드 0이었다. `PY`는 `$HOME/.virtualenvs/coffee-price-prediction/bin/python`이다.
- 같은 사본의 `notebooks/`에서 `PY -m jupyter nbconvert --to notebook --execute --output-dir /private/tmp/coffee-run2-review.7gZUr3/output 13_ic_by_horizon.ipynb 14_direction_by_horizon.ipynb`를 실행했다. 8개·14개 코드 셀이 각각 오류 없이 실행됐고 종료 코드는 0이었다. `wc -l period_openings.jsonl`은 1 → 1이었다.
- `PY /private/tmp/coffee-run2-review.7gZUr3/verify_artifacts.py /private/tmp/coffee-run2-review.7gZUr3`로 확인했다. 첫 셀은 계획 원문과 일치했고 첫 셀만 담은 커밋 `81302b1`·`d2f4201`은 결과 커밋보다 앞섰다. 노트북 14의 판정 표·D1·D2·주기 결론·리허설 후보 출력과 `binary_verdict` 호출 인자는 `2cc8964`와 같았다. 결과 JSON 두 개, 개봉 로그, `14_direction_auc_by_horizon.png`는 `2cc8964`, `c5951ee`, 재실행 사본에서 모두 바이트 단위로 같았다. 노트북 14 탐색의 입력 관측일 최댓값은 2019-12-31, 사용한 기준일·목표일 최댓값은 2019-12-23·2019-12-31, 평가 기준일 최솟값은 2012-01-03이었다.
- `git diff --stat 1b91f0a..c5951ee`에서 Run 문서 외에 바뀐 파일은 노트북 14뿐이었다. 기준 9·10의 두 `git diff --stat main -- …`는 출력 없이 종료 코드 0, 운영 파일 3개의 `grep`은 일치 없이 종료 코드 1이었다. 시작과 종료의 HEAD는 `94f81fc4b644dfe5815a51e132b228db024895be`였고 `git status --porcelain=v1 --untracked-files=all` 출력은 비어 있었다.

**동작**

1. `notebooks/14_direction_by_horizon.ipynb:96`에서 원자료를 2019-12-31 이하로 자른 뒤 `build`에 넘긴다.
2. `notebooks/14_direction_by_horizon.ipynb:791`에서 후보별로 `explore_folds → use → walk_forward → binary_verdict`를 호출한다. `use`는 학습·평가일의 최댓값을 모으고 빈 fold에서는 건너뛴다.
3. `notebooks/14_direction_by_horizon.ipynb:808`에서 확장 묶음의 fold로 기본 묶음도 평가해 D2 손실을 비교한다. 빈 확장 표는 비교 없이 행 수 0과 NaN 세 값으로 기록한다.
4. `notebooks/14_direction_by_horizon.ipynb:877`, `:1129`에서 등록한 순서로 후보를 고르고 D1·D2를 판정한다.
5. `notebooks/14_direction_by_horizon.ipynb:1257`에서 방향 JSON에 넣을 dict를 만든다. `:1277`에서 사용한 날짜를 검사하고 `:1415`에서 합성 자료를 같은 탐색·판정·후보 선택·직렬화 함수에 넣는다.
6. `notebooks/14_direction_by_horizon.ipynb:1662`에서 기존 개봉 기록의 후보와 설정을 확인하고 기록된 판정을 읽는다. `:2016`에서 리허설과 종합 결과를 방향 JSON에 저장한다.

**차단 지적**

1. **Worker 2 — 합성 셀이 빈 D2의 bootstrap 호출과 `diff`·`low` 회귀를 놓친다.** 지시서 `3-1-worker.md:146`은 “`block_bootstrap_mean_diff`를 부르지 않고 그 쌍을 행 수 0, `diff`·`low`·`high` NaN으로 남긴다”고 요구한다. 임시 사본의 `tree/`에서 `PYTHONPATH="$PWD" PY ../probe_run2.py ../old14.ipynb`를 실행했다. `:809`의 `if len(ext) == 0`을 `if False`로 바꾼 경우와 빈 쌍의 `diff=1.0`, `low=-1.0`을 넣은 경우 모두 합성 셀이 `PASS`였다. 호출을 감시한 첫 번째 변이는 `AssertionError: bootstrap received empty losses`를 냈다. 수락 조건을 위반한 두 변이에서 원래 합성 셀이 실패해야 한다. **원인 — Worker 판단.** 결정 기록은 “확장 묶음만 fold가 빈다(빈 D2도 같이 확인)”라고 적었지만, 합성 셀은 빈 쌍의 행 수와 `high`만 검사한다.

2. **Worker 2 — 합성 셀이 변경된 날짜 검사를 실행하지 않는다.** 지시서 `3-1-worker.md:147`은 평가 행이 있는 후보에만 하한을 검사하고 `USED`가 비었을 때 상한 검사를 건너뛰라고 요구한다. 같은 명령에서 `:1279`의 `if USED["기준일"]`을 뒤집어도 합성 셀은 `PASS`였다. 뒤집은 날짜 검사 코드를 전원 빈 결과에 직접 실행하면 `ValueError: max() iterable argument is empty`로 중단됐다. 평가일 하한을 기존의 전체 최솟값 비교로 되돌려도 전원 빈 결과에서 `AssertionError`가 발생했다. 두 변이에서 합성 셀이 실패해야 한다. 현재 날짜 검사는 합성 빈 표와 혼합 표에서 통과했고, 범위 밖 기준일·목표일을 주입한 검사에서는 실패했다. **원인 — Worker 판단.** 결정 기록은 “모두 빈 경우 빈 Series의 `all()`은 True”라고 설명한다. 합성 셀이 호출하는 `direction_result`는 dict를 반환하고 날짜 검사는 그 함수 밖에 있다.

3. **지시서 — 완료 기준 5의 지표와 검증 문구가 빠졌다.** `spec.md:45`는 “계획과 지시서는 이 문장을 글자 그대로 옮긴다”고 명시한다. `spec.md:51`의 “(AUC, AUC 5% 분위, macro-F1과 세 기준선, Brier와 기준선, 통과 여부)”와 “시험한 후보의 수(24)와 통과한 수가 적혀 있다”가 `briefs/3-1-worker.md:141`에서는 “`binary_verdict` 결과와 평가 행 수가 표로 있다”와 “(…)”로 축약됐고 “(확인: 노트북 실행 결과, JSON, `grep binary_verdict`)”도 빠졌다. **원인 — 지시서.** 루프 계획은 전체 지시를 지시서에 위임했고, 지시서의 해당 줄이 명세 원문보다 짧다. 실제 판정 표와 출력에서는 해당 지표와 후보 수를 확인했다.

**사소한 지적** — 없음.

**영향 범위** — 실제 `walk_forward`의 빈 표를 `binary_verdict`에 그대로 넘겨 평가 행 0, `undetermined=True`, `passed=False`가 되는 것을 확인했다. 이전 `use([], 5)`는 `ValueError: need at least one array to concatenate`를 냈고, 같은 빈 조건을 새 코드에 넣으면 기본 묶음이 계속 평가되고 빈 D2는 개선 쌍으로 세지 않았다. 전원 빈 경우 5거래일·LogisticModel·기본 묶음을 골랐다. 합성 셀 실행 전후 `verdicts`·`d2`·`USED`가 유지됐다. 실제 자료에서 고른 LightGBMClassifier·기본 묶음·5거래일은 기록과 일치했다. 사본의 `notebooks/`에서 `PY ../../probe_read_only.py`를 실행해 기존 개봉 기록을 읽는 동안 `open_period` 호출 0회를 확인했다.

**확인 못 한 것** — DB 테스트 17개는 연결 설정 없이 건너뛰었다. Jupyter 종료 시 커널의 하위 프로세스 열거는 샌드박스 권한에 막혔다. 셀 실행, 출력 파일, 종료 코드 및 개봉 기록 보존은 확인했다.

**참고** — 1단계 판정 뒤 `decisions/3-1.md`를 읽어 원인을 대조했다.