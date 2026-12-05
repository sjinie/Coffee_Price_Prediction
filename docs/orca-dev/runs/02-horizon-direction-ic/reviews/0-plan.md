FAIL

- **모드와 대상:** plan (Hard) — `docs/orca-dev/runs/02-horizon-direction-ic/spec.md` (초안, Q1–Q6 추천 포함), `docs/orca-dev/runs/02-horizon-direction-ic/plan.md`
- **실행한 명령과 결과:**
  - `grep -n "dataset\|validation" coffee/pipeline.py coffee/api.py coffee/portfolio.py` → 종료 0. `coffee/pipeline.py:23`, `coffee/portfolio.py:15`에서 `build_dataset` import 줄 2건이 매칭됨 (`coffee.dataset`·`coffee.validation` import는 없음).
  - `grep -rn "coffee\.dataset\|from.*dataset import\|coffee\.validation\|from.*validation import" coffee tests notebooks` → 종료 0. 호출자는 `tests/test_dataset.py`, `tests/test_validation.py`, `notebooks/10–12`뿐임.
  - `ls -la notebooks/ notebooks/results/` → 종료 0. `notebooks/period_openings.jsonl` 없음, `notebooks/10–12`와 `feature_stationarity.json` 존재.
  - `python3`로 `notebooks/results/feature_stationarity.json`과 `coffee/features.py` 대조 → 종료 0. 전체 75개(유지 46, 그대로 둠 4, 변환 제안 19, 제외 제안 6), 유지+그대로 둠 50개(기본 45 + 후보 5: `cot_net_oi`, `cot_net_oi_chg_4w`, `dollar_chg_20`, `dollar_chg_60`, `vix_chg_20`)가 `dataset.build` 출력 열과 100% 일치.
  - `python3 -c 'rows = [{"name": "h120_undetermined", "auc_q05": float("nan")}, {"name": "h20_valid", "auc_q05": 0.58}]; print("max() picks:", max(rows, key=lambda r: r["auc_q05"]))'` → 종료 0, 출력 `max() picks: {'name': 'h120_undetermined', 'auc_q05': nan}`.
  - `git status --short && git log -n 5 --oneline`, `"$HOME/.virtualenvs/coffee-price-prediction/bin/python" --version` → 샌드박스 권한 제한으로 실패(아래 "확인 못 한 것"에 기재).

- **차단 지적:**
  1. **[계획 / 명세] 리허설 판정 해석 규칙이 Q4(통과 후보 0개일 때 리허설 개봉)와 정면 모순된다**
     - **문제:** `plan.md`의 노트북 14 계산 전 등록 셀이 리허설 결과의 해석을 `통과 → 확인됨`, `탈락 → 과적합 의심`으로 고정해 두어, 탐색에서 통과한 후보가 0개일 때(Q4) 리허설을 열면 두 분기 모두 사실과 정반대 결론이 출력된다.
     - **증명 (원문 대조):**
       - `spec.md:83` (Q4): `통과한 후보가 없을 때의 리허설 | 추천(미확정): 그래도 한 번 연다. AUC 5% 분위가 가장 큰 후보를 "통과하지 못한 최선 후보"라고 사유에 적어 연다. 탐색의 부정 결과가 리허설에서도 같은지 확인하는 용도다`
       - `spec.md:31` (목표): `③ 탐색에서 고른 후보 하나가 리허설 구간(2020–2021)에서도 같은 판정을 받는가.`
       - `plan.md:115` (노트북 14의 첫 셀): `통과한 후보가 없으면 24개 가운데 AUC 5% 분위가 가장 큰 것을 "통과하지 못한 최선 후보"로 올린다. 리허설 구간(2020–2021)은 이 후보 하나로 open_period를 한 번만 부르고, 같은 binary_verdict로 판정한다. 리허설에서 통과하면 "탐색의 결과가 새 구간에서 한 번 더 확인됐다", 탈락하면 "탐색의 결과는 그 구간에 맞춰진 것일 수 있다"로 적는다.`
       - 탐색에서 탈락한 후보가 리허설에서도 탈락하면 부정 결과가 재현된 것인데 `"탐색의 결과는 그 구간에 맞춰진 것일 수 있다"`가 출력되고, 리허설에서 통과하면 탐색과 엇갈렸는데 `"탐색의 결과가 새 구간에서 한 번 더 확인됐다"`가 출력된다. 기존 `notebooks/results/return_direction_results.json:116–198`에서 수축 없는 `Logistic`·`LightGBM분류` 9개 조합 전부가 `Brier(원래) > Brier(기본 비율)`(0.256–0.307 대 0.251–0.263)로 탈락했고 `plan.md:237`도 24개 전원 탈락을 예상 위험으로 적었으므로, Q4 분기는 실제 실행에서 발생할 가능성이 높다.
     - **어긋나는 기준:** `spec.md:31` 목표 ③, `spec.md:49` 완료 기준 3(계산 전 등록의 정확성), `spec.md:83` Q4. 탐색 통과 후보와 탐색 탈락 후보의 2×2 판정 문구를 구분하거나, Q4에서 통과 후보 0개일 때 리허설을 열지 않도록 정해야 한다.

  2. **[계획] 리허설 후보 및 다음 주기 선택 규칙에 피처 묶음 동률 기준과 `NaN` (`undetermined`) 처리가 빠져 있다**
     - **문제:** 후보 24개는 `(모델 2 × 피처 묶음 2 × 주기 6)`인데, 리허설 후보 선택 규칙에 피처 묶음(`기본` 대 `확장`)의 동률 우선순위가 없고, `undetermined=True`(`auc_q05=NaN`)인 후보가 섞이거나 24개 전부가 `undetermined`일 때의 처리 규칙이 없다. 다음 Run으로 넘길 주기 선택에도 동률 기준이 빠져 있다.
     - **증명 (원문 대조 및 실행):**
       - `plan.md:113`: `다음 Run으로 넘길 주기는 통과한 후보 가운데 AUC 5% 분위가 가장 큰 후보의 주기다.` (동률 기준 없음)
       - `plan.md:115`: `리허설에 올릴 후보(하나). 통과한 후보 가운데 AUC 5% 분위가 가장 큰 것. 같으면 주기가 짧은 쪽, 그래도 같으면 LogisticModel. 통과한 후보가 없으면 24개 가운데 AUC 5% 분위가 가장 큰 것을 "통과하지 못한 최선 후보"로 올린다.` (`기본` 대 `확장` 동률 기준 없음)
       - `coffee/validation.py:189–191, 196–200`: `undetermined`가 참이면 `auc_q05 = float("nan")`, `pass_auc = False`.
       - 실행한 명령: `python3 -c 'rows = [{"name": "h120_undetermined", "auc_q05": float("nan")}, {"name": "h20_valid", "auc_q05": 0.58}]; print("max() picks:", max(rows, key=lambda r: r["auc_q05"]))'`
       - 실제 출력: `max() picks: {'name': 'h120_undetermined', 'auc_q05': nan}` / 기대 출력: `{'name': 'h20_valid', 'auc_q05': 0.58}`.
       - 얕은 트리(`num_leaves=7, min_child_samples=80`)인 `LightGBMClassifier`가 후보 피처 5개를 분기에 쓰지 않으면 같은 주기의 `기본`과 `확장`이 동일한 `auc_q05`를 낼 수 있고, `NaN` 처리 없이 `max`를 쓰면 `undetermined` 후보가 리허설에 올라갈 수 있다.
     - **어긋나는 기준:** `spec.md:49, 51, 53` 완료 기준 3·5·7(모호함 없는 계산 전 후보 선택 규칙과 되돌릴 수 없는 리허설 1회 개봉). 동률 순서에 피처 묶음(예: `기본` 우선)을 추가하고, 113줄도 같은 동률 순서를 가리키며, `auc_q05` 비교에서 `NaN`을 제외하고 24개 전부 `NaN`일 때의 동작을 계산 전 등록에 명시해야 한다.

  3. **[계획 / 인터페이스] `information_coefficient` 계약에 bootstrap 유효 표본이 없거나 지나치게 적을 때의 동작이 빠져 있다**
     - **문제:** 입력 전체가 상수가 아니어도 원형 블록 bootstrap(`block=120`)에서 재표본이 상수가 되어 `NaN`으로 빠질 수 있다. 현재 계약은 `NaN` 표본을 제외한다고만 적어, 유효 표본이 0개일 때 충돌(`IndexError`)하거나 극소수 유효 표본만으로 `significant=True`가 나오는 경계가 정의되지 않았다.
     - **증명 (원문 및 코드 대조):**
       - `plan.md:38–39, 43`: `돌려주는 값: ic, low, high(2.5%·97.5% 백분위), n(쓴 행 수), significant(구간이 0을 포함하지 않음). 남은 행이 30개보다 적거나 한쪽이 상수면 ic·low·high는 NaN, significant는 False다.` / `표본이 상수라 상관이 NaN이면 그 표본은 백분위 계산에서 뺀다.`
       - 같은 모듈 `coffee/validation.py:187–194` (`binary_verdict`): `auc_valid = float(len(boot_aucs) / N_RESAMPLE); undetermined = auc_valid < 0.5`이면 `auc_q05 = float("nan"); pass_auc = False`로 처리한다.
       - 실제 50개 대상 피처에 계절·사건 희소 피처가 포함돼 있다(`coffee/features.py:367–373`, `notebooks/results/feature_stationarity.json:619–672`): `br_tmin7_z_frost`(9개월 상수 0), `br_rain30_z_flowering`(10개월 상수 0), `br_drought_days90`, `co_wet_days90`, `br_cold_days30`.
       - `interfaces.md` (`## 설계할 때`, 7–10줄): `계약을 먼저 쓴다. ... 오류가 나는 경우와 그때 돌려주는 것`.
     - **어긋나는 기준:** `spec.md:48` 완료 기준 2, `interfaces.md` 설계 계약(Worker 2의 Task 1-1 테스트와 Worker 1의 Task 1-2 구현이 같은 경계를 전제해야 함). `binary_verdict`와 마찬가지로 유효 재표본 비율 하한(예: 50% 미만 또는 0개이면 `low=high=NaN`, `significant=False`)을 계약과 Task 1-1 테스트에 명시해야 한다.

  4. **[계획] 루프 2 Task 2-1의 "② 종합" 판정이 명세·계산 전 등록에 없고, 규칙 자체도 두 가지로 읽힌다**
     - **문제:** 노트북 14의 루프 2 작업에 새 판정 문구(`"도움이 된다" / "근거가 약하다" / "도움이 된다는 근거가 없다"`)가 들어가 있으나, 이 규칙은 `spec.md`에도 노트북 14 첫 셀(계산 전 등록)에도 없다. 게다가 입력이 "소스별 판정(3개)"인지 "가설 I1(1개)"인지 모호하다.
     - **증명 (원문 대조):**
       - `spec.md:62` (제약): `가설, 후보, 판정 규칙은 계산 전에 노트북 첫 셀에 적고 먼저 커밋한다.`
       - `spec.md:31, 47–57`, `plan.md:73–118`: 어디에도 "도움이 된다 / 근거가 약하다 / 도움이 된다는 근거가 없다" 종합 판정이 없다.
       - `plan.md:227` (Task 2-1): `② 종합: ic_by_horizon.json의 소스별 판정과 D2를 나란히 놓고, 둘 다 지지면 "도움이 된다", 하나만이면 "근거가 약하다", 둘 다 아니면 "도움이 된다는 근거가 없다"를 출력한다.`
       - `plan.md:85, 111`: `ic_by_horizon.json`의 소스별 판정은 3개 소스 각각의 `"IC가 있다/없다"`이고, `"지지/기각"`은 전체 가설 `I1`의 판정이다. `D2`는 3개 소스를 함께 넣은 확장 묶음 대 기본 묶음 비교 1개의 `"지지/기각"`이다.
       - 두 해석: (해석 1) 전체 가설 `I1`과 `D2` 둘을 조합해 후보 소스 전체에 대한 결론을 낸다. (해석 2) 소스 3개 각각의 IC 판정과 전체 `D2`를 짝짓는다(이 경우 D2는 소스별 기여를 가를 수 없다).
     - **어긋나는 기준:** `spec.md:49, 62` 계산 전 등록 원칙 및 `plan` 모드 모호함 기준. 종합 판정을 둘 것이라면 `spec.md`와 노트북 14 첫 셀에 옮기고 비교 대상을 `I1`과 `D2`로 명확히 적거나, 판정 문구 없이 표로 나란히만 놓도록 정리해야 한다.

  5. **[계획] Task 1-3 수락 기준("`information_coefficient`로만 계산")과 연도별 IC 표(`plan.md:88`) 사이의 모호함 및 실행 비용 충돌**
     - **문제:** Task 1-3 수락 기준이 본 IC(300쌍)와 연도별 부호 일치용 IC(300쌍 × 14년 = 4,200회)를 구분하지 않아, 워커가 연도별 IC까지 `information_coefficient`로 호출해야 하는지 점 상관을 써야 하는지 가릴 수 없다.
     - **증명 (원문 대조):**
       - `plan.md:88` (노트북 13 첫 셀): `판정에 쓰지 않고 표에만 적는 것. 기준일의 연도별 IC(2006–2019, 그해의 행이 30개 이상일 때) 가운데 전체 IC와 부호가 같은 해의 비율.`
       - `plan.md:197` (Task 1-3 수락 기준): `IC는 coffee.validation.information_coefficient로만 계산한다. 쌍의 수 300, 피처 수 50을 assert한다.`
       - `plan.md:45`: `비용: 쌍 하나에 순위 계산 1,000번(행 3,500개 안팎). 300쌍 전체가 몇 분 안이다.`
       - `plan.md:198`: `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/13_ic_by_horizon.ipynb가 오류 없이 끝나고, 두 번 실행한 JSON이 같다.`
       - 두 해석: (해석 1) 연도별 IC 4,200회도 `information_coefficient`를 호출한다 → 부호만 보는데 bootstrap 1,000회를 4,200번 추가 실행(총 450만 회, 두 번 실행 검증 시 900만 회)해 45줄의 비용 추정이 깨지고 2019년 `h=120`(약 130행)에 `block=120` bootstrap을 돌리게 된다. (해석 2) 연도별 IC는 `scipy.stats.spearmanr`로 점 상관만 낸다 → 197줄 문구 위반 여부가 모호하다. 아울러 한 해 내내 상수인 희소 피처(`co_wet_days90`, `br_cold_days30` 등)에서 연도별 IC가 `NaN`인 해를 비율 분모에서 빼는지도 정의돼 있지 않다.
     - **어긋나는 기준:** `spec.md:50` 완료 기준 4 및 Task 수락 기준의 명확성. 300쌍의 본 IC·구간은 `information_coefficient`, 연도별 부호 일치 비율은 점 Spearman 상관(상수로 `NaN`인 해는 분모 제외)으로 구분해 적어야 한다.

- **사소한 지적:**
  1. **[명세] 완료 기준 9의 `grep` 확인 명령이 현재 코드의 `build_dataset` import에 이미 걸린다**
     - 원문: `spec.md:55` (`grep -n "dataset\|validation" coffee/pipeline.py coffee/api.py coffee/portfolio.py`에 import 줄이 없음).
     - 실행 출력: `coffee/pipeline.py:23:from .features import add_news, build_dataset, trading_sessions`, `coffee/portfolio.py:15:from coffee.features import ..., build_dataset, clean_sources`. 패턴을 `coffee\.dataset\|\.dataset\|coffee\.validation\|\.validation`으로 좁히면 정확하다.
  2. **[명세 Q1·Q2 추천 검토] 사용자 승인 전 Q1·Q2 판단에 필요한 핵심 전제 두 가지가 `spec.md`에 빠져 있다**
     - Q1(`spec.md:80`, `plan.md:239`): `120일`의 탐색 구간(8년) 독립 표본 약 16개는 적었으나, 리허설 구간(2020–2021, 2년)에서 `target_date_120 <= 2021-12-31`을 적용하면 평가 행이 약 380행(겹치지 않는 구간 약 3.1개, 원형 블록 bootstrap 4블록)뿐이라 리허설 검정력이 극히 낮다는 점이 빠져 있다.
     - Q2(`spec.md:81`): `notebooks/results/return_direction_results.json:116–198`에서 수축 없는 `Logistic`·`LightGBM분류` 9개 조합이 Brier에서 전부 기준선에 졌던 전력(`plan.md:237`에만 언급)이 `spec.md` Q2 설명에 없다. 사용자가 Q2(수축 제외)와 Q4(전부 탈락해도 리허설 1회 소진)를 결정할 때 함께 판단해야 할 사실이다.
  3. **[계획] `D1`의 다중 비교 해석에서 후보 간 상관이 고려되지 않았다**
     - 원문: `plan.md:106, 110` (`많아야 1.2개쯤 통과할 수 있다`, `통과한 후보가 2개 이상이면 지지`). `기본`(45개)과 `확장`(45+5개)은 피처의 90%가 같고 이웃 주기는 창이 겹쳐, 우연 통과 1건이 `기본`·`확장` 쌍으로 함께 통과해 2건(D1 지지)이 되기 쉽다. 통과한 서로 다른 `(모델, 주기)` 수를 표에 병기하는 편이 안전하다.
  4. **[계획 / 인터페이스] `build(sources, horizons=HORIZONS)`의 잘못된 `horizons` 오류 계약 누락 및 Task 1-2의 "50줄 이하" 제약**
     - `plan.md:24–28`에 `horizons`가 비어 있거나 `h < 1`일 때의 오류 규정이 없고 `coffee/targets.py:39–43`도 `h <= 0`을 검증하지 않는다(`interfaces.md` 오류 계약).
     - `plan.md:180`(Task 1-2 `더한 줄이 50줄 이하다`): 차단 지적 3의 유효 표본 비율 가드와 docstring을 포함하면 50줄을 근소하게 넘을 수 있어, 줄 수 상한이 방어 코드 축소로 이어지지 않게 조정하는 편이 낫다.
  5. **[계획] Task 2-1 재실행 시 실패한 개봉 기록(`error != None`) 검사 및 탐색 `assert` 셀 위치 명시**
     - `plan.md:227`은 기록 파일에 이 Run의 리허설 줄이 있으면 그 결과를 읽는다고만 적었다. `coffee/validation.py:143–146`은 예외로 끝난 시도도 `result: None, error: ...`로 기록하므로 읽을 때 `entry["error"] is None`을 확인해야 한다. 또한 노트북 14의 탐색 범위 `assert <= 2019-12-31`은 루프 2 리허설 절 앞에 유지돼야 한다(`spec.md:52`).

- **확인 못 한 것:**
  - `git status`, `git log`, `git diff main` 실행: 이 워크트리의 `.git`이 샌드박스 밖 저장소 메타데이터를 가리켜 `fatal: gitfile does not point to a valid repository: /Users/sj/orca/workspaces/Coffee_Price_Prediction/Run-2/.git`로 실행되지 않았다. 특히 `docs/orca-dev/runs/01-problem-target-foundation/record.md:10`에 Run 1 PR #20의 병합이 "Run 밖"으로 적혀 있는데, `main`에 Run 1이 아직 병합되지 않았다면 `spec.md:55–56`(완료 기준 9·10)의 `git diff --stat main -- configs coffee/features.py coffee/sources.py`와 `notebooks/1[0-2]*.ipynb`가 Run 1 변경 때문에 비어 있지 않게 된다. 구현 전 `main` 병합 여부(또는 비교 기준 커밋)를 확인해야 한다.
  - 외부 venv Python(`$HOME/.virtualenvs/coffee-price-prediction/bin/python`): 샌드박스 권한 제한(`operation not permitted`)으로 실행하지 못했고 시스템 `python3`에는 `numpy`·`scipy`가 없다(리뷰 범위 제한상 전체 `pytest`와 노트북 실행도 제외). 따라서 `information_coefficient` 300쌍의 실측 소요 시간과 희소 피처에서의 실제 bootstrap `NaN` 비율은 실측하지 못했다.
  - 원자료 복사 원본(`/Users/sj/Workspace/Coffee_Price_Prediction/data/sources`, `spec.md:68` Q5): 워크트리 밖 경로라 파일 존재 여부를 확인하지 못했다.

- **참고:**
  - 전체 구조(새 모듈 없이 `dataset.build` 인자 1개 + `validation.information_coefficient` 함수 1개, 루프 2개 분리, 1-3과 1-4의 파일 비겹침, Hard 수준에 맞는 테스트 선행 Task 1-1 → 구현 Task 1-2, 형태 비교 A 대 B)는 주니어 포트폴리오 제약과 `project.md` 경계에 잘 맞는다.
  - `spec.md`의 Q3(유지·그대로 둠 50개만 사용, 변환 제안 19개 이월), Q5(원자료 복사, `.env` 미복사), Q6(구현 전 계획 리뷰) 추천은 타당하며, `feature_stationarity.json`의 피처 이름 50개와 `coffee.models`의 `LogisticModel`/`LightGBMClassifier` 기본 인자, `evaluate.block_bootstrap_mean_diff` 시그니처도 현재 코드와 모두 일치한다.
