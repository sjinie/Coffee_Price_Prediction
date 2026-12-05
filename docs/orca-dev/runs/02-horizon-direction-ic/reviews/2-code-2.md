PASS

**모드와 대상** — Hard code 재확인. Run `02-horizon-direction-ic`의 마지막 루프, Task 2-1·2-2·2-3. 기준 `61ab038`, 이전 끝 `b18f5e7`, 검토한 끝 `1b91f0a`. 이전 차단 3건이 모두 해결됐고 명세 완료 기준 1–11을 확인했다.

**실행한 명령과 결과**

- `git archive 1b91f0a`로 만든 저장소 밖 사본에서 `PY -m pytest`를 실행했다. 197개 수집, **180 passed, 17 skipped**, 종료 코드 0. 기본 `build`의 Run 이전 출력, 사용자 지정 주기의 타깃 열, IC의 합성 입력과 경계값 테스트를 포함한다(기준 1·2·10).
- 같은 사본의 `notebooks/`에서 기록 파일 한 줄을 확인한 뒤 `PY -m jupyter nbconvert --to notebook --execute --output-dir /private/tmp/coffee-run2-recheck.Lxg98z/out 13_ic_by_horizon.ipynb 14_direction_by_horizon.ipynb`를 실행했다. 종료 코드 0, 실행한 코드 셀은 각각 8개·13개, 셀 오류는 0개였다. `wc -l period_openings.jsonl`은 전후 모두 1이었다. `git show 1b91f0a:<경로> | cmp - <사본의 파일>`로 개봉 기록과 결과 JSON 두 개가 커밋본과 바이트 단위로 일치함을 확인했다(기준 7·8).
- `PY /private/tmp/coffee-run2-recheck.Lxg98z/out/check_artifacts.py /private/tmp/coffee-run2-recheck.Lxg98z/out`로 등록 원문과 커밋 순서를 확인했다. 두 첫 셀의 본문은 계획과 일치하며, 첫 셀만 커밋한 `81302b1`·`d2f4201`은 각각 결과 커밋보다 앞선다. `fe656ae`와 비교해 노트북 14에서 첫 셀을 포함한 탐색 부분 13개 셀의 소스·출력, 방향 JSON의 기존 키와 값이 모두 같았다. IC 표는 50×6쌍(우연 기대 15쌍), 방향 표는 24후보의 AUC·F1·Brier·기준선·평가 행 수와 판정을 담았다. 두 노트북의 탐색 입력 관측일·기준일·목표일 최댓값은 각각 2019-12-31·2019-12-23·2019-12-31이었다(기준 3–6).
- 기준 9·10의 `git diff --stat main -- …` 두 명령은 출력 없이 종료 코드 0이었다. 운영 파일 3개의 `coffee.dataset`·`coffee.validation` import 검사 `grep`은 일치 없이 종료 코드 1이었다.
- 개발 기록 37–39번과 구조 문서의 연구 경로 절을 결과 JSON·개봉 기록·계획의 결정 내역·이전 리뷰와 대조했다. IC가 있는 쌍 20/300, I1 기각·I2 지지(1/18), D1 기각(0/24)·D2 기각(1/12), 다음 주기 미선택이 일치한다. 개봉 기록의 평가 행 500개, AUC 0.499(5% 분위 0.433), macro-F1 0.507, Brier 0.270(기준 0.252)과 최종 탈락도 일치한다. 개발 기록이 인용한 발견의 귀속을 이전 리뷰와 대조했고, 리허설은 이미 본 구간으로 설명한다. 구조 문서에 `horizons`, IC 함수, 노트북 13·14가 설명돼 있다(기준 11).

**동작**

1. 노트북 14는 원자료를 2019-12-31 이하로 자른 뒤 `build`하고, 후보별 탐색 예측을 `binary_verdict(block=h)`로 판정한다. `notebooks/14_direction_by_horizon.ipynb:96`, `:798`.
2. `conclude`가 등록 순서로 후보를 고른다. 리허설 절은 그 후보의 모델·피처·주기를 받아 2021-12-31 이하 원자료로 별도의 데이터셋을 만든다. `notebooks/14_direction_by_horizon.ipynb:864`, `:1304`, `:1309`.
3. `score`는 `binary_verdict(block=H_R)`를 호출해 평가 행 수와 날짜를 더한다. 예행연습은 탐색 표로 채점해 `None`과 NaN을 같은 결측으로 비교하고, 개봉 전 합성 셀이 한 클래스와 빈 표를 검사한다. `notebooks/14_direction_by_horizon.ipynb:1320`, `:1370`, `:1419`.
4. 개봉 셀은 기존 기록의 후보·설정을 확인하고 기록된 판정을 읽는다. 기록이 없을 때만 `open_period`가 잠금 안에서 평가하고 결과를 기록한다. `notebooks/14_direction_by_horizon.ipynb:1474`, `coffee/validation.py:114`, `:138`.
5. 평가 행이 있으면 날짜 범위를 확인한다. 탐색과 리허설의 통과 여부로 등록 문장을 고르고, 판정 불가이면 그 사실도 표시한다. `notebooks/14_direction_by_horizon.ipynb:1623`, `:1638`.
6. 종합 표는 IC의 I1·소스별 판정과 D2를 나란히 보여 준다. 마지막 셀이 리허설 및 종합 결과를 방향 JSON에 추가한다. `notebooks/14_direction_by_horizon.ipynb:1770`, `:1813`.

**차단 지적** — 없음.

**사소한 지적** — 없음.

**영향 범위** — 안전 근거는 일치하는 기존 개봉 기록이 있으면 평가 함수를 호출하지 않는다는 점이다. `PYTHONPATH=<끝 커밋 사본> PY /private/tmp/coffee-run2-recheck.Lxg98z/out/probe_recheck.py`에서 실제 개봉 함수를 호출 감시용 대체 함수로 바꿨다. 커밋된 기록을 읽을 때 호출은 0회였다. 오류 기록은 오류를 표시하고 중단했고, 후보나 피처 목록이 다른 경우도 호출 0회로 중단했다. `elif mine`을 `elif not mine`으로 뒤집자 대체 함수가 호출돼 실패했다. 24개 탐색 판정에서 다시 고른 LightGBMClassifier·기본 묶음·5거래일이 기록의 후보와 일치하며 기본 피처 45개는 순서까지 같았다. 합성 2022-01-01 관측은 리허설 `build`에 전달되지 않았다. 결과 문장 네 개는 첫 셀과 글자 그대로 같았고, 종합 표와 저장 셀은 기존 I1·소스별 판정·D2 값을 사용했다.

**이전 지적의 해결 여부**

1. **해결.** 같은 재현 스크립트에서 판정 불가 후보 24개와 한 클래스뿐인 2019년 합성 평가 행 40개를 사용했다. `b18f5e7`은 `TypeError: unsupported operand type(s) for -: 'NoneType' and 'float'`로 멈췄다. `1b91f0a`는 등록대로 LogisticModel·기본 묶음·5거래일을 고르고 `auc=None`인 채 예행연습을 통과했다. 결측끼리의 비교를 실패로 바꾸자 새 합성 확인 셀이 실패했다.
2. **해결.** 실제 `walk_forward`의 빈 반환을 넣었을 때 `b18f5e7`은 `ValueError: NaTType does not support strftime`을 냈다. `1b91f0a`는 평가 행 0, 날짜 세 값 `None`, `undetermined=True`, `passed=False`를 반환했다. 이후 셀이 등록된 탈락 문장과 판정 불가 표시를 출력했고 저장 결과는 메모리에서 엄격한 JSON으로 직렬화됐다. 날짜 결측 처리와 빈 표의 날짜 검사 조건을 각각 뒤집자 검증이 실패했다. 평가 행이 있는 합성 표의 키·값·날짜 형식은 두 커밋에서 같았다.
3. **해결.** `plan.md:240`과 `briefs/2-1-worker.md:197`의 Task 2-1 수정 가능 목록에 모두 “`docs/images/14_*.png`(다시 실행해 바뀔 때만)”이 있다. `git diff --name-only 61ab038..1b91f0a -- docs/images`의 출력은 비어 있었다.

**확인 못 한 것** — DB 테스트 17개는 연결 설정 없이 건너뛰었다. 두 커널은 종료 과정에서 하위 프로세스 열거가 샌드박스에 막혔다(`PermissionError: [Errno 1] Operation not permitted`). 노트북 셀 실행, 출력 파일 및 종료 코드는 확인했다. 실제 리허설은 기존 개봉 기록만 읽었고 봉인 구간은 열지 않았다. 빈 합성 표에서는 NumPy의 빈 평균 경고가 있었으며 위의 판정 및 저장은 완료됐다.

**참고** — 1단계 판정을 적은 뒤 결정 기록 `2-1.md`·`2-3.md`를 읽었다. 시작과 종료의 HEAD는 `0bd0a0abe1dc1576a6e356426a85596bb85438b9`로 같았으며 `git status --porcelain=v1 --untracked-files=all`의 출력은 비어 있었다. 보고서 원문을 [2-code-recheck.md](/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee_Price_Prediction-Run-2/6692d95b-10de-49cd-8e68-3ee3f45031c3/scratchpad/2-code-recheck.md)에 저장했다.
