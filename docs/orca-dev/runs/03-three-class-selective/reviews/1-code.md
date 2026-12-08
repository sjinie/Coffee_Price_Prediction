FAIL

**모드와 대상**  
Hard code 리뷰, Run 3 루프 1의 Task 1-1·1-2·1-3, `a18169e..14fb5f2`. 작업 트리 HEAD는 리뷰 전후 모두 `16cd0ac`이고, 끝 커밋과의 차이는 리뷰 지시서 추가 한 건이다. 리뷰 전후 `git status --porcelain`은 빈 출력이었다.

**실행한 명령과 결과**

- `PYTHONDONTWRITEBYTECODE=1 PY -m pytest -p no:cacheprovider`는 234개를 수집해 217개 통과, DB 테스트 17개 건너뜀으로 끝났다.
- 끝 커밋의 임시 사본에서 `PY -m jupyter nbconvert --to notebook --execute notebooks/15_three_class_selective.ipynb --output-dir <임시 폴더>`를 두 번 실행했다. 두 번 모두 종료 코드 0, 셀 오류 0개이며 JSON과 PNG는 커밋과 바이트 단위로 같다. 커널 종료 중 macOS 샌드박스에서 `psutil`의 프로세스 조회가 거부됐으나 출력 파일은 생성됐다.
- `git log --oneline 14fb5f2 -- notebooks/15_three_class_selective.ipynb`와 `git show`로 등록 커밋 `d7edf0d`가 결과 커밋보다 앞서고, 등록 커밋의 셀이 하나이며, 허용된 제목을 뺀 본문이 계획의 인용문과 일치하고 최종 커밋에서도 그대로임을 확인했다.
- `git diff --stat main -- notebooks/period_openings.jsonl`과 명세 기준 10의 보호 경로 diff는 모두 빈 출력이었다. 탐색 결과의 입력 관측일, 사용 기준일, 사용 목표일 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이다. 합성 확인 셀이 통과했고, 탐색은 12개 후보와 24개 판정에서 통과 0개를 보고했다.

**동작**

1. 노트북 15의 첫 코드 셀은 원자료를 2019-12-31까지 잘라 `build`를 호출하고 기본 피처 45개를 읽는다 (`notebooks/15_three_class_selective.ipynb:104`).
2. `explore`는 모델·학습 방식·주기별로 `explore_folds`와 `walk_forward`를 호출해 매년 별도의 평가표를 만든다 (`notebooks/15_three_class_selective.ipynb:222`, `coffee/validation.py:47`).
3. `three_class`가 고정 경계로 라벨을 만들고, `ThreeClassModel`은 상승·하락 분류기의 확률을 정규화한다. `TrendOnlyModel`은 보합 행을 뺀 뒤 이진 분류를 학습한다 (`coffee/targets.py:68`, `coffee/models.py:261`, `coffee/models.py:284`).
4. `walk_forward`는 3분류 확률과 학습 비율을 열로 싣고, 배열형 예측은 기존 `pred` 열에 담는다 (`coffee/validation.py:53`).
5. `score`는 전체 행의 확률 판정 A와 선택적으로 낸 방향 예측의 판정 B를 계산한다 (`notebooks/15_three_class_selective.ipynb:192`, `coffee/validation.py:261`, `coffee/validation.py:343`).
6. 같은 fold에서 모든 행을 학습한 이진 분류기와 N1을 비교하고, 가설과 후보 순서를 계산한다. 연도별 표를 표시하고 JSON을 저장한다 (`notebooks/15_three_class_selective.ipynb:249`, `notebooks/15_three_class_selective.ipynb:276`, `notebooks/15_three_class_selective.ipynb:1435`, `notebooks/15_three_class_selective.ipynb:1677`).

**차단 지적**

1. **Worker 1 · Task 1-1. 판정 규칙을 바꾸는 두 변이를 테스트가 검출하지 못한다.** 명세의 “합성 확인과 테스트”는 “수정을 되돌리면 실패하는가”로 확인하도록 하고, 계획은 `pass_f1 = f1_macro > 네 기준선의 최댓값`과 `precision_gap_q05`의 “5% 분위”를 요구한다. 끝 커밋의 별도 임시 사본에서 `coffee/validation.py:301`의 `max`를 `min`으로 바꾼 뒤 `PY -m pytest -p no:cacheprovider tests/test_validation.py`를 실행하니 `82 passed`였다. `coffee/validation.py:367`에서 정밀도 차의 `np.percentile(precision_gaps, 5)`를 `95`로 바꾼 별도 사본도 `82 passed`였다. 각각 적어도 한 테스트가 실패해야 한다. 합성 입력으로 원본과 변이를 직접 비교하면 macro-F1이 0.25이고 기준선이 0.167~0.333인 경우 `pass_f1`이 `False → True`로 바뀐다. seed 2로 만든 독립 무작위 라벨과 방향 예측 750개, 블록 20에서는 정밀도 차 분위가 `-0.055423 → 0.017423`으로 바뀌어 `pass_precision`도 `False → True`가 된다. **원인은 Worker 판단.** 결정 기록 `1-1.md`의 시행착오는 “`call_verdict`의 세 조건, `valid < 0.5`, `three_class_verdict`의 `auc_valid < 0.5`를 하나씩 빼고” 검증했다고 적었다. 두 판정의 기준선 집계와 분위 수준을 가르는 사례가 빠졌다.
2. **Worker 1 · Task 1-3. 저장된 연도별 표에서 4개 연도의 예측 건수가 생략된다.** 명세 기준 6은 “연도별 지표 표(판정 없음)”가 계산 결과에서 출력되고 JSON에 있기를 요구한다. 계획의 등록 문구는 “후보마다 평가 연도별 평가 행 수, 예측을 낸 행 수, AUC”로 지표를 지정한다. `PY -m jupyter nbconvert --to notebook --execute ...` 뒤 `python3 -c`로 실행본의 `cells[10].outputs[0].data["text/html"]`에서 `thead`를 읽었다. 커밋본과 재실행본 두 개 모두 `예측을 낸 행 수`의 연도 헤더가 `2012, 2013, ..., 2018, 2019`였으며, 기대 출력은 `2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019`다. JSON에는 12 × 8 = 96개 행이 있다. **원인은 Worker 판단.** `briefs/1-3-worker.md:140`은 기준 6에서 표 출력과 JSON을 모두 요구한다. `notebooks/15_three_class_selective.ipynb:1435`의 24열 pivot을 기본 표시 설정으로 반환하면서 표 출력 일부가 잘렸다.
3. **지시서 · Task 1-1·1-2. 인터페이스 계약 본문이 누락됐다. 2단계에서 발견.** `nl -ba`로 끝 커밋의 `briefs/1-1-worker.md:159`와 `briefs/1-2-worker.md:157` 이하를 확인했다. 각각 “인터페이스 (계획에서 글자 그대로)”라고 한 뒤 인터페이스 제목과 여는 `python` 펜스만 있다. 이에 대응하는 계획에는 “`y`, `year`, `train_up_rate`는 지금과 같다”와 “`rows`는 행 번호 배열, `y`는 그 행의 `z_h`다” 등 시그니처와 동작 계약이 있다. 지시서만으로는 수락 기준이 참조하는 계약을 읽을 수 없다. **원인은 지시서.** 결정 기록 `1-1.md`는 “본문이 비어 있었다”, `1-2.md`는 “같은 커밋(a18169e)의 `plan.md` ‘경계와 인터페이스’ 절을 글자 그대로의 정의로 읽었다”고 적었다. Worker가 계획 원문을 찾아 적용해 구현에서 계약이 빠진 사례는 확인되지 않았다.

**사소한 지적**

없음.

**영향 범위**

- 기존 호출의 안전 근거는 배열 예측과 빈 fold가 예전 평가표 계약을 유지한다는 점이다. `git show a18169e:coffee/validation.py`로 읽은 이전 함수와 현재 함수를 같은 합성 데이터·실제 `LogisticModel`로 호출했다. 빈 fold와 평가 행이 있는 fold 모두 `pd.testing.assert_frame_equal`이 통과했다. 실제 LightGBM을 쓰는 두 새 래퍼도 같은 평가일 100개와 유한한 수치 출력을 유지했다.
- 임시 사본에서 `TrendOnlyModel`의 보합 필터를 제거하자 해당 테스트가 평가 예측 200개 모두 다른 것으로 실패했다. `three_class`의 상승 조건을 `>=`로 바꾸자 경계값 테스트가 실패했다. 두 회귀는 현재 테스트가 잡는다.

**확인 못 한 것**

DB 연결 테스트 17개는 건너뛰었다. 리허설에서의 실제 `open_period` 호출과 문서 갱신은 루프 2 범위다. 리허설과 봉인 데이터의 통계나 평가는 실행하지 않았다.