# 명세: 여러 원자재를 묶은 방향 예측 (Run 5)

- 수준: Hard
- 수준의 근거: 새로 정할 설계 결정이 둘 이상이다(자산별 교체일 규칙, 공통 피처와 자산별 표준화, 묶음 학습 모델, 날짜 블록 판정). 통과 후보가 나오면 루프가 둘이 되고(탐색과 문서 → 리허설) 되돌릴 수 없는 호출(리허설 구간의 `open_period`)이 있다. `coffee/sources.py`, `coffee/rollover.py`의 함수에 인자를 더한다.
- Reviewer의 Effort는 사용자 지정으로 medium이다(Hard의 힌트는 high).
- **계획 리뷰와 구현의 순서.** 모든 Worker Task는 계획 리뷰가 PASS한 뒤에 시작한다. 리뷰 한도(첫 리뷰와 재확인 한 번)를 다 쓰고도 FAIL이면 Worker를 띄우지 않고, 남은 차단 지적과 Coordinator의 의견을 사용자에게 올려 답을 기다린다. **실제로 그렇게 됐다.** 첫 리뷰 FAIL(차단 6건), 재확인 FAIL(차단 2건). Coordinator가 남은 2건을 사용자에게 올렸고, 사용자가 2026-12-07에 두 건을 고친 뒤 리뷰 없이 진행하기로 정했다(아래 표의 마지막 줄).

## 영향 분야

| 분야 | 문서 | 근거 |
|---|---|---|
| 인터페이스 | references/domains/interfaces.md | `coffee.sources.fetch_cot`와 `coffee.rollover`에 인자와 함수를 더하고, 새 모듈 `coffee.pooled`, 새 클래스 `coffee.models.PooledPairModel`, 새 함수 `coffee.validation.date_block_verdict`를 만든다 |

`project.md`의 "늘 걸리는 분야"대로 `AGENTS.md` '데이터와 시점'의 규칙을 리뷰 기준에 넣는다.

## 목표

커피(KC=F)의 5·20거래일 방향 예측이 방향 기준선(커피의 학습 구간 상승 비율)을 유의하게 넘는지를, 소프트 원자재 선물 다섯(KC=F, SB=F, CC=F, CT=F, OJ=F)을 함께 학습해 표본을 늘린 설계로 시험한다. 이 Run이 끝나면 다섯 자산의 공통 피처 22개를 만드는 코드가 `coffee` 패키지에 있고, 탐색 구간(2012–2019)에서 (a) 커피만 학습한 모델과 (b) 다섯 자산을 묶어 학습한 모델을 같은 커피 평가 행에서 비교한 결과와 계산 전에 등록한 종료 규칙의 판정이 노트북 17과 개발 기록에 있다.

## 하지 않을 것

- 기후 피처(커피 것도, 다른 자산 것도). 산지 통화 환율(헤알, 페소). 뉴스 감성. 자산 구분 피처(one-hot).
- 공통 피처 22개 밖의 피처, `LogisticModel`(C=0.1)·`LightGBMClassifier`(기본값) 밖의 모델과 설정. 설정 탐색, 확률 보정, 피처 선택.
- 5·20거래일 밖의 주기. 3분류 타깃, 선택적 예측.
- 다른 자산의 교체일을 거래량 급증일로 옮기는 보정. 가격의 오류 시세 정리(어느 자산의 가격도 고치지 않는다. 커피의 기존 연구 경로도 가격은 고치지 않는다). 2008-07-18 이전의 COT 정정 조사(CFTC의 공지 목록이 그날부터 있다).
- 로부스타(Yahoo에 2005년부터의 자료가 없다).
- 봉인 구간(2022–2026)의 개봉. 주 판정을 통과한 후보가 없을 때의 리허설 개봉. 리허설 구간을 이 Run에서 두 번 이상 여는 것.
- 운영 모델 `2026-10-06`, 일일 배치의 출력(`source_jobs`, `candidate_jobs`, `update_all`의 기본 동작), DB, API, 화면의 변경. `coffee/dataset.py`, `coffee/features.py`, 노트북 01–16과 그 결과 파일의 변경.
- 새 의존성.

## 완료 기준

번호를 붙인다. 계획과 지시서는 이 문장을 글자 그대로 옮긴다. `PY`는 `"$HOME/.virtualenvs/coffee-price-prediction/bin/python"`이다.

1. `configs/settings.yaml`에 `softs`(자산 다섯의 Yahoo 기호, CFTC 시장 코드, 인도월, LTD 규칙, 쓰지 않는 COT 집계일 `cot_skip`)가 있고, `coffee.sources.softs_jobs()`가 KC를 뺀 네 자산의 가격과 COT 수집 목록(8개, 이름 `soft_<자산 소문자>_prices`, `soft_<자산 소문자>_cot`)을 `source_jobs`와 같은 형식으로 낸다. `fetch_cot(start, end, market_code=None)`은 `market_code`를 주면 그 시장을, 주지 않으면 지금처럼 설정의 Coffee C를 조회한다. `source_jobs()`와 `candidate_jobs()`가 내는 목록은 Run 전과 같다. 테스트가 이를 확인한다(네트워크 없이, 요청을 흉내 내서). `AGENTS.md`의 '데이터와 시점'에 "묶음 학습용 소스(네 자산의 가격·COT)는 `softs_jobs()`로만 받고 일일 배치는 받지 않는다"는 문장이 있다. (확인: `PY -m pytest tests/test_sources.py tests/test_candidates.py`, `AGENTS.md`)
2. `coffee.rollover.roll_adjusted(close, months, month_shift, from_end)`가 있고 테스트가 다음을 확인한다. (a) 기본 인자(KC 규칙)의 결과가 `adjusted_prices(close)`의 `log_price`, `ret`, `roll_day` 열과 같다. (b) `month_shift=-1, from_end=1`이면 LTD가 인도월 전달의 마지막 거래일이고 교체일은 그 다음에 처음 종가가 있는 날이다. (c) `from_end=17`이면 LTD가 인도월 끝에서 17번째 거래일이다. `adjusted_prices`의 기존 테스트는 고치지 않고 통과한다. (확인: `PY -m pytest tests/test_rollover.py`)
3. `coffee.pooled`에 `ASSETS`(다섯), `COMMON_FEATURES`(이름 22개), `build_pooled(sources, horizons=(5, 20))`가 있고 테스트가 다음을 확인한다. (a) 돌려주는 표는 (날짜, 자산)이 한 행이고 날짜 오름차순이며 `asset` 열과 `COMMON_FEATURES`, `y_h`, `z_h`, `target_date_h` 열이 있다. (b) KC 행의 `y_h`, `z_h`, `target_date_h`는 `coffee.dataset.build(sources, horizons)`의 같은 열과 같다. (c) 표준화하는 피처 16개는 그 자산의 그 행까지의 값(그 행 포함)의 평균과 표준편차로 계산되고(손으로 계산한 작은 입력), 그 행까지의 값이 250개 미만이면 결측이다. (d) 어느 행의 피처도 그 뒤 날짜의 입력을 바꿔서는 달라지지 않는다. (e) 자산마다 자기 COT와 자기 교체일 규칙이 쓰인다(한 자산의 COT나 가격을 바꾸면 그 자산의 행만 달라진다. 달러 지수를 바꾸면 모든 자산이 달라진다). (f) `volume_chg`와 요일 열 넷이 `plan.md`의 "공통 피처의 정의"대로다. (g) 설정의 `cot_skip`에 적힌 집계일의 COT 행은 그 자산의 피처에 쓰이지 않는다(그 행의 값을 바꿔도 결과가 같다). (확인: `PY -m pytest tests/test_pooled.py`)
4. `coffee.models.PooledPairModel`이 있고 테스트가 다음을 확인한다. (a) `predict`가 돌려주는 표의 `p_single`은 같은 분류기를 KC 학습 행만으로 학습한 예측과 같고 `p_pooled`는 모든 학습 행으로 학습한 예측과 같다. (b) `base` 열은 그 행의 자산의 학습 행에서 타깃이 0보다 큰 비율이다. (c) `asset` 열이 있다. (d) `walk_forward`에 그대로 넘길 수 있다. (e) 평가 행의 자산이 학습 행에 없으면 `KeyError`다(결측 기준선을 내지 않는다). (확인: `PY -m pytest tests/test_models.py`)
5. `coffee.validation.date_block_verdict(dates, up, prob_up, base_rate, block)`가 있고 테스트가 다음을 확인한다. (a) 돌려주는 키가 `binary_verdict`와 같다. (b) 날짜마다 같은 행이 k개 겹친 입력에서 `auc_q05`가, 겹치지 않은 입력의 `binary_verdict`의 `auc_q05`와 같다(같은 날짜의 행을 통째로 뽑는다). (c) `f1_macro`, `brier`, `base_brier`는 같은 입력의 `binary_verdict`와 같다. (d) 한 클래스뿐이면 판정 불가다. (확인: `PY -m pytest tests/test_validation.py`)
6. 노트북 17의 첫 셀에 가설, 후보, 공통 피처, 판정 규칙, 종료 규칙, 리허설 규칙이 `plan.md`의 "계산 전 등록"과 글자 그대로 적혀 있고, 그 셀만 담은 커밋이 결과를 담은 커밋보다 앞선다. (확인: `git log --oneline -- notebooks/17_*.ipynb`, 첫 셀과 `plan.md`의 대조)
7. 노트북 17의 결과에 후보 8개(모델 2 × 주기 2 × 학습 방식 2)의 주 판정(커피 평가 행의 `binary_verdict`, 기준선은 커피의 학습 구간 상승 비율), 쌍 4개의 Brier 차(묶음 − 커피만)와 95% 구간(커피 평가 행, 블록 길이 h), 묶음 후보 4개의 보조 판정(다섯 자산 전체 평가 행의 `date_block_verdict`), 자산별 평가 행 수가 표로 있다. 시험한 후보의 수(8), 판정별 통과 수, 가설 P1·P2·P3의 판정, 종료 규칙의 판정, 리허설에 올릴 후보(없으면 "없음"), 지난 후보에서 어림한 참고 AUC(5거래일 0.535, 20거래일 0.564. 통과 기준이 아니다)가 계산 결과에서 출력되고 `notebooks/results/pooled_softs_direction.json`에 있다. (확인: 노트북 실행 결과, JSON)
8. 노트북 17의 탐색 부분은 다섯 자산 모두 2019-12-31 이하로 자른 원자료로 만든 표만 쓴다. 입력 관측일의 최댓값과 학습·평가에 쓴 행의 기준일·목표일 최댓값이 출력돼 있고 모두 2019-12-31 이하다. (확인: 노트북의 자료 범위 출력과 검사 함수)
9. 노트북 17의 `assert`, `save_result` 호출, `open_period` 호출은 모두 함수 본문 안에 있고, 그 함수들은 합성 확인(`synthetic_run`)이 부른다. 셀의 최상위에는 `assert`, `if`, `for`, `while`, `try`가 없고, 표를 받아 값을 내는 계산은 한 줄이라도 함수 안에 있다. (확인: `PY docs/orca-dev/runs/04-tail-event-features/evidence/nb_check.py notebooks/17_pooled_softs_direction.ipynb`가 `OK`를 출력하고 종료 코드 0. 이 스크립트는 최상위의 표 계산을 잡지 못하므로 "표를 받아 값을 내는 계산은 함수 안"은 셀의 코드를 읽어 대조한다)
10. 노트북 17의 합성 확인이 실제 자료의 계산보다 앞에 있고, 실제 자료가 지나는 것과 같은 함수를 아래 합성 입력으로 돌려 모두 예외 없이 끝난다. (a) fold가 없는 표(피처 하나가 모두 결측): 주 판정 8개와 보조 판정 4개가 모두 판정 불가, P1 기각, 종료 규칙은 "종료", 리허설 후보 없음, 저장 함수(저장 대역)까지 지난다. (b) 커피 평가 행의 타깃이 한 클래스뿐인 표: 주 판정이 판정 불가다. (c) 다섯 자산 모두에 신호를 심은 표(피처 하나가 타깃의 부호를 담는다): 주 판정을 통과한 묶음 후보가 있고 P1 채택, 종료 규칙은 "계속", 리허설 후보는 통과한 묶음 후보 가운데 `auc_q05`가 가장 큰 것이다. (d) 커피를 뺀 네 자산에만 신호를 심은 표: 보조 판정을 통과한 후보가 있어도 주 판정 통과가 없으면 P1 기각, 종료 규칙은 "종료", 리허설 후보 없음이다. (e) fold는 있는데 어느 fold의 학습 행에 KC 행이 없는 표, 그리고 KC 학습 행의 타깃이 한 클래스뿐인 표: fold 검사 함수가 학습 전에 `AssertionError`로 멈춘다(판정을 내지 않는다). Worker가 (a)–(e)가 확인하는 조건마다 그 조건을 뒤집으면 합성 확인이 실패하는지를 임시 사본에서 변이로 확인하고 출력을 결정 기록에 적는다. (확인: 노트북 실행 결과, 셀의 순서, 결정 기록의 변이 출력)
11. 리허설 구간의 처리가 등록한 규칙과 같다. 주 판정을 통과한 묶음 후보가 없으면: `git diff 3c8baea -- notebooks/period_openings.jsonl`의 출력이 비어 있고 노트북 17에 `open_period`를 부르는 코드가 없다. 통과한 묶음 후보가 있으면: `notebooks/period_openings.jsonl`에 `run`이 `05-pooled-softs-direction`이고 `period`가 `rehearsal`인 줄이 정확히 하나 있고 `sealed`인 줄은 없으며 Run 2·3·4의 줄은 `3c8baea`의 것과 바이트 단위로 같고, 합성 확인이 "기록에 이 Run의 줄이 있으면 `open_period`를 부르지 않는다"를 호출 횟수를 세는 대역으로 확인하며, 노트북 17을 다시 실행해도 줄이 늘지 않고 결과 JSON이 같다. 개봉이 오류로 끝나 기록에 오류 줄이 남았으면 다시 열지 않고 결과에 "리허설 결과가 없다"와 오류 이름을 적는다. (확인: 두 명령의 출력, 기록 파일, 노트북, 재실행 전후 해시)
12. 운영 경로와 지난 실험이 바뀌지 않았다. 기준은 이 Run이 갈라진 커밋 `3c8baea`(PR #23 병합)다. `git diff --stat 3c8baea -- model_artifacts coffee/pipeline.py coffee/api.py coffee/db.py coffee/dataset.py coffee/features.py frontend 'notebooks/0*.ipynb' 'notebooks/1[0-6]*.ipynb' notebooks/results/direction_by_horizon.json notebooks/results/ic_by_horizon.json notebooks/results/three_class_selective.json notebooks/results/tail_event_features.json`의 출력이 비어 있다. (확인: 명령의 출력)
13. `PY -m pytest`가 통과한다. 수집한 테스트 수가 Run 전(258개: 241 passed, 17 skipped)보다 줄지 않았다. 노트북 17은 처음부터 끝까지 오류 없이 다시 실행되고 재실행 전후의 결과 JSON이 같다. 루프가 둘이면 마지막 루프의 끝에서 다시 확인한다. (확인: 명령 출력, `PY -m jupyter nbconvert --to notebook --execute --inplace notebooks/17_pooled_softs_direction.ipynb`, 해시)
14. `docs/development_log.md`에 이 Run의 결과(후보 수, 판정별 통과 수, 가설과 종료 규칙의 판정, 리허설의 처리, 사전 계산의 최소 AUC와 교체일 조사)와 "누가 무엇을 찾았나"가 새 항목으로 있다. 다른 자산의 교체일 달력이 거래소 문서와 대조되지 않았고 거래량 급증일과의 일치가 61–63%였다는 점, 후보 여럿을 각각 5% 검정으로 본 한계가 적혀 있다. `docs/architecture.md`에 공통 피처, 자산별 표준화, 묶음 학습, 주 판정과 보조 판정이 적혀 있다. 문서의 수치는 결과 JSON과 같고, 규칙을 설명한 문장은 코드와 같다. (확인: 두 파일의 내용, JSON·코드와의 대조)

## 제약

- **자료 범위.** 탐색은 평가 기준일 2012–2019에서만 한다. 다른 자산의 가격과 COT는 2019-12-31까지만 받는다(통과 후보가 나와 리허설을 열 때만 2021-12-31까지 받는다). 봉인(2022–2026)은 열지 않는다.
- **개봉 기록.** `notebooks/period_openings.jsonl`을 지우거나 없는 상태로 노트북 14·15·16을 실행하지 않는다(리허설이 다시 열린다). 노트북 13–16의 첫 셀은 고치지 않는다.
- **계산 전 등록.** 가설, 후보, 판정 규칙, 종료 규칙, 기준값은 계산 전에 노트북 17의 첫 셀에 적고 먼저 커밋한다. 바꿔 보지 않는다. 결과를 본 뒤 규칙을 바꾸게 되면 그 사실과 이유를 새 셀과 개발 기록에 적는다(첫 셀은 고치지 않는다).
- **노트북의 구조.** `assert`, 저장, 개봉 호출은 합성 확인이 부르는 함수 안에만 둔다. 합성 확인의 조건마다 뒤집으면 실패하는지를 Worker가 변이로 확인한다. "부르지 않는다"는 계약은 호출 횟수로 확인한다.
- **시점.** 피처는 자산마다 그 행까지의 값만으로 표준화한다. 전체 기간의 통계를 쓰지 않는다.
- **수집 경로.** 네 자산의 가격과 COT는 `softs_jobs()`로만 받는다. `candidate_jobs()`(커피의 후보 소스)와 `source_jobs()`(일일 배치)는 그대로다. `AGENTS.md`의 후보 소스 문장 옆에 이 경로를 적는다.
- **COT의 공개 시점.** 다섯 시장 모두 커피의 지연·정정 표(`candidates.cot.delayed`)를 쓴다(쓸 수 있는 날을 늦추기만 한다). 그 표에 없는 다른 시장의 정정(`research/01-cot-other-markets.md`)은 그 집계분을 쓰지 않는 것으로 처리한다(설정의 `cot_skip`).
- **기존 코드.** `binary_verdict`, `walk_forward`, `open_period`, `explore_folds`, `dataset.build`, `candidate_features`는 고치지 않는다. `adjusted_prices(close)`와 `fetch_cot(start, end)`의 결과는 그대로다. 운영 모델과 일일 배치의 출력은 바꾸지 않는다.
- **리허설 구간은 세 번 본 구간이다**(Run 2, 3, 4). 열게 되면 독립 검증이 아니라 확인이라고 기록한다.
- **기록.** 결점이나 발견을 적을 때는 누가 찾았는지 사실대로 적는다. 사용자에게 올리는 수치는 결과 JSON에서 다시 읽는다. 문서 담당의 글은 수치뿐 아니라 규칙을 설명한 문장도 코드와 대조한다.
- **단순함.** 주니어 포트폴리오다. 사용자가 왜 이렇게 했는지 설명할 수 있는 구조만 둔다.

## 인터뷰에서 정한 것

Coordinator가 사전 계산(`research/00-precheck.txt`)을 보여 주고 Q1–Q9를 추천 답과 함께 물었다. 사용자가 2026-12-07에 Q3을 바꾸고 "나머지는 추천안대로 적용해서 구현 시작"으로 승인했다.

| 질문 | 정한 답 |
|---|---|
| Q1 주 판정의 범위 | 커피 평가 행만. 기준선은 커피의 학습 구간 상승 비율. 보조 판정(다섯 자산 전체 행, 같은 날짜를 통째로 뽑는 블록 bootstrap)만 통과하면 통과로 치지 않는다 |
| Q2 자산 구분 피처 | 넣지 않는다 |
| Q3 커피 전용 피처 | **사용자가 정함:** 기후는 빼고 COT와 환율 피처를 넣는다. 다른 자산도 자기 COT로 같은 식의 피처를 만든다. 환율 피처는 Coordinator가 직전 답에서 "COT와 달러만"으로 제안한 달러 지수의 20·60거래일 변화다(산지 통화는 자산마다 달라 한 열로 묶을 수 없어 넣지 않는다. Coordinator의 해석이며 사용자에게 보고한다) |
| Q4 공통 피처 | 22개. 수익률·추세 6(`ret_1`, `ret_5`, `ret_20`, `ret_60`, `ret_250`, `ma_gap_60`), 변동성 5(`vol_5`, `vol_20`, `vol_60`, `vol_ratio_5_60`, `vol_ratio_20_60`), 거래량 변화율 1(`volume_chg`), COT 2(`cot_net_oi`, `cot_net_oi_chg_4w`), 달러 지수 2(`dollar_chg_20`, `dollar_chg_60`), 계절 2(`month_sin`, `month_cos`), 요일 4. 계절과 요일을 뺀 16개를 자산마다 그 행까지의 값으로 표준화한다(값 250개 미만이면 결측). Coordinator가 질문에서 "17개"라고 센 것은 틀렸고 18개였다(COT·달러 4개를 더해 22개) |
| Q5 다른 자산의 교체일 | 달력 후보(`research/00-precheck-rule.md`의 표)로 KC와 같은 방식의 보정을 한다. 거래소 문서와 대조하지 않았고 거래량 급증일과의 일치가 61–63%(KC 83%)라는 한계를 기록한다 |
| Q6 후보와 통과 규칙 | 후보 8개(모델 2 × 주기 2 × 학습 방식 2). 통과는 `binary_verdict`의 세 조건 그대로. 다중 비교는 한계로 등록한다. (a) 대 (b)는 같은 커피 평가 행의 Brier 차의 블록 bootstrap 95% 구간 |
| Q7 리허설 | 주 판정을 통과한 묶음 후보가 있으면 한 번 열고 확인으로만 읽는다. 없으면 열지 않는다. 봉인은 이 Run에서 열지 않는다 |
| Q8 종료 규칙 | 묶음 후보 4개 가운데 주 판정 통과가 0이면 방향 예측 실험을 끝내고 범위·변동성을 최종 산출물로 확정한다. 보조 판정만 통과한 경우도 종료다. 계산 전에 등록한다 |
| Q9 수준과 Role 명세 | Hard, Reviewer medium. Role 명세는 git 공용 폴더로 옮겼다(`d60ebec`). Worker 1은 antigravity `gemini-4-neon-medium`, Worker 2는 claude `claude-opus-5-5` medium, Reviewer는 codex `gpt-6.2-sol` medium |
| 승인 뒤 Coordinator가 설계에서 정한 것 (사용자에게 보고한다) | ① 가설 P2("묶으면 나아진다")의 기준은 쌍 4개 가운데 Brier 차의 95% 구간 위 끝이 0보다 작은 쌍이 2개 이상이다(Run 2의 D2와 같은 수). ② 리허설 후보는 통과한 묶음 후보 가운데 `auc_q05`가 가장 큰 것 하나다. ③ 거래량 변화율은 `log(최근 5거래일 평균 / 최근 60거래일 평균)`이고 거래량이 0이거나 없는 날은 빼고 평균한다(5일 창은 값 3개 이상, 60일 창은 40개 이상). ④ 통과 후보가 없으면 리허설을 여는 코드 자체를 쓰지 않는다(루프 2에서 통과 후보가 있을 때만 쓴다). ⑤ 커피만 학습한 후보가 주 판정을 통과하고 묶음 후보는 통과하지 못하면 종료 규칙은 그대로 "종료"로 판정하고, 그 사실을 사용자에게 올리는 질문으로 기록한다 |
| 계획 리뷰 뒤에 고친 것 (2026-12-07, `reviews/0-plan.md` FAIL 차단 6건. Coordinator가 고쳤고 사용자에게 보고한다) | ① 완료 기준 11·12의 비교 기준을 `main`에서 `3c8baea`로 바꿨다(로컬 `main`이 Run 4 병합 전인 `276baf3`에 머물러 있어 시작 상태에서 이미 실패했다). ② 네 자산의 수집 경로를 `softs_jobs()`로 명시하고 `AGENTS.md`에 적기로 했다. 다른 시장의 COT 정정을 CFTC 공지에서 찾아(`research/01-cot-other-markets.md`) 커피의 표에 없는 정정(설탕 2017-03-28, 코코아 2010-04-20, 오렌지주스 2013-04-17 공지분)은 쓰지 않게 했다(완료 기준 1·3(g)). ③ 사전 계산의 상관에 2012년 목표일이 섞인 것을 고쳐 다시 계산했다(`research/00-precheck-result.md`). ④ 0.535·0.564를 "통과에 필요한 값"이 아니라 지난 후보의 참고 추정치로 적었다(완료 기준 7, 등록 글). ⑤ KC 학습 행이 없는 fold와 학습에 없는 자산의 기준선: fold 검사 함수가 학습 전에 멈추고, 모델은 결측 대신 `KeyError`를 낸다(완료 기준 4(e), 10(e)). ⑥ 리허설의 재실행·오류 계약을 완료 기준 11과 계획의 루프 2에 적었다. 사소: 완료 기준 9의 검사 범위, `clean_sources`가 가격을 고치지 않는다는 사실(Coordinator가 틀리게 적었다), 교체일 달력의 사전 기준 판정("확인하지 못했다")을 결과 문서에 적었다 |
| 계획 리뷰의 재확인 뒤에 사용자가 정한 것 (2026-12-07, `reviews/0-plan-2.md` FAIL 차단 2건) | Q1: 오렌지주스의 COT는 2013-04-17 공지 직전 4주의 집계분(2013-03-19, 03-26, 04-02, 04-09)을 쓰지 않는다. Q2: 탐색 결과가 루프 1의 JSON과 같은지를 `open_period` 호출 전에 확인하게 고치고, 두 수정은 세 번째 계획 리뷰 없이 진행한다. 루프 2를 띄우게 되면 그 전에 사용자에게 알린다 |
