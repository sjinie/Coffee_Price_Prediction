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
