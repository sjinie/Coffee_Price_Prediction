# 원두 예산, 얼마로 잡을까

커피 선물 가격이 한 달, 석 달, 여섯 달 뒤 **어디까지 오를 수 있는지** 매일 계산해, 원두를 미리 사야 하는 카페에 **예산 상한**과 **모자랄 확률**로 답하는 1인 데이터 분석 프로젝트다. 자료 수집부터 분석, 예측 모델, 매일 도는 파이프라인, 화면까지 이어져 있다.

**[화면 보기](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/)** · [매일의 실행 기록](https://github.com/sjinie/Coffee_Price_Prediction/actions/workflows/daily.yml) · [결정 기록](docs/decisions.md) · [구조](docs/architecture.md)

[![첫 화면: 최근 1년의 가격과 지난 예측 범위, 오늘 계산한 예산 상한](docs/images/dashboard.png)](https://coffee-price-sjinie.koreacentral.cloudapp.azure.com/)

*2026-12-21 종가 기준. 석 달 뒤 가격이 338센트를 넘을 확률이 10%다.*

## 요점

| 물은 것 | 답 | 근거 |
|---|---|---|
| 석 달 뒤 원두 값을 맞힐 수 있나 | **못 맞힌다** | LightGBM은 "지금 가격 그대로"보다 오차가 7–23% 컸다 |
| 그러면 무엇을 말할 수 있나 | **어디까지 오를 수 있나** | 넘을 확률이 10%라고 한 가격을 2022–2026년에 실제로 넘은 비율은 11%, 9%, 7%였다 |
| 날씨와 엘니뇨가 도움이 되나 | **여섯 달 뒤에는 된다** | 배우지 않은 2022–2026년에 "그대로"보다 점수가 4.5% 좋았다 |
| 뉴스로 다음 가격을 알 수 있나 | **알 수 없다** | 중요한 기사만 걸러도 다음 날부터는 관계가 없었다. 예측에서 빼고 설명에 쓴다 |
| 단순한 방법보다 나은가 | **낫다고 말할 수 없다** | "늘 같은 여유 두기"와 비슷했다. 대신 어떤 예산이든 모자랄 확률을 답한다 |

## 분석은 이 순서로 읽는다

| 노트북 | 질문 | 알게 된 것 |
|---|---|---|
| [01 자료](notebooks/01_data.ipynb) | 자료를 그대로 믿어도 되나 | 공개가 늦는 값, 오류 시세, 선물 만기가 바뀌는 날의 가짜 점프를 먼저 처리해야 한다 |
| [02 문제](notebooks/02_problem.ipynb) | 무엇을 예측해야 하나 | 가격 하나는 못 맞힌다. "얼마까지 오를 수 있나"로 바꿨다 |
| [03 뉴스](notebooks/03_news.ipynb) | 뉴스가 가격을 앞서나 | 기사 제목 14,556건을 Decision 모델로 분류했다. 뉴스는 가격이 움직인 뒤에 이유를 적는다 |
| [04 모델](notebooks/04_model.ipynb) | 어떤 모델이 나은가 | 한 달과 여섯 달은 선형 결합, 석 달은 CatBoost. 범위의 폭은 단순할수록 좋았다 |
| [05 예산](notebooks/05_budget.ipynb) | 카페가 쓸 만한가 | 한 달 뒤의 확률은 실제와 3%p 안에서 맞았다. 석 달과 여섯 달은 위험을 6–7%p까지 낮게 말했다 |

## 어떻게 돌아가나

```mermaid
flowchart LR
  A[Yahoo · FRED · NOAA<br/>NASA · Google News] --> B[수집과 정리]
  B --> C[예측<br/>선형 결합 · CatBoost]
  B --> D[뉴스 분류<br/>Decision 모델]
  C --> E[(PostgreSQL)]
  D --> E
  E --> F[FastAPI] --> G[Vue 화면]
```

수집, 예측, 뉴스 분류는 하루 한 번 GitHub Actions에서 돈다. PostgreSQL, API, 화면은 메모리 1 GiB짜리 Azure 서버에 있다. `main`에 병합하면 테스트를 거쳐 자동으로 배포되고, 응답하지 않으면 이전 버전으로 돌아간다.

**결과를 믿을 수 있게 지킨 것**

1. 값마다 언제 알려졌는지를 따져 그날 뒤부터만 쓴다. 미래의 자료를 바꿔도 과거의 입력과 예측이 그대로인지 테스트한다.
2. 비교 규칙은 계산하기 전에 노트북에 적는다. 떨어진 비교도 지우지 않는다.
3. 2022–2026년은 고른 뒤에만 열고, [열 때마다 이유와 결과를 남긴다](notebooks/period_openings.jsonl).
4. 그날 낸 예측과 나중에 계산한 예측을 섞지 않는다. 성적은 SQL 뷰가 실제 종가로 채점한다.

## 직접 실행하기

Docker와 [FRED API 키](https://fred.stlouisfed.org/docs/api/api_key.html)(무료)가 필요하다. AI Gateway 키가 없으면 뉴스 분류만 건너뛴다.

```bash
cp .env.example .env                          # POSTGRES_PASSWORD와 FRED_API_KEY를 채운다
docker compose up -d --build                  # PostgreSQL, API, 화면
docker compose run --rm pipeline migrate      # 표를 만든다
docker compose run --rm pipeline daily        # 2005년부터의 자료를 받고 오늘의 예측을 저장한다
docker compose run --rm pipeline backfill     # 2022년부터의 예측을 채운다
```

`http://localhost:8080`에서 화면이 열린다.

<details>
<summary>테스트와 노트북</summary>

```bash
python3.12 -m venv ~/.virtualenvs/coffee && source ~/.virtualenvs/coffee/bin/activate
pip install -r requirements.txt
pytest                                        # DB 테스트는 COFFEE_TEST_DATABASE_URL이 있을 때만 돈다
cd frontend && npm ci && npm test && npm run build
```

노트북은 `data/sources/`의 자료로 다시 실행할 수 있다. 과거 뉴스(노트북 03)는 저장소에 올리지 않아 다시 실행하려면 새로 모아야 한다.

</details>

## 폴더

```
coffee/           수집, 입력, 모델, 평가, 파이프라인, API
notebooks/        분석 다섯 편과 확인 기간을 연 기록
model_artifacts/  서비스 중인 모델
frontend/         Vue 화면
deploy/           서버 구성과 배포 스크립트
tests/            누수, 피처, 모델, DB, 파이프라인 테스트
docs/             구조, 결정 기록, 학부 때의 문서(old_docs)
data_code/        학부 때의 코드(2025년)
```

## 한계

1. 뉴욕 아라비카 선물의 가격이다. 카페가 사는 원두 값에는 환율, 산지 프리미엄, 운송비, 로스터의 마진이 더 붙는다.
2. 80% 범위에 2022–2026년에는 70–73%만 들어왔다. 2024년에는 여섯 달 뒤의 상한을 세 번에 한 번 넘었다.
3. 2022–2026년은 여러 번 열어 본 기간이다. 처음 보는 시험은 배포한 뒤 매일 쌓이는 예측이다.
4. 뉴스 분류를 사람이 확인한 정확도는 아직 없다. 큰 언어 모델과의 일치율(92.5%)만 있다.

투자 조언이 아니다.
