PASS

**모드와 대상**  
Hard code 재확인. Run 5의 `bc0af7e..bc3582f`에서 Task 1-1·1-3·1-5를 검토했다. 이전 차단 세 건이 모두 해결됐고 새 차단 지적은 없다. 리뷰 전후 HEAD는 `0cbbff9`였고, 두 시점 모두 `git status --porcelain` 출력이 비어 있었다.

**실행한 명령과 결과**

| 명령 | 결과 |
|---|---|
| `PY -m pytest -p no:cacheprovider -q` | 269 passed, 17 skipped, 2 warnings. 총 286개로 Run 전 258개 이상 |
| `PY -m pytest -p no:cacheprovider tests/test_{sources,candidates,rollover,pooled,dataset,targets}.py` | 78 passed |
| `PY -m jupyter nbconvert --to notebook --execute <임시 사본> --output-dir <임시 폴더>` | 종료 코드 0. 코드 셀 6개 실행, 셀 오류 0개. `cmp` 종료 코드 0, 결과 JSON의 SHA-256 일치 |
| `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/17_pooled_softs_direction.ipynb` | `OK`, 종료 코드 0 |
| `git diff 3c8baea -- notebooks/period_openings.jsonl` 및 완료 기준 12의 보호 경로 비교 | 모두 출력 없음 |

`PY`는 `$HOME/.virtualenvs/coffee-price-prediction/bin/python`이다. 노트북 첫 셀은 사전 등록 커밋 및 계획과 일치했다. 재실행 결과는 후보 8개, 쌍 4개, 보조 판정 4개였다. 주 판정 통과는 커피만 0개, 묶음 0개였고 보조 판정은 1개가 통과했다. 종료 판정은 `종료`, 리허설 후보는 `없음`이었다.

**동작**

1. 노트북은 합성 확인을 먼저 실행한 뒤 캐시 원자료를 2019-12-31까지 잘라 `build_pooled`에 넘긴다. `notebooks/17_pooled_softs_direction.ipynb:392`, `:609–622`
2. `build_pooled`는 자산별 표를 만들고 날짜순으로 합친다. `coffee/pooled.py:64–73`
3. 자산별 표는 자기 교체일 규칙으로 종가를 보정하고, 원래 거래량을 같은 거래일 축에 맞춰 5·60행 이동평균의 로그 비율을 계산한다. `coffee/pooled.py:30–44`
4. 피처 16개는 자산별로 해당 행까지의 값만으로 표준화되고, 보정 가격과 종가로 만든 타깃과 결합된다. `coffee/pooled.py:23–27`, `:52–61`
5. 탐색은 fold를 검사한 뒤 같은 평가 행에서 커피만 학습한 모델과 묶음 학습 모델을 비교한다. 주 판정은 커피 행, 보조 판정은 다섯 자산 행을 사용한다. `notebooks/17_pooled_softs_direction.ipynb:148–166`, `:632–634`
6. 표시용 반올림은 `rounded` 안에서 실행되고, `save_explore`는 날짜 범위를 검사한 뒤 JSON을 저장한다. `notebooks/17_pooled_softs_direction.ipynb:272`, `:299–301`, `:1194–1198`, `:1235`

**차단 지적**  
없음. 1단계 판정 뒤 세 Task의 수정 결정 기록을 대조했다. 판정에 추가할 차단 사항은 없었다.

**사소한 지적**  
없음.

**영향 범위**  
원래 거래량의 날짜를 그대로 인덱스로 쓸 수 있는 근거는 노트북의 `load_sources`가 날짜 중복을 거부한다는 점이다. 임시 Parquet에 같은 날짜의 정상 종가 행과 결측 종가 행을 넣고 실제 `load_sources`를 호출해 `ValueError: prices: 날짜가 중복됩니다`를 확인했다. 탐색 캐시의 가격 파일 다섯 개는 각각 중복 날짜 0건, 종가 결측과 양수 거래량이 겹치는 행 0건이었다. 노트북 재실행의 결과 JSON과 저장된 표시 표도 기존 값과 일치했다.

**이전 지적의 해결 여부**

1. **해결 — Task 1-3, 완료 기준 3(f).** `_make_pooled_sources()`로 만든 SB 자료에서 2016-01-19 종가를 결측으로 두고 거래량만 `1`에서 `100000`으로 바꾸자 다음 거래일 `volume_chg`가 `-2.1612373`에서 `7.0018890`으로 바뀌었다. 두 값 모두 계획의 계산과 일치했다. 임시 사본에서 거래량 입력을 `indexed["volume"]`으로 되돌리고 `pytest tests/test_pooled.py -k includes_positive_volume`을 실행하자 `-1.1198403`과 기대값 `7.0018890`의 차이로 새 테스트가 실패했다.
2. **해결 — Task 1-1, 완료 기준 3(e).** `build_pooled`의 `roll_day`를 각 자산의 설정으로 직접 계산한 값과 비교한 결과 SB·CC·CT·OJ 모두 차이 0행이었다. 임시 사본에서 자산 하나씩 LTD 인자를 `9`로 바꾸자 네 변이 모두 `test_per_asset_cot_and_rollover_isolation_and_shared_dollar`가 실패했다. 이전 OJ 변이로 자료 경로 전체를 다시 실행한 결과는 `1 failed, 77 passed`였다.
3. **해결 — Task 1-5, 완료 기준 9.** 노트북 코드 셀을 `ast.parse`해 함수 밖의 `.round()`를 찾은 결과가 기존 `[('tables', 3), ('tables', 4), ('tables', 5)]`에서 기대값 `[]`로 바뀌었다. 표시 표의 값은 그대로였고, 재실행 결과 JSON도 바이트 단위로 일치했다.

**확인 못 한 것**  
DB 테스트 17개는 건너뛰었다. 노트북 커널 종료 중 `psutil`의 하위 프로세스 조회가 권한 제한을 받았다. 노트북 출력 파일과 결과 JSON 검증은 완료했다. 원자료 재수집과 리허설·봉인 구간 개봉은 재확인 범위에서 제외했다.