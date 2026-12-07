FAIL

**모드와 대상**  
Hard code 리뷰, Run 5 마지막 루프. Task 1-1~1-6의 `9e8d945..bc0af7e` 변경을 검토했다. 시작과 종료 시점의 HEAD는 리뷰 지시서 커밋 `7d80a19`였고, 두 시점 모두 `git status --porcelain` 출력이 비어 있었다.

**실행한 명령과 결과**

| 검증 | 결과 |
|---|---|
| `PY -m pytest -p no:cacheprovider -q` | 268 passed, 17 skipped, 2 warnings. 수집 285개로 Run 전 258개 이상 |
| 자료 경로 지정 테스트 6개 파일 | 77 passed |
| `tests/test_models.py tests/test_validation.py` | 120 passed, 2 warnings |
| 노트북 17 임시 사본 `nbconvert --to notebook --execute` | 종료 코드 0. 코드 셀 6개 모두 오류 출력 0개. 원본과 재실행 결과 JSON의 `cmp` 종료 코드 0, SHA-256 동일 |
| `nb_check.py notebooks/17_pooled_softs_direction.ipynb` | `OK`. 별도 AST 검사에서 함수 밖 표 계산 3개 확인 |
| `git diff 3c8baea`의 완료 기준 11·12 지정 경로 | 두 비교 모두 출력 없음. 노트북 17에 `open_period` 호출 없음 |

첫 셀의 등록 문구는 계획과 일치했고, 등록 커밋 `f64dee9`의 노트북에는 그 셀 하나만 있었다. 결과 JSON에는 주 판정 8개, 쌍 비교 4개, 보조 판정 4개와 참고 AUC가 있다. 주 판정 통과는 커피만 0/4, 묶음 0/4이고 보조 판정 통과는 1/4다. P1 기각, P2·P3 채택, 종료 규칙은 `종료`, 리허설 후보는 `없음`이다. 개발 기록의 결과 표도 JSON과 대조했다.

**동작**

1. `softs_jobs()`가 KC를 제외한 가격·COT 작업 8개를 만들고, `fetch_cot`는 시장 코드가 생략되면 기존 Coffee C 설정을 쓴다. `coffee/sources.py:148`, `:195`
2. 노트북 17은 합성 확인을 먼저 실행하고, 캐시 원자료를 관측일 2019-12-31 이하로 자른 뒤 묶음 표를 만든다. `notebooks/17_pooled_softs_direction.ipynb:552`, `:602`
3. `build_pooled`는 자산별 교체일 보정, 공통 피처 22개, 기본 타깃을 계산하고 자산별 결과를 날짜순으로 합친다. `coffee/pooled.py:30`, `:64`
4. 각 주기에서 `explore_folds`가 학습·평가 위치를 정한다. 노트북은 학습 클래스와 평가 자산의 학습 포함 여부를 확인한 뒤 `walk_forward`를 호출한다. `coffee/validation.py:22`, `notebooks/17_pooled_softs_direction.ipynb:166`
5. `PooledPairModel`은 KC 행만으로 한 번, 전체 학습 행으로 한 번 학습하고, 두 확률과 평가 자산별 학습 상승 비율을 돌려준다. `coffee/models.py:317`
6. `score`는 KC 평가 행에서 주 판정과 Brier 차를 계산하고, 전체 평가 행은 같은 날짜의 행을 함께 뽑는 보조 판정에 넘긴다. `notebooks/17_pooled_softs_direction.ipynb:148`, `coffee/validation.py:455`
7. `hypotheses`가 가설과 종료 여부를 정하고 `save_explore`가 날짜 범위를 확인한 뒤 JSON을 저장한다. 재실행의 입력 관측일·기준일·목표일 최댓값은 각각 `2019-12-31`, `2019-12-23`, `2019-12-31`이었다. `notebooks/17_pooled_softs_direction.ipynb:208`, `:272`

**차단 지적**

1. **Worker 2, Task 1-3 — 종가가 없으면 유효 거래량까지 빠진다.** 완료 기준 3(f)가 가리키는 계획은 “거래량이 0 이하이거나 없는 날은 값이 없는 날로 보고 평균에서 뺀다”고 정한다. `coffee/pooled.py:34–43`은 종가 결측 행을 제거한 표에서 거래량도 읽는다. `PYTHONPATH="$PWD/tests:$PWD" PY -c …`에서 `test_pooled._make_pooled_sources()`로 합성 자료를 만들고 SB의 390번째 행(`2016-01-19`)의 종가를 `NaN`으로 둔 채 거래량만 `1`에서 `100000`으로 바꿨다. `build_pooled`가 낸 다음 거래일의 `volume_chg`는 두 번 모두 `-1.1198403`이었다. 계획대로 원래 거래량으로 5·60행 평균과 누적 표준화를 계산하면 `-2.1612373`에서 `7.0018890`으로 바뀐다. 현재 탐색 캐시의 다섯 가격 파일에는 이 조건에 해당하는 행이 각각 0개였다. **원인 — Worker 판단.** 지시서는 거래량 자체의 조건을 그대로 옮겼고, 결정 기록 `1-3.md`는 `_asset_table`에서 `volume_chg`를 새로 계산했다고 적었다.

2. **Worker 1, Task 1-1 — 오렌지주스에 잘못된 교체일 규칙을 적용해도 자료 경로 테스트가 통과한다.** 완료 기준 3(e)는 “자산마다 자기 COT와 자기 교체일 규칙이 쓰인다”는 점을 테스트로 확인하라고 요구한다. `tests/test_pooled.py:215`의 교체일 대조는 SB만 검사한다. `bc0af7e` 임시 사본에서 `coffee/pooled.py:38`의 마지막 인자를 `9 if asset == "OJ" else spec["ltd_from_end"]`로 바꾼 뒤 자료 경로 지정 테스트 6개 파일을 실행했다. 결과는 `77 passed`였다. 같은 합성 입력에서 OJ의 `roll_day`를 설정값 `15`로 직접 계산한 결과와 비교하면 30행이 달랐다. 기대 결과는 차이 0행이며, 이 변이에서는 OJ 교체일 계약 테스트가 실패해야 한다. **원인 — Worker 판단.** 지시서는 3(e)를 그대로 옮겼다. 설정값을 확인하는 테스트와 SB의 실제 교체일을 확인하는 테스트가 있어도 OJ 설정이 묶음 표 계산에 전달되는지는 확인하지 못한다.

3. **Worker 2, Task 1-5 — 노트북의 표시 셀이 함수 밖에서 표를 계산한다.** 완료 기준 9는 “표를 받아 값을 내는 계산은 한 줄이라도 함수 안에 있다”고 정한다. `notebooks/17_pooled_softs_direction.ipynb:1191–1193`은 `display(cand_table.round(4))`, `display(pair_table.round(5))`, `display(aux_table.round(4))`를 함수 밖에서 실행한다. `PY -c …`로 코드 셀을 `ast.parse`하고 함수 정의를 제외한 노드에서 `.round`를 찾은 결과는 `[('tables', 3), ('tables', 4), ('tables', 5)]`였다. 기대 결과는 `[]`다. **원인 — Worker 판단.** 지시서는 표시와 표 계산을 구분했고, 결정 기록 `1-5.md`도 “표를 받아 값을 내는 계산은 함수 안”이라고 인용했다. 표시 호출의 인자에서 실행되는 반올림 계산이 빠졌다.

**사소한 지적**

- **Task 1-6, 구조 문서.** `docs/architecture.md:224`는 `dataset.build`가 “이 코드를 부르지 않고 바뀌지 않았다”고 설명한다. `coffee/dataset.py:29`의 `adjusted_prices(close)`는 `coffee/rollover.py:94`에서 새 `roll_adjusted(close)`를 호출한다. 기존 데이터셋 함수의 소스와 결과는 그대로지만, 구조 문서의 호출 설명에는 새 공용 보정 함수가 빠져 있다.

**영향 범위**

- 기존 커피 경로가 유지되는 근거는 기본 인자의 `roll_adjusted`가 이전 `adjusted_prices`와 같은 날짜에 같은 보정을 한다는 점이다. `9e8d945`의 함수를 별도로 불러 탐색 캐시의 KC 종가 3,776행을 비교했다. `pd.testing.assert_frame_equal(..., check_exact=True)`가 `delivery_window`를 포함한 4개 열 모두에서 통과했다.
- 임시 사본에서 단일 모델의 KC 학습 마스크를 반전하자 모델 테스트 2개가 실패했다. 날짜 블록 판정이 행 단위 결과를 그대로 반환하도록 조건을 반전하자 날짜 단위 재표집 테스트 2개가 실패했다. 노트북의 P1 조건을 반전하자 합성 확인에서 `AssertionError`가 발생했다. 결정 기록의 전체 변이 결과는 19개 중 18개 포착이다. 남은 한 조건인 전체 학습 행의 두 클래스 여부는 그 부분집합인 KC 학습 행에 두 클래스가 있으면 성립한다.

**확인 못 한 것**

- 외부 원자료를 다시 받는 경로와 조건부 리허설 개봉은 실행 범위에서 제외했다. 노트북 사본 실행은 성공했으나, 커널 종료 시 하위 프로세스 조회와 별도 `ps` 확인은 샌드박스 권한으로 제한됐다. 노트북 셀 출력과 결과 JSON 비교는 완료했다.