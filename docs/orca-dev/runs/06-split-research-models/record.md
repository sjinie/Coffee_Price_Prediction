# Run 기록: `coffee/models.py`를 서빙용과 연구용으로 나눈다

Planner가 설계를 마치며 이 파일을 만들어 머리말과 "인계"를 쓰고, 그 뒤는 Coordinator가 쓴다. Task가 끝날 때마다 "Task별 기록"에 덧붙이고, 검증 단계에서 "검증"을, 검토 단계에서 "검토 결과"를, 마무리 단계에서 나머지를 완성한다. 다음 Run은 다른 세션에서 시작하고, 그 세션이 이 Run에 대해 아는 것은 이 문서가 전부다. 확인한 것만 쓰고, 추측은 추측이라고 적는다. 코드와 커밋 기록에서 바로 보이는 것은 경로만 가리키고, 거기서 보이지 않는 것(이유, 함정, 버린 방법)을 쓴다.

- 날짜: 2026-12-09
- 브랜치: coordinator-planner-worker-run
- PR:
- 수준: Medium
- 이어지는 이전 Run: 없음 (Run 05와 주제가 다르다)
- 목표: `coffee/models.py`에서 동결 번들이 쓰지 않는 모델을 `coffee/research_models.py`로 옮겨, `models.py`만 보면 운영에 영향을 주는 코드가 어디까지인지 알 수 있게 한다. 예측 결과, `coffee.models`에서 가져올 수 있는 이름, 노트북, 동결 번들은 바뀌지 않는다.
- 결과: 진행 중
- 마지막으로 끝난 단계: 5. 검토
- Orca Run ID: run_fd1e99525c99
- 설계 변경 대기: 없음

## 인계

Planner가 계획 리뷰를 통과한 뒤 쓴다. Coordinator는 Planner를 띄운 세션이고, Planner의 대화를 모른다. 명세와 계획에 이미 있는 것은 다시 쓰지 않고, 거기에 없지만 구현을 조율할 때 알아야 하는 것만 쓴다.

- **읽을 문서:** `spec.md`, `plan.md`, `briefs/1-worker.md`, `briefs/2-worker.md`, `briefs/3-worker.md`, `reviews/0-plan.md`
- **먼저 띄울 Task:** Task 1 하나. 선행 관계가 1 → 2 → 3 한 줄이라 함께 띄울 것이 없다. Task 1이 끝나면 Task 2, Task 2가 끝나면 Task 3을 띄운다.
- **윤곽만 있는 Task:** 없음. 세 Task 모두 지시서가 있다.
- **계획 리뷰에서 넘긴 것:** PASS, 차단 지적 없음. 사소한 지적 둘은 고치지 않고 넘긴다.
  1. `plan.md` Task 2의 수락 기준 (나)("참조하던 모듈 수준 이름이 옮겨 간 파일의 모듈 수준에 모두 있다")가 `_build_model_spec`의 `RESEARCH_MODELS`를 예외로 적지 않았다. 이 이름은 함수 안 import로 온다. `briefs/2-worker.md`의 "검사 스크립트와 테스트"에는 이 예외가 적혀 있으므로 워커는 헷갈리지 않는다. 수락 기준 문장은 계획에서 글자 그대로 옮겨야 해서 고치지 않았다.
  2. Task 2의 수정 가능한 파일이 6개다(코드 4개와 증거 출력 2개). 계획 단계의 "5개 넘는 파일" 규칙에 걸리지만 둘은 명령의 출력을 저장하는 파일이라 나누지 않았다.
- **사용자가 정한 것 가운데 문서에 없는 것:** 없음. 명세의 승인은 2026-12-09에 사용자가 Planner의 터미널에서 "추천안대로 알아서 해"라고 답한 것이다. Planner가 추천한 것은 `spec.md`의 "인터뷰에서 정한 것"에 적힌 그대로이고, 번들을 읽는 CI 테스트를 넣지 않는 것도 그 추천에 들어 있었다.
- **주의할 것:**
  - **이번 Run의 역할 값은 저장된 `roles.md`와 다르다. 사용자가 이번 Run에 지정한 값을 쓴다.** Worker 1 = 에이전트 `claude`, 모델 `claude-opus-5-5`, Effort `xhigh`. Worker 2 = 에이전트 `claude`, 모델 `claude-sonnet-5-5`, Effort `medium`. Reviewer = 에이전트 `antigravity`, 모델 `gemini-4-neon-medium`(Effort는 모델 ID에 들어 있어 따로 넘기지 않는다). Task 1과 Task 3은 Worker 2, Task 2는 Worker 1이다. 두 Worker 모두 커밋할 수 있다.
  - **antigravity Reviewer는 명령마다 사용자 승인을 묻는다.** 4단계에서 Reviewer를 띄우면 사용자에게 Orca 화면에서 승인해 달라고 알린다. 대신 승인하지 않는다.
  - **Reviewer의 `worker_done` 본문은 세 문장 요약뿐이다.** 계획 리뷰에서 그랬다. 보고서 전문은 Reviewer의 채팅 마지막 답에 있고, `orca orchestration worker-read`는 긴 글을 잘라서 돌려준다. `reviews/0-plan.md`에는 `worker_done` 본문이 그대로 들어 있다. 전문은 사용자가 Orca에서 Reviewer의 채팅(dispatch `ctx_969489cbc8d6`)을 열어 볼 수 있다. 4단계의 코드 리뷰에서 같은 일이 생기면, 전문을 받을 방법(예: Reviewer에게 보고서를 작업 폴더 밖 임시 파일에 써서 `--body-file`로 보내 달라고 하기)을 사용자와 정한다.
  - **Planner는 Reviewer를 직접 띄우지 못한다.** Orca가 `nested_worker_depth_exceeded`로 거절한다(워커는 1단계까지만 중첩). 이번 계획 리뷰의 Reviewer는 Planner의 요청으로 Coordinator가 띄웠다. 설계 변경으로 Planner를 다시 띄우게 되면 그때도 Reviewer는 Coordinator가 띄운다.
  - **지시서의 "알아둘 것"에 덧붙일 자리가 있다.** `briefs/2-worker.md`는 Task 1이 끝난 뒤, `briefs/3-worker.md`는 Task 2가 끝난 뒤 덧붙일 것이 있으면 "(… 조율 담당이 덧붙일 것이 있으면 이 아래에 적는다.)" 줄 아래에 적는다. 없으면 그대로 띄운다.
  - **Task 1의 출력이 Task 2의 기준이다.** Task 2는 `evidence/predict_hashes.py`와 `evidence/predictions-before.txt`를 고칠 수 없다. Task 2가 이 둘이 틀렸다고 물어 오면 Task 1의 워커에게 돌려보낸다.
  - **로컬 `data/`는 저장소 밖 폴더를 가리키는 심볼릭 링크이고 다른 세션이 수집을 돌리면 바뀐다.** 바뀌면 이동 전후 해시가 달라져 `diff`가 실패한다. 그때는 출력 첫 줄(입력 표의 해시)이 다르다. Task 2의 검증 명령 가운데 `SAME-AGAIN` 줄이 지금 데이터로 기준 코드의 출력을 다시 만들어 비교하므로, 그 줄이 통과하면 예측은 같은 것이다. 이 Run이 도는 동안 `PY -m coffee.sources`를 실행하지 않는다.
  - **Docker가 필요하다(완료 기준 3).** Planner가 기준 코드로 `docker build --target pipeline`과 세 번들 읽기를 확인했다(2026-12-09, 이미지 `coffee-pipeline:run06-base`. 지워도 된다). Task 2의 워커가 Docker를 쓸 수 없다고 물어 오면 `plan.md`의 "위험과 대응"대로 새 venv에 `requirements-pipeline.txt`만 설치해 같은 Python 한 줄을 실행하게 한다.
  - **`main` 병합이 곧 일일 배치 배포다.** 4단계의 코드 리뷰 지시서와 5단계 검토에서 명세의 제약 1~3(pickle 경로, 노트북·테스트의 import 문, torch 없는 배치 이미지)을 확인 항목으로 든다. 병합은 Run이 하지 않는다. PR까지다.
  - **`docs/orca-dev/project.md`는 이번 Run에서 고치지 않는다(사용자 결정).** 마무리할 때 "남은 일"에 고칠 내용을 적는다: Python 테스트 수 313(DB 없이 통과하는 수와 건너뛰는 수는 그때 `PY -m pytest`로 확인한 값), 프론트 테스트 23, 운영 모델 `2026-12-08b`, "고치면 안 되는 곳"이 `model_artifacts/2026-10-06/`만 가리키는 것(지금은 세 버전 모두), 머리말의 "Orchestrator" 표기.
  - **마무리할 때 "남은 일"에 함께 적을 것:** 번들을 읽어 예측하는 테스트가 CI에 없다(사용자가 합성 데이터의 비용을 이유로 뺐다. 다음에 운영 클래스를 옮기면 `evidence/predict_hashes.py`로 전후를 비교해야 한다). `dir(coffee.models)`와 탭 자동완성에 옮긴 이름이 나오지 않는다.

### 다시 인계

(Coordinator가 설계 변경 때문에 Planner에게 돌려보냈을 때만. 무엇이 왜 막혔는지를 Coordinator가 적고, Planner가 고친 것과 다시 띄울 Task를 덧붙인다)

## 한 일

(두세 문장. 무엇을 만들었고 명세의 완료 기준 중 무엇이 채워졌는지)

## Task별 기록

Task가 끝날 때마다 한 항목씩 덧붙인다. Run이 끝나기 전에 세션이 끊기면 여기서부터 이어간다.

- 기준 커밋: `392b321` (첫 워커를 띄우기 직전의 HEAD. Planner의 인계 커밋 `ce9718e` 뒤에 계획 리뷰 보고서를 전문으로 바꾼 문서 커밋 하나가 있다)

### Task 1: 예측 해시 스크립트와 이동 전 출력

- **한 일:** Worker 2(claude sonnet-5-5 medium)가 `evidence/predict_hashes.py`(53줄)와 기준 커밋 `76421e3`의 코드로 낸 `evidence/predictions-before.txt`(13줄)를 만들었다. 입력은 5,516행 152열이고 번들·지평 9개의 해시 앞 16자가 Planner가 적어 둔 값과 모두 같다. 클래스 목록은 `2026-10-06`이 `DistributionModel` 하나, 나머지 둘이 다섯 클래스이고 모두 `coffee.models`다.
- **띄운 것:** 1. 처음 맡김(Worker 2, dispatch `ctx_89ca8fc35231`)
- **채운 완료 기준:** 2와 8의 "이동 전" 절반. 비교는 Task 2가 한다.
- **커밋:** `35a15eb`
- **결정:** 결정 기록 `decisions/1.md` 참조.
- **시행착오:** 없음. Coordinator가 보고를 믿지 않고 직접 확인했다: 기준 코드로 낸 출력과 지금 코드로 낸 출력이 모두 저장 파일과 `diff` 결과가 같고(`SAME-BASE`, `SAME-CURRENT`), `coffee/`, `tests/`, `notebooks/`, `model_artifacts/`, `frontend/` 변경이 없다.
- **뒤의 Task로 넘기는 것:** Task 2는 `evidence/predict_hashes.py`와 `evidence/predictions-before.txt`를 고치지 않는다.

### Task 2: 연구용 모델을 `coffee/research_models.py`로 옮긴다

- **한 일:** Worker 1(claude opus-5-5 xhigh)이 검사 스크립트 `evidence/check_move.py`와 새 테스트 `test_research_models_load_only_on_demand`를 먼저 쓰고 이동 전 실패를 확인한 뒤, 정의 43개를 `coffee/research_models.py`(1,424줄)로 옮겼다. `coffee/models.py`는 617줄이 됐고 `__getattr__`과 `_build_model_spec`의 한 줄이 더해졌다. 옮기는 데는 저장소 밖의 일회용 AST 줄 범위 스크립트를 썼고 커밋하지 않았다.
- **띄운 것:** 1. 처음 맡김(Worker 1, dispatch `ctx_15e179dc3643`)
- **채운 완료 기준:** 1~8 (Coordinator가 Docker 빌드 말고 전부 직접 다시 실행해 확인했다). `pytest` 294 passed, 20 skipped(DB 테스트), 0 failed(합 314). `tests/`의 변경은 더한 줄 17, 삭제 0. 예측 해시가 이동 전과 `diff` 결과가 같다. `check_move.py`가 `OK 정의 65개, 이름 79개 검사`로 종료 코드 0. 두 import 순서 모두 성공. `import coffee.models`와 `import coffee.pipeline` 뒤 `torch`와 `coffee.research_models`가 `sys.modules`에 없다. `notebooks/`, `model_artifacts/`, `frontend/` 변경 없음. 완료 기준 3의 Docker `pipeline` 이미지 확인(`PIPELINE-OK`, 번들 지평 `[[5,20,60],[20,60,120],[20,60,120]]`)은 워커가 실행한 출력(`evidence/after-move.txt`)만 읽었고 Coordinator가 다시 돌리지 않았다.
- **커밋:** `4fae354`(검사 스크립트), `0a9bf46`(이동과 새 테스트), `f8f452e`(검증 출력)
- **결정:** 결정 기록 `decisions/2.md`. 두 가지가 눈에 띈다. `check_move.py`는 이름으로 새 파일의 정의를 찾아 줄 범위를 비교하고, (다)는 집합이 아니라 기준 파일 순서의 목록으로 비교해 순서 유지도 잡는다. 계획이 정한 두 import 블록은 바꾸지 않고 (나)가 처음부터 통과했다.
- **시행착오:** `check_move.py`가 거짓 통과하지 않는지 본문 한 글자 변경, import 하나 제거, 최상위 문장 추가, 다른 파일에 같은 정의 추가의 네 가지로 일부러 망가뜨려 모두 실패하는 것을 확인하고 되돌렸다. 커밋 메시지를 `cat >`로 쓰다 셸이 멈춘 것 말고 막힌 곳은 없었다.
- **뒤의 Task로 넘기는 것:** Task 3의 문서는 `evidence/`의 파일만 숫자의 근거로 쓴다. `AttributeError` 문구가 없는 이름에 대해 `coffee.research_models`를 가리키는 것은 계획이 받아들인 동작이다(문서에 적을 수 있다).

### Task 3: 문서에 변경과 이유를 적는다

- **한 일:** Worker 2(claude sonnet-5-5 medium)가 `docs/architecture.md`의 "모듈" 표에서 `models.py` 행을 고치고 `research_models.py` 행(가르는 기준과 "번들에 넣을 클래스는 `models.py`에 두고 동결한다" 규칙)을 더했으며, 연구 경로 행이 두 파일을 가리키게 했다. `docs/development_log.md`에 `## 54.` 항목을 더했다. Coordinator가 diff를 읽고 숫자(617줄, 1,424줄, 294 passed, 20 skipped)와 "누가 찾고 정했나"의 사용자 발언이 `spec.md`의 인터뷰 기록과 맞는 것을 확인했다.
- **띄운 것:** 1. 처음 맡김(Worker 2, dispatch `ctx_035127a2c008`)
- **채운 완료 기준:** 9
- **커밋:** `e4193ce`
- **결정:** 결정 기록 `decisions/3.md`. 54번 항목에 "코드 리뷰가 아직 없다"고 적혀 있다. 리뷰가 끝나면 Coordinator가 리뷰에서 나온 것을 덧붙인다.
- **시행착오:** 없음.
- **뒤의 Task로 넘기는 것:** 없음. 다음은 4단계 검증이다.

## 검증

검증을 마칠 때마다 한 항목씩 덧붙인다. 보통은 Run에 한 번이고, Task를 더해 다시 검증했으면 그만큼 는다.

### 검증 1

- **대상:** Task 1~3, `392b321..a089e66`
- **기계적 검사:** 통과. 커밋되지 않은 변경 없음, 커밋 8개의 파일이 모두 해당 Task의 "수정 가능한 파일"과 결정 기록 안, 억제 주석과 테스트 건너뛰기 없음, 결정 기록 3개 커밋됨. Task 1과 3의 커밋은 `Task:` 줄이 Co-Authored-By 줄 앞 단락에 있어 `git log`의 트레일러 형식으로는 안 잡힌다(`--grep='^Task: N$'`로는 모두 찾힌다). 실패로 보지 않았다.
- **리뷰:** `reviews/1-code.md`. 1회차, 판정 PASS, 차단 지적 0건, 사소한 지적 0건. 재확인은 없었다. 리뷰어는 antigravity `gemini-4-neon-medium`(다른 프로바이더)이다. `reviews/0-plan.md`의 계획 리뷰도 PASS(사소한 지적 2개는 고치지 않음).
- **리뷰어가 실행하지 못한 것(샌드박스):** `git` 명령 전부(워크트리 `.git`이 샌드박스 밖을 가리킨다), 프로젝트 venv의 `pytest`, 로컬 `data/`로 예측 해시 재현, Docker 빌드와 실행. 그래서 완료 기준 1·2·3·5와 `check_move.py`는 리뷰어가 확인하지 못했다. 리뷰어가 실행한 것은 AST·`symtable` 정적 분석, 스텁을 주입한 import 순서·`__getattr__`·`_build_model_spec` 확인, 번들 9개의 SHA-256 대조다. **이 네 기준은 독립 리뷰의 확인이 없다.** 조율 담당(AI)이 끝 커밋에서 직접 실행한 출력으로 대신했다(`evidence/review-check.txt`).
- **되돌린 Task:** 없음.
- **결정과 시행착오:**
  - 리뷰어의 `worker_done` 본문은 요약 한 문단뿐이고 보고서 전문은 채팅의 마지막 답에만 있다. `worker-read`는 긴 글을 1,200자 부근에서 잘라 준다. 계획 리뷰와 코드 리뷰 모두 리뷰어에게 전문을 `worker_done` 본문에 그대로 다시 보내 달라고 요청해 받았다(승인이 한 번씩 더 필요했다). 계획 리뷰에서는 처음에 요약 문단을 "원문"으로 저장해 원문 저장 규칙을 어겼고, 전문을 받아 `392b321`에서 바로잡았다.
  - Planner가 Reviewer를 직접 띄우지 못한다(Orca `nested_worker_depth_exceeded`, 워커는 1단계까지만 중첩). 계획 리뷰의 Reviewer는 Coordinator가 띄웠다.
  - `evidence/review-check.txt`의 `base code from` 진단 줄은 `python -c`가 현재 폴더를 sys.path 맨 앞에 두는 탓에 기준 코드가 아닌 현재 코드를 가리켰다(진단 줄의 결함). 같은 파일 끝에 정정과 올바른 확인(스크립트 파일로 실행하면 `PYTHONPATH`가 적용되고 표준 오류의 `coffee.__file__`이 임시 폴더를 가리킨다)을 덧붙였다. `SAME-BASE-AGAIN` 판정은 이 정정과 무관하게 유효하다.
- **넘기는 것:** 더한 Task 없음. 남은 완료 기준 없음.

## 검토 결과

| 완료 기준 | 확인 | 증거 |
|---|---|---|
| 1. `pytest` 통과, 313개 이상, `tests/`에 기존 줄 삭제·수정 없음 | 확인함 (294 passed + 20 skipped = 314, 실패 0. `tests/`는 17줄 추가, 삭제 0) | `evidence/review-check.txt`(끝 커밋에서 Coordinator 실행), `evidence/after-move.txt`(Worker 실행). 리뷰어는 확인 못 함 |
| 2. 세 번들 모든 지평의 예측이 이동 전후 비트 단위로 같음 | 확인함 (9개 해시와 입력 표 해시, 이동 전 파일과 `diff` 빈 출력. 기준 커밋 코드를 다시 실행해도 같음) | `evidence/predictions-before.txt`, `predictions-after.txt`, `evidence/review-check.txt`. 리뷰어는 `predictions-before.txt`와 `-after.txt`의 바이트 일치만 확인하고 재실행은 못 함 |
| 3. torch 없는 환경에서 `import coffee.models`·`import coffee.pipeline` 성공, 번들 읽기, `torch`·`coffee.research_models` 미로드 | 확인함 (Docker `pipeline` 이미지, `PIPELINE-OK`, 번들 지평 `[[5,20,60],[20,60,120],[20,60,120]]`) | `evidence/review-check.txt`, `evidence/after-move.txt`. 리뷰어는 Docker를 못 돌렸다 |
| 4. 기준 커밋의 공개 이름이 모두 있음 | 확인함 (이름 79개, `check_move.py`의 (라)) | `evidence/review-check.txt`. 리뷰어는 스텁 실행으로 일부 이름(옮긴 이름 4개, 옮긴 import 5개)을 확인했고 `check_move.py`는 못 돌렸다 |
| 5. `git diff`에 `notebooks/`, `model_artifacts/`, `frontend/` 변경 없음 | 확인함 (빈 출력) | `evidence/review-check.txt`. 리뷰어는 `git`을 못 써서 번들 SHA-256 대조로만 확인했다 |
| 6. 옮긴 정의의 본문이 글자 그대로 같음 | 확인함 (정의 65개, `_build_model_spec`만 예외) | `evidence/review-check.txt`(`check_move.py` 종료 코드 0). 리뷰어는 AST로 정의 목록과 상대 순서만 확인했다 |
| 7. 두 import 순서 모두 성공 | 확인함 (`ORDER-OK`) | `evidence/review-check.txt`, `reviews/1-code.md`(스텁 실행 `TEST A`, `TEST B`) |
| 8. 번들이 찾는 `coffee.*` 클래스 목록이 같고 `__module__`이 모두 `coffee.models` | 확인함 (다섯 클래스, 목록 줄이 이동 전 파일과 같음) | `evidence/predictions-before.txt`, `evidence/review-check.txt` |
| 9. `docs/architecture.md`와 `docs/development_log.md`에 변경과 이유 | 확인함 (모듈 표의 `models.py`·`research_models.py` 행, 연구 경로 행, `## 54.` 항목) | `docs/architecture.md`, `docs/development_log.md`, `reviews/1-code.md` |

- **막는 문제:** 없음. 완료 기준은 모두 증거와 함께 채워졌고 전체 테스트가 통과했다. `project.md`가 정한 별도 검사(타입 검사 없음)는 없다.
- **명세의 제약 1~3(병합이 곧 배포):** 1. 다섯 클래스의 `__module__`이 모두 `coffee.models`이고 `model_artifacts/` 변경이 없다. 2. 노트북·테스트의 import 문이 바뀌지 않았다(`notebooks/` 변경 없음, `tests/`는 새 테스트 하나를 끝에 더하기만). 3. 두 모듈 최상단에 `torch`·`chronos`·`catboost`·`lightgbm` import가 없고, Docker 배치 이미지에서 `torch`와 `coffee.research_models`가 로드되지 않는다.
- **의도, 구조, 디자인에서 본 것:** 사용자가 정한 "하지 않을 것"(`features.py`, `validation.py`, 프론트, 안 쓰는 클래스 삭제, VM·DB, 새 모델 동결, `project.md` 수정)은 하나도 들어오지 않았다. 코드 변경은 `coffee/models.py`, `coffee/research_models.py`, `tests/test_horizon_modeling.py` 셋이고, 새로 쓴 코드는 `__getattr__`, `_build_model_spec`의 한 줄, import 블록, docstring, 구역 주석, 테스트 하나다. 구조 쪽에서 눈에 띄는 것은 없다. 화면이 없어 디자인 검토는 해당 없다.
- **사소한 지적(고치지 않음):** 없는 이름을 `coffee.models`에서 찾으면 `AttributeError` 메시지가 `coffee.research_models`를 가리킨다(계획이 받아들인 동작). 노트북은 실행하지 않았고 이름 79개의 `getattr` 확인으로 대신했다.

## 결정

Run 전체에서 다음 Run이 알아야 할 결정과 그 이유. Task별 기록과 검증에서 골라 정리한다. 설계 결정, Worker의 질문에 답하며 정한 것, 사용자가 정한 것을 모두 적는다. ADR로 남긴 것은 ADR 경로만 적는다.

| 결정 | 이유 | 버린 대안 |
|---|---|---|
| | | |

## 변경사항

무엇이 어디에 생기고 바뀌었는지. 다음 Run이 어디를 보면 되는지 알 수 있게 경로를 붙인다.

- 

## 주의점

다음에 이 코드를 건드릴 때 알아야 할 것. 깨지기 쉬운 곳, 암묵적인 전제, 건드리면 안 되는 것.

- 

## 시행착오

Task별 기록과 검증에서, 다음 Run이 같은 길을 다시 가지 않게 알아야 할 것만 골라 적는다. 시도했다가 버린 방법과 그 이유, Worker가 막혔던 지점, 반려된 리뷰와 그 원인.

- 

## 남은 일

- **이번에 하지 않은 것:**
- **넘긴 리뷰 지적:** (reviews/ 의 어느 파일, 어느 항목)
- **다음 Run 후보:** (나눠 둔 조각이 있으면 순서대로)

## 다음 Run이 먼저 읽을 것

(이 기록 외에 꼭 열어 봐야 할 파일이 있으면 경로와 이유. 없으면 "없음")
