# 프로젝트 기준

프로젝트 셋업 단계에서 Coordinator가 사용자와 정한다. 모든 Run의 Coordinator, Worker, Reviewer가 읽는다. 사용자가 언제든 직접 고칠 수 있다. 다만 변경을 통과시키려고 기준을 낮추지 않는다.

설정 파일과 스크립트에서 바로 알 수 있는 것은 다시 적지 않고 위치만 가리킨다.

- 확정한 날짜: 2026-12-03 (2026-12-10에 테스트 수와 동결 모델 표기를 지금 값으로 고쳤다. 2026-12-11에 노트북 26·27의 테스트 2개를 반영했다)

## 명령

Python은 저장소 밖 venv를 쓴다. 아래에서 `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다. 프로젝트 안에 `.venv`를 만들지 않는다.

| 용도 | 명령 | 언제 돌리나 |
|---|---|---|
| 전체 테스트 (Python) | `PY -m pytest` — DB 없이 301 passed, 20 skipped, 약 2분 20초. CI는 `COFFEE_TEST_DATABASE_URL`을 주고 torch 없이 돌린다. 2026-12-10에 312 passed, 2 skipped였고(건너뛰는 2개는 torch가 필요한 테스트), 그 뒤 torch가 필요 없는 테스트 2개를 더했다 | 검증, 검토 |
| 일부 테스트 | `PY -m pytest tests/test_<이름>.py -k <이름>` | Worker의 조각마다 |
| 전체 테스트 (프론트) | `cd frontend && npm test` — 24 passed | `frontend/`를 고쳤을 때 |
| 타입 검사 | 없음. 추가하지 않는다 | – |
| 린트 | 없음. 추가하지 않는다 | – |
| 빌드 | `cd frontend && npm run build`. Docker 빌드 세 개는 CI(`.github/workflows/ci.yml`)가 한다 | 작업 끝(프론트), CI(Docker) |
| 화면 자료 갱신 | `PY -m coffee.portfolio` → `frontend/src/research-data.json` | 예측 방법을 바꿨을 때 |
| 원자료 수집 | `PY -m coffee.sources` → `data/sources/*.parquet`. `.env`의 `FRED_API_KEY`가 필요하다 | 노트북을 다시 실행하기 전 |
| 앱 실행 | 로컬 전체: `docker compose up -d --build` → http://localhost:8080 (`.env` 필요, `.env.example` 참고). 화면만: `cd frontend && API_TARGET=<운영 주소> npx vite` | 검토 |

## 코드 스타일

- **따르는 문서와 설정:** `AGENTS.md`(작업 규칙 전체), `docs/architecture.md`(구조와 데이터 계약).
- **설정에 없는 규칙:**
  - 학부 졸업생이 읽고 설명할 수 있는 코드를 우선한다. 필요 없는 프레임워크·추상화·서비스·의존성을 추가하지 않는다.
  - 주석·문서·표·그래프는 한국어로 쓴다.
  - 실험은 계산 전에 후보와 판단 규칙을 노트북 첫 셀에 적는다. 결과를 본 뒤 규칙을 바꾸면 그 사실을 기록한다.
  - 모델 비교는 같은 날짜·같은 지평의 기준선과 한다. 한 번 본 평가 구간을 미사용 test라고 부르지 않는다.

## 경계

- **구성과 의존 방향:**
  - `notebooks/` → `coffee/`. 노트북과 일일 배치가 같은 `coffee.features`·`coffee.models`를 쓴다. 노트북 전용 피처 계산을 따로 만들지 않는다.
  - `coffee/pipeline.py`, `coffee/api.py` → 나머지 `coffee` 모듈. SQL은 `coffee/db.py`와 `coffee/schema.sql`에만 둔다. `db.py`와 `api.py`는 API 이미지용이라 pandas·torch 없이 동작해야 한다.
  - `frontend/` → API 응답, 모델 metadata, `research-data.json`, `research.js`. 화면이 예측 방법에 따라 달라지는 내용은 이 넷에서만 온다.
- **고치면 안 되는 곳:**
  - `data/old_data/`, `data_code/old_code/`, `docs/old_docs/`: 이전 버전의 기록이다. 지우거나 고치지 않는다.
  - `model_artifacts/`의 세 버전(`2026-10-06`, `2026-12-08`, `2026-12-08b`): 동결 모델이다. 운영은 `2026-12-08b`를 읽는다(`configs/settings.yaml`의 `model_version`). 예측을 정하는 값(모델 파일, 매수 기준, 피처, 벌점)을 바꾸지 않는다. 새 모델은 새 버전 폴더로 동결한다(개발 기록 30).
  - 이미 해시로 등록한 노트북의 사전 등록 셀: 지난 실험의 기록이다. 새 실험은 새로 등록한다.
  - 운영 VM과 운영 DB: Run은 건드리지 않는다.
- **드러나지 않는 함정:**
  - `main`에 병합하면 다음 일일 배치(`.github/workflows/daily.yml`)가 그 코드로 운영 DB에 쓴다. API·화면은 VM에 따로 배포해야 바뀌지만 파이프라인은 병합이 곧 배포다.
  - 수집 데이터(`data/`)와 `.env`는 git에 없다. 없는 환경에서는 노트북과 `coffee.portfolio`를 실행할 수 없다.
  - 예측 방법을 바꾸면 화면 자료도 같은 변경에서 고쳐야 한다(`AGENTS.md` '예측 방법을 바꿀 때'). `tests/test_portfolio.py`가 어긋남을 잡는다. 테스트를 고쳐 통과시키지 않는다.

## 품질 기준

### 바닥 기준

설치 없이 항상 적용한다.

- 새 억제 주석을 넣지 않는다. (`# noqa`, `# type: ignore`, `eslint-disable` 등)
- 빈 구현과 빈 `except`를 남기지 않는다.
- 테스트를 건너뛰게 하거나 지우지 않는다. 꼭 그래야 하면 이유를 결정 기록에 쓴다.
- 비밀값을 코드에 넣지 않는다. 로그·예외·URL·커밋에도 남기지 않는다.
- 변경을 통과시키려고 이 문서의 기준을 낮추지 않는다.

### 수치 기준

| 항목 | 규칙과 이유 | 확인 명령 | 언제 | 실패하면 |
|---|---|---|---|---|
| Python 테스트 | 모두 통과. 시점 규칙과 DB 계약을 테스트가 지킨다 | `PY -m pytest` | 작업 끝 | 막음 |
| 프론트 테스트·빌드 | 모두 통과 | `cd frontend && npm test && npm run build` | `frontend/`를 고친 작업 끝 | 막음 |
| CI | python·frontend·docker 세 작업 통과 | PR의 CI 결과 | CI | 막음 |

### 측정만 하는 것

| 지표 | 지금 값 | 방향 |
|---|---|---|
| pytest 테스트 수 | 321 (DB 없이 301 + DB 20) | 줄지 않게 |
| 프론트 테스트 수 | 24 | 줄지 않게 |

커버리지는 재지 않는다. `pytest-cov`를 새 의존성으로 넣지 않기로 했다(주니어 포트폴리오에 필요한 수준을 넘는다). 대신 새 로직에는 테스트를 함께 쓴다.

### 예외

| 규칙 | 경로 | 이유 | 담당 | 만료일 |
|---|---|---|---|---|

## 도메인 문서

- **구조:** 단일. 이 프로젝트는 용어와 결정을 이미 `docs/architecture.md`(현재 구조·데이터 계약)와 `docs/development_log.md`(시행착오와 의사결정, 번호 붙은 항목)에 적고 있다. `GLOSSARY.md`와 `docs/adr/`를 새로 만들지 않고, 용어는 architecture.md에, 설계 결정은 development_log.md의 새 항목으로 적는다.

## 늘 걸리는 분야

없음. 다만 모든 Run은 `AGENTS.md` '데이터와 시점'의 규칙(각 값이 언제 알려졌는지, 학습 구간 밖 정보 차단)을 리뷰 기준에 넣는다.

## 배포

- **병합 뒤 배포를 맡는 것:** 파이프라인은 `daily.yml`이 `main`의 코드로 매일 실행한다. API·화면은 사용자가 `docs/architecture.md` '배포와 되돌리기' 절차로 VM에 수동 배포한다. Run은 배포하지 않는다.
