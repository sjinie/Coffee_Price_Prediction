# 원두 예산, 얼마로 잡을까

원두를 미리 사야 하는 카페가 예산을 얼마로 잡을지 돕는 1인 데이터 분석 프로젝트다. 커피 선물 가격이 한 달, 석 달, 여섯 달 뒤 **어디까지 오를 수 있는지** 매일 계산해, 그보다 비싸질 확률이 10%인 가격(**예산 상한**)과 내 예산이 **모자랄 확률**을 보여 준다. 2025년 학부 캡스톤의 주제를 2026년 9월에 문제 정의부터 다시 시작했다.

**[화면 보기](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/)** · [매일의 실행 기록](https://github.com/sjinie/Coffee_Price_Prediction/actions/workflows/daily.yml) · [결정 기록](docs/decisions.md) · [구조](docs/architecture.md)

[![첫 화면: 최근 1년의 가격과 지난 예측 범위, 오늘 계산한 예산 상한](docs/images/dashboard.png)](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/)

*2026-12-23 기준. 석 달 뒤에 살 원두라면 지금의 295센트가 아니라 338센트(1kg에 7.44달러)로 예산을 잡는다. 그보다 비싸질 확률이 10%다.*

**결과.** 넘을 확률이 10%라고 한 상한을 2022–2026년에 실제로 넘은 날은 한 달 뒤 11%, 석 달 뒤 9%, 여섯 달 뒤 7%였다. 매일의 배치는 2026년 10월 5일부터 81일 동안 79번 돌았고 모두 끝까지 마쳤다.

## 무엇을 보고 무엇을 정했나

| 물은 것 | 본 것 | 정한 것 |
|---|---|---|
| 석 달 뒤 가격을 맞힐 수 있나<br/>[노트북 02](notebooks/02_problem.ipynb) | LightGBM은 "지금 가격 그대로"보다 오차가 7% 컸고, 가장 나은 방법도 0.6% 작은 데 그쳤다 | **질문을 바꿨다.** "얼마가 될까"가 아니라 "얼마까지 오를 수 있나"에 답한다 |
| "사라, 기다려라"고 말해도 되나<br/>[결정 기록 10](docs/decisions.md#10-사라-기다려라를-없앴다) | 신호의 적중률은 늘 사라고 할 때보다 3–8%p 높았다. 그러나 석 달짜리 독립된 표본이 20개뿐이다 | **신호를 없앴다.** 남의 돈이 걸린 판단에는 근거가 얇아 확률만 보여 준다 |
| 뉴스가 가격을 앞서나<br/>[노트북 03](notebooks/03_news.ipynb) | 기사 제목 14,556건을 분류했다. 같은 날 가격과는 약하게 이어졌지만(상관 0.17) 예측 시험 네 가지는 모두 떨어졌다 | **예측에 넣지 않는다.** 크게 움직인 주에 무엇이 이유로 꼽혔는지 보여 주는 데 쓴다 |
| 요즘 출렁이면 범위를 넓혀야 하나<br/>[노트북 04](notebooks/04_model.ipynb) | 그렇게 하던 계산이 석 달과 여섯 달 뒤에는 실제와 거꾸로 움직이고 있었다 | **계산을 뺐다.** 규칙을 먼저 적고 후보 다섯을 견줘 가장 단순한 "늘 같은 폭"을 골랐다 |
| 어떤 모델이 나은가<br/>[노트북 04](notebooks/04_model.ipynb) | 트리와 딥러닝은 단순한 모델을 분명히 이기지 못했다. 날씨와 엘니뇨는 2022–2026년에 여섯 달 뒤의 오차를 4.5% 줄였다. 2001–2005년에는 이득이 없었다 | **날씨 지표의 선형 결합을 쓴다.** 석 달만 [CatBoost](docs/decisions.md#6-예측-범위의-가운데-값은-단순한-모델로-조금만-옮긴다)다 |
| 카페가 쓸 만한가<br/>[노트북 05](notebooks/05_budget.ipynb) | "지난 1년에 오른 만큼" 여유를 두면 여섯 달 뒤에 26–32%가 상한을 넘었다. 모델의 상한은 7%였고, 늘 같은 여유(37%)를 두는 방법과 점수가 비슷했다 | **상한 하나로 끝내지 않는다.** 내 예산이 모자랄 확률과 그 이유를 함께 보여 준다 |

## 한 일

| 단계 | 한 일 | 볼 곳 |
|---|---|---|
| 수집<br/>Python | 네 곳에서 자료 12개를 매일 받아, 값이 공개된 뒤부터만 입력으로 쓴다 | [수집](coffee/sources.py), [입력](coffee/features.py), [노트북 01](notebooks/01_data.ipynb) |
| 저장<br/>SQL | 표 6개와 뷰 3개. 윈도우 함수로 빠진 날과 튀는 값을 찾고, 지난 예측을 실제 종가와 조인해 채점한다 | [스키마와 뷰](coffee/schema.sql), [조회](coffee/db.py) |
| 운영<br/>GitHub Actions | 매일 수집하고 예측한다. 테스트를 통과한 코드만 배포하고, 응답하지 않으면 이전 버전으로 되돌린다 | [배치](.github/workflows/daily.yml), [배포](.github/workflows/ci.yml) |
| 화면<br/>FastAPI, Vue | 예산을 움직이면 모자랄 확률이 바뀐다 | [화면](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/), [API](coffee/api.py) |

## 운영하며 고친 것

| 증상 | 원인 | 고친 것 |
|---|---|---|
| 예약 실행이 여섯 번 연속 실패로 끝났다<br/>(9월 28일–10월 3일) | 한 번은 서버 접속 시간 초과, 다섯 번은 뉴스 단계 하나가 막혀 전체가 실패로 끝난 것 | 예측에 꼭 필요한 오류만 실패로, 나머지는 경고로 나눴다. 그 뒤 경고가 난 9번에도 예측은 모두 저장됐다 |
| FRED 자료만 가끔 한꺼번에 받지 못했다 | 실패한 5번은 모두 미국 중부가 아직 전날인 시각이었다. FRED에 없는 "오늘"을 물은 것으로 본다 | 장이 마감된 마지막 날까지만 요청한다 |
| 예측 범위의 폭이 하루만 수만으로 튀었다 | 1,900대여야 할 페소 환율이 3.67로 적혀 있었다 | 그 전까지의 변화에서 크게 벗어난 값만 직전 값으로 바꾼다. 다음 날 값을 미리 쓰는 보간은 하지 않는다 |
| 일찍 손으로 돌린 실행의 예측을 고칠 수 없었다<br/>(11월 11일) | 한 번 저장한 그날의 예측은 바꾸지 못하게 해 두었다 | 예약 실행만 다시 쓸 수 있고, 예약 시각 전에는 예측을 저장하지 않는다 |

## 어떻게 돌아가나

```mermaid
flowchart LR
  A[Yahoo · FRED<br/>NOAA · NASA] --> B
  N[Google News] --> D
  subgraph actions["GitHub Actions · 하루 한 번"]
    B[수집과 정리] --> C[예측]
    D[뉴스 분류]
  end
  subgraph server["Azure 서버"]
    P[(원자료<br/>Parquet)]
    E[(PostgreSQL<br/>저장 · 채점)] --> F[FastAPI] --> G[Vue 화면]
  end
  B <--> P
  B -->|가격 · 날씨| E
  C --> E
  D --> E
```

- **배치는 GitHub Actions, 서버는 DB와 화면만.** 서버 메모리가 1 GiB라 나눴다. 예약 실행이 보통 8시간쯤 늦게 시작하지만, 하루에 한 번 바뀌는 자료라 받아들였다.
- **미래의 자료가 섞이지 않게.** 자료의 뒷부분을 바꿔도 과거의 입력과 학습된 모델이 그대로인지 테스트한다.
- **다시 돌려도 안전하게.** 같은 날을 두 번 돌려도 행이 겹치지 않는다. 그날 낸 예측과 나중에 계산한 예측은 서로 덮어쓰지 못한다.

## 직접 실행하기

Docker와 [FRED API 키](https://fred.stlouisfed.org/docs/api/api_key.html)(무료)가 필요하다. 이미지를 만든 뒤 `http://localhost:8080`의 화면이 채워지기까지 1분쯤 걸린다.

```bash
cp .env.example .env                          # POSTGRES_PASSWORD와 FRED_API_KEY를 채운다
docker compose up -d --build                  # PostgreSQL, API, 화면
docker compose run --rm pipeline migrate      # 표를 만든다
docker compose run --rm pipeline daily        # 2005년부터의 자료를 받고 오늘의 예측을 저장한다
docker compose run --rm pipeline backfill     # 2022년부터의 예측을 채운다
```

<details>
<summary>실행할 때 알아 둘 것, 테스트, 폴더</summary>

AI Gateway 키가 없으면 경고를 남기고 뉴스 분류만 건너뛴다. `daily`를 뉴욕 거래일 다음 날 오전 8시–오후 3시 17분(한국 시각)에 돌리면 그날의 자료가 아직 다 나오지 않아 예측을 저장하지 않는다. 그래도 `backfill`까지 돌리면 화면이 채워진다.

```bash
python3.12 -m venv ~/.virtualenvs/coffee && source ~/.virtualenvs/coffee/bin/activate
pip install -r requirements.txt
pytest                                        # 아래 DB가 없으면 DB 테스트는 건너뛴다
(cd frontend && npm ci && npm test && npm run build)

# DB 테스트까지 돌리려면. 표를 지우고 다시 만들므로 이름에 test가 든 DB에서만 돈다
docker run -d --rm --name coffee-test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=coffee_test -p 5433:5432 postgres:17
COFFEE_TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/coffee_test pytest
```

노트북은 `data/sources/`의 자료로 다시 실행할 수 있다. 04는 처음 한 번 원자재 선물 26종과 2004년 이전의 가격·날씨를 더 받는다. 과거 뉴스(`data/news/headlines.parquet`)는 저장소에 없어 노트북 03과 `python -m coffee.portfolio`는 이 파일이 있어야 돈다.

```
coffee/           수집, 입력, 모델, 평가, 파이프라인, API
notebooks/        분석 다섯 편과 2022–2026년 성적을 볼 때마다 남긴 기록
model_artifacts/  서비스 중인 모델
frontend/         Vue 화면
configs/          자료의 출처와 모델 버전
deploy/           서버 구성과 배포 스크립트
.github/          매일의 배치와 테스트·배포 워크플로
tests/            누수, 피처, 모델, DB, 파이프라인 테스트
docs/             구조, 결정 기록, 학부 때의 문서(old_docs)
data_code/        학부 때의 코드(2025년)
```

</details>

## 한계

1. 뉴욕 아라비카 선물의 가격이다. 카페가 사는 원두 값에는 환율, 산지 프리미엄, 운송비, 로스터의 마진이 더 붙는다.
2. 80%가 들어와야 할 범위에 2022–2026년의 실제 가격은 70–73%만 들어왔다. 벗어난 날은 예상보다 싸진 쪽이 더 많았다.
3. 2022–2026년은 모델을 견주며 [40번 넘게 열어 본 기간](notebooks/period_openings.jsonl)이다. 진짜 시험은 배포한 뒤 매일 쌓이는 예측이다.

투자 조언이 아니다.
