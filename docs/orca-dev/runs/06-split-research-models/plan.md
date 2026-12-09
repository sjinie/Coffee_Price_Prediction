# 계획: `coffee/models.py`를 서빙용과 연구용으로 나눈다

기준 커밋은 `76421e3`이다. `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`, `RUN`은 `docs/orca-dev/runs/06-split-research-models`다.

## 설계

### 구성 요소와 책임

| 파일 | 상태 | 책임 |
|---|---|---|
| `coffee/models.py` | 줄어든다 (2,011줄 → 600줄 안팎) | 동결 번들이 쓰는 모델과 그 헬퍼, 번들 저장·읽기, 옮긴 이름을 찾아 주는 `__getattr__` |
| `coffee/research_models.py` | 새로 생긴다 (1,400줄 안팎) | 동결 번들이 쓰지 않는 모델 전부와 등록표 `RESEARCH_MODELS` |
| `tests/test_horizon_modeling.py` | 테스트 하나를 끝에 더한다 | 연구 모듈이 필요할 때만 읽히는지, 어느 쪽을 먼저 import해도 되는지 |
| `RUN/evidence/predict_hashes.py` | 새로 생긴다 | 세 번들의 예측 해시와 번들이 찾는 클래스 목록을 출력한다(완료 기준 2, 8) |
| `RUN/evidence/check_move.py` | 새로 생긴다 | 본문이 글자 그대로 옮겨졌는지, 이름이 모두 남았는지 검사한다(완료 기준 4, 6) |
| `docs/architecture.md`, `docs/development_log.md` | 고친다 | 두 모듈의 역할과 가르는 기준, 이번 변경의 이유 |

**어느 정의가 어디에 있는가.** 기준 커밋의 `models.py`에는 최상위 정의가 65개 있다. 아래 22개가 `models.py`에 남고 나머지 43개가 `research_models.py`로 간다. 목록은 기준 파일을 AST로 읽어, 남길 뿌리(`Naive`, `buy_signal`, `price_range`, `save_bundle`, `load_bundle`, 번들의 다섯 클래스, `_build_model_spec`)에서 이름 참조를 따라가 얻었다. `_build_model_spec`이 `RESEARCH_MODELS`를 참조하는 한 줄만 따라가지 않았다(아래 "결정" 1).

- **`models.py`에 남는 22개 (기준 파일의 줄 번호):** `Naive`(28), `HAR_FEATURES`(134), `buy_signal`(366), `Z80`(377), `price_range`(380), `LEVELS`(391), `CLIP`(392), `DistributionModel`(395), `_sha256`(520), `_json_safe`(524), `save_bundle`(535), `load_bundle`(552), `_fit_scaler`(568), `_transform_scaled`(578), `_inner_year_folds`(598), `CatBoostModel`(693), `TargetScaledModel`(1432), `ForecastCombinationModel`(1563), `crps_from_shape`(1810), `_expanding_oos_splits`(1825), `HorizonDistributionModel`(1846), `_build_model_spec`(2004).
- **`research_models.py`로 가는 43개:** `Momentum`, `RidgeModel`, `LightGBMModel`, `_moving_average`, `DLinearModel`, `ScaledReturn`, `ShrunkReturn`, `RETURN_ALGORITHMS`, `RETURN_DEFAULTS`, `return_model`, `describe_return`, `LogisticModel`, `LightGBMClassifier`, `BASE_CLASSIFIERS`, `ThreeClassModel`, `TrendOnlyModel`, `BundlePairModel`, `PooledPairModel`, `ShrunkProbability`, `_make_windows`, `RandomForestModel`, `RandomForestClassifierModel`, `CatBoostClassifierModel`, `_ScaledLinearBase`, `ZeroInterceptRidgeModel`, `ElasticNetModel`, `HuberLinearModel`, `CompactDLinearModel`, `PyTorchDLinearModel`, `_chronological_split`, `_train_torch_net`, `_PyTorchWindowBase`, `PyTorchTemporalCNNModel`, `PyTorchITransformerModel`, `NeuralCRPSVolatilityModel`, `NeuralQuantileRangeModel`, `PLSModel`, `OverlapThinnedBaggingModel`, `RollingWindowModel`, `CausalFeatureSelectorModel`, `CalibratedClassifierModel`, `DistributionEvalModel`, `RESEARCH_MODELS`.

두 파일 모두 정의의 순서는 기준 파일에서의 상대 순서를 그대로 둔다. 클래스 본문과 기본 인자가 import할 때 평가되므로 순서를 바꾸면 깨질 수 있고, 순서가 같아야 전후를 눈으로 대조하기 쉽다.

### 경계와 인터페이스

**`coffee/models.py`의 import 블록.** 남는 정의가 쓰는 것만 둔다.

```python
import copy
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.special import ndtr

from .evaluate import crps_normal
```

**`coffee/research_models.py`의 import 블록.** `torch`, `chronos`, `catboost`, `lightgbm`은 여기에 두지 않는다. 기준 파일에서 함수 안에 있던 import는 그 자리에 그대로 둔다.

```python
import copy

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .evaluate import LOOKBACK
from .models import (CLIP, HAR_FEATURES, LEVELS, CatBoostModel, DistributionModel, ForecastCombinationModel,
                     HorizonDistributionModel, TargetScaledModel, _build_model_spec, _expanding_oos_splits,
                     _fit_scaler, _inner_year_folds, _transform_scaled)
from .targets import three_class
```

`from .models import` 목록의 13개는 옮긴 정의가 참조하는 `models.py`의 이름 전부다. 모두 `models.py`에 직접 정의되어 있어 `__getattr__`을 거치지 않는다.

**`models.py`에 새로 더하는 `__getattr__`.** 파일의 마지막 정의로 둔다.

```python
def __getattr__(name: str):
    """옮긴 연구용 이름을 처음 찾을 때 research_models에서 가져온다.

    노트북과 테스트의 `from coffee.models import …`를 그대로 두기 위해서다. 일일 배치는 이 함수를 거치지 않는다.
    """
    if name.startswith("__"):
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from . import research_models
    return getattr(research_models, name)
```

- 입력은 `coffee.models`에 직접 없는 속성 이름이다. 출력은 `coffee.research_models`의 같은 이름의 객체다. 같은 객체이므로 `coffee.models.PooledPairModel is coffee.research_models.PooledPairModel`이 참이다.
- 어디에도 없는 이름이면 `AttributeError`가 난다. `from coffee.models import 없는이름`은 지금처럼 `ImportError`가 된다.
- 밑줄 두 개로 시작하는 이름은 연구 모듈을 읽지 않고 바로 `AttributeError`를 낸다. import 기계와 pickle이 `__path__`, `__all__` 같은 이름을 찔러 볼 때 연구 모듈이 딸려 읽히지 않게 하기 위해서다.
- 비용: 옮긴 이름을 처음 찾을 때 `research_models.py`를 한 번 import한다(sklearn 포함). 그 뒤는 `sys.modules`에서 온다.

**`_build_model_spec`의 바뀐 본문.** 한 줄만 더한다. 나머지는 기준과 글자 그대로 같다.

```python
def _build_model_spec(spec):
    """JSON 직렬화용 {"class": 이름, "params": ...} 명세를 모델 객체로 바꾼다."""
    if not isinstance(spec, dict):
        return spec
    from .research_models import RESEARCH_MODELS  # 등록표에 연구용 클래스가 함께 있어 쓸 때 가져온다
    cls_name = spec["class"]
    if cls_name not in RESEARCH_MODELS:
        raise KeyError(f"알 수 없는 연구 모델 명세입니다: {cls_name!r}")
    return RESEARCH_MODELS[cls_name](**copy.deepcopy(spec.get("params", {})))
```

**불변 조건.**

- `import coffee.models`와 `import coffee.pipeline`은 `coffee.research_models`를 읽지 않는다. 번들을 `load_bundle`로 읽고 예측해도 읽지 않는다.
- 어느 모듈을 먼저 import해도 된다. `models.py`는 모듈 수준에서 `research_models`를 import하지 않으므로 import 시점의 순환이 없다.
- 번들의 다섯 클래스는 `__module__`이 `coffee.models`다. 옮긴 클래스는 `coffee.research_models`가 된다. 이동 전에 노트북이 저장한 옮긴 클래스의 pickle은 `coffee.models.<이름>`을 찾는데, `__getattr__`이 찾아 준다.
- 앞으로 동결 번들에 넣을 클래스는 `models.py`에 두고 동결한다. 연구 모듈의 클래스를 그대로 동결하면 일일 배치가 연구 모듈을 읽게 되어 이 경계가 무너진다. 이 규칙을 두 모듈의 docstring과 `architecture.md`에 적는다.

**모듈 docstring.** 기준 파일의 docstring에서 사용법(`model.fit`, `model.predict`) 부분은 `models.py`에 그대로 두고, "창 입력 모델(DLinear)은 …" 문단은 `research_models.py`로 옮긴다. 두 파일에 아래 뜻의 문장을 더한다.

- `models.py`: 동결 번들(`model_artifacts/`)이 쓰는 모델과 번들 저장·읽기만 여기에 둔다. 나머지 모델은 `research_models.py`에 있고 이름은 계속 `coffee.models`에서 가져올 수 있다. 번들에 넣을 클래스는 이 파일에 두고 동결한다.
- `research_models.py`: 동결 번들이 쓰지 않는 모델이다. 노트북과 테스트만 쓴다. 일일 배치 이미지에는 torch가 없으므로 `torch`·`chronos`는 함수 안에서 import한다.

**구역 주석.** 기준 파일 565줄의 `# --- 20·60·120거래일 재편 및 연구용 모델 (Run 6+) ---`는 내용이 맞지 않게 되므로 지운다. `models.py`에서 `load_bundle` 다음, `_fit_scaler` 앞에 `# --- 20·60·120거래일 서빙 모델과 그 헬퍼 ---`를 둔다. 그 밖의 구역 주석은 더하지 않는다.

**마이그레이션(옛 경로의 유지).** `references/domains/migration.md`의 "설계할 때"에 따라 적는다.

- 방식은 어댑터다. 옛 경로 `coffee.models.<이름>`을 `__getattr__`이 새 위치로 이어 준다.
- 권고다. 옛 경로를 없애는 날짜를 두지 않는다. 노트북의 사전 등록 셀이 해시로 묶여 있어 호출자를 옮길 수 없기 때문이다.
- 되돌리기는 이 Run의 PR을 revert하는 것이다. 번들, 데이터, DB 스키마가 바뀌지 않으므로 그 밖에 되돌릴 것이 없다.
- 데이터를 지우는 단계, 되돌릴 수 없는 단계, 강제 종료 날짜가 없다.

### 데이터 흐름

- **일일 배치:** `coffee.pipeline` → `from .models import buy_signal, load_bundle` → `load_bundle`이 joblib으로 번들을 읽는다 → pickle이 `coffee.models.HorizonDistributionModel` 등 다섯 클래스를 `models.py`에서 직접 찾는다 → `quantiles`·`prob_up`·`spread`·`distribution`. 이 경로는 `__init__`을 부르지 않으므로 `_build_model_spec`도, `research_models.py`도 거치지 않는다.
- **노트북·테스트:** `from coffee.models import PooledPairModel` → `models.py`에 없음 → `__getattr__` → `research_models.py`를 import → 객체를 돌려준다.
- **명세로 모델 만들기:** `TargetScaledModel({"class": "ZeroInterceptRidgeModel", …})` → `_build_model_spec` → `research_models.RESEARCH_MODELS`에서 클래스를 찾는다.

### 결정

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| 1. `models.py`는 연구 모듈을 모듈 수준에서 import하지 않고 `__getattr__`으로 늦게 찾아 준다. `RESEARCH_MODELS`는 연구 모듈로 옮기고 `_build_model_spec`이 쓸 때 가져온다 | 등록표 `RESEARCH_MODELS`가 서빙 클래스 5개와 연구 클래스 20개를 한 dict에 담고 있고, 서빙 클래스 `TargetScaledModel`·`HorizonDistributionModel`의 `__init__`이 `_build_model_spec`을 부른다. 이 한 줄을 끊어야 두 파일이 갈라진다. 늦게 찾으면 어느 쪽을 먼저 import해도 되고, 일일 배치가 연구 모듈을 읽지 않아 연구 코드의 실수가 배치를 죽이지 못한다. 번들을 읽는 경로는 `__init__`을 부르지 않으므로 서빙 결과에 영향이 없다(사용자 승인, 명세 제약 6) | **맨 아래에서 바로 import해 다시 내보내기.** 본문을 한 글자도 안 고치지만, 새 프로세스에서 `coffee.research_models`를 먼저 import하면 `ImportError`가 나고(반쯤 읽힌 모듈에서 이름을 꺼내게 된다), 일일 배치가 연구 모듈 전체를 읽는다 |
| 2. 가르는 기준은 "동결 번들이 쓰는가"다. 파일 위쪽의 예전 모델도 옮긴다 | 세 번들을 unpickle하며 기록한 `coffee.*` 클래스는 다섯 개뿐이다. 구역 제목은 실제 쓰임과 맞지 않았다(다섯 가운데 넷이 "연구용" 구역에 있었다) | 구역 제목(565줄 이후)으로 가르기 |
| 3. `models.py`의 import 블록에서 남는 정의가 쓰지 않는 import를 뺀다 | 서빙 파일에 `sklearn.linear_model.Ridge` 같은 import가 남으면 운영 범위를 잘못 읽게 된다. 빠진 이름(`Ridge`, `make_pipeline`, `StandardScaler`, `LOOKBACK`, `three_class`)은 연구 모듈이 import하므로 `coffee.models.<이름>`으로 계속 찾을 수 있다(완료 기준 4) | import 블록을 그대로 두기 |
| 4. 예측이 같음을 로컬의 실제 데이터로 이동 전후에 비교한다. 기대값 테스트와 합성 데이터를 만들지 않는다 | 사용자가 합성 데이터의 비용을 이유로 뺐다. 같은 데이터가 로컬 `data/`에 있고 세 번들 모두 전체 5,516행 예측이 몇 초에 된다(2026-12-09 확인). VM은 건드리지 않는다 | 합성 행 + 기대값 JSON 테스트, Azure VM에서 확인 |
| 5. 기준 커밋의 코드는 `git archive 76421e3 coffee configs`로 임시 폴더에 풀어 `PYTHONPATH`로 가리킨다. 스크립트는 데이터와 번들의 경로를 현재 작업 폴더 기준으로 잡는다 | 이동 뒤에도 누구든(Reviewer 포함) "이동 전" 출력을 다시 만들 수 있다. `coffee.config.ROOT`는 코드 위치를 따라가므로 스크립트가 경로를 직접 잡아야 두 코드가 같은 데이터를 읽는다 | 이동 전에 한 번만 실행해 저장하기(다시 확인할 수 없다) |
| 6. 새 테스트는 하나만 더한다(`test_research_models_load_only_on_demand`) | `__getattr__`은 새 로직이라 회귀 테스트가 하나 필요하다. 옮긴 이름을 찾아 주는 동작 자체는 기존 테스트가 `coffee.models`에서 옮긴 이름을 import하므로 이미 검증된다. 새 테스트는 기존 테스트가 보지 않는 두 가지(연구 모듈이 딸려 읽히지 않는다, 먼저 import해도 된다)만 본다. 번들은 읽지 않는다 | 번들을 읽어 예측하는 CI 테스트(명세의 "하지 않을 것") |
| 7. 사용자의 작업 단위 T2(의존 관계 정리)는 Task로 두지 않는다 | 이 계획의 "어느 정의가 어디에 있는가"가 그 결과다. Task 2의 `check_move.py`가 같은 목록을 코드로 다시 검사한다 | 목록만 만드는 Task를 따로 두기 |

## Task 계획

선행 관계는 1 → 2 → 3이다. Worker 1은 claude `claude-opus-5-5` Effort `xhigh`, Worker 2는 claude `claude-sonnet-5-5` Effort `medium`이다. 둘 다 커밋할 수 있다.

### Task 1: 예측 해시 스크립트와 이동 전 출력

- **담당:** Worker 2
- **설명:** 세 번들의 예측 해시와 번들이 찾는 클래스 목록을 출력하는 스크립트 `RUN/evidence/predict_hashes.py`를 쓰고, 기준 커밋의 코드로 실행한 출력을 `RUN/evidence/predictions-before.txt`에 저장한다. 코드(`coffee/`)는 건드리지 않는다.
- **맡은 완료 기준:**
  - 2. 같은 기계에서 같은 로컬 `data/`로, 기준 커밋의 코드와 이동 뒤의 코드가 낸 예측이 비트 단위로 같다. 대상은 세 번들(`2026-10-06`, `2026-12-08`, `2026-12-08b`)의 모든 지평이고, 입력은 `build_serving_dataset(load_sources())`의 전체 행에 `news_score = 0.0` 열을 더한 표다. 지평마다 `distribution`·`quantiles`·`prob_up`·`spread`의 출력을 이어 붙인 배열의 SHA-256을 비교한다. 입력 표의 해시도 함께 남겨 전후 입력이 같음을 보인다. 확인 방법: 이동 전 출력과 이동 후 출력을 `evidence/`에 저장하고 `diff`가 빈 출력이다.
  - 8. 세 번들이 unpickle할 때 찾는 `coffee.*` 클래스의 목록이 이동 전후로 같고, 그 클래스들의 `__module__`이 모두 `coffee.models`다.

  이 Task는 두 기준의 "이동 전" 절반을 만든다. "이동 후" 절반과 비교는 Task 2가 한다.
- **수락 기준:**
  - [ ] 저장소 루트에서 `PYTHONPATH=<코드 루트> PY RUN/evidence/predict_hashes.py`가 종료 코드 0으로 끝나고, 표준 출력에 입력 표의 해시 한 줄, 번들·지평마다 해시 한 줄(9줄), 번들마다 찾은 `coffee.*` 클래스와 각 클래스의 `__module__` 한 줄(3줄)이 있다. 출력에 시각·경로처럼 실행마다 달라지는 값이 없다.
  - [ ] `<코드 루트>`를 기준 커밋을 푼 임시 폴더로 한 출력과 `.`(지금의 작업 폴더)로 한 출력이 같고, 같은 명령을 두 번 실행한 출력이 같다.
  - [ ] `RUN/evidence/predictions-before.txt`가 기준 커밋의 코드로 실행한 표준 출력 그대로다.
- **검증 명령:**

  ```bash
  PY="$HOME/.virtualenvs/coffee-price-prediction/bin/python"; RUN=docs/orca-dev/runs/06-split-research-models
  BASE=$(mktemp -d) && git archive 76421e3 coffee configs | tar -x -C "$BASE"
  PYTHONPATH="$BASE" $PY $RUN/evidence/predict_hashes.py > /tmp/before-1.txt
  PYTHONPATH="$BASE" $PY $RUN/evidence/predict_hashes.py > /tmp/before-2.txt
  PYTHONPATH=. $PY $RUN/evidence/predict_hashes.py > /tmp/current.txt
  diff /tmp/before-1.txt /tmp/before-2.txt && diff /tmp/before-1.txt /tmp/current.txt && diff /tmp/before-1.txt $RUN/evidence/predictions-before.txt && echo SAME
  wc -l < $RUN/evidence/predictions-before.txt   # 13 이상
  git status --porcelain -- coffee tests notebooks model_artifacts frontend   # 빈 출력
  ```
- **수정 가능한 파일:** `docs/orca-dev/runs/06-split-research-models/evidence/predict_hashes.py`, `docs/orca-dev/runs/06-split-research-models/evidence/predictions-before.txt`
- **선행 Task:** 없음
- **분야:** 없음
- **크기:** S

### Task 2: 연구용 모델을 `coffee/research_models.py`로 옮긴다

- **담당:** Worker 1
- **설명:** "설계"대로 43개 정의를 `coffee/research_models.py`로 옮기고, `coffee/models.py`에 `__getattr__`을 더하고 `_build_model_spec`에 한 줄을 더한다. 먼저 검사 스크립트 `RUN/evidence/check_move.py`와 새 테스트를 써서 실패하는 것을 확인한 뒤 옮긴다. 끝나면 완료 기준 1~8의 출력을 `RUN/evidence/`에 남긴다.
- **맡은 완료 기준:**
  - 1. `PY -m pytest`가 실패 없이 끝나고, 수집된 테스트가 313개 이상이다. `git diff 76421e3..HEAD -- tests/`에 기존 줄의 삭제나 수정이 없다(테스트의 import 문을 바꾸지 않았다).
  - 2. 같은 기계에서 같은 로컬 `data/`로, 기준 커밋의 코드와 이동 뒤의 코드가 낸 예측이 비트 단위로 같다. 대상은 세 번들(`2026-10-06`, `2026-12-08`, `2026-12-08b`)의 모든 지평이고, 입력은 `build_serving_dataset(load_sources())`의 전체 행에 `news_score = 0.0` 열을 더한 표다. 지평마다 `distribution`·`quantiles`·`prob_up`·`spread`의 출력을 이어 붙인 배열의 SHA-256을 비교한다. 입력 표의 해시도 함께 남겨 전후 입력이 같음을 보인다. 확인 방법: 이동 전 출력과 이동 후 출력을 `evidence/`에 저장하고 `diff`가 빈 출력이다.
  - 3. `requirements-pipeline.txt`만 설치한 환경(Docker `pipeline` 이미지)에서 `import coffee.models`와 `import coffee.pipeline`이 성공하고, 세 번들을 `load_bundle`로 읽을 수 있다. 그 뒤 `sys.modules`에 `torch`와 `coffee.research_models`가 없다.
  - 4. 기준 커밋의 `coffee.models`가 가진 최상위 이름(밑줄 두 개로 시작하는 것은 제외) 각각에 대해 이동 뒤에도 `getattr(coffee.models, 이름)`이 성공한다.
  - 5. `git diff --stat 76421e3..HEAD -- notebooks/ model_artifacts/ frontend/`의 출력이 비어 있다.
  - 6. 기준 커밋 `models.py`의 최상위 정의(클래스, 함수, 상수 대입) 각각의 본문(시작 줄부터 끝 줄까지)이 이동 뒤 `coffee/models.py`와 `coffee/research_models.py` 가운데 정확히 한 곳에 글자 그대로 있다. 예외는 `_build_model_spec` 하나다(제약 6).
  - 7. 새 프로세스에서 `coffee.models`보다 `coffee.research_models`를 먼저 import해도 성공한다. `PY -c "import coffee.research_models, coffee.models"`와 `PY -c "import coffee.models, coffee.research_models"`가 모두 종료 코드 0이다.
  - 8. 세 번들이 unpickle할 때 찾는 `coffee.*` 클래스의 목록이 이동 전후로 같고, 그 클래스들의 `__module__`이 모두 `coffee.models`다.
- **수락 기준:**
  - [ ] `PYTHONPATH=. PY RUN/evidence/check_move.py`가 종료 코드 0이다. 이 스크립트는 기준 파일(`git show 76421e3:coffee/models.py`)의 최상위 정의 65개 각각에 대해 (가) 본문 전체 줄이 계획이 정한 파일 한 곳에 글자 그대로 있고 다른 파일에는 없으며(`_build_model_spec`은 `from .research_models import RESEARCH_MODELS`가 든 한 줄을 뺀 나머지가 같다), (나) 그 본문이 기준 파일에서 참조하던 모듈 수준 이름이 옮겨 간 파일의 모듈 수준(정의와 import)에 모두 있고, (다) 두 파일에 65개와 `models.py`의 `__getattr__` 말고 다른 최상위 정의가 없으며, (라) 기준 파일의 최상위 이름(정의, 대입, import한 이름. 밑줄 두 개로 시작하는 것은 제외) 각각에 `getattr(coffee.models, 이름)`이 성공하는지 검사한다. 이동 전 상태에서 실행하면 종료 코드 1이다.
  - [ ] `tests/test_horizon_modeling.py` 끝에 더한 `test_research_models_load_only_on_demand`가 통과한다. 이 테스트는 새 프로세스 둘을 띄워 (가) `import coffee.pipeline` 뒤 `sys.modules`에 `coffee.research_models`와 `torch`가 없고, (나) `import coffee.research_models, coffee.models` 뒤 `coffee.models.PooledPairModel is coffee.research_models.PooledPairModel`이 참인지 본다. 이동 전 상태에서 실행하면 실패한다.
  - [ ] 아래 검증 명령이 모두 통과하고, 그 출력이 `RUN/evidence/predictions-after.txt`(해시 스크립트의 표준 출력 그대로)와 `RUN/evidence/after-move.txt`(나머지 명령과 출력)에 저장되어 있다.
- **검증 명령:**

  ```bash
  PY="$HOME/.virtualenvs/coffee-price-prediction/bin/python"; RUN=docs/orca-dev/runs/06-split-research-models
  # 기준 1
  $PY -m pytest 2>&1 | tail -3                                   # 실패 0, 통과+건너뜀 합이 314 이상
  git diff 76421e3..HEAD --numstat -- tests/                     # 삭제 열(둘째 열)이 모두 0
  # 기준 2, 8
  PYTHONPATH=. $PY $RUN/evidence/predict_hashes.py > $RUN/evidence/predictions-after.txt
  diff $RUN/evidence/predictions-before.txt $RUN/evidence/predictions-after.txt && echo SAME
  BASE=$(mktemp -d) && git archive 76421e3 coffee configs | tar -x -C "$BASE"
  PYTHONPATH="$BASE" $PY $RUN/evidence/predict_hashes.py | diff - $RUN/evidence/predictions-after.txt && echo SAME-AGAIN
  # 기준 4, 6
  PYTHONPATH=. $PY $RUN/evidence/check_move.py                   # 종료 코드 0
  # 기준 7
  $PY -c "import coffee.research_models, coffee.models" && $PY -c "import coffee.models, coffee.research_models" && echo ORDER-OK
  # 기준 3
  docker build --target pipeline -t coffee-pipeline:run06 .
  docker run --rm --entrypoint python coffee-pipeline:run06 -c "import sys, coffee.models, coffee.pipeline; from coffee.pipeline import load_models; print([sorted(load_models(v)['distribution']) for v in ('2026-10-06', '2026-12-08', '2026-12-08b')]); assert 'torch' not in sys.modules; assert 'coffee.research_models' not in sys.modules; print('PIPELINE-OK')"
  # 기준 5
  git diff --stat 76421e3..HEAD -- notebooks/ model_artifacts/ frontend/   # 빈 출력
  ```
- **수정 가능한 파일:** `coffee/models.py`, `coffee/research_models.py`, `tests/test_horizon_modeling.py`(끝에 테스트 하나를 더하기만 한다), `docs/orca-dev/runs/06-split-research-models/evidence/check_move.py`, `docs/orca-dev/runs/06-split-research-models/evidence/predictions-after.txt`, `docs/orca-dev/runs/06-split-research-models/evidence/after-move.txt`
- **선행 Task:** 1
- **분야:** 인터페이스, 마이그레이션
- **크기:** M (코드 파일 4개. 새로 쓰는 줄은 `__getattr__`, import 블록, docstring, 테스트, 검사 스크립트로 150줄 안팎이고, `research_models.py`의 1,300여 줄은 옮긴 것이다)

### Task 3: 문서에 변경과 이유를 적는다

- **담당:** Worker 2
- **설명:** `docs/architecture.md`의 모듈 표를 두 모듈에 맞게 고치고, `docs/development_log.md`에 54번 항목을 더한다.
- **맡은 완료 기준:**
  - 9. `docs/architecture.md`의 모듈 설명에 두 모듈의 역할과 가르는 기준이 있고, `docs/development_log.md`에 이번 변경과 이유를 적은 새 항목이 있다.
- **수락 기준:**
  - [ ] `docs/architecture.md`의 "모듈" 표에서 `models.py` 행이 남은 내용(동결 번들이 쓰는 모델, 번들 저장·읽기, 옮긴 이름을 찾아 주는 `__getattr__`)을 말하고, `research_models.py` 행이 새로 있으며, 가르는 기준("동결 번들이 쓰는가")과 "번들에 넣을 클래스는 `models.py`에 두고 동결한다"는 규칙이 적혀 있다. "`models.py` (연구 경로가 더한 것)" 행은 그 클래스들이 지금 있는 파일을 가리킨다.
  - [ ] `docs/development_log.md` 끝에 `## 54.` 항목이 있고, 무엇을 왜 옮겼는지, 가르는 기준, 등록표 때문에 본문을 고친 두 곳과 버린 대안, 확인한 증거(`RUN/evidence/`의 파일), 하지 않은 것을 담는다. 발견과 결정마다 누가 찾고 정했는지를 사실대로 적는다.
  - [ ] 두 파일 말고는 바뀐 파일이 없고, 과거 Run을 서술한 문단은 고치지 않았다.
- **검증 명령:**

  ```bash
  grep -n "research_models" docs/architecture.md | head            # 모듈 표에 행이 있다
  grep -n "^## 54\." docs/development_log.md                        # 한 줄
  git log --format= --name-only --grep="^Task: 3$" | sort -u       # docs/architecture.md, docs/development_log.md, 결정 기록만
  ```
- **수정 가능한 파일:** `docs/architecture.md`, `docs/development_log.md`
- **선행 Task:** 2
- **분야:** 없음
- **크기:** S

## 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 옮긴 정의가 쓰는 이름을 새 파일의 import에서 빠뜨린다 | 그 함수가 불릴 때에야 `NameError`가 난다. 테스트가 그 경로를 지나지 않으면 통과해 버린다 | `check_move.py`의 (나)가 기준 파일에서 각 본문이 참조하던 모듈 수준 이름을 새 파일의 모듈 수준과 대조한다 |
| 번들의 다섯 클래스 가운데 하나가 실수로 옮겨진다 | 일일 배치가 연구 모듈을 읽게 된다(동작은 하지만 경계가 무너진다) | `predict_hashes.py`가 클래스마다 `__module__`을 출력하고(기준 8), Docker 확인과 새 테스트가 `coffee.research_models`가 읽히지 않았음을 단언한다 |
| `__getattr__`이 오타 난 이름의 오류 문구를 바꾼다 | `AttributeError`의 문구가 `coffee.research_models`를 가리킨다 | 받아들인다. 예외의 종류는 그대로다 |
| Docker를 쓸 수 없다 | 기준 3을 확인하지 못한다 | 워커가 멈추고 묻는다. Coordinator는 `uv venv`로 새 venv를 만들어 `requirements-pipeline.txt`만 설치한 환경에서 같은 Python 한 줄을 실행하는 것으로 바꿔 지시한다 |
| 로컬 `data/`가 실행 사이에 바뀐다(다른 세션이 수집을 돌린다) | 전후 해시가 달라져 거짓 실패가 난다 | 입력 표의 해시가 출력 첫 줄에 있어 원인이 바로 보인다. 그때는 기준 코드로 "이동 전"을 다시 만들어 비교한다(검증 명령의 `SAME-AGAIN` 줄) |
| `main` 병합이 곧 일일 배치 배포다 | 틀리면 다음 배치가 실패한다 | 병합 전에 완료 기준 1~8의 출력을 `RUN/evidence/`에 남긴다. 최종 검토는 명세의 제약 1~3을 리뷰 기준에 넣는다 |

## 구현 중 정한 것

(구현과 검증 단계에서 Worker의 질문에 답하며 정한 것, 사용자가 정한 것을 덧붙인다)
