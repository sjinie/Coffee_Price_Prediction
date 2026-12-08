PASS

**모드와 대상**

Hard code 재확인. Run 4 루프 1, Task 1-1·1-2·1-3. 판정 대상은 `cd95cf8`이고 재확인 범위는 `c405d4a..cd95cf8`이다. 실행은 `git archive cd95cf8`로 만든 `/private/tmp/tailreview2.ZaX5BR`에서 했다.

**이전 지적의 해결 여부**

1. **해결.** 이전과 같은 `PYTHONPATH="$PWD" MPLBACKEND=Agg PY plot-full-probe.py`에서 평가 행 60개와 사건 0회를 재현했다. LogisticModel 60거래일의 Brier 차 `-0.060312097428457855`는 여전히 구간 하단 `-0.06031209742845785`보다 작았다. 이전에는 `ValueError: 'yerr' must not contain negative values`로 끝났고, 이번에는 그림 셀을 지나 `SAVE CALLED`를 출력하고 종료 코드 0으로 끝났다. 합성 확인에서 그림의 막대 길이 보정을 제거하자 같은 오류로 실패했다. 결정 기록 1-3의 수정 설명과 일치한다.
2. **사용자 결정으로 종결.** 기존 명세의 “계획 리뷰가 PASS한 뒤에 시작한다”는 선행 조건은 미충족이었다. 두 계획 리뷰 첫 줄은 모두 `FAIL`이고 차단은 각각 8건과 5건이다. `cd95cf8`의 명세는 “실제로는 이 조건을 채우지 못했다”와 “재확인 뒤의 계획 수정은 리뷰를 받지 않았다”를 명시하며, 계획도 “Task 1-3은 계획 리뷰의 PASS 없이 시작했다”고 기록한다. 적용 지시에서 확인한 사용자의 “사실대로 기록하고 진행” 결정에 따라 이 항목은 차단에서 제외했다. `git merge-base --is-ancestor 99d0d16 c405d4a`는 0이었고 등록 커밋의 노트북은 계산 결과보다 앞섰다.

**실행한 명령과 결과**

- 지정 venv의 `PY -m pytest -p no:cacheprovider`는 **241 passed, 17 skipped**. `nb_check.py notebooks/16_tail_event_features.ipynb`는 `OK`. `tail_counts.py`의 사건별 켜진 날 수는 225·139·433·173·425였다.
- `PY -m jupyter nbconvert --to notebook --execute notebooks/16_tail_event_features.ipynb --output-dir out`는 종료 코드 0으로 실행본을 저장했다. 실행본에 셀 오류가 없었다. 커널 종료 중 `psutil`의 `sysctl` 권한 오류가 로그에 남았다. 결과 JSON과 PNG의 SHA-1은 실행 전후 각각 `b1935d6d659a2263bf12940f548a495c779ff056`, `fc9381edcf92eb234435185e32ee02fa419fd30a`로 같았다.
- 첫 셀의 7,278자가 계획의 등록문과 일치했다. `PY verify.py`와 연도별 표 대조에서 후보 12×18, 묶음 비교 6×7, 판정 E 30×30, 연도별 12×16 표의 값이 표시 정밀도에서 JSON과 일치했고 열 생략은 없었다. A·E 통과는 0, 사건 수 10 이상인 E는 10칸, X0–X3은 모두 기각, 후보는 LogisticModel·20거래일이었다. 입력 관측일·사용 기준일·사용 목표일의 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이었다.
- 완료 기준 10의 운영 경로·이전 실험 `git diff --stat main`은 빈 출력, `git diff --numstat main -- coffee/features.py`는 `55  0`이었다. `git diff --stat main -- notebooks/period_openings.jsonl`도 빈 출력이었다.

**동작**

- 노트북 16:165에서 원자료를 관측일로 자르고 거래일 표에 극단치 피처 일곱 개를 붙인다. 피처 정의는 `coffee/features.py:502`에 있다.
- 노트북 16:311의 `explore`는 주기별로 52개 피처가 완전한 행의 fold와 학습 라벨을 확인한다.
- `walk_forward`는 같은 평가 행에 두 묶음의 확률을 싣는다. `coffee/validation.py:53`, `coffee/models.py:300`
- 노트북 16:251의 `score`는 거래일 위치에서 사건을 세고, 부호 라벨과 확률 0.5 문턱으로 E를 채점한다. X2에는 사건이 켜진 행의 손실만 들어간다.
- 노트북 16:342와 360에서 가설을 판정하고 A 통과 여부, AUC 5% 분위, 짧은 주기, LogisticModel 순으로 후보를 고른다.
- 노트북 16:418의 `draw`는 음수 오차 막대 길이를 0으로 제한한다. 391행의 `save_explore`는 입력과 사용 날짜를 검증한 뒤 JSON을 저장한다.

**차단 지적**

없음.

**사소한 지적**

새 지적 없음. 이전 두 사소 지적도 수정됐다. 사건 행 선택을 제거한 `PY probe.py score-x2`는 기대 Brier 차 `-0.03` 대신 `0.10333333333333335`가 나와 실패했고, 판정 E의 렌더링된 열 이름은 한국어로 바뀌었다.

**영향 범위**

- `PY probe.py foldless`와 `PY probe.py noevents`는 실제 탐색·그림·저장 셀을 끝까지 실행했다. 두 결과 모두 E 30칸의 사건 수가 0이고 전부 판정 불가였다. fold가 없는 경우 A 12개도 모두 판정 불가였고 LogisticModel·5거래일을 골랐다.
- `PY probe.py time`에서는 다섯 절단점 뒤의 입력을 바꿔도 앞의 일곱 피처가 같았다. `PY probe.py score-gate`와 `score-direction`은 각각 사건 수 10 문턱과 확률 방향 조건을 뒤집었을 때 합성 확인에서 실패했다.
- 임시 사본의 `PY ../mutate.py`에서 2σ 경계를 바꾸면 피처 테스트 1건, 사건 간격 경계를 바꾸면 사건 테스트 2건, 확장 피처를 빼면 독립 예측과 대조하는 두 분류기 테스트가 실패했다. 원본 전체 테스트에서는 모두 통과했다.

**확인 못 한 것**

- 노트북은 `load_sources`가 원자료를 로드한 직후 관측일을 자른다. 탐색 계산이 2019년 말까지의 데이터만 사용한다는 점은 확인했다. Parquet 역직렬화 단계에서 이후 관측일까지 제외하는 해석은 구현에 해당하지 않는다. 리허설·봉인 구간의 타깃이나 개봉 경로는 사용하지 않았고, 노트북 13–15도 실행하지 않았다.
- 워크트리 HEAD는 리뷰 전후 `0a3be01`이었다. 리뷰 중 워크트리에 미추적 Task 2-1 브리프 두 개와 결정 기록 한 개가 나타났다. 이 리뷰의 쓰기는 저장소 밖 임시 사본과 보고서에 한정했다.

**reportPath**

`/private/tmp/claude-501/-Users-sj-orca-workspaces-Coffee-Price-Prediction-Run-4/1eeb359a-1ef4-48da-8a92-5d9112b9ea4f/scratchpad/1-code-review-2.md`
