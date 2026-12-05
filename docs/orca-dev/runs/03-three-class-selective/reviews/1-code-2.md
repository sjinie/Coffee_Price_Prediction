PASS

**모드와 대상**

Hard code 재확인. Run 3 루프 1의 Task 1-1·1-2·1-3, `a18169e..ec1da7b`. 이전 끝 커밋은 `14fb5f2`다. 검증은 `ec1da7b`의 임시 사본에서 실행했다. 작업 트리의 HEAD는 전후 모두 `7525497`이었고, `git status --porcelain`은 전후 모두 빈 출력이었다.

**실행한 명령과 결과**

- `PY -m pytest -p no:cacheprovider`는 236개를 수집했고 219개 통과, DB 테스트 17개 건너뜀으로 끝났다.
- `PY -m jupyter nbconvert --to notebook --execute notebooks/15_three_class_selective.ipynb --output-dir <임시 폴더>`는 종료 코드 0, 셀 오류 0개로 끝났다. `cmp`로 재실행 JSON과 커밋본이 바이트 단위로 같음을 확인했다. 실행 결과는 후보 12개, 판정 24개를 보고했고 합성 확인을 통과했다. 입력 관측일, 사용 기준일, 사용 목표일의 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이었다.
- `git log --oneline ec1da7b -- notebooks/15_three_class_selective.ipynb`와 첫 셀 대조에서 등록 커밋 `d7edf0d`가 결과 커밋 `14fb5f2`보다 앞섰다. 등록 커밋에는 셀이 하나 있고, 계획이 허용한 제목을 뺀 본문이 등록 당시와 최종본 모두 계획과 일치했다.
- `git diff --stat main -- notebooks/period_openings.jsonl`과 완료 기준 10의 운영·이전 실험 경로 diff는 빈 출력이었다.

**동작**

1. 노트북 15는 원자료를 2019-12-31까지 자른 뒤 `build`를 호출한다 (`notebooks/15_three_class_selective.ipynb:116`).
2. `explore`는 후보마다 연도별 fold를 만들고 `walk_forward`에 넘긴다 (`notebooks/15_three_class_selective.ipynb:222`).
3. `three_class`가 고정 경계로 라벨을 만든다. `ThreeClassModel`은 분류기 두 개의 출력으로 세 클래스 확률을 만들고, `TrendOnlyModel`은 학습에서 보합 행을 제외한다 (`coffee/targets.py:68`, `coffee/models.py:261`, `coffee/models.py:284`).
4. `walk_forward`는 DataFrame형 예측의 열을 평가표에 싣고, 배열형 예측은 `pred` 열에 담는다 (`coffee/validation.py:53`).
5. `score`는 학습 방식에 맞춰 판정 A를 계산하고, 방향을 낸 예측에 대해 판정 B를 계산한다 (`notebooks/15_three_class_selective.ipynb:192`, `coffee/validation.py:261`, `coffee/validation.py:343`).
6. 노트북은 후보별 판정과 연도별 지표를 표시하고 탐색 결과를 JSON으로 저장한다 (`notebooks/15_three_class_selective.ipynb:1067`, `notebooks/15_three_class_selective.ipynb:1590`, `notebooks/15_three_class_selective.ipynb:1832`).

**이전 지적의 해결 여부**

1. **해결 · Task 1-1.** 이전과 같은 두 변이를 별도 임시 사본에 적용하고 각각 `PY -m pytest -q -p no:cacheprovider tests/test_validation.py`를 실행했다. F1 기준선의 `max`를 `min`으로 바꾸자 `test_three_class_f1_must_beat_the_best_baseline_not_the_worst`가 실패했다. 기대한 `pass_f1=False` 대신 `True`였다. 정밀도 차의 5% 분위수를 95%로 바꾸자 `test_call_verdict_gaps_are_5_percent_quantiles_of_resampled_gaps`가 실패했다. 기대값은 0.183111이었고 변이 출력은 0.296434였다. 두 실행 모두 `1 failed, 83 passed`였다.
2. **해결 · Task 1-3.** 저장본과 재실행본에서 `years.pivot_table` 셀의 HTML을 읽었다. 둘 다 12행 × 24열이었고, 평가 행 수·예측을 낸 행 수·AUC 각각에 2012–2019년 열이 모두 있었다. 함께 바뀐 후보 표도 두 출력에서 각각 12행 × 28열을 확인했다.
3. **해결 · 지시서.** `8f2055f`에서 보완한 `briefs/1-1-worker.md`와 `briefs/1-2-worker.md`의 인터페이스 절을 각각 추출해 `plan.md`와 대조했다. 두 지시서 모두 해당 계약 3개가 글자 그대로 들어 있었다. 결정 기록을 확인한 결과, 두 Worker는 최초 지시서에서 누락된 계약을 계획 원문으로 확인하고 구현했다.

**차단 지적**

없음.

**사소한 지적**

없음.

**영향 범위**

- `a18169e`의 `walk_forward`와 현재 함수를 동일한 합성 데이터와 실제 `LogisticModel`로 실행했다. 빈 fold와 평가 행이 100개인 fold 모두 `pd.testing.assert_frame_equal`을 통과했다.
- 실제 `LightGBMClassifier`를 사용하는 두 래퍼도 `walk_forward`에서 각각 동일한 평가일 100개와 유한한 수치 출력을 반환했다. `git diff --exit-code 14fb5f2..ec1da7b -- coffee`는 빈 출력이었다.

**확인 못 한 것**

DB 테스트 17개는 건너뛰었다. 노트북 실행 종료 시 샌드박스가 `psutil`의 프로세스 조회를 거부했으며, 실행본 저장과 셀 출력 검증은 완료했다. 리허설 개봉과 개발·구조 문서 갱신은 루프 2 범위다.