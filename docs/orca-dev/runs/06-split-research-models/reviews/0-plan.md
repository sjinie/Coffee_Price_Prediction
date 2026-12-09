PASS

- **모드와 대상:** `plan` 모드 — [spec.md](file:///Users/sj/orca/workspaces/Coffee_Price_Prediction/logperch/docs/orca-dev/runs/06-split-research-models/spec.md), [plan.md](file:///Users/sj/orca/workspaces/Coffee_Price_Prediction/logperch/docs/orca-dev/runs/06-split-research-models/plan.md) (프로젝트 기준: [project.md](file:///Users/sj/orca/workspaces/Coffee_Price_Prediction/logperch/docs/orca-dev/project.md), 분야 문서: `interfaces.md`, `migration.md`의 `## 설계할 때`)

- **실행한 명령과 결과:**
  1. `python3` AST 분석([coffee/models.py](file:///Users/sj/orca/workspaces/Coffee_Price_Prediction/logperch/coffee/models.py)): 최상위 정의 65개, import 14개 확인. 계획의 잔류 22개(줄 번호 전원 일치)·이동 43개 분할에 누락·중복·초과 없음. 두 파일의 계획된 import 블록에 미사용 import 0건, 누락 참조는 예외로 명시된 `_build_model_spec -> RESEARCH_MODELS` 1건뿐. 기준 파일의 비-dunder 최상위 이름 79개(정의 65 + import 14)가 모두 이동 후 `models.py` 또는 `research_models.py`에 존재함을 확인.
  2. `python3` 번들 바이트 스캔(`model_artifacts/{2026-10-06,2026-12-08,2026-12-08b}/distribution/*.joblib`): 세 번들의 9개 joblib 파일에서 참조하는 `coffee/models.py` 심볼이 `DistributionModel`, `HorizonDistributionModel`, `ForecastCombinationModel`, `TargetScaledModel`, `CatBoostModel` 5개뿐임을 확인.
  3. `python3` 저장소 스캔(`coffee/`, `tests/`, `notebooks/`): `coffee/pipeline.py`는 `buy_signal, load_bundle`만 import하고, `coffee/portfolio.py`는 `HAR_FEATURES`만 import하며(`models.py` 잔류), `coffee/api.py`·`coffee/db.py`는 `coffee.models`를 import하지 않음. `models import *`, `dir(models)`, `models.__dict__` 등 `__getattr__` 우회·깨짐 패턴 0건.
  4. `python3` 임시 프로토타입(`/tmp` 임시 디렉터리): `models.py`의 `__getattr__`(dunder 가드 포함) + `_build_model_spec` 지연 import + `research_models.py` 상단 `from .models import ...` 구조로 6개 시나리오(선행 import 순서 2종, dunder 조회 시 `research_models` 미적재, `is` 동일성, 미존재 이름의 `ImportError`/`AttributeError`, `_build_model_spec` 호출) 모두 종료 코드 0 통과(`CHECK1-OK` ~ `CHECK6-OK`).
  5. `tests/test_horizon_modeling.py` 끝 개행 확인(`Ends with newline: True`), `docs/development_log.md` 마지막 항목 `## 53.` 확인, `DistributionModel`·`HorizonDistributionModel`의 `distribution`/`quantiles`/`prob_up`/`spread` 메서드 존재 확인, `coffee/sources.py`의 `load_sources(directory=...)` 및 `coffee/dataset.py`의 `build_serving_dataset(sources)` 인자·경로 계약 확인.
  6. `git status -s`, `$HOME/.virtualenvs/coffee-price-prediction/bin/python --version`, `ls -la data/`: 샌드박스 외부 경로 접근 제한으로 실패(아래 "확인 못 한 것").

- **차단 지적:** 없음.

- **사소한 지적:**
  1. **[계획]** [plan.md](file:///Users/sj/orca/workspaces/Coffee_Price_Prediction/logperch/docs/orca-dev/runs/06-split-research-models/plan.md#L183) Task 2 수락 기준 1의 `(나)` 문구: `check_move.py`의 `(나)`가 "그 본문이 기준 파일에서 참조하던 모듈 수준 이름이 옮겨 간 파일의 모듈 수준(정의와 import)에 모두 있고"라고 적혀 있으나, `(가)`에서 예외로 둔 `_build_model_spec`은 기준 파일에서 모듈 수준 이름 `RESEARCH_MODELS`를 참조하고 이동 후에는 함수 내부 지연 import(`from .research_models import RESEARCH_MODELS`)로 바뀌어 `models.py` 모듈 수준에는 없다. `(나)`에서도 `_build_model_spec`의 `RESEARCH_MODELS` 예외를 함께 명시하면 구현 시 불필요한 혼선을 줄일 수 있다.
  2. **[계획]** [plan.md](file:///Users/sj/orca/workspaces/Coffee_Price_Prediction/logperch/docs/orca-dev/runs/06-split-research-models/plan.md#L208) Task 2 수정 가능한 파일 수: 총 6개(`coffee/models.py`, `coffee/research_models.py`, `tests/test_horizon_modeling.py`, `evidence/check_move.py`, `evidence/predictions-after.txt`, `evidence/after-move.txt`)로 5개를 1개 넘는다. 다만 실제 코드·테스트·스크립트는 4개이고 나머지 2개는 검증 명령 출력 리다이렉션 파일이며, 이동과 검증이 한 단위로 묶여 있어 분리할 필요는 없다.

- **확인 못 한 것:**
  - 샌드박스 권한 제한으로 워크트리 `.git`이 가리키는 상위 저장소(`git status`), 외부 venv(`$HOME/.virtualenvs/coffee-price-prediction/bin/python`), 심볼릭 링크된 로컬 데이터(`data -> /Users/sj/Workspace/Coffee_Price_Prediction/data`)에는 직접 접근·실행하지 못했다. 이에 따라 기준 커밋 `76421e3`의 실제 커밋 내용과 현재 `pytest` 수집 수(313개), 로컬 `data/sources/`의 실제 존재 여부 및 `2026-10-06` 번들의 전체 피처 충족 여부는 파일·메타데이터·AST 확인으로 대체했다.

- **참고:**
  - 명세의 수준 판정(Medium), 영향 분야(`interfaces.md`, `migration.md`)의 `## 설계할 때` 요구 사항(어댑터 방식, 권고 유지 및 날짜 미설정, 되돌리기 경로, `__getattr__` 계약과 성능·오류·불변 조건), 9개 완료 기준과 Task 1 → 2 → 3 매핑, 파일 범위 비중복, `docs/architecture.md`의 두 표(`## 모듈`, `## 운영과 따로 있는 연구 경로`) 동시 반영 계획 모두 저장소 상태와 잘 맞물린다.