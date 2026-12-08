# CFTC Commitments of Traders (COT) 지연 공개 및 가용 시점 조사 보고서

조사 기준일: 2026-12-03  
조사 대상 기간: 2005-01 ~ 2026-12  
대상 상품: ICE Coffee C (CFTC 계약 코드 `083731`, API `https://publicreporting.cftc.gov/resource/6dca-aqww.csv`)

---

## 질문별 답

### 1. 2005년 1월 ~ 2026년 12월 중 COT 보고서가 평소 일정보다 늦게 공개된 기간

**결론:** 2005-01 ~ 2026-12 기간 중 평소 일정(화요일 집계분을 그 주 금요일 15:30 ET에 공개, 연방 공휴일 주에는 다음 영업일 15:30 ET)을 넘어선 대규모 지연 기간은 총 **4건**(연방정부 셧다운 3건 + 제3자 사이버 사고 1건)이며, 그 외 **대통령 행정명령 추가 공휴일/국가 애도의 날**로 화요일 이후(+7일) 또는 비정기 월요일로 밀린 단발 사례가 확인된다.

1. **2013년 10월 미국 연방정부 셧다운 (2013-10-01 ~ 2013-10-16):** 16일간 연방정부 운영 중단으로 CFTC가 보고서 작성을 멈춤. 2013-10-01 ~ 2013-10-29 집계분이 지연되었고, **2013-11-08(금)**에 정상 일정으로 복귀 예정임을 공지.
   - 출처: [CFTC Press Release 6738-13](https://www.cftc.gov/PressRoom/PressReleases/6738-13), [CFTC Press Release 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13)
2. **2018년 12월 ~ 2019년 1월 미국 연방정부 셧다운 (2018-12-22 ~ 2019-01-25):** 35일간 예산 공백으로 2018-12-21(집계일 12-18) 이후 전면 중단. 2018-12-24 ~ 2019-02-26 집계분이 지연되었으며, 매주 화·금 2건씩 순차 공개해 **2019-03-08(금)**에 정상 일정 복귀 예정임을 공지.
   - 출처: [CFTC Historical Special Announcements (2018-12-22, 2019-01-30)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm), [CFTC Press Release 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19)
3. **2023년 2월 ~ 3월 ION Cleared Derivatives 사이버 사고:** 2023년 1월 말 파생상품 청산·처리 소프트웨어 제공업체 ION의 랜섬웨어 사고로 보고사들이 포지션 데이터를 제출하지 못함. 2023-01-31 ~ 2023-03-14 집계분(7주치)이 지연되었고, **2023-03-24(금)**(집계일 2023-03-21)부터 정상 일정으로 복귀.
   - 출처: [CFTC Historical Special Announcements (2023-02-02 ~ 2023-03-21)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm), [CFTC Statement 020223](https://www.cftc.gov/PressRoom/SpeechesTestimony/cftcstatement020223), [PR 8655-23](https://www.cftc.gov/PressRoom/PressReleases/8655-23), [PR 8662-23](https://www.cftc.gov/PressRoom/PressReleases/8662-23)
4. **2025년 10월 ~ 11월 미국 연방정부 셧다운 (2025-10-01 ~ 2025-11-12):** 43일간 예산 공백으로 보고서 처리·공개가 중단. 초기 일정(PR 9138-25)은 2026-01-23 정상화 예정이었으나 가속 일정(PR 9147-25)으로 앞당겨 2025-09-30 ~ 2025-12-16 집계분(12주치)이 지연 후 **2025-12-29(월)**(집계일 2025-12-23, 성탄절 주 원래 예정일과 동일)에 정상 일정으로 복귀.
   - 출처: [CFTC Press Release 9138-25](https://www.cftc.gov/PressRoom/PressReleases/9138-25), [CFTC Press Release 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25), [CFTC Historical Special Announcements](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm)
5. **단발성 특수 휴무로 인한 지연(2014년 12월 등):**
   - **2014-12-23(화) 집계분:** 오바마 대통령 행정명령으로 2014-12-26(금)이 연방 공휴일로 추가 지정되어(12-25 목 성탄절과 연속 휴무), **2014-12-30(화) 15:30 ET**에 공개됨(집계일 + 7일). ([CFTC Historical Special Announcements, 2014-12-19](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm))
   - **2025-01-07(화) 집계분:** 지미 카터 전 대통령 국가 애도의 날(2025-01-09 목) CFTC 휴무로 **2025-01-13(월) 15:30 ET**에 공개됨(집계일 + 6일). ([CFTC Historical Special Announcements, 2025-01-07](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm))
   - (참고: 2008-12-29 공개 시 에너지 3개 계약만 2009-01-02로 지연되었고 Coffee C는 정상 공개됨. 2018-12-05 부시 전 대통령 애도의 날은 해당 주 공개일 변경 공지는 `HistoricalSpecialAnnouncements`에 기록되어 있으나 구체적 공개일 문구는 없음. 2005-01 ~ 2008-06 구간은 `HistoricalSpecialAnnouncements`가 2008-07-18부터 수록되어 있어 공식 페이지상 별도 지연 공지를 확인하지 못함.)

---

### 2. 지연 기간별 집계일 · 실제 공개일 표 및 정상 일정 복귀일

CFTC Public Reporting API(`6dca-aqww.csv`, 계약 코드 `083731`)에서 2005-01-01 ~ 2026-11-24 전체 1,143건의 `report_date_as_yyyy_mm_dd`를 직접 조회해 지연 기간 내 실제 저장된 집계일(비화요일 포함)을 모두 대조 확인했다.

#### (1) 2013년 10월 셧다운 (정상 일정 복귀일: **2013-11-08 (금)**, 집계일 `2013-11-05`부터 정상)

| 지연 사유 | 집계일 (API 확인) | 실제 공개일 | 근거 주소 | 확인 여부 |
|---|---|---|---|---|
| 2013 연방정부 셧다운 | 2013-10-01 (화) | 2013-10-25 (금) | [PR 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13) | 공식 공지로 확인 |
| 2013 연방정부 셧다운 | 2013-10-08 (화) | 미확인 (2013-10-28 주간 중 롤링 공개 예고) | [PR 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13) | 미확인 (규칙상 2013-11-08 적용) |
| 2013 연방정부 셧다운 | 2013-10-15 (화) | 미확인 (2013-10-28 주간 중 롤링 공개 예고) | [PR 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13) | 미확인 (규칙상 2013-11-08 적용) |
| 2013 연방정부 셧다운 | 2013-10-22 (화) | 미확인 (2013-11-04 주간 중 롤링 공개 예고) | [PR 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13) | 미확인 (규칙상 2013-11-08 적용) |
| 2013 연방정부 셧다운 | 2013-10-29 (화) | 미확인 (2013-11-04 주간 중 롤링 공개 예고) | [PR 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13) | 미확인 (규칙상 2013-11-08 적용) |
| (정상 복귀) | 2013-11-05 (화) | 2013-11-08 (금) (정상 일정 복귀 예정일) | [PR 6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13) | 공식 공지로 확인 (예정일) |

- **주의:** CFTC가 2013-10-28 주간 및 2013-11-04 주간의 개별 공개일을 후속 보도자료로 남기지 않았다(`6746-13` ~ `6764-13` 전수 확인 결과 없음). 따라서 프로젝트 규칙에 따라 미확인 4건(`2013-10-08` ~ `2013-10-29`)은 정상 일정 복귀일인 **2013-11-08**부터 사용하는 것이 안전하다.

#### (2) 2018년 12월 ~ 2019년 1월 셧다운 (정상 일정 복귀일: **2019-03-08 (금)**, 집계일 `2019-03-05`부터 정상)

PR 7864-19는 첫 지연분(`2018-12-24` → `2019-02-01`)의 날짜를 명시하고, 이후에는 *"매주 화요일 1건, 금요일 1건씩 정상 일정에 도달할 때까지 순차 공개 예정(expects to publish)"*이라는 일반 규칙만 공지했다. CFTC가 2025년처럼 사후 확정 표를 별도로 올리지 않았으므로, `2018-12-31` 이후 날짜는 공식 공지의 일반 규칙에서 도출한 **추정**이다(더 보수적으로는 정상 복귀일 `2019-03-08` 적용 가능).

| 지연 사유 | 집계일 (API 확인) | 실제 공개일 | 근거 주소 | 확인 여부 |
|---|---|---|---|---|
| 2018-19 셧다운 | 2018-12-24 (**월**, 성탄절) | 2019-02-01 (금) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 공식 공지로 확인 |
| 2018-19 셧다운 | 2018-12-31 (**월**, 신정) | 2019-02-05 (화) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-01-08 (화) | 2019-02-08 (금) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-01-15 (화) | 2019-02-12 (화) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-01-22 (화) | 2019-02-15 (금) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-01-29 (화) | 2019-02-19 (화) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (2/18 월 공휴일, 2/19 화 영업일) |
| 2018-19 셧다운 | 2019-02-05 (화) | 2019-02-22 (금) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-02-12 (화) | 2019-02-26 (화) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-02-19 (화) | 2019-03-01 (금) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| 2018-19 셧다운 | 2019-02-26 (화) | 2019-03-05 (화) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (공지 규칙: 화·금 순차) |
| (정상 복귀) | 2019-03-05 (화) | 2019-03-08 (금) | [PR 7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19) | 추정 (규칙상 정상 복귀일) |

#### (3) 2023년 2월 ~ 3월 ION 사이버 사고 (정상 일정 복귀일: **2023-03-24 (금)**, 집계일 `2023-03-21`부터 정상)

CFTC가 당일 공지로 매 회차 실제 공개일을 명시해 전건 확인된다.

| 지연 사유 | 집계일 (API 확인) | 실제 공개일 | 근거 주소 | 확인 여부 |
|---|---|---|---|---|
| 2023 ION 사이버 사고 | 2023-01-31 (화) | 2023-02-24 (금) | [Historical Special Announcements (2023-02-24)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 2023 ION 사이버 사고 | 2023-02-07 (화) | 2023-03-03 (금) | [Historical Special Announcements (2023-03-03)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 2023 ION 사이버 사고 | 2023-02-14 (화) | 2023-03-08 (수) | [Historical Special Announcements (2023-03-08)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 2023 ION 사이버 사고 | 2023-02-21 (화) | 2023-03-10 (금) | [Historical Special Announcements (2023-03-10)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 2023 ION 사이버 사고 | 2023-02-28 (화) | 2023-03-14 (화) | [Historical Special Announcements (2023-03-14)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 2023 ION 사이버 사고 | 2023-03-07 (화) | 2023-03-16 (목) | [Historical Special Announcements (2023-03-16)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 2023 ION 사이버 사고 | 2023-03-14 (화) | 2023-03-21 (화) | [Historical Special Announcements (2023-03-21)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| (정상 복귀) | 2023-03-21 (화) | 2023-03-24 (금) (정상 일정) | [Historical Special Announcements](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 (추가 지연 공지 없음) |

#### (4) 2025년 10월 ~ 11월 셧다운 (정상 일정 복귀일: **2025-12-29 (월)**, 집계일 `2025-12-23`부터 정상)

2025-12-09 가속 일정 보도자료(PR 9147-25)에 집계일별 공개일이 표로 확정 공지되어 있다. (초기 PR 9138-25 일정에서 `2025-11-10` 이후가 앞당겨짐.)

| 지연 사유 | 집계일 (API 확인) | 실제 공개일 | 근거 주소 | 확인 여부 |
|---|---|---|---|---|
| 2025 연방정부 셧다운 | 2025-09-30 (화) | 2025-11-19 (수) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-10-07 (화) | 2025-11-21 (금) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-10-14 (화) | 2025-11-25 (화) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-10-21 (화) | 2025-12-02 (화) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-10-28 (화) | 2025-12-05 (금) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-11-04 (화) | 2025-12-09 (화) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-11-10 (**월**, Veterans Day) | 2025-12-10 (수) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-11-18 (화) | 2025-12-12 (금) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-11-25 (화) | 2025-12-15 (월) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-12-02 (화) | 2025-12-17 (수) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-12-09 (화) | 2025-12-19 (금) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| 2025 연방정부 셧다운 | 2025-12-16 (화) | 2025-12-23 (화) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |
| (정상 복귀) | 2025-12-23 (화) | 2025-12-29 (월) (원래 일정과 동일) | [PR 9147-25](https://www.cftc.gov/PressRoom/PressReleases/9147-25) | 공식 공지로 확인 |

#### (5) 기타 개별 지연 (공휴일 + 행정명령/애도의 날)

| 지연 사유 | 집계일 (API 확인) | 실제 공개일 | 근거 주소 | 확인 여부 |
|---|---|---|---|---|
| 12/25 + 12/26(금) 행정명령 공휴일 | 2014-12-23 (화) | 2014-12-30 (화) 15:30 ET | [Historical Special Announcements (2014-12-19)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 12/24(목) 행정명령 + 12/25(금) 공휴일 | 2020-12-21 (**월**) | 2020-12-28 (월) 15:30 ET | [Historical Special Announcements (2020-12-28)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |
| 카터 전 대통령 국가 애도의 날(1/9 목) | 2025-01-07 (화) | 2025-01-13 (월) 15:30 ET | [Historical Special Announcements (2025-01-07)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm) | 공식 공지로 확인 |

---

### 3. 평소 일정에서 "집계일 + 6일(다음 월요일)부터 쓴다"는 규칙이 공개 전 값을 쓰게 되는 경우

**결론:** 위 4개 지연 기간 외에도 **3가지 경우**에서 "집계일 + 6일" 규칙이 공개 전 값을 쓰게 된다.

1. **대통령 행정명령 추가 공휴일로 공개가 화요일(집계일 + 7일)로 밀린 경우:**
   - **2014-12-23(화) 집계분 → 2014-12-30(화) 15:30 ET 공개.** 12월 25일(목) 성탄절과 12월 26일(금) 대통령 행정명령 공휴일이 겹쳐 공개가 2영업일(화요일)로 밀렸다. `집계일 + 6일`은 2014-12-29(월)이 되어 공개 전 값을 쓰게 된다.
   - 출처: [CFTC Historical Special Announcements (2014-12-19)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm)
2. **집계일 자체가 화요일이 아닌 월요일인 주에, 공개가 다음 월요일 15:30 ET에 이루어진 경우:**
   - CFTC API(`6dca-aqww.csv`, `083731`) 확인 결과 2005~2026년 사이 **비화요일 집계일 14건**(월요일 13건, 수요일 1건: `2006-07-03`, `2007-01-03(수)`, `2007-12-24`, `2007-12-31`, `2008-12-22`, `2009-11-09`, `2012-12-24`, `2012-12-31`, `2017-07-03`, `2018-12-24`, `2018-12-31`, `2020-12-21`, `2023-07-03`, `2025-11-10`)이 존재한다.
   - 월요일 집계일에 기계적으로 `+ 6일`을 더하면 **일요일**이 된다. 이 중 그 주 후반 공휴일로 공개가 다음 **월요일**(`집계일 + 7일`)로 밀린 경우(예: `2008-12-22(월)` → `2008-12-29(월)` 공개, `2020-12-21(월)` → `2020-12-28(월)` 공개)에는 일요일/월요일 장에 공개 전 값을 쓰게 된다.
   - 출처: [CFTC Historical Special Announcements (2008-12-29, 2020-12-28)](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm), CFTC API(`6dca-aqww.csv`)
3. **월요일 장중·종가(ICE Coffee C 정규장 마감 13:30 ET) 기준으로 쓰는 경우 — 모든 월요일 공개 주:**
   - CFTC [2026 Release Schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm) 확인 결과, 정규 연방 공휴일만으로는 금요일 공휴일과 월요일 공휴일이 연속(3일 간격)으로 겹치지 않아 최대 **월요일 15:30 ET**까지(`2026년 6회: 01/05*, 06/22*, 07/06*, 11/16*, 11/30*, 12/28*`)만 밀린다.
   - 그러나 CFTC의 월요일 지연 공개 시각은 **15:30 ET**이므로, 만약 "집계일 + 6일(다음 월요일)부터 쓴다"가 월요일 당일 거래(ICE Coffee C 정규장 13:30 ET 마감 이전)에 COT 값을 넣는 의미라면 **연간 4~6회의 모든 공휴일 지연 주(월요일 15:30 ET 공개)**에서 공개 전 값을 쓰게 된다. 반면 "월요일 15:30 ET 이후(즉 화요일 장부터) 쓴다"면 위 1, 2번 예외만 피하면 된다.

---

## 추천 (실무 규칙 설계 제안)

1. **기본 가용일 계산:** `집계일 + 6일` 대신 **"집계일이 속한 주의 화요일을 기준일로 잡아(월요일 집계면 +1일, 수요일 집계면 -1일) + 6일(또는 안전하게 +7일 화요일)"**로 계산하거나, 월요일 15:30 ET 공개 주까지 완전히 배제하려면 **기본 규칙을 "다음 주 화요일(또는 월요일 장 마감 후)"**로 두는 것을 권장한다.
2. **예외 표(Override Table) 반영:**
   - 2013 셧다운: `2013-10-01` → `2013-10-25`, `2013-10-08`~`2013-10-29` → `2013-11-08`
   - 2014 연말: `2014-12-23` → `2014-12-30` (실제 공개일 `2014-12-30 15:30 ET`이므로 거래일 기준 `2014-12-31`부터 사용 권장)
   - 2018-19 셧다운: `2018-12-24` → `2019-02-01`, `2018-12-31`~`2019-02-26`은 위 추정 표 또는 보수적으로 `2019-03-08` 적용
   - 2020 연말: `2020-12-21` → `2020-12-28`
   - 2023 ION 사고: 위 표의 7개 확정 날짜 적용 (`2023-02-24` ~ `2023-03-21`)
   - 2025 셧다운: 위 PR 9147-25 표의 12개 확정 날짜 적용 (`2025-11-19` ~ `2025-12-23`, 정상화 `2025-12-29`)

---

## 확인하지 못한 것

1. **2013년 10월 28일 주간 및 11월 4일 주간 개별 보고서(`2013-10-08`, `10-15`, `10-22`, `10-29`)의 정확한 공개일:** CFTC 공식 보도자료(`6745-13`)에는 주간 단위 예고만 있고, 사후 확정 날짜 공지가 없었다.
2. **2019년 2월 ~ 3월(`2018-12-31` ~ `2019-02-26`)의 사후 실제 공개일 확정 기록:** `7864-19`의 "매주 화·금 1건씩" 예고 규칙만 공식 확인되었고, 중간 변동 여부를 확인해 주는 CFTC 사후 공지는 찾지 못했다.
3. **2005-01 ~ 2008-06 구간의 소규모 지연 여부:** CFTC `HistoricalSpecialAnnouncements` 페이지가 2008-07-18부터 수록되어 있어 그 이전 공지는 확인하지 못했다(단, 웹 검색상 2005~2008-06 기간에 셧다운이나 대규모 시스템 지연 보도자료는 확인되지 않음).

## 더 볼 만한 것

- CFTC 수정 보고서(Revision): `HistoricalSpecialAnnouncements`에 Coffee C(`083731`)의 사후 포지션 수정 공지(예: `2010-05-27`, `2019-04-03`, `2008-11-14`)가 있으므로, 백테스트 시 최초 공개 시점 데이터와 수정본 차이를 점검할 여지가 있다.
