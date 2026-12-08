# 커피 선물(KC=F) 예측용 추가 데이터 소스 조사 보고서

## 요약 및 결론

5개 핵심 후보와 추가 3개 후보를 공식 문서·약관 확인 및 Python(`pandas`, `requests`, `yfinance`) 실요청으로 검증한 결과, **무료·2005년 무렵부터 현재까지·공개 시점 식별** 세 조건을 가장 깔끔하게 통과하는 후보는 **1) CFTC COT Legacy (`6dca-aqww`)**, **2) 달러 지수 (`yfinance DX-Y.NYB` 또는 `FRED DTWEXBGS`+`ALFRED`)**이며, **4) 브라질 커피 수출량 (`Comex Stat API`)**은 2005년 이후 월별 전 구간을 무료 API로 받을 수 있으나 당해 연도 잠정치 수정 때문에 과거 빈티지 복원이 안 되어 보수적 시차 적용 시에만 조건부로 쓸 수 있습니다. 반면 **3) 둘째 근월물(`c2`)**과 **5) ICE 인증 재고**는 무료이면서 이용약관을 준수해 2005년부터 자동 수집할 수 있는 공개 경로를 찾지 못했습니다.

---

## 1. 후보별 비교 표

| 항목 | 1. 투기 포지션 (CFTC COT) | 2-A. 달러 인덱스 (DXY) | 2-B. 달러 인덱스 (광의 지수) | 3. 둘째 근월물 가격 (`c2`) | 4-A. 브라질 커피 수출량 | 4-B. 브라질 커피 수출량 | 5. ICE 인증 재고 |
|---|---|---|---|---|---|---|---|
| **제공 기관과 주소** | 미국 CFTC Public Reporting<br>https://publicreporting.cftc.gov/ | Yahoo Finance (`DX-Y.NYB`)<br>https://finance.yahoo.com/quote/DX-Y.NYB/ | 세인트루이스 연준 FRED / ALFRED (`DTWEXBGS`)<br>https://fred.stlouisfed.org/series/DTWEXBGS | Nasdaq Data Link(`CHRIS/ICE_KC2`), Yahoo Finance, Stooq, Investing.com, Barchart, ICE | 브라질 산업통상서비스부 MDIC (Comex Stat)<br>https://api-comexstat.mdic.gov.br/ | 브라질 커피수출협회 (Cecafé)<br>https://www.cecafe.com.br/en/statistics/brazilian-exports/ | Intercontinental Exchange (ICE) Report 42<br>https://www.ice.com/report/42 |
| **내려받는 방법** | Socrata API (CSV/JSON, 키 불필요)<br>`.../resource/6dca-aqww.csv` (`083731`) | Python `yfinance` API | 직접 CSV 다운로드 (API 키 불필요)<br>`fredgraph.csv?id=DTWEXBGS`<br>`alfredgraph.csv?id=DTWEXBGS&vintage_date=...` | **무료 자동 수집 불가**<br>- `CHRIS` 2024-08 종료(410)<br>- `yfinance` 만기 월물 404<br>- Stooq 404 | `POST /general` JSON API (키 불필요)<br>또는 포털 CSV/Excel<br>*(구 `balanca.economia.gov.br`은 SSLError)* | 포털 화면에서 기간·유형별 Excel/문서 수동 다운로드 (공개 REST API 없음) | 웹 화면(SPA) 열람/수동 다운로드<br>(무료 공개 API 없음, 유료 ICE Data Services 필요) |
| **시작 시점 ~ 끝 시점** | **Legacy (`6dca-aqww`)**: `1986-01-15` ~ `2026-11-24` (2005년 이후 1,143건)<br>*(Disagg `72hh-3qpy`는 `2006-06-13`부터)* | `2004-01-02` ~ `2026-12-03` (5,780행) | `2006-01-02` ~ `2026-11-27` (5,455행)<br>*(구 지수 `DTWEXB`는 `1995-01-04`~`2019-12-31`)* | Investing.com·Barchart 웹 화면에는 장기 이력 존재하나 무료 API/CSV 미제공 | `1997` ~ `2026-10` (NCM `09011110` 기준 `2005-01`~`2026-10` 262개월 연속 확인) | 2005년 이후 월별 통계 포털 내 보유 | ICE 아카이브 안내상 약 20년치(`2007`~현재 추정, 2005~2006년 공백 가능성) |
| **주기** | 주간 (매주 화요일 마감 기준) | 일간 (거래일) | 일간 (미국 영업일) | 일간 (거래일) | 월간 | 월간 (일부 일일 요약) | 일간 (거래일) |
| **공개 시점 · 과거 공개일 · 수정 여부** | 관측일(화) **+3일 뒤 금요일 15:30 ET** (연방 공휴일 시 차주 월요일 15:30 ET). 원칙적 비수정(중대 오류 시만 특별 공지). 과거 공개일 산출 가능. | 당일 장 마감 시점(T+0). 사후 수정 없음. 과거 공개일=거래일. | 연준 H.10 기준 관측일 **+1영업일 ~16:15 ET** 공개. 매년 1분기 무역 가중치 갱신 시 과거 값 소급 수정(`2006-01-02` 값이 `101.4163`→`101.4155` 변경 확인). **ALFRED로 과거 빈티지 조회 가능.** | (유료·화면 소스 기준 거래일 종가 T+0) | 익월 **10영업일 이내** 발표(`2026-10`월분은 `2026-11-06` 갱신 확인). 당해 연도 매월 잠정치 수정, 익년 초 확정. **과거 빈티지(최초 발표치) 조회 불가.** | 익월 둘째 주(10~15일경 영업일) 발표. 통관·선적 보정 시 소급 수정 가능. **과거 빈티지 조회 불가.** | 당일 장 마감 후 보고서 게시. 이력 보고서가 있더라도 자동 수집 불가. |
| **무료 여부 · 약관상 제약** | **완전 무료 (Public Domain)**.<br>미 연방정부 공공데이터로 상업·재배포 제약 없음. | **무료**이나 Yahoo Finance 비공식 피드로 상업적 재배포 제한. | **완전 무료**.<br>연준 공공통계, FRED/ALFRED 이용약관(출처 표기 등) 준수 시 자유 활용. | Investing.com·Barchart·ICE 모두 **약관상 자동 스크래핑·추출 명시적 금지** (Barchart CSV 일괄 다운로드는 Premier 유료). | **완전 무료 (키 불필요)**.<br>브라질 공공데이터. 연속 호출 시 rate-limit(약 10초 대기) 주의. | 열람·수동 다운로드는 무료이나 자동 수집 API 없음. | 웹 열람은 무료이나 **ICE Report Center Click-Through Agreement**상 자동 수집·우회·재배포 금지. |
| **가격 방향 가설 (1문장)** | 비상업 투기 세력의 순매수 포지션이 역사적 극단에 치우치면 추세 과열 후 평균 회귀(반전) 신호로 작동할 수 있다 ([Sanders et al.](https://www.researchgate.net/publication/24024001_Smart_Money_CFTC_Large_Traders_in_Agricultural_Futures_Markets), [SSRN ML 연구](https://www.semanticscholar.org/paper/Does-the-CFTC-Report-Have-Predictive-Power-A-Machine-Learning-Approach)). | 달러 강세는 비미국 산지 통화 약세 및 달러 표시 원자재 구매력 하락을 통해 커피 선물 가격에 하방 압력을 준다. | (좌동) 특히 `DTWEXBGS`는 브라질·콜롬비아 등 신흥국 교역 가중치를 반영해 실질 수출국 통화 여건을 포착한다 ([FRED DTWEXBGS](https://fred.stlouisfed.org/series/DTWEXBGS)). | 근월물 대비 원월물 스프레드(백워데이션/콘탱고)는 현물 재고 긴축도와 편의수익을 반영해 선물 방향성과 상관된다. | 세계 최대 산지인 브라질의 월별 생두 수출 급증은 국제 공급 확대와 산지 헤지 매도로 연결되어 단기 가격 상승을 억제할 수 있다 ([CABI/Vesper 등](https://www.cabidigitallibrary.org/)). | (좌동) 아라비카·로부스타 및 항구별 선적 구분이 가능해 공급 흐름 파악에 유리하다. | 거래소 인증 재고의 감소는 실물 인도 가능 물량 고갈을 뜻하므로 백워데이션과 강세 압력을 높인다. |
| **실제 요청 확인** | **확인 완료** (Socrata JSON API로 `6dca-aqww` 1,942건, `72hh-3qpy` 1,068건 조회) | **확인 완료** (`yfinance` `DX-Y.NYB` 5,780행 조회) | **확인 완료** (FRED CSV 5,455행 및 ALFRED `vintage_date=2020-02-01` CSV 조회) | **확인 완료** (`yfinance` 만기 월물 404, Stooq 404 확인; Nasdaq `CHRIS` 410은 공식/커뮤니티 문서로 확인) | **확인 완료** (`POST /general` NCM `09011110` 262개월 및 `/dates/updated` 조회) | 포털 페이지 구조·안내 확인 (고정 API 부재) | `ice.com/report/42` HTTP 200 및 클릭스루 약관 경로 확인 |
| **조건 통과 여부** | **통과 (Legacy `6dca-aqww`)**<br>*(단, Managed Money는 2006-06부터)* | **조건부 통과**<br>*(약관상 비공식 피드, 프로젝트가 이미 `KC=F`에 사용 중)* | **부분 통과**<br>*(2006-01-02 시작이라 2005년 1년 공백)* | **미통과** | **부분 통과**<br>*(과거 빈티지 미제공 → 보수적 래그 필요)* | **미통과 / 비권장** | **미통과** |

---

## 2. 조사 중 눈에 띈 추가 후보 (3개)

세 가지 조건(무료, 2005년 무렵부터 현재까지, 공개 시점 식별 가능)을 모두 통과하며 실제 Python 요청으로 검증된 추가 후보는 다음과 같습니다.

| 항목 | 추가 1. CBOE 변동성 지수 (`VIXCLS`) | 추가 2. 미국 10년 기대인플레이션 (`T10YIE`) | 추가 3. 브라질 기준금리 (`SELIC` 목표, SGS 432) |
|---|---|---|---|
| **제공 기관과 주소** | 세인트루이스 연준 FRED (`VIXCLS`)<br>https://fred.stlouisfed.org/series/VIXCLS | 세인트루이스 연준 FRED (`T10YIE`)<br>https://fred.stlouisfed.org/series/T10YIE | 브라질 중앙은행(BCB) SGS API (`432`)<br>https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados |
| **내려받는 방법** | 직접 CSV 다운로드 (키 불필요)<br>`fredgraph.csv?id=VIXCLS` | 직접 CSV 다운로드 (키 불필요)<br>`fredgraph.csv?id=T10YIE` | REST JSON API (키 불필요, **10년 단위 분할 요청** 필수) |
| **시작 시점 ~ 끝 시점** | `1990-01-02` ~ `2026-12-01` (9,631행) | `2003-01-02` ~ `2026-12-02` (6,240행) | `2005-01-01` ~ `2026-12-02` (2005~2014 구간 3,652건 확인) |
| **주기** | 일간 (미국 거래일) | 일간 (미국 영업일) | 일간 (Copom 결정 반영) |
| **공개 시점 · 수정 여부** | 당일 장 마감 확정 후 반영(익일 기준 누수 없음). 사후 수정 없음. | 미국 재무부 채권 수익률 마감 후 익영업일 반영. 원칙적 비수정. | Copom 회의 종료 **당일 저녁** 공식 발표. 사후 수정 없음. |
| **무료 여부 · 약관상 제약** | 완전 무료 (FRED 약관 준수). | 완전 무료 (FRED 약관 준수). | 완전 무료 (**ODbL** 오픈데이터 라이선스, 출처 표기). |
| **가격 방향 가설 (1문장)** | 글로벌 금융시장 공포(VIX 급등) 구간에서는 기관의 위험자산 일괄 청산으로 원자재 선물도 동반 하락 압력을 받는다 ([MDPI TVP-VAR 연구](https://www.mdpi.com/)). | 기대인플레이션 상승은 실물자산·농산물 전반에 대한 인플레이션 헤지 수요를 자극해 커피 선물 가격에 상방 압력을 준다. | 브라질 기준금리(SELIC) 인상은 헤알화 강세 압력과 산지 농가의 자금조달·재고 보유 비용 상승을 통해 수출·선물 공급 타이밍에 영향을 준다. |
| **실제 요청 확인** | **확인 완료** (9,631행 조회) | **확인 완료** (6,240행 조회) | **확인 완료** (2005~2014년 3,652건 조회, 10년 초과 시 406 제한 확인) |
| **조건 통과 여부** | **통과** | **통과** | **통과** |

---

## 3. 추천 (참고용 의견)

최대 3개를 고른다면 다음 조합이 비용·약관·시점 엄밀성 측면에서 가장 현실적입니다. (최종 선택은 사용자 판단입니다.)

1. **CFTC COT Legacy (`6dca-aqww`, `083731`)**: 2005년 이전부터 현재까지 무료 공공 API로 빠짐없이 제공되며, 금요일 15:30 ET(화요일 +3일)라는 명확한 공개 시점과 비수정 원칙 덕분에 시점 누수(look-ahead bias) 없이 바로 피처화할 수 있습니다.
2. **달러 지수 (`yfinance DX-Y.NYB` 또는 `FRED DTWEXBGS`+`ALFRED`)**: 2005년 1년치를 반드시 포함하려면 `DX-Y.NYB`(`2004-01-02`~)가 유리하고, 공식 통계·빈티지 엄밀성을 중시한다면 `DTWEXBGS`+`ALFRED`(`2006-01-02`~)가 안전합니다.
3. **FRED `VIXCLS` (또는 `T10YIE` / `Comex Stat API`)**: 일별 동기화와 2005년 완전 커버를 우선하면 `VIXCLS`·`T10YIE`가 즉시 연동 가능하며, 펀더멘털(산지 수출)을 중시한다면 `Comex Stat API`에 익월 +10영업일 이상(또는 확정치 기준 +1년)의 보수적 공개 시점 규칙을 적용해 사용하는 방안이 있습니다.

---

## 4. 확인하지 못한 것 · 더 볼 만한 것

- **확인하지 못한 것:**
  - `ICE Report 42`의 실제 파일 내부 시작 연도(2007년 여부는 ICE 아카이브 안내 기준이며, 클릭스루 약관으로 인해 Python 자동 요청으로 직접 확인하지 않음).
  - `Cecafé` 포털 내부의 개별 과거 Excel 파일 시작 연도(고정 URL·API 부재로 수동 브라우저 클릭 필요).
- **더 볼 만한 것:**
  - **USDA FAS PSD (`psd_coffee_csv.zip`)**: `1960`~`2026`년 전 세계 커피 수급 데이터가 무료 일괄 CSV로 제공되는 것은 확인했으나, 과거 연도 행이 최신 수정치로 덮어쓰여(`Market_Year 2020`의 `Calendar_Year=2022, Month=6` 등) 원시 발표 빈티지 복원이 불가능함.
  - **로부스타 선물 (`RM=F`, `RC=F`)**: `yfinance`에서 404 반환으로 무료 일별 수집 불가 확인.
