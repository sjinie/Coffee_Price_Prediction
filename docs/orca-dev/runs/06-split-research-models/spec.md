# 명세: `coffee/models.py`를 서빙용과 연구용으로 나눈다

- 수준: Medium
- 수준의 근거: Hard 조건 해당 없음. 공개 이름과 동작이 그대로이고, 저장된 데이터·동결 모델을 바꾸지 않으며, 새로 정할 설계 결정은 두 모듈이 서로를 부르는 방식 하나다. 되돌리기는 PR 하나를 revert하면 된다.

## 영향 분야

| 분야 | 문서 | 근거 |
|---|---|---|
| 인터페이스 | references/domains/interfaces.md | 모듈 경계를 새로 만든다(`coffee/research_models.py`). `coffee.models`가 내보내는 이름은 그대로 둔다 |
| 마이그레이션 | references/domains/migration.md | 코드를 새 모듈로 옮기고 옛 경로(`coffee.models.<이름>`)를 계속 유지한다. 데이터 스키마는 바꾸지 않는다 |

## 목표

`coffee/models.py`(2,011줄)에는 운영 예측 경로와 실험용 모델이 섞여 있다. 동결 모델(번들)이 쓰지 않는 모델을 새 모듈 `coffee/research_models.py`로 옮겨, `models.py`만 보면 운영에 영향을 주는 코드가 어디까지인지 알 수 있게 한다. 예측 결과, `coffee.models`에서 가져올 수 있는 이름, 노트북, 동결 모델은 하나도 바뀌지 않는다.

## 하지 않을 것

- `features.py`, `validation.py`, 프론트엔드 리팩터링.
- 안 쓰는 클래스 삭제(`DLinearModel`, `ShrunkReturn` 포함). 지우지 않고 옮긴다.
- 운영 VM, 운영 DB, 새 모델 동결. 검증도 VM에서 하지 않는다.
- 합성 데이터로 만든 예측 기대값 테스트. 번들을 읽어 예측하는 테스트를 CI에 새로 넣지 않는다(인터뷰 Q3).
- `docs/orca-dev/project.md` 수정. 고칠 내용은 기록의 "남은 일"에 적는다(인터뷰 Q4).
- 이름 변경, 시그니처 변경, 로직 정리, 죽은 코드 삭제, 새 의존성.

## 완료 기준

기준 커밋은 `76421e3`이다. `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.

1. `PY -m pytest`가 실패 없이 끝나고, 수집된 테스트가 313개 이상이다. `git diff 76421e3..HEAD -- tests/`에 기존 줄의 삭제나 수정이 없다(테스트의 import 문을 바꾸지 않았다).
2. 같은 기계에서 같은 로컬 `data/`로, 기준 커밋의 코드와 이동 뒤의 코드가 낸 예측이 비트 단위로 같다. 대상은 세 번들(`2026-10-06`, `2026-12-08`, `2026-12-08b`)의 모든 지평이고, 입력은 `build_serving_dataset(load_sources())`의 전체 행에 `news_score = 0.0` 열을 더한 표다. 지평마다 `distribution`·`quantiles`·`prob_up`·`spread`의 출력을 이어 붙인 배열의 SHA-256을 비교한다. 입력 표의 해시도 함께 남겨 전후 입력이 같음을 보인다. 확인 방법: 이동 전 출력과 이동 후 출력을 `evidence/`에 저장하고 `diff`가 빈 출력이다.
3. `requirements-pipeline.txt`만 설치한 환경(Docker `pipeline` 이미지)에서 `import coffee.models`와 `import coffee.pipeline`이 성공하고, 세 번들을 `load_bundle`로 읽을 수 있다. 그 뒤 `sys.modules`에 `torch`와 `coffee.research_models`가 없다.
4. 기준 커밋의 `coffee.models`가 가진 최상위 이름(밑줄 두 개로 시작하는 것은 제외) 각각에 대해 이동 뒤에도 `getattr(coffee.models, 이름)`이 성공한다.
5. `git diff --stat 76421e3..HEAD -- notebooks/ model_artifacts/ frontend/`의 출력이 비어 있다.
6. 기준 커밋 `models.py`의 최상위 정의(클래스, 함수, 상수 대입) 각각의 본문(시작 줄부터 끝 줄까지)이 이동 뒤 `coffee/models.py`와 `coffee/research_models.py` 가운데 정확히 한 곳에 글자 그대로 있다. 예외는 `_build_model_spec` 하나다(제약 6).
7. 새 프로세스에서 `coffee.models`보다 `coffee.research_models`를 먼저 import해도 성공한다. `PY -c "import coffee.research_models, coffee.models"`와 `PY -c "import coffee.models, coffee.research_models"`가 모두 종료 코드 0이다.
8. 세 번들이 unpickle할 때 찾는 `coffee.*` 클래스의 목록이 이동 전후로 같고, 그 클래스들의 `__module__`이 모두 `coffee.models`다.
9. `docs/architecture.md`의 모듈 설명에 두 모듈의 역할과 가르는 기준이 있고, `docs/development_log.md`에 이번 변경과 이유를 적은 새 항목이 있다.

## 제약

1. **pickle 경로.** `DistributionModel`, `HorizonDistributionModel`, `CatBoostModel`, `ForecastCombinationModel`, `TargetScaledModel`은 `coffee/models.py`에 그대로 정의되어 있어야 한다. `model_artifacts/` 아래의 어떤 파일도 건드리지 않는다(세 버전 모두).
2. **노트북과 테스트의 import 문을 고치지 않는다.** 옮긴 이름은 모두 `coffee.models`에서 계속 가져올 수 있어야 한다.
3. **일일 배치 이미지에는 torch가 없다.** 두 모듈 모두 최상단에서 `torch`·`chronos`를 import하지 않는다. 지금의 늦은 import(함수 안 import)를 그대로 옮긴다.
4. **두 모듈이 서로를 부르는 방식(인터뷰 Q1).** `research_models.py`는 최상단에서 `models.py`의 기반 클래스·헬퍼를 가져온다. `models.py`는 불러올 때 `research_models.py`를 import하지 않고, 옮긴 이름을 누군가 찾을 때 그때 가져와 돌려준다. 그래서 어느 쪽을 먼저 import해도 되고, 일일 배치는 연구 모듈을 읽지 않는다.
5. **main 병합이 곧 파이프라인 배포다**(`daily.yml`). 병합 전에 완료 기준 1~8의 출력을 `evidence/`에 남긴다. 최종 검토는 제약 1~3을 리뷰 기준에 넣는다.
6. **코드는 옮기기만 한다.** 사용자가 승인한 예외는 둘뿐이다. 현재 운영 중인 서빙 결과에 영향을 주지 않는다는 조건이다.
   - `_build_model_spec`에 `RESEARCH_MODELS`를 늦게 가져오는 줄 하나를 더한다. `RESEARCH_MODELS` 등록표는 본문 그대로 `research_models.py`로 옮긴다.
   - `models.py`에 옮긴 이름을 찾아 주는 모듈 수준 `__getattr__`을 새로 더한다.
   - 그 밖에 새로 생기는 것은 두 파일의 import 문, 모듈 docstring, 구역 주석뿐이다.
7. **가르는 기준(인터뷰 Q2).** `models.py`에 남는 것은 동결 번들이 쓰는 다섯 클래스, `Naive`, `buy_signal`, `price_range`, `save_bundle`/`load_bundle`, `_build_model_spec`, 그리고 이들이 직접 쓰는 헬퍼·상수다. 나머지는 파일 위쪽의 예전 모델까지 모두 옮긴다.

## 인터뷰에서 정한 것

| 질문 | 정한 답 |
|---|---|
| Q1. 두 모듈이 서로를 부르는 방식 | 처음 제안(맨 아래에서 바로 import, 연구 모듈을 먼저 import하면 오류)을 버렸다. 사용자가 "운영 서빙 결과에 영향이 없으면 코드 본문을 고쳐도 된다"고 해, 늦게 찾아 주는 방식(제약 4)과 예외 두 가지(제약 6)로 정했다 |
| Q2. 옮기는 범위 | 파일 위쪽의 예전 모델(`Momentum`, `RidgeModel`, `ThreeClassModel`, `PooledPairModel` 등)도 옮긴다. 기준은 구역 제목이 아니라 동결 번들이 쓰는지다 |
| Q3. 예측이 같음을 확인하는 방법 | 합성 데이터와 기대값 테스트를 만들지 않는다. 실제 데이터로 이동 전후를 비교한다. 사용자는 Azure VM을 제안했으나, 같은 데이터가 로컬 `data/`에 있어 로컬에서 한다(세 번들 모두 전체 5,516행 예측이 되는 것을 2026-12-09에 확인). VM은 건드리지 않는다. `2026-10-06` 번들이 요구하는 `news_score`는 DB에서 오는 값이라 0.0으로 채운다. 전후 입력이 같으면 비교에 충분하다 |
| Q4. `project.md`의 오래된 표기 | 이번 Run에서 고치지 않는다. 올바른 값(Python 313, 프론트 23, 운영 `2026-12-08b`, 경계 절이 `2026-10-06`만 가리키는 것)을 기록의 "남은 일"에 적는다 |
| Q5. 이름과 수준 | 새 모듈 `coffee/research_models.py`, Run 폴더 `06-split-research-models`, 수준 Medium |
| Run 05와의 관계 | 이어지지 않는다. Run 05의 기록은 참고하지 않는다 |
