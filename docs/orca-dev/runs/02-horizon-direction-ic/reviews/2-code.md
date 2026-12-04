FAIL

**모드와 대상** — Hard code, Run 2의 마지막 루프. Task 2-1(Worker 2), Task 2-2(Documenter). 기준 `61ab038`, 끝 `b18f5e7`.

**실행한 명령과 결과**

- 끝 커밋을 `git archive b18f5e7`로 저장소 밖에 펼쳐 `PY -m pytest`를 실행했다. 197개 수집, 180 passed, 17 skipped, 종료 코드 0. `build`의 기본 출력과 사용자 지정 주기, IC 함수의 합성 입력 계약을 검증했다(기준 1·2·10).
- 같은 사본의 `notebooks/`에서 `PY -m jupyter nbconvert --to notebook --execute --output-dir <임시 폴더> 13_ic_by_horizon.ipynb 14_direction_by_horizon.ipynb`를 실행했다. 종료 코드 0, 코드 셀 8개와 12개가 각각 실행됐고 셀 오류는 0개였다. `wc -l period_openings.jsonl`은 전후 모두 1이었다. `cmp`는 개봉 기록과 결과 JSON 두 파일이 각각 커밋본과 바이트 단위로 같음을 확인했다(기준 7·8의 커밋 자료 경로).
- `git show` 결과를 Python으로 대조했다. 두 노트북의 등록 본문은 계획과 일치하고, `git merge-base --is-ancestor`로 등록 커밋 두 개가 각각 결과 커밋보다 앞선 것을 확인했다. `fe656ae`와 비교한 노트북 14의 기존 셀 13개는 소스와 출력이 같았고 JSON의 기존 키와 값도 전부 같았다. IC 표에는 50×6개 결과와 우연 기대 15쌍이 있었고, 방향 표에는 후보 24개와 판정·기준선·행 수가 있었다. 재실행 출력에서 두 탐색 입력의 관측일 최댓값과 목표일 최댓값은 2019-12-31, 기준일 최댓값은 2019-12-23이었다(기준 3–6).
- 기준 9·10의 `git diff --stat main -- …` 두 명령은 출력이 없었고 운영 파일 3개의 import 검사 `grep`은 일치 없이 종료 코드 1이었다. `git grep -n binary_verdict b18f5e7 -- notebooks/14_direction_by_horizon.ipynb`는 탐색과 리허설에서 각각 798행과 1322행의 호출을 찾았다.
- 결과 파일과 개발 기록 37–39번, 구조 문서의 연구 경로 절을 대조했다. I1 기각·I2 지지(1/18), D1 기각(0/24)·D2 기각(1/12), 선택한 다음 주기가 없다는 결론, 개봉 기록의 후보·판정·수치가 일치했다. 사용자 결정과 리뷰 지적의 귀속은 계획의 “구현 중 정한 것”과 기존 리뷰 보고서에 맞았다. 구조 문서에 `horizons`, IC 함수, 노트북 13·14가 있다(기준 11).

**동작**

1. 노트북 14는 소스별로 2019-12-31까지 자른 뒤 `build`하고 노트북 12의 피처 방침으로 기본·확장 묶음을 만든다. `notebooks/14_direction_by_horizon.ipynb:96`.
2. 후보별 탐색 fold의 예측을 `binary_verdict(block=h)`로 판정한다. `conclude`가 등록된 순서로 후보를 고르고, 기존 결과 셀이 탐색 JSON과 자료 범위 검사를 맡는다. `notebooks/14_direction_by_horizon.ipynb:798`, `:864`, `:1236`.
3. 리허설 절은 원자료를 따로 읽어 2021-12-31까지 자르고 `build`한다. 후보의 모델·피처·주기는 탐색 결론에서 가져온다. `notebooks/14_direction_by_horizon.ipynb:1304`.
4. 개봉 셀 앞에서 선택 후보의 탐색 예측으로 `score`를 실행한다. `score`는 같은 판정 함수에 `block=h`를 넘기고 날짜와 행 수를 더한다. `notebooks/14_direction_by_horizon.ipynb:1320`, `:1369`.
5. 개봉 셀은 Run의 기록을 찾아 결과를 읽거나, 기록이 없을 때 `open_period`에 채점 함수를 넘긴다. `open_period`는 잠금을 잡고 평가·채점을 실행해 한 줄을 기록한다. `notebooks/14_direction_by_horizon.ipynb:1411`, `coffee/validation.py:114`, `:138`.
6. 탐색과 리허설의 통과 여부로 등록 문장을 고른 뒤, IC의 I1·소스별 판정과 방향의 D2 판정을 표에 옮기고 JSON에 저장한다. `notebooks/14_direction_by_horizon.ipynb:1558`, `:1712`, `:1755`.

**차단 지적**

1. **Worker 2 — 탐색 후보가 모두 판정 불가이고 선택 후보의 AUC가 없으면 개봉 전 셀이 중단된다.** 명세 Q4(`spec.md:83`)는 “24개가 모두 판정 불가여도 계획의 ‘후보의 순서’로 하나를 골라 연다”고 정한다. `conclude`는 이 경우 5거래일·`LogisticModel`·기본 묶음을 고른다. 실제 `binary_verdict`가 한 클래스만 있는 평가 표에 돌려준 `auc=nan`을 `score`가 `None`으로 바꾸고, 예행연습의 `np.isclose`가 그 값을 받으면 실패한다. `notebooks/14_direction_by_horizon.ipynb:1324`, `:1374`.
   - **증명.** 임시 사본에서 `PY /private/tmp/coffee-run2-review.WlVQru/probe.py`를 실행했다. 판정 불가 후보 24개와 2019년 합성 평가 행 40개를 넣자 `dry AUC: actual verdict = nan ; after score serialization = None`과 `dry before opening: TypeError unsupported operand type(s) for -: 'NoneType' and 'float'`가 나왔다. 기대한 동작은 같은 결측 판정을 확인한 뒤 예행연습을 통과하고 개봉 셀에 도달하는 것이다. 실제 개봉 함수는 호출하지 않았다.
   - **원인 — Worker 판단.** `decisions/2-1.md:10`은 “예행연습 셀이 탐색 1절의 그 후보 판정(평가 행 수, passed, AUC, Brier)과 같은지 `assert`한다”고 적었다. 두 경로의 결측 표현이 다른 경우를 비교에서 처리하지 않았다.

2. **Worker 2 — 리허설 평가 행이 0개면 판정 불가가 개봉 오류로 기록된다.** Task 2-1 지시서(`briefs/2-1-worker.md:183`)는 리허설 결과가 판정 불가이면 “‘탈락’ 쪽 문장을 쓰고 판정 불가였다는 사실을 함께 출력한다”고 정한다. `walk_forward`는 쓸 fold가 없으면 빈 표를 반환하고, `binary_verdict`는 그 표를 판정 불가로 처리한다. `score`는 그 결과를 돌려주기 전에 비어 있는 날짜를 포맷한다. `open_period`에서 이 예외가 나면 그 호출로 해당 Run의 개봉 기회가 소진된다. `coffee/validation.py:72`, `:138`, `notebooks/14_direction_by_horizon.ipynb:1325`.
   - **증명.** 임시 사본에서 `PY /private/tmp/coffee-run2-review.WlVQru/probe_empty.py`를 실행했다. 합성 데이터와 빈 fold에 실제 `walk_forward`와 `score`를 적용한 결과는 `walk_forward rows=0, undetermined=True, passed=False`에 이어 `ValueError: NaTType does not support strftime`이었다. 기대한 결과는 평가 행 수 0과 `undetermined=True, passed=False`의 반환, 그리고 등록된 탈락 문장과 판정 불가 표시다. 개봉 함수는 호출하지 않았다.
   - **원인 — Worker 판단.** `decisions/2-1.md:9`는 “`score` 안에서 `data_r.loc[table.index, target_date]`로 찾는다”고 적었다. 평가 행이 없을 때 날짜가 비어 있는 경우를 처리하지 않았다. 후속 셀의 날짜 범위 `assert`도 평가 행이 있는 경우에만 적용해야 이 경로가 끝까지 동작한다.

3. **지시서 — Task 2-1의 수정 허용 범위가 계획보다 넓다.** `plan.md:240`은 “수정 가능한 파일: `notebooks/14_direction_by_horizon.ipynb`, `notebooks/results/direction_by_horizon.json`, `notebooks/period_openings.jsonl`”로 범위를 정했다. `briefs/2-1-worker.md:197`은 그 목록에 “`docs/images/14_*.png`(다시 실행해 바뀔 때만)”을 추가했다. 지시서의 수정 가능 파일을 계획과 일치시키라는 리뷰 기준에 어긋난다. 실제 리뷰 범위의 `git diff --name-only 61ab038..b18f5e7 -- docs/images` 출력은 비어 있었다.
   - **원인 — 지시서.** 계획은 Task 1-4의 허용 목록에만 해당 그림을 명시했다(`plan.md:229`). Task 2-1에서 허용한 근거는 결정 기록에 없다.

**사소한 지적** — 없음.

**영향 범위** — 재실행이 안전한 근거는 이 Run의 기존 개봉 줄이 있으면 채점 경로로 들어가지 않는다는 점이다. `probe.py`에서 커밋된 기존 기록으로 호출 0회를 확인했고, 기록 오류·후보 불일치·피처 불일치는 각각 호출 0회로 중단됐다. 임시 스크립트에서 `elif mine`을 `elif not mine`으로 뒤집으니 기존 기록에서도 대체 함수가 호출되어 검사가 실패했다. 이 검사는 탐색 결과 24개로 후보를 다시 골라 기록 모델·주기·기본 피처 45개(순서 포함)가 같은지, 네 문장이 첫 셀과 글자 그대로 같은지, 합성 2022년 관측이 리허설 `build` 입력에서 빠지는지도 확인했다. 실제 리허설은 기존 기록 한 줄로만 확인했다.

**확인 못 한 것** — 샌드박스가 커널 종료 시 프로세스 열거를 차단해 두 커널의 하위 프로세스 정리는 확인하지 못했다(`PermissionError: [Errno 1] Operation not permitted`). 노트북 출력, 종료 코드, 기록 및 결과 파일 비교는 모두 확인했다. DB 연결이 필요한 테스트 17개는 실행 대상에서 건너뛰었다.

**참고** — 시작과 종료 시점의 HEAD는 `fda8e45`로 같았고 작업 트리와 인덱스의 변경 출력은 비어 있었다. 보고서 원문은 `/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee-Price-Prediction-Run-2/6692d95b-10de-49cd-8e68-3ee3f45031c3/scratchpad/2-code-review.md`에 저장했다.
