PASS

**모드와 대상** — Hard code 재확인. Run `02-horizon-direction-ic` 루프 3, Worker 2의 Task 3-1·3-2. 전체 범위는 `6f48ff6..725a0f8`, 재확인 범위는 `c5951ee..725a0f8`다. 이전 차단 3건을 모두 해결했고 새 차단 지적은 없다.

**실행한 명령과 결과**

- `git archive 725a0f8`로 펼친 `/private/tmp/coffee-run2-recheck.GWVInt/tree`에서 `PY -m pytest`를 실행했다. 197개 수집, 180 passed, 17 skipped, 종료 코드 0이었다. `PY`는 `$HOME/.virtualenvs/coffee-price-prediction/bin/python`이다.
- 사본의 `notebooks/`에서 `PY -m jupyter nbconvert --to notebook --execute --output-dir /private/tmp/coffee-run2-recheck.GWVInt/output 13_ic_by_horizon.ipynb 14_direction_by_horizon.ipynb`를 실행했다. 코드 셀 8개와 14개가 각각 오류 없이 실행됐고 종료 코드는 0이었다. `wc -l period_openings.jsonl`은 전후 모두 1이었다. 기록된 후보는 탐색 결과와 같은 LightGBMClassifier·기본 묶음·5거래일이었다. 기록 처리 셀을 `PY /private/tmp/coffee-run2-review.7gZUr3/probe_read_only.py`로 따로 실행했을 때도 출력은 `open_period calls = 0`이었다.
- `PY /private/tmp/coffee-run2-recheck.GWVInt/verify_artifacts.py /private/tmp/coffee-run2-recheck.GWVInt`로 완료 기준 3·5·6·7·8을 대조했다. 두 노트북의 등록 셀은 계획 원문과 일치했고 등록 커밋 `81302b1`·`d2f4201`은 결과 커밋보다 앞섰다. 노트북 14는 요구 지표를 모두 포함한 판정 표 24행을 출력했다. 시험한 후보 24개, 통과 0개, D1·D2 기각, 다음 Run으로 넘길 주기 없음이 `2cc8964`와 같았다. 판정 표·D1·D2·결론·리허설 후보 출력과 `binary_verdict` 호출 인자도 같았다. 두 결과 JSON, 개봉 기록, `docs/images/14_direction_auc_by_horizon.png`는 `2cc8964`, `725a0f8`, 재실행 사본에서 바이트 단위로 일치했다.
- 노트북 13·14의 탐색 입력 관측일 최댓값은 2019-12-31이었다. 사용한 기준일·목표일 최댓값은 2019-12-23·2019-12-31, 평가 기준일 최솟값은 2012-01-03이었다. 리허설 입력 관측일 최댓값은 2021-12-31이며, 기존 기록에는 이 Run의 `rehearsal` 한 줄만 있고 `sealed`는 0줄이었다.
- 완료 기준 9·10의 `git diff --stat main -- …` 두 명령은 출력 없이 종료 코드 0이었다. 운영 파일 3개의 import 확인 `grep`은 일치 없이 종료 코드 1이었다. `git diff --stat 1b91f0a..c5951ee`와 `git diff --name-only 1b91f0a..725a0f8 -- . ':(exclude)docs/orca-dev'`를 확인했다. Run 문서 밖에서 바뀐 파일은 노트북 14뿐이어서 나머지 완료 기준은 루프 2 재확인 결과를 유지한다.

**동작**

1. `notebooks/14_direction_by_horizon.ipynb:96`에서 원자료를 2019-12-31 이하로 자르고 `build`에 넘긴다.
2. `notebooks/14_direction_by_horizon.ipynb:111`의 `use`는 빈 fold에서 돌아오고, 행이 있는 fold의 기준일·목표일 최댓값을 모은다.
3. `notebooks/14_direction_by_horizon.ipynb:791`의 `explore`는 `explore_folds → use → walk_forward → binary_verdict` 순서로 후보를 판정한다. `:809`에서 빈 D2 쌍은 행 수 0과 NaN 세 값으로 남기고 넘어간다.
4. `notebooks/14_direction_by_horizon.ipynb:877`의 `conclude`가 후보와 주기 결론을 고르고, `:1129`의 `hypotheses`가 D1·D2를 판정한다.
5. `notebooks/14_direction_by_horizon.ipynb:1257`에서 결과 dict를 만들고, `:1277`에서 날짜 하한·상한을 검사한다. `:1430` 이후 합성 셀도 같은 함수들을 호출한다.
6. `notebooks/14_direction_by_horizon.ipynb:1697`에서 개봉 기록을 찾아 기존 판정을 읽고, `:2057`에서 리허설 결과와 종합 판정을 JSON에 저장한다.

**차단 지적** — 없음.

**사소한 지적** — 없음.

**영향 범위** — 사본의 `tree/`에서 `PYTHONPATH="$PWD" PY ../probe_run2_recheck.py`로 노트북 함수와 합성 셀을 추출해 실행했다. 기본 묶음만 평가 가능한 경우 탐색이 끝났고, 확장 후보 4개는 평가 행 0, `undetermined=True`, `passed=False`였다. 빈 D2 쌍은 개선 건수 0으로 집계됐다. 전원 판정 불가일 때는 등록 순서대로 5거래일·LogisticModel·기본 묶음을 골랐다. `use`의 빈 fold 조건을 뒤집자 `ValueError: need at least one array to concatenate`가 났다. 합성 셀 실행 전후 `verdicts`·`d2`·`USED`와 원래 bootstrap 함수, JSON 파일, 개봉 기록이 유지됐다. 리허설 절 이후의 셀 소스도 `2cc8964`와 일치했다.

**이전 지적의 해결 여부**

1. **해결.** 같은 변이 스크립트에서 빈 D2 분기를 끄자 `AssertionError: 빈 D2 쌍에서 block_bootstrap_mean_diff를 불렀다`가 났다. 빈 쌍의 `diff`·`low`·`high`를 각각 숫자로 바꾸자 세 경우 모두 합성 셀의 NaN 검사가 `AssertionError`를 냈다. 원본 셀은 통과했다.
2. **해결.** 같은 스크립트에서 `if used["기준일"]`을 뒤집자 `ValueError: max() iterable argument is empty`가 났다. 하한 검사를 전체 최솟값 비교로 되돌리자 전원 빈 입력에서 `AssertionError`가 났다. 원본 `check_dates`는 혼합 입력과 전원 빈 입력에서 통과했고, 하한 이전의 평가 기준일과 상한 이후의 기준일·목표일을 넣었을 때 각각 `AssertionError`를 냈다.
3. **해결.** `verify_artifacts.py`로 `spec.md`의 기준 5·8을 `briefs/3-1-worker.md`·`briefs/3-2-worker.md`와 대조했다. 네 쌍 모두 번호부터 검증 문구까지 바이트 단위로 일치했다.

**확인 못 한 것** — `COFFEE_TEST_DATABASE_URL` 미설정으로 DB 테스트 17개가 건너뛰어졌다. Jupyter의 커널 종료 중 하위 프로세스 열거는 샌드박스에서 `PermissionError`가 났다. 두 노트북의 셀 실행과 출력 저장, nbconvert 종료 코드 0을 확인했다.

**참고** — 1단계 PASS를 기록한 뒤 `decisions/3-1.md`와 `decisions/3-2.md`를 읽었다. 워크트리 HEAD는 시작과 종료에 `781eb72`였고 `git status --porcelain=v1 --untracked-files=all` 출력은 전후 모두 비어 있었다.