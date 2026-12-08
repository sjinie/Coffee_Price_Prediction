# 루프 1 기계적 검사 (Orchestrator, 2026-12-03)

기준 커밋 `cec1b5c`, 검사 시점 HEAD `6ca2cc2`.

| 검사 | 결과 |
|---|---|
| 전체 테스트 `PY -m pytest` | 144 passed, 17 skipped (DB 테스트는 `COFFEE_TEST_DATABASE_URL`이 없어 건너뜀) |
| 커밋의 `Task:` 줄과 파일 범위 | 워커 커밋 24개 모두 그 Task의 수정 가능한 파일과 결정 기록 안 |
| 구현 Task(1-3, 1-4, 1-7, 1-8)가 테스트 파일을 고쳤는지 | 고치지 않음 |
| 바닥 기준(억제 주석, 건너뛰기, 빈 예외 처리) | 없음. 새 `except` 두 곳은 `SourceError`로 다시 올리거나 기록 뒤 다시 올림 |
| 결정 기록 8개 | 모두 채워져 커밋됨 |
| `notebooks/period_openings.jsonl` | 없음 |
| 비밀값 | `tests/test_candidates.py`의 가짜 값(`secret-key`)뿐. `.gitignore`가 `.env`, `.env.*`를 덮음 |
| 지운 심볼 | 없음. `price_features`, `update_all`, `load_sources`는 시그니처에 선택 인자만 더함 |
| 스키마·API·파이프라인 파일 | 바뀌지 않음 |
| 운영 출력 불변(완료 기준 13) | `git archive main`과 이 브랜치에서 같은 `data/sources`로 동결 모델 `2026-10-06`의 예측(기준일 2026-09-09–2026-12-02의 60일 × 3지평 = 180행)을 계산. 두 출력 JSON의 SHA-256이 모두 `b6024eba8efc36320f2b5d4aeac7b062c77b99899b235951dcb2fc31124563f4` |

확인 못 함: 의존성 감사(`pip-audit` 미설치, 이번 루프에 새 의존성 없음), DB 테스트 17개.

## 리뷰 수정 뒤 다시 (Orchestrator, 2026-12-03)

검사 시점 HEAD `0f820c7`. 리뷰 수정 커밋은 `77f2007..0f820c7`.

| 검사 | 결과 |
|---|---|
| 전체 테스트 | 158 passed, 17 skipped |
| 커밋의 `Task:` 줄과 파일 범위(`cec1b5c..HEAD` 전체) | 모두 그 Task의 수정 가능한 파일과 결정 기록 안 |
| 구현 Task가 테스트 파일을 고쳤는지 | 고치지 않음 |
| 바닥 기준 | 없음 |
| `notebooks/period_openings.jsonl` | 없음 |
| 운영 출력 불변(완료 기준 13) | 같은 방법으로 다시 계산. 180행, SHA-256 `b6024eba8efc36320f2b5d4aeac7b062c77b99899b235951dcb2fc31124563f4`로 `main`과 같음 |
| 수집 명령(완료 기준 1) | `PY -m coffee.sources`를 2026-12-03 09시대 UTC에 실행, 종료 코드 0. 출력 아래 |
| `git ls-files -- data .env` | 비어 있음 |

```
prices: ok, 마지막 날짜 2026-12-02
fx_cop: ok, 마지막 날짜 2026-12-02
macro_brl: ok, 마지막 날짜 2026-11-23
macro_rate: ok, 마지막 날짜 2026-12-01
macro_oil: ok, 마지막 날짜 2026-12-01
macro_freight: ok, 마지막 날짜 2026-10-01
enso: ok, 마지막 날짜 2026-09-01
weather_br_sul_minas: ok, 마지막 날짜 2026-12-01
weather_br_cerrado: ok, 마지막 날짜 2026-12-01
weather_br_alta_mogiana: ok, 마지막 날짜 2026-12-01
weather_co_huila: ok, 마지막 날짜 2026-12-01
weather_co_caldas: ok, 마지막 날짜 2026-12-01
weather_co_antioquia: ok, 마지막 날짜 2026-12-01
candidate_dollar: ok, 마지막 날짜 2026-12-02
candidate_vix: ok, 마지막 날짜 2026-12-01
candidate_cot: ok, 마지막 날짜 2026-11-24
prices: 마지막 날짜 2026-12-02, 마감된 최신 거래일 2026-12-02
```

(위에는 `update_all`의 운영 형식 줄 `  <이름>: ok` 16줄이 먼저 찍힌다.) 헤알(`macro_brl`)은 9일 늦다. 사유는 루프 2의 문서 Task가 개발 기록에 적는다.

## 재확인 뒤의 수정 검증 (Orchestrator, 2026-12-03)

재확인(`reviews/1-code-2.md`)의 차단 3건을 고친 뒤, 사용자 결정에 따라 세 번째 리뷰 대신 Orchestrator가 실행으로 검증했다. 검사 시점 HEAD `0a2f439`.

| 검사 | 결과 |
|---|---|
| 전체 테스트 | 162 passed, 17 skipped |
| 파일 범위, 구현 Task의 테스트 수정, 바닥 기준 | 문제 없음 |
| 운영 출력 불변 | 180행, SHA-256 `b6024eba8efc36320f2b5d4aeac7b062c77b99899b235951dcb2fc31124563f4`로 `main`과 같음 |
| `notebooks/period_openings.jsonl` | 없음 |

첫 리뷰의 재현(`PYTHONPATH=. PY evidence/loop1-review-repro.py opening broken cot price f1`):

```
opening: ['RuntimeError', 'BrokenBarrierError'] entries: 1
broken store: [('broken', 'failed', None), ('next', 'ok', '2019-01-02')] next saved: True
malformed COT: [{'source': 'candidate_cot', 'status': 'failed', 'error': 'SourceError: COT 응답에 빈 값이 있음'}] file unchanged: True noncomm_long: 69517.0
prices: 마지막 날짜 2019-12-03, 마감된 최신 거래일 2019-12-02
가격이 마감된 최신 거래일보다 늦은 날짜다(마감 전 봉이나 미래 날짜)
CLI exit: 1
F1-only failure: {'pass_auc': True, 'pass_f1': False, 'pass_brier': True, 'passed': False}
```

(`opening`의 `BrokenBarrierError`는 재현 스크립트가 두 채점 호출을 장벽에서 만나게 하는데 이제 하나만 채점하기 때문이다. 기록은 한 줄이다.)

재확인의 재현(`PYTHONPATH=. PY evidence/loop1-recheck-repro.py interrupt serialization cot store`):

```
interrupt first: KeyboardInterrupt score calls: [2] log rows: 1
interrupt retry: RuntimeError score calls: [2] log rows: 1
serialization first: TypeError score calls: [2] log rows: 1
serialization retry: RuntimeError score calls: [2] log rows: 1
empty_numeric result: SourceError same bytes: True
empty_body result: SourceError same bytes: True
nat_date result: SourceError same bytes: True
bad_quotes result: ParserError same bytes: True
broken: failed, 마지막 날짜 None
next: ok, 마지막 날짜 2019-12-02
prices: 마지막 날짜 2019-12-02, 마감된 최신 거래일 2019-12-02
main exit: 1
next saved: True
```

남은 것: `bad_quotes`(따옴표가 깨진 COT 응답)는 `SourceError`가 아니라 pandas `ParserError`로 끝난다. 파일은 보존되고 `update_all`이 `failed`로 잡는다. 리뷰 지적 밖이라 고치지 않았다.
