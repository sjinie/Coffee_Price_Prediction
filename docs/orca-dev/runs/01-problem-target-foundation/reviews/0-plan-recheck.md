FAIL

## 모드와 대상

Hard · plan · Run 1 문제 정의·타깃·검증 토대 재확인. `f9a41c5..a853881`의 명세·계획 변경을 이전 차단 12건, 프로젝트 기준, 분야별 설계 문서와 대조했다. [명세](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md) · [계획](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md) · [이전 리뷰](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/reviews/0-plan.md)

## 실행한 명령과 결과

- `git archive HEAD`를 저장소 밖에 풀고 지정 Python으로 `-B -m pytest -q -p no:cacheprovider`를 실행했다. **72 passed, 17 skipped**. PostgreSQL 없이 실행했다.
- 별도 임시 사본에서 `npm ci --no-audit --no-fund`, `npm test`, `npm run build`를 실행했다. **22 passed**, 빌드 성공.
- `git ls-files -- data .env` 출력은 비어 있었다. 전후 HEAD는 `a853881`이었고 staged·unstaged diff는 비어 있었다. 기존 미추적 `orca.yaml`의 SHA-256도 같았다.

## 차단 지적

1. **계획 · 기준 12 · 이전 1번 — COT 정정본이 정정 공지보다 먼저 피처에 들어간다.** 기존 셧다운 재현에서 2018-12-24 집계분은 새 예외표를 적용하자 2019-01-02에 결측, 2019-02-01에 `1.0`으로 바뀌었다. 그러나 CFTC는 Coffee C의 2010-05-18 집계분에 05-27, 2019-03-26 집계분에 04-03 추가 포지션을 반영했다고 공지했다. `PY -B -c`로 CFTC CSV에서 해당 두 행을 받아 `(noncomm_long − noncomm_short) / open_interest`를 계산하고 계획의 `집계일 + 7일`로 `features.asof`에 붙였다. 정정 전인 2010-05-25에 `0.095650`, 2019-04-02에 `−0.163990`이 붙었다. 가용일을 정정 공지일로 바꾸자 두 날짜 모두 해당 집계분이 결측이었다. 명세 108행의 “각 값은 실제로 공개된 뒤에만 쓴다”를 만족하려면 최초 공개값이 없는 정정 행의 사용 시점이나 제외 규칙을 계약과 테스트에 넣어야 한다. [계획 180행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:180) · [CFTC 정정 공지]​(https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm)

2. **계획 · 기준 8(c)–(d) · 이전 5번 — 개봉 기록은 남지만 평가 경계와 설정 고정이 강제되지 않는다.** 명세 51–52행은 리허설을 Run마다 한 번, 봉인을 최종 후보 선정 뒤 한 번 열도록 하고 106행은 “가중치와 스케일러만 해마다 다시 맞춘다”고 한다. 계획 89–118행은 모델 팩토리에 설정의 복사본을 주고 채점 함수에 `score(data, 예측)`으로 전체 표를 넘긴다. 계획대로 작성한 합성 시제품을 `PY -B -c`로 실행하니 리허설 채점 함수가 봉인 연도의 합성 타깃 `[0.2, 0.9]`를 읽었고 리허설 실패만 기록됐다. 봉인 평가에서는 기록된 `alpha=0.3`과 달리 상태를 가진 팩토리가 fold마다 `[0.1, 0.8]`을 적용했고, 설정을 바꾼 두 번째 호출도 허용됐다. 기대 결과는 리허설에서 봉인 타깃에 닿지 않고, 봉인 fold마다 같은 설정을 쓰며, 허용 횟수를 넘긴 평가가 시작되지 않는 것이다. [명세 51행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md:51) · [계획 89행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:89)

3. **계획 · 기준 5 · 이전 6번 — 알려진 가격 왜곡이 있는 후보도 타깃 선택 조건을 통과한다.** 명세 101행은 “알려진 가격 왜곡이 없다”를 요구한다. 계획 259행은 보정 가격을 사용했고 1차 자기상관의 95% 구간이 0을 포함하면 이 조건을 충족한 것으로 판정한다. `PY -B -c`에서 `default_rng(21).normal(0, .02, 168)`로 만든 합성 월별 표본의 73번째 값에 인위적인 `+0.25`를 더했다. ADF p값은 `1.85×10⁻²⁴`, KPSS p값은 `0.10`, 자기상관 bootstrap 95% 구간은 `[−0.144, 0.126]`이었다. 계획상 월평균 후보는 세 조건을 모두 통과한다. 기대 결과는 이미 확인한 인위적 점프가 선택 규칙의 왜곡 항목에서 드러나는 것이다. 월평균 후보의 선정 자격과 분산 비교는 수정됐다. [명세 101행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md:101) · [계획 256행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:256)

4. **계획 · 기준 1 · 이전 9번 — 가격이 늦어도 Task 1-7의 수락 기준을 통과한다.** 명세 74행은 가격 파일의 마지막 날짜가 “실행 시점에 마감된 최신 거래일”이어야 한다고 한다. 계획 174–179행의 계산은 장중 수집 종료일을 바로잡지만 가장 최근 마감 **달력 날짜**를 돌려준다. `PY -B -c`에서 `2026-12-06T12:00Z`를 넣으면 계획식은 `2026-12-05`, 기존 `pipeline.scheduled_time`의 최신 거래일은 `2026-12-04`다. `update_all`에 가격을 12-03까지만 반환하는 fixture를 넣으니 `status=ok, last_date=2026-12-03`이었다. 계획 446행은 이 출력을 기록하면 충족된다. 기대 결과는 실제 마지막 가격 날짜를 거래일 달력과 대조해 **기준 1 미충족**을 드러내는 것이다. 실패한 소스에 기존 마지막 날짜를 표시하는 일은 Task에 추가됐다. [명세 74행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md:74) · [Task 1-7](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:439)

5. **계획 · 기준 9 · 이전 11번 — 노트북 10의 미확인 교체 표에 서로 다른 기간 제한이 적용된다.** 루프 2 공통 규칙은 “타깃·피처·수익률의 통계는 기준일과 목표일이 모두 2019-12-31 이하인 행으로만 계산한다”고 한다. Task 2-1의 첫 수락 기준은 기간을 한정하지 않은 교체 목록을 요구한 뒤 “미확인 교체 각각의 앞뒤 5거래일 종가·거래량·수익률”을 요구한다. 문장 그대로면 2020년 이후 미확인 교체도 수익률 표에 들어간다. 공통 규칙을 우선하면 같은 교체는 날짜와 확인 상태까지만 표에 들어간다. 마지막 셀에서 날짜를 검사하도록 추가했으므로, 두 지시가 같은 범위를 가리켜야 수락 여부를 가릴 수 있다. [루프 2 공통 규칙](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:475) · [Task 2-1 수락 기준](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:485)

6. **명세·계획 · 기준 15 — 삭제 범위는 맞췄지만 기존 노트북의 공용 코드를 수정할 수 있는지 충돌한다.** 명세 112행은 “노트북 01–07과 그것이 쓰는 코드는 이 Run에서 고치거나 지우지 않는다”고 한다. 계획 194행과 Task 1-8은 기존 `price_features` 본문을 `_price_features` 호출로 바꾸라고 한다. `rg -n 'build_dataset\(' notebooks/01_data_and_eda.ipynb`는 73행의 `data = build_dataset(sources)`를 찾았고, `coffee/features.py:402`에서 그 호출이 `price_features`에 닿는 것을 확인했다. 명세를 글자 그대로 적용하면 이 추출은 허용되지 않는다. 공용 코드의 동작을 보존하는 리팩터링까지 허용하려는 뜻이라면 명세에 그 범위를 명시해야 한다. [명세 112행](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/spec.md:112) · [Task 1-8](/Users/sj/Workspace/Coffee_Price_Prediction/docs/orca-dev/runs/01-problem-target-foundation/plan.md:454)

## 사소한 지적

없음.

## 이전 지적의 해결 여부

| 번호 | 판정 | 확인 결과 |
|---|---|---|
| 1 | 미해결 | 셧다운 예외는 재현을 통과했다. 정정 행의 공개 시점 처리가 남았다. 차단 1. |
| 2 | 해결 | 기존 `fetch_macro` fixture에서 `DTWEXBGS`의 2014년 가상 관측에 `100.5`가 미리 붙는 것을 재현했다. 새 계획은 해당 계열을 제거하고 `DX-Y.NYB`를 사용한다. |
| 3 | 해결 | 2014-09의 달력 LTD는 `09-18`, Yahoo 종가만 쓴 LTD와 거래량 급증일은 `09-17`, 달력 LTD 뒤 첫 종가는 `09-19`였다. Task 2-1은 세 근거 분류와 건수를 요구한다. |
| 4 | 해결 | 교체일 결측 하나가 든 합성 창에서 기존 최소 관측 수는 5·20·60일 모두 유효값 0개였다. 새 최소 관측 수 `4·19·58`을 적용하자 각각 5·20·60개가 계산됐다. |
| 5 | 미해결 | 평가 예외는 기록된다. 봉인 자료 접근과 반복 개봉, 실제 모델 설정의 제한이 남았다. 차단 2. |
| 6 | 미해결 | 월평균 후보 및 분산 비교는 반영됐다. 왜곡 판정이 알려진 가격 오류를 통과시킨다. 차단 3. |
| 7 | 해결 | 합성 Ljung–Box 재현에서 수익률·절댓값·부호의 p값은 각각 `0.457307`, `0.000000`, `0.000000`이었다. 새 규칙은 부호를 직접 검정해 H3를 기각한다. |
| 8 | 해결 | 기존 블록 샘플러에서 단일 클래스 표본은 `252/1000`, 단일 클래스 AUC는 `NaN`이었다. 계획은 1,000회를 고정하고 유효 표본과 판정 불가의 처리 기준을 정했다. |
| 9 | 미해결 | 마감 직전 경계와 실패 날짜 표시는 반영됐다. 최신 마감 거래일과 가격의 실제 마지막 날짜를 대조하는 수락 기준이 없다. 차단 4. |
| 10 | 해결 | 임시 pytest에서 예전 제외 목록은 `test_validation.py`를 수집하다 종료 코드 `2`를 냈다. 새 제외 목록은 `1 passed`, 종료 코드 `0`이었다. |
| 11 | 미해결 | 모든 루프 2 Task에 수락 기준과 명령이 생겼다. 노트북 10의 적용 기간이 충돌한다. 차단 5. |
| 12 | 해결 | 이번 Run에서 삭제하지 않는 범위는 일치한다. 수정 범위의 새 충돌은 차단 6에 적었다. |

## 확인 못 한 것

- 2026년 9월 이전의 실제 가격 교체일은 개별 월물 가격을 확보하지 못해 직접 확인하지 못했다. 2020년 이후 실제 수익률과 타깃 통계는 계산하지 않았다.
- 전체 소스 갱신, 새 노트북 실행, 변경 후 동결 모델 출력 대조는 구현 전 재확인에서 실행하지 않았다.
