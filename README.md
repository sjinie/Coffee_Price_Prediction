# 원두 예산, 얼마로 잡을까

커피 선물 가격이 한 달, 석 달, 여섯 달 뒤 **어디까지 오를 수 있는지** 매일 계산하는 1인 데이터 분석 프로젝트다. 원두를 미리 사야 하는 카페에 두 가지를 알려 준다. 그보다 비싸질 확률이 10%인 가격(**예산 상한**)과 내 예산이 **모자랄 확률**이다. 문제를 정하는 일부터 분석 방법, 모델, 시스템 구조의 기술적 결정까지 맡았다.

**[화면 보기](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/)** · [매일의 실행 기록](https://github.com/sjinie/Coffee_Price_Prediction/actions/workflows/daily.yml) · [결정 기록](docs/decisions.md) · [구조](docs/architecture.md)

[![첫 화면: 최근 1년의 가격과 지난 예측 범위, 오늘 계산한 예산 상한](docs/images/dashboard.png)](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/)

*2026-12-23 종가 기준. 석 달 뒤 가격이 1파운드에 338센트를 넘을 확률이 10%다.*

## 한 일

| 단계 | 한 일 | 볼 곳 |
|---|---|---|
| 문제 정의 | 가격 하나는 맞힐 수 없다는 것을 확인하고, 카페의 질문을 "얼마까지 오를 수 있나"로 바꿨다 | [노트북 02](notebooks/02_problem.ipynb) |
| 수집과 정리<br/>Python | Yahoo, FRED, NOAA, NASA에서 자료 12개를 매일 받아 입력 36개를 만든다. 공개가 늦는 값은 공개된 뒤부터만 쓰고, 오류 시세와 선물 만기가 바뀌는 날의 가짜 점프를 거른다 | [수집](coffee/sources.py), [입력](coffee/features.py), [만기 보정](coffee/prices.py) |
| 저장과 검사<br/>SQL | 표 6개와 뷰 3개를 설계했다. 윈도우 함수로 빠진 날과 튀는 값을 찾고, 지난 예측을 실제 종가와 조인해 채점한다 | [스키마와 뷰](coffee/schema.sql), [조회](coffee/db.py) |
| 모델 비교 | 통계, 트리, 딥러닝 모델을 "지금 가격 그대로"와 견줬지만 복잡한 모델은 분명히 이기지 못했다. 한 달과 여섯 달은 단순한 선형 결합을 쓰고, 석 달은 선형과 차이가 분명하지 않아 먼저 쓰던 CatBoost를 그대로 뒀다 | [노트북 04](notebooks/04_model.ipynb), [시험한 모델들](docs/decisions.md#시험하고-쓰지-않은-것) |
| 매일의 운영<br/>GitHub Actions | 2026년 10월 5일부터 12월 24일까지 81일 동안 예약 실행이 79번 돌았고 모두 끝까지 마쳤다. 9번은 자료나 뉴스 일부가 빠져 경고를 남겼다 | [실행 기록](https://github.com/sjinie/Coffee_Price_Prediction/actions/workflows/daily.yml), [워크플로](.github/workflows/daily.yml) |
| 전달<br/>FastAPI, Vue | 카페 운영자가 자기 예산을 넣으면 모자랄 확률이 나온다. 테스트를 통과한 코드만 자동으로 배포된다 | [화면](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/), [테스트와 배포](.github/workflows/ci.yml) |

## 분석에서 얻은 답

| 물은 것 | 답 | 근거 |
|---|---|---|
| 석 달 뒤 원두 값을 맞힐 수 있나 | **못 맞힌다** | 2012–2021년 석 달 뒤 예측에서 LightGBM은 "지금 가격 그대로"보다 오차가 7% 컸고 가장 나은 방법도 0.6% 작은 데 그쳤다 |
| 그러면 무엇을 말할 수 있나 | **어디까지 오를지** | 넘을 확률이 10%라고 한 가격을 2022–2026년에 실제로 넘은 날은 한 달 뒤 11%, 석 달 뒤 9%, 여섯 달 뒤 7%였다. 상한은 그날 가격보다 평균 13%, 24%, 41% 높았다 |
| 날씨와 엘니뇨가 도움이 되나 | **2012년 이후 여섯 달 뒤에는 됐다** | 그 전까지의 자료로만 배워 예측했을 때 "그대로"보다 오차(CRPS)가 2012–2021년에 3.8%, 2022–2026년에 4.5% 작았다. 같은 모델을 2001–2005년에 대 보면 차이가 없어, 늘 통하는 관계라고 보지는 않는다 |
| 뉴스로 다음 가격을 알 수 있나 | **알 수 없다** | 중요한 기사만 걸러도 그 뒤의 방향과 크기를 맞히지 못했다(2012–2021년 자료로 한 시험 네 가지 모두 불합격). 예측에서 빼고 설명에 쓴다 |
| 예산 상한이 단순한 방법보다 나은가 | **낫다고 말할 수 없다** | "늘 같은 여유 두기"(과거에 오른 폭으로 정한 여유를 늘 더하는 방법)와 비슷했다. 모델이 더하는 것은 그날의 자료에 따라 예측 범위를 위아래로 조금 옮기는 일이다 |

## 분석은 이 순서로 읽는다

노트북의 "탐색 구간"은 모델을 고른 2012–2021년, "확인 구간"은 고른 뒤에 성적을 본 2022–2026년이다.

| 노트북 | 질문 | 알게 된 것 |
|---|---|---|
| [01 자료](notebooks/01_data.ipynb) | 자료를 그대로 믿어도 되나 | 공개가 늦는 값, 오류 시세, 선물 만기가 바뀌는 날의 가짜 점프를 먼저 처리해야 한다 |
| [02 문제](notebooks/02_problem.ipynb) | 무엇을 예측해야 하나 | 가격 하나는 못 맞힌다. "얼마까지 오를 수 있나"로 바꿨다 |
| [03 뉴스](notebooks/03_news.ipynb) | 뉴스가 가격을 앞서나 | 정해진 선택지에 확률로 답하는 모델(Decision 모델) 10종을 견줘 하나를 고르고 기사 제목 14,556건을 분류했다. 같은 날의 가격과는 약하게 이어졌지만 그 뒤의 가격은 알려 주지 못했다 |
| [04 모델](notebooks/04_model.ipynb) | 어떤 모델이 나은가 | 한 달과 여섯 달은 날씨 지표마다 직선을 맞춰 평균 낸 모델(선형 결합), 석 달은 CatBoost. 범위의 폭은 늘 같게 두는 것이 한 달·석 달·여섯 달을 평균했을 때 가장 나았다. 더 옛날 자료(2001–2005년)까지 배우게 해도 나아지지 않았다 |
| [05 예산](notebooks/05_budget.ipynb) | 카페가 쓸 만한가 | 모자랄 확률은 한 달 뒤에는 5%p, 석 달 뒤에는 6%p 안에서 실제와 맞았다. 여섯 달 뒤에는 2012–2021년에 최대 11%p 높게, 2022–2026년에 최대 7%p 낮게 계산했다 |

## 어떻게 돌아가나

```mermaid
flowchart LR
  A[Yahoo · FRED<br/>NOAA · NASA] --> B
  N[Google News] --> D
  subgraph actions["GitHub Actions · 하루 한 번"]
    B[수집과 정리] --> C[예측<br/>선형 결합 · CatBoost]
    D[뉴스 분류<br/>SubQ Snap 1.3]
  end
  subgraph server["Azure 서버"]
    E[(PostgreSQL<br/>저장 · 채점)] --> F[FastAPI] --> G[Vue 화면]
  end
  B -->|가격 · 날씨| E
  C --> E
  D --> E
```

수집, 예측, 뉴스 분류는 하루 한 번 GitHub Actions에서 돈다. PostgreSQL, API, 화면은 메모리 1 GiB짜리 Azure 서버에 있다. `main`에 병합하면 테스트를 거쳐 자동으로 배포되고, 응답하지 않으면 이전 버전으로 돌아간다.

**결과를 믿을 수 있게 지킨 것**

1. 값마다 언제 알려졌는지를 따져 그날 뒤부터만 쓴다. 미래의 자료를 바꿔도 과거의 입력과 예측이 그대로인지 테스트한다.
2. 가격 모델과 뉴스 시험의 비교 규칙은 계산하기 전에 노트북에 적는다. 통과하지 못한 비교도 지우지 않는다.
3. 모델은 2012–2021년 성적으로 고른다. 석 달만 예외로, 선형이 조금 나았지만 차이가 분명하지 않아 쓰던 CatBoost를 그대로 두었다. 2022–2026년 성적은 [볼 때마다 이유와 결과를 남긴다](notebooks/period_openings.jsonl).
4. 그날 낸 예측과 나중에 계산한 예측을 섞지 않는다. 성적은 [SQL 뷰](coffee/schema.sql) `forecast_outcomes`가 실제 종가로 채점한다.

## 직접 실행하기

Docker와 [FRED API 키](https://fred.stlouisfed.org/docs/api/api_key.html)(무료)가 필요하다. AI Gateway 키가 없으면 경고를 남기고 뉴스 분류만 건너뛴다.

```bash
cp .env.example .env                          # POSTGRES_PASSWORD와 FRED_API_KEY를 채운다
docker compose up -d --build                  # PostgreSQL, API, 화면
docker compose run --rm pipeline migrate      # 표를 만든다
docker compose run --rm pipeline daily        # 2005년부터의 자료를 받고 오늘의 예측을 저장한다
docker compose run --rm pipeline backfill     # 2022년부터의 예측을 채운다
```

`http://localhost:8080`에서 화면이 열린다. 이미지를 만든 뒤 화면이 채워지기까지 맥에서 1분쯤 걸렸다. `daily`를 뉴욕 거래일 다음 날 오전 8시–오후 3시 17분(한국 시각)에 돌리면 그날의 자료가 아직 다 나오지 않아, 예측을 저장하지 않고 경고를 남긴다. 그래도 `backfill`까지 돌리면 화면이 채워진다.

<details>
<summary>테스트와 노트북</summary>

```bash
python3.12 -m venv ~/.virtualenvs/coffee && source ~/.virtualenvs/coffee/bin/activate
pip install -r requirements.txt
pytest                                        # 아래 DB가 없으면 DB 테스트는 건너뛴다
(cd frontend && npm ci && npm test && npm run build)

# DB 테스트까지 돌리려면. 표를 지우고 다시 만들므로 이름에 test가 든 DB에서만 돈다
docker run -d --rm --name coffee-test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=coffee_test -p 5433:5432 postgres:17
COFFEE_TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/coffee_test pytest
```

노트북은 `data/sources/`의 자료로 다시 실행할 수 있다. 04는 처음 한 번 원자재 선물 26종과 2004년 이전의 커피 가격·날씨·엘니뇨 지수를 더 받는다. 과거 뉴스(`data/news/headlines.parquet`)와 그 뉴스를 한꺼번에 모은 코드는 저장소에 없다. 노트북 03과 `python -m coffee.portfolio`는 이 파일이 있어야 돈다.

</details>

## 폴더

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

## 한계

1. 뉴욕 아라비카 선물의 가격을 다룬다. 카페가 사는 원두 값에는 환율, 산지 프리미엄, 운송비, 로스터의 마진이 더 붙는다.
2. 80%는 들어와야 할 범위에 2022–2026년의 실제 가격은 70–73%만 들어왔다. 벗어난 날 가운데는 범위보다 싸진 날이 더 많았다. 2024년에는 여섯 달 뒤의 상한을 세 번에 한 번 넘었다.
3. 2022–2026년 성적은 여러 모델을 견주며 이미 40번 넘게 확인했다. 앞으로의 시험은 배포한 뒤 매일 쌓이는 예측이다.
4. 뉴스 분류가 맞는지 사람이 확인하지는 않았다. 실제 기사 240개에서 큰 언어 모델 3종의 다수결과 92.5% 같았다는 것만 안다.
5. 엘니뇨 지수와 2011–2015년 이전의 경제지표는 처음 공개된 값의 기록이 없다. 나중에 고쳐졌을 수 있는 지금 값을 쓰고, 공개된 날짜는 가정했다.

투자 조언이 아니다.
