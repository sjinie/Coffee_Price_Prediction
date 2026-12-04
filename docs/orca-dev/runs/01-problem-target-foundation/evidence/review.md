# 검토 단계 증거 (Orchestrator, 2026-12-04)

검토 시점 HEAD `cb2294b`. 모든 명령은 이 시점에 다시 실행했다. `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`.

## 완료 기준별 확인

| 기준 | 확인 | 증거 |
|---|---|---|
| 1. 수집 명령의 소스별 상태와 마지막 날짜, 가격 = 마감된 최신 거래일, 늦은 소스의 사유, `data/`·`.env` 비추적 | 확인함 | `loop1-mechanical.md` "리뷰 수정 뒤 다시"의 수집 출력(2026-12-03, 종료 코드 0, 16개 ok, 가격 2026-12-02 = 마감된 최신 거래일). 헤알 지연 사유는 `docs/development_log.md` 35번. `git ls-files -- data .env` 0줄 |
| 2. 보정 가격 함수와 (a)–(d) 테스트 | 확인함 | `PY -m pytest tests/test_rollover.py …` 포함 90 passed. (d)는 `tests/test_dataset.py::test_build_leaves_the_raw_price_file_unchanged`(파일 SHA-256)와 `test_rollover.py`(입력 계열) |
| 3. 보정 방법·한계·교체일 목록·전후 비교·확인하지 못한 교체 수·평가 창 비율 | 확인함 | 노트북 10 재실행(종료 코드 0). "거래량 급증일과 LTD가 일치한 건수: 106/109건(직접 확인 1건 포함) … 간접 근거도 없는 미확인: 3건" |
| 4. 기본 타깃 세 가지와 (a)–(d) 테스트 | 확인함 | `tests/test_targets.py` 포함 90 passed |
| 5. 선택 규칙의 계산 전 등록과 커밋 순서, 정상성·자기상관·분산 표, Working 효과, 고른 기본 타깃 | 확인함 | `git log --reverse -- notebooks/11_…`: `e741be5`(마크다운 셀 하나) → `85e1005` → `8a10c0f` → `cb2294b`. 첫 셀은 계속 같다. 기본 타깃 `z_h`. 오류 시세 분기는 아래 "루프 2 재확인 뒤 수정의 검증" |
| 6. 가설 H1–H6의 계산 전 등록과 결과가 노트북·개발 기록에 | 확인함 | 노트북 11, `notebooks/results/hypotheses.json`, `docs/development_log.md` 36번(리뷰어가 세 곳의 수치 일치를 확인, `reviews/2-code-2.md`) |
| 7. 피처 정상성 표와 비정상 피처의 처리 | 확인함 | 노트북 12, `notebooks/results/feature_stationarity.json`(75개: 정상 46, 비정상 27, 판단 불가 2) |
| 8. 탐색·리허설·봉인 분할과 (a)–(d) 테스트 | 확인함 | `tests/test_validation.py` 포함 90 passed |
| 9. 리허설·봉인을 열지 않음, 노트북 통계가 2019-12-31까지 | 확인함 | `notebooks/period_openings.jsonl` 없음. 노트북 10–12 재실행의 마지막 셀이 데이터셋 입력·출력 상한과 통계에 쓴 기준일·목표일 최댓값 2019-12-31을 출력하고 `assert` 통과 |
| 10. 2분류 판정 함수와 테스트 | 확인함 | `tests/test_validation.py` 포함 90 passed |
| 11. 추가 데이터 조사 표에 다섯 후보 | 확인함 | 노트북 12의 마크다운에 투기 포지션, 달러 인덱스, 원월물, 브라질 수출량, 인증 재고, VIX, `DTWEXBGS`를 바꾼 이유가 있음 |
| 12. 후보 최대 3개의 수집기·시점 규칙·테스트, 수집 파일의 기간 | 확인함 | `candidate_cot` 1,143행 2005-01-04–2026-11-24, `candidate_dollar` 5,520행 2005-01-03–2026-12-02, `candidate_vix` 5,685행 2005-01-03–2026-12-01. 시점 규칙 테스트는 90 passed에 포함 |
| 13. 운영 출력 불변 | 확인함 | `git archive main`과 HEAD에서 같은 `data/sources`로 동결 모델 `2026-10-06`의 예측 180행(기준일 2026-09-09–2026-12-02 × 3지평). SHA-256 둘 다 `b6024eba8efc36320f2b5d4aeac7b062c77b99899b235951dcb2fc31124563f4`. 리뷰어도 2019년까지 자료로 따로 확인(`ec77e33d…`, `reviews/2-code-2.md`) |
| 14. pytest, 프론트 테스트·빌드, 테스트 수 | 확인함 | `PY -m pytest` 162 passed, 17 skipped(DB, `COFFEE_TEST_DATABASE_URL` 없음). 테스트 수 89 → 179(DB 없이 72 → 162). `npm test` 22 pass 0 fail, `npm run build` 성공 |
| 15. 새 노트북 재실행, 새 함수의 호출, 01–07 불변 | 확인함 | 노트북 셋 종료 코드 0. 새 함수 26개 모두 정의 밖에서 쓰임(`loop2-mechanical.md`). `git diff --stat main -- 'notebooks/0*.ipynb'` 비어 있음 |
| 16. architecture·AGENTS·development_log | 확인함 | "보정 가격": architecture 9곳, AGENTS 1곳, development_log 4곳. "봉인": architecture 5곳, AGENTS 1곳. 개발 기록 32–36번 |

## 루프 2 재확인 뒤 수정의 검증 (리뷰어의 재현을 그대로)

노트북 11과 `common.py`를 저장소 밖 폴더 두 곳에 복사해 실행했다(결과 JSON이 그 폴더의 `results/`에 쓰여 저장소를 건드리지 않는다).

- 그대로 실행: 종료 코드 0. 결과 JSON이 커밋된 `notebooks/results/hypotheses.json`과 바이트 단위로 같다(`cmp` 출력 없음).
- `spike_table = find_spikes(...)` 앞에 `data.loc["2018-11-20", "log_price"] += 1.0`을 넣은 사본: 종료 코드 0. JSON의 `"기본 타깃": null`, `"오류 시세 날": [{"날짜": "2018-11-20", "보정 로그 가격": 5.0170, "직전 대비 변화": 0.9848}]`. 결론 셀이 "2006–2019년에 오류 시세 규칙에 걸린 날이 1일 있어 세 후보 모두 조건 2를 '왜곡 있음'으로 판정했다. 커피 가격은 고치지 않으므로 처리 방법을 사용자에게 올린다"를 출력.

## 의도와 구조에서 본 것

- 명세의 목표(타깃·검증 토대)를 채웠다. 예측 모델은 바꾸지 않았고 예측 성능도 아직 재지 않았다. 사용자의 처음 요청("예측 수준을 높이고 싶다")에는 Run 2 이후에 답한다. PR 본문에 이 점을 적는다.
- 새 코드는 모듈 넷 407줄(`rollover.py` 74, `targets.py` 64, `validation.py` 230, `dataset.py` 39)과 `sources.py`·`features.py`의 추가다. `validation.py`가 가장 큰데, 잠금과 예외 경로가 리뷰에서 두 번 차단 지적을 받은 결과다.
- 운영 경로와 연구 경로가 Run 6까지 함께 있다(데이터셋을 만드는 방법이 둘). 계획의 형태 비교에서 의도한 중간 상태다.
- 막는 문제 없음. 사소한 것은 아래에 둔다.

## 사소한 것 (남은 일로 넘김)

- 따옴표가 깨진 COT 응답은 `SourceError`가 아니라 pandas `ParserError`로 끝난다(파일은 보존, 수집 결과는 `failed`).
- 문서 커밋 `7279810`은 `Task: 2-4`가 git trailer로 읽히지 않는다(`git log --grep`으로는 찾힘). 이후 문서 커밋 `39e3fd6`은 trailer로 넣었다.
- DB 테스트 17개는 이 Mac에서 돌리지 못했다. CI가 돌린다.
- 회귀 테스트 `test_build_dataset_output_is_unchanged_by_this_run`의 고정값은 Mac에서만 확인했다(상대 오차 1e-9). Linux CI에서 처음 돈다.
