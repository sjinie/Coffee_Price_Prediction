FAIL

**모드와 대상** — Hard code, Run 2 루프 1의 Task 1-1~1-4, `0f51bfb..dce146b`.

**실행한 명령과 결과**

- `PY -m pytest -p no:cacheprovider -k 'not (rehearsal_drops or period_folds_follow or open_period or sealed_period or rehearsal_opens or failed_model_is_logged or failed_score_is_logged or interrupted_or_unwritable_opening)'` — 195개 수집, 158 passed, 17 skipped, 20 deselected. 195개는 명세의 기준값 179개 이상이다. 첫 실행에서는 임시 사본에 `.github/workflows/daily.yml`이 빠져 테스트 하나가 실패했다. 끝 커밋의 `.github`를 사본에 포함해 재실행한 결과가 위 수치다.
- `cd notebooks && PY -m jupyter nbconvert --to notebook --execute --output-dir <임시 출력 폴더> 13_ic_by_horizon.ipynb 14_direction_by_horizon.ipynb` — 끝 커밋의 임시 사본에서 종료 코드 0. 두 JSON과 두 PNG 모두 커밋된 파일과 `cmp` 종료 코드 0이었다. 두 노트북의 입력 관측일, 사용한 기준일, 목표일 최댓값은 각각 2019-12-31, 2019-12-23, 2019-12-31이었다. 원본 워크트리는 리뷰 전후 `git status --porcelain`이 비었고 HEAD는 `5391662`였다.
- 명세 9·10의 `git diff --stat main -- …` 두 명령 모두 0바이트를 출력했다. 운영 경로 세 파일의 import 확인용 `grep`은 매치 없이 종료 코드 1이었고, `git grep -n binary_verdict dce146b -- notebooks/14_direction_by_horizon.ipynb`는 실제 호출을 798행에서 찾았다.
- 등록 커밋과 끝 커밋의 노트북 JSON을 `git show`로 비교했다. `81302b1`과 `d2f4201`은 각각 마크다운 셀 하나가 든 노트북 한 파일을 추가했고, `git merge-base --is-ancestor`로 각 결과 커밋에 앞선 것을 확인했다. 등록 셀은 끝 커밋까지 그대로다. Task 4개의 완료 기준 문장, 수락 기준, 수정 가능 파일, 검증 명령도 계획·지시서 사이에서 일치했다.

**동작**

1. 두 노트북은 로컬 Parquet를 읽고 2019-12-31 이하만 남긴 소스 사본으로 `build`를 호출한다. `notebooks/13_ic_by_horizon.ipynb:80`, `notebooks/14_direction_by_horizon.ipynb:96`.
2. `build`는 기존 거래일 축 및 피처 계산을 유지하며 `horizons`를 `base_targets`에 넘긴다. `base_targets`는 거래일 축을 주기만큼 이동해 목표일과 타깃을 만든다. `coffee/dataset.py:17`, `coffee/dataset.py:40`, `coffee/targets.py:38`.
3. 노트북 13은 기준일이 2012-01-01 이상이고 목표일이 2019-12-31 이하인 행으로 피처별 IC를 잰다. IC 함수는 결측을 제거하고 각 원형 블록 재표본의 순위를 다시 매긴 뒤 유효 재표본의 백분위를 반환한다. `notebooks/13_ic_by_horizon.ipynb:5025`, `coffee/validation.py:258`.
4. 노트북 13은 유효한 연도만 부호 일치 비율의 분모에 넣고, 인접 주기에 같은 부호의 유의한 쌍으로 I1을, 과거 수익률의 유의한 쌍 수로 I2를 판정해 JSON에 저장한다. `notebooks/13_ic_by_horizon.ipynb:5001`, `:5863`, `:5902`, `:7136`.
5. 노트북 14는 모델·묶음·주기마다 목표일이 평가 연도 전에 끝나는 학습 행으로 모델을 새로 fit하고, 평가 행의 상승 여부·예측 확률·학습 상승 비율로 `binary_verdict(block=h)`를 부른다. `coffee/validation.py:36`, `:63`, `notebooks/14_direction_by_horizon.ipynb:795`.
6. D2 비교용 기본 모델은 확장 후보와 같은 fold로 학습·평가한다. 두 평가 인덱스를 대조하고 행별 Brier 손실의 확장 − 기본 차이를 bootstrap한다. `notebooks/14_direction_by_horizon.ipynb:803`.
7. 노트북 14는 통과 후보 수와 통과한 모델·주기 수를 따로 세고 D1에 후자를 쓴다. AUC 5% 분위의 NaN을 뒤로 보내며, 동률은 주기·모델·묶음 순으로 해소해 리허설 후보를 JSON에 저장한다. `notebooks/14_direction_by_horizon.ipynb:864`, `:1118`, `:1236`.

**차단 지적**

1. **Worker 2, Task 1-1. IC 테스트가 블록 길이의 두 배 경계와 유효 재표본 0개를 보호하지 못한다.** 계획의 수락 기준은 “행 수가 `block`의 2배보다 적은 입력은 `ic`는 값이 있고 `low`와 `high`가 NaN·`significant=False`”를 테스트하라고 한다. `tests/test_validation.py:558`의 입력은 `n=30, block=120` 한 가지라 `n < block`도 만족한다.
   - 임시 사본의 `coffee/validation.py:266`에서 `n < 2 * block`을 `n < block`으로 바꾸고 `PY -B -m pytest -q -p no:cacheprovider tests/test_validation.py -k information_coefficient`를 실행했다. 정상이면 이 변경을 잡아야 하지만 `13 passed, 36 deselected`가 나왔다. 같은 사본에 `information_coefficient(np.arange(39.), np.arange(39.), 20)`을 직접 호출하니 `low=0.9999999999999999, high=1.0, valid=1.0, significant=True`가 나왔다. 원본의 계약상 출력은 `ic=1.0, low=NaN, high=NaN, valid=0.0, significant=False`였다. 원본은 `n=40, block=20`에서 구간도 정상 반환했다.
   - 블록 경계를 원복한 뒤 `if not boot:` 분기만 제거한 사본에서도 같은 pytest 명령이 `13 passed, 36 deselected`였다. `_block_samples`가 같은 행만 담은 재표본을 1,000개 돌려주도록 고정하고 `n=39, block=10`으로 호출하니 변이본에서 `IndexError: index -1 is out of bounds for axis 0 with size 0`가 났다. 원본에서 확인한 기대 출력은 점 IC를 유지하고 `low=high=NaN, valid=0.0, significant=False`를 반환하는 것이다.
   - **원인 — Worker 판단.** 지시서는 `30행, block=120`을 “예”로 줬다. Task 1-1 결정 기록에는 “valid는 0 < valid < 1과 low·high 유한까지만 검사”라고 적혀 있다. 예시가 두 경계를 가르지 못하며 일부 상수 재표본의 테스트도 전부 무효인 재표본을 검증하지 않는다. Task 1-2의 원본 구현은 두 경계에서 직접 검증을 통과했다.

2. **지시서, Task 1-3·1-4. 사전 등록 첫 셀의 원문 대조에 제목 예외가 추가됐다.** `plan.md:73`은 “아래 두 절을 Worker가 각 노트북의 첫 셀(마크다운)에 글자 그대로 옮기고”라고 쓰고, 리뷰 지시서는 첫 셀이 블록과 “글자 그대로 같고(인용 표시만 뗌)”인지 확인하라고 했다. 두 Worker 지시서 149행은 “그 위에 노트북 제목 … 한 줄을 둘 수 있다”를 더했다. `git show`로 꺼낸 첫 셀을 인용 표시만 제거한 계획 블록과 비교한 결과 두 노트북 모두 `first_exact=False`였다. 기대값은 `True`다. 실제 첫 줄은 각각 `# 13. 주기별 정보 계수(IC)`, `# 14. 주기별 방향 예측`이고, 두 계획 블록의 첫 줄은 `**질문.**`으로 시작한다.
   - **원인 — 지시서.** Task 1-4 결정 기록은 “위에 `# 14. 주기별 방향 예측` 한 줄을 뒀다”고 적었고, 두 Worker 모두 지시서가 허용한 대로 제목을 등록 커밋에 넣었다. 제목과 빈 줄을 빼면 양쪽 본문은 글자 그대로 일치하고, 등록 뒤 가설·후보·판정 규칙을 바꾼 흔적은 없다.

**사소한 지적** — 없음.

**영향 범위**

- 기본 `build` 호출을 유지하는 노트북 10–12의 import와 호출 경로를 확인했다. `0f51bfb` 코드에 Task 1-1 테스트를 넣어 `PY -B -m pytest -q -p no:cacheprovider tests/test_dataset.py tests/test_validation.py -k 'unchanged_by_this_run or horizon or information_coefficient'`를 실행한 결과, 출력 고정 검사 두 개는 통과했고 새 동작 검사 15개는 `TypeError` 또는 `ImportError`로 실패했다. 끝 커밋에서는 해당 테스트가 모두 통과했다.
- 두 노트북의 첫 코드 셀에서 `build` 입력을 감싸 소스 16개 각각의 날짜가 컷오프 이하인지 검사했다. 원자료를 2016-12-30까지만 잘라 다시 만들었을 때 공통 3,021행의 피처 50개가 2019년 말까지 사용한 결과와 일치했다. 잘라 만든 자료의 IC 점 추정치·사용 행 수·연도별 부호 일치 집계 300쌍도 독립 계산과 JSON에서 일치했다.
- 실제 연구 데이터의 연도별 fold 96개에서 학습 목표일이 평가 연도 전에 끝나고 평가 행의 기준일과 목표일이 탐색 범위 안인지 검사했다. 120일 확장 fold 하나로 두 실제 모델에 학습 1,329행과 평가 250행을 동일하게 전달했고, 타깃과 학습 상승 비율이 같았다. 로지스틱 모델의 `StandardScaler` 평균도 학습 행의 평균과 일치했다.
- 재실행한 노트북은 한국어 표와 그림을 생성했다. IC는 300쌍 중 20쌍이 유의했고 기대 수는 15쌍이었다. I1은 기각, I2는 지지였다. 방향 후보 통과는 0/24, 통과한 모델·주기는 0, D2에서 구간 상한이 0보다 작은 쌍은 1/12였다. D1·D2는 기각이며 탐색에서 계산된 리허설 후보는 LightGBMClassifier·기본 묶음·5거래일이다.

**확인 못 한 것**

- `open_period` 호출이 금지되어 이를 호출하는 합성 테스트 20개까지 포함한 전체 pytest는 실행하지 않았다. DB 테스트 17개도 로컬 실행에서 건너뛰었다. 원본과 실행 사본 모두 `notebooks/period_openings.jsonl`이 없다.
- 샌드박스가 프로세스 목록 조회를 차단했다. nbconvert의 커널 정리 과정에서도 `PermissionError: [Errno 1] Operation not permitted`가 기록됐으며, 두 노트북 출력 파일 생성과 nbconvert 종료 코드 0은 확인했다.