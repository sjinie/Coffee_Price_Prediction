PASS

**모드와 대상**

Hard code 리뷰, Run 3 마지막 루프. `06c33fd..d84c3bb`의 Task 2-1과 2-2를 검토하고 Run 전체의 완료 기준 1–12를 확인했다. 작업 트리의 HEAD는 리뷰 지시서 커밋 `17c9f47`이며, 검토 대상 끝 커밋과의 차이는 해당 지시서 한 파일이다.

**실행한 명령과 결과**

- `PYTHONDONTWRITEBYTECODE=1 PY -m pytest -p no:cacheprovider`는 236개를 수집해 219 passed, 17 skipped로 끝났다. Run 이전의 197개보다 39개 늘었다. 기준 1–4의 경계값, NaN, 확률 합, 보합 학습 행 제외, 두 모델의 `walk_forward` 연결, 무작위·신호·판정 불가 사례를 검사하는 테스트가 포함됐다.
- `git log --oneline -- notebooks/15_*.ipynb`와 첫 셀 대조에서 기준 5를 확인했다. `d7edf0d`에는 등록 셀 하나만 있고 계산 결과를 담은 `14fb5f2`보다 앞선다. 첫 셀 본문은 계획의 인용 표시를 떼면 일치하며, 루프 2 전후 기존 셀의 소스도 같다.
- Run 2와 Run 3의 기록이 한 줄씩 있는 것을 확인하고, `d84c3bb`의 저장소 밖 임시 사본에서 `PY -m jupyter nbconvert --to notebook --execute notebooks/15_three_class_selective.ipynb --output-dir /private/tmp/coffee-review-UII3sB/output`을 실행했다. 종료 코드는 0이고 출력 노트북에 오류 셀은 0개였다. `shasum -c hashes.before`에서 개봉 기록과 결과 JSON 모두 `OK`였다. 이 실행으로 기준 6–9와 11을 확인했다.
- 노트북 출력과 JSON에 후보 12개, 판정 24개, 세 판정 함수의 통과 수 각각 0, AUC 통과·Brier만 탈락 0, 연도별 결과 96행, T1·S1·N1 기각과 리허설 후보가 있다. 탐색에 쓴 관측일·기준일·목표일의 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이었다. 빈 표·한 클래스·빈 fold의 합성 확인을 통과했다. 리허설은 기록의 500행과 판정 A·B 탈락을 출력했다.
- `git diff --numstat main -- notebooks/period_openings.jsonl`은 `1\t0`을 출력했다. `git show main:notebooks/period_openings.jsonl`의 바이트는 현재 첫 줄과 같았고 봉인 줄은 0개였다. 기준 10에 지정한 `git diff --stat main -- …`과 `git diff main -- docs/development_log.md | grep '^-[^-]'`는 모두 빈 출력이었다.
- 기준 12는 개발 기록 40·41번과 구조 문서의 Run 3 절에서 확인했다. 후보·통과 수, 가설, N1 여섯 쌍, 리허설 후보·개봉 시각·행 수·판정 수치를 결과 JSON 및 개봉 기록과 대조했다. Run 2의 리허설 결과를 알고 후보의 종류를 정한 사실과 두 학습 방식·두 판정의 정의가 적혀 있다. 제목의 집계 표현은 아래 사소한 지적에 적었다.

**동작**

1. 노트북 15는 원자료를 2019년 말로 자르고 탐색 데이터셋을 만든다. `notebooks/15_three_class_selective.ipynb:112`
2. 리허설 절은 자료를 2021년 말로 자른 뒤 `conclude(verdicts)`에서 후보를 읽고 모델 클래스와 설정을 구성한다. `notebooks/15_three_class_selective.ipynb:1884`
3. `rehearsal_score`는 탐색의 `score`를 호출하고 기준일·목표일 범위를 더한 뒤 결측값을 JSON의 null로 바꾼다. `notebooks/15_three_class_selective.ipynb:1901`
4. 개봉 셀 앞의 합성 확인은 빈 표와 한 클래스 표를 채점하고, Run 3 기록이 없음·정상·오류인 경우의 분기를 검사한다. `notebooks/15_three_class_selective.ipynb:2000`
5. 개봉 셀은 이 Run의 줄이 없을 때만 후보 하나를 `open_period`에 넘긴다. `open_period`는 잠금 아래 기존 기록을 확인하고 fold 평가와 채점 결과를 한 줄로 남긴다. `notebooks/15_three_class_selective.ipynb:2072`, `coffee/validation.py:101`
6. 노트북은 기록을 읽어 판정 B 조합에 해당하는 등록 문장을 고르고, 평가 범위·판정·시각·Run 2 이력을 JSON에 저장한다. `notebooks/15_three_class_selective.ipynb:1926`, `notebooks/15_three_class_selective.ipynb:2178`

**차단 지적**

없음.

**사소한 지적**

1. Task 2-2. [개발 기록 40번](/Users/sj/orca/workspaces/Coffee_Price_Prediction/Run-3/docs/development_log.md:448) 제목의 “3분류 후보 12개와 선택적 예측 24개 판정”은 후보와 판정의 범위를 혼동한다. 명세 기준 6은 “시험한 후보의 수(12)와 판정의 수(24)”로 구분한다. 같은 개발 기록의 표와 결과 JSON은 3분류 학습 후보 6개와 큰 추세만 학습 후보 6개, 판정 A 12개와 선택적 예측 판정 B 12개를 보여 준다. 본문의 집계는 맞다.
2. 계획과 Task 2-1 지시서. `plan.md:300`과 `briefs/2-1-worker.md:147`의 사전 점검 명령은 `--ExecutePreprocessor.cwd=notebooks`를 지정한다. 빈 임시 노트북에 이 옵션을 주면 `Config option \`cwd\` not recognized by \`ExecutePreprocessor\`.`를 출력한 뒤 변환을 계속한다. 기대한 동작은 지정한 디렉터리에서 커널을 실행하는 것이다. 2단계에서 읽은 `decisions/2-1.md`에는 Worker가 작업 경로를 넘긴 `nbclient`로 사전 점검을 마쳤다고 기록돼 있고, 개발 기록 41번도 이 대체 실행을 설명한다. 계획과 지시서에 남은 명령의 재현성 문제다.

**영향 범위**

- 재실행의 안전 근거는 같은 Run의 리허설 줄이 있으면 실제 개봉 함수에 진입하지 않는다는 점이다. 임시 스크립트에서 실제 개봉 셀을 실행하되 개봉 함수 자리에 호출 즉시 실패하는 대역을 넣었다. 기존 정상 줄과 합성 오류 줄 모두 호출 0회였다. 조건을 반대로 바꾸면 `AssertionError: unexpected open_period`가 발생했다.
- 두 학습 방식의 합성 자료로 노트북의 리허설 사전 점검 셀을 실행했다. 원본은 둘 다 통과했고, 기록 오류 조건을 반대로 바꾸면 둘 다 `AssertionError`가 났다. 실제 재실행에서는 개봉 기록의 SHA-1 `fd983607e1dae07d4230fbaed24ca831fa2553ce`와 결과 JSON의 SHA-1 `363e0a76b9eda3eee46915a95169fb0138b4c5fe`가 그대로였다.
- 저장소 안에는 파일을 쓰지 않았다. 리뷰 전후 HEAD는 `17c9f47`이고 `git status --porcelain`은 빈 출력이었다.

**확인 못 한 것**

- 최초 개봉과 실제 개봉 실패는 재현하지 않았다. 오류 기록을 읽는 분기는 합성 입력으로 확인했다.
- DB 테스트 17개는 건너뛰었다. nbconvert는 종료 시 커널 자식 프로세스를 조사하는 중 샌드박스의 `sysctl` 권한 오류를 기록했다. 노트북 실행과 두 파일의 해시 검증은 완료됐다.
