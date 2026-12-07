# 다른 네 시장의 COT 공개 시점 (Run 5)

계획 리뷰(`reviews/0-plan.md` 차단 2)가 "커피로 조사한 지연·정정 표를 다른 시장에 그대로 쓰는 근거가 없다"고 짚어, Coordinator가 2026-12-07에 CFTC의 [Historical Special Announcements](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) 페이지를 받아 네 시장의 코드와 이름이 나오는 공지를 모두 읽었다. 커피의 조사는 `docs/orca-dev/runs/01-problem-target-foundation/research/03-cot-release.md`, `04-cot-revisions.md`다.

시장 코드: 코코아 `073732`, 설탕 11호 `080732`, 면화 2호 `033661`, 오렌지주스 `040701` (커피 `083731`).

## 커피의 표가 그대로 맞는 것

- **발표 지연(2013년·2018–2019년·2025년 셧다운, 2023년 ION 사고).** 공지가 "the Commitments of Traders report will not be published", "the CFTC suspended publication of the weekly COT report"처럼 보고서 전체를 가리킨다. 시장을 가리지 않는다.
- **2019-03-26 집계분 → 2019-04-03 정정.** 공지의 목록에 `ICUS Cotton No. 2 (CFTC ID 033661)`, `ICUS Cocoa (CFTC ID 073732)`, `ICUS Sugar No. 11 (CFTC ID 080732)`, `ICUS Coffee C (CFTC ID 083731)`가 있다. 오렌지주스는 없다(표를 그대로 쓰면 며칠 늦게 쓰게 될 뿐이다).
- **2010-05-18 집계분 → 2010-05-27 정정.** `ICE Futures U.S. Cocoa (CFTC ID 073732) and Coffee (CFTC ID 083731)`.
- **2012-11-27 집계분 → 2012-12-05.** 계약을 밝히지 않은 정정. 커피처럼 포함된 것으로 본다.

커피의 표는 쓸 수 있는 날을 늦추기만 한다. 해당하지 않는 시장에 적용돼도 값이 며칠 늦게 쓰일 뿐 미래 값이 섞이지 않는다.

## 커피의 표에 없는 것 (자산별로 더 처리한다)

| 시장 | 집계일 | 공지 | 원문 |
|---|---|---|---|
| 설탕 `080732` | 2017-03-28 | 2017-04-04 정정 | `April 4, 2017: Due to position reporting errors affecting several contract markets caused by account transfers and other updates, today we have published updated commitment reports for as of date March 28, 2017. The following markets are affected: … ICUS Sugar #11 (CFTC ID 080732) …` |
| 코코아 `073732` | 2010-04-20 | 2010-04-23에 내지 않고 2010-04-28에 냄 | `April 28, 2010: The reports published on April 23, 2010 for trade date April 20, 2010 now include ICE OTC Henry Hub Natural Gas (CFTC ID 023391) and ICE Futures U.S. Cocoa (CFTC ID 073732).` |
| 오렌지주스 `040701` | 밝히지 않음 (공지 직전 4주: 2013-03-19, 03-26, 04-02, 04-09) | 2013-04-17 정정 | `April 17, 2013 : Due to position reporting errors in ICUS Frozen Concentrated Orange Juice (CFTC #040701) caused by account transfers, we have published updated commitment reports for this contract market today.` |

- **처리:** 이 집계분들(설탕 하나, 코코아 하나, 오렌지주스 넷)은 그 자산의 피처에 쓰지 않는다(`softs.<자산>.cot_skip`). 정정된 값이 정정 전부터 쓰이는 일을 막는 가장 단순한 방법이다. 주간 보고서 하나가 빠지면 직전 보고서의 값이 한 주 더 쓰인다(만료가 14일이라 대개 빈 날이 생기지 않는다. 확인하지는 않았다).
- 오렌지주스의 공지는 집계일을 밝히지 않았다. 계획 리뷰의 재확인(`reviews/0-plan-2.md` 차단 1)이 직전 보고서 하나만 빼는 것으로는 모자랄 수 있다고 짚었고, 사용자가 2026-12-07에 공지 직전 4주의 집계분을 빼기로 정했다. 네 주가 이어서 빠지면 그 사이에 직전 값이 만료돼 오렌지주스의 COT 피처가 몇 주 결측이 된다.
- 면화는 2019-03-26 말고는 이름이 나온 정정이 없다.

## 값이 바뀌지 않는 공지 (처리하지 않는다)

- `July 19, 2013`: ICE 코코아의 일부 포지션을 Noncommercial에서 Commercial로 재분류("Effective with this week's Commitments of Traders report"). 과거 값을 고친 것이 아니라 그 주부터 분류가 바뀐 것이다. 코코아의 `cot_net_oi`에 이 주에 수준 변화가 있을 수 있다.

## 확인하지 못한 것

- 공지 페이지는 2008-07-18부터 있다. 2005-01–2008-07-17의 정정은 확인하지 못했다(커피의 조사와 같은 한계).
- CFTC API는 지금의(정정된) 값만 준다. 정정 전 값과의 차이는 재지 못했다.
- 페이지는 Coordinator가 받아 코드와 이름으로 찾아 읽었고, 다른 사람이나 모델이 다시 확인하지 않았다.
