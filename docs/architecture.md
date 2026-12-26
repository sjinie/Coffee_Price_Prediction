# 구조

왜 이렇게 했는지는 [결정 기록](decisions.md)에 있다. 이 문서에는 지금 코드가 어떻게 되어 있는지만 적는다.

## 데이터 흐름

```mermaid
flowchart LR
  subgraph actions["GitHub Actions · 하루 한 번"]
    S[수집<br/>sources.py] --> F[정리와 입력<br/>features.py]
    F --> M[예측<br/>model.py]
    N[뉴스 수집과 분류<br/>news.py]
  end
  subgraph vm["서버 · Azure VM"]
    P[(PostgreSQL)] --> A[API<br/>api.py] --> W[화면<br/>frontend/]
  end
  S -->|가격 · 날씨| P
  M --> P
  N --> P
```

노트북과 매일의 배치가 같은 함수(`features.build_dataset`)로 입력을 만든다. 분석할 때와 서비스할 때의 계산이 달라지지 않게 하기 위해서다.

| 파일 | 하는 일 |
|---|---|
| `coffee/sources.py` | 데이터 12개를 받아 `data/sources/*.parquet`에 이어 붙인다. 하나가 실패해도 나머지는 저장한다 |
| `coffee/prices.py` | 거래일 달력, 만기 교체일, 교체 점프를 뺀 가격, h거래일 뒤의 정답 |
| `coffee/features.py` | 오류 시세를 거르고 예측 시점까지 알려진 값으로 입력 36개를 만든다 |
| `coffee/model.py` | 중앙값 예측(`LinearCenter`, `TreeCenter`)에 지금까지의 예측 오차를 더한 `PriceRangeModel` |
| `coffee/evaluate.py` | 한 해씩 미리 예측해 보기, 점수, 95% 구간, 확인 기간을 연 기록 |
| `coffee/news.py` | Google News에서 기사 제목을 모으고 Decision 모델(SubQ Snap 1.3)로 분류한다 |
| `coffee/pipeline.py` | 명령 셋: `migrate`(표 만들기), `daily`(하루치 갱신), `backfill`(지난 예측 채우기) |
| `coffee/db.py`, `schema.sql` | 표와 뷰, 읽고 쓰는 SQL |
| `coffee/api.py` | 읽기 전용 API |
| `coffee/portfolio.py` | 화면이 API로 읽을 수 없는 연구 숫자를 `frontend/src/research-data.json`으로 만든다 |

설정은 `configs/settings.yaml` 한 곳에 있다.

## 언제부터 쓸 수 있는 값인가

| 데이터 | 출처 | 사용 시작일 |
|---|---|---|
| 커피 선물 종가 (KC=F) | Yahoo Finance | 그날 마감부터 |
| 콜롬비아 페소 | Yahoo Finance | 다음 날 |
| 브라질 헤알, WTI 유가, 해상 운임 | FRED가 보관한 최초 공개 값(ALFRED) | 공개 다음 날. 공개 기록이 없는 과거 값은 7일(운임 45일) 늦는다고 가정 |
| 엘니뇨 지수 (ONI) | NOAA | 3개월 평균의 마지막 달이 끝나고 10일 뒤 |
| 산지 여섯 곳의 비와 기온. 예측에는 브라질 세 곳과 콜롬비아 우일라만 쓴다 | NASA POWER | 관측 4일 뒤 |
| 커피 기사 제목 | Google News | 예측에 쓰지 않는다 |

## 모델

`h거래일 뒤 로그수익률의 분포 = 중앙값 예측 + 지금까지의 예측 오차`

1. **중앙값.** 한 달과 여섯 달 뒤 예측에는 `LinearCenter`(날씨·엘니뇨·계절 입력 26개)를, 석 달 뒤 예측에는 `TreeCenter`(CatBoost, 입력 36개)를 쓴다.
2. **예측 오차.** 2012년부터 해마다 전년까지의 데이터만 학습해 예측해 보고 실제와의 차이를 모두 모은다. 이렇게 모은 오차에서 오차의 중앙값을 빼 중심을 0으로 맞춘다. 중앙값 예측에 이 오차의 10%, 50%, 90% 지점을 더하면 범위의 아래 끝, 중앙값, 예산 상한이 된다.
3. **저장.** `model_artifacts/<버전>/`에 모델 파일과 `metadata.json`(입력, 성적, 파일 해시)을 둔다. 해시가 다르면 읽지 않는다. 학습은 2021-12-31까지 결과가 나온 데이터로 한 번 했다.

**새 모델을 올리는 순서**

1. `configs/settings.yaml`의 `model_version`을 새 값으로 바꾼다. 빠뜨리면 이미 있는 버전이라 저장되지 않고 테스트에서도 드러나지 않는다.
2. 노트북 04와 05가 2022–2026년 성적을 기록할 때 붙이는 이름(`RUN`, 04의 `36-center-vs-no-change`)과 `coffee/portfolio.py`의 `BUDGET_RUN`을 새로 정한다. 그대로 두면 이전 모델의 성적을 다시 읽게 되고 테스트에서도 드러나지 않는다.
3. 노트북 04를 실행해 저장한 뒤 05를 실행한다.
4. `python -m coffee.portfolio`로 화면의 연구 숫자를 다시 만든다. 빠뜨리면 테스트가 실패한다.
5. `content.js`와 `TrustSection.vue`의 문장에 직접 적은 숫자를 노트북 결과에 맞춘다. 이 부분은 테스트가 잡지 못한다.

## 표

| 이름 | 한 행 | 메모 |
|---|---|---|
| `prices` | 거래일 | 받은 종가 그대로. `roll_day`는 만기가 바뀐 날 |
| `weather` | 산지 × 날 | 화면의 원형 그림에 쓴다 |
| `models` | 모델 버전 | 서비스 중인 버전은 하나뿐이다 |
| `forecasts` | 버전 × 기준일 × 지평(20·60·120거래일) | 분위수 19개. `kind`로 당일에 낸 예측(`live`)과 나중에 계산한 예측(`backfill`)을 구분한다 |
| `news` | 기사 제목 | 분류 확률과 `important` |
| `pipeline_runs` | 배치 실행 | 결과, 단계별 기록, 경고 이유 |
| `forecast_outcomes` (뷰) | 결과가 나온 예측 | 범위 안에 들었는지, 상한을 넘었는지. 화면의 범위와 상한 성적은 여기서 나온다 |
| `data_quality` (뷰) | 품질 검사 하나 | 아래 네 종류의 검사 다섯 개를 집계한다. `problems`가 0이면 통과. 아래 "매일의 배치" 참고 |
| `news_daily` (뷰) | 하루 | 중요 뉴스 수와 압력(오를 확률 − 내릴 확률)의 평균 |

파이프라인은 쓰기 계정(`coffee_pipeline`), API는 읽기 전용 계정(`coffee_api`)으로 접속한다.

## 매일의 배치

`.github/workflows/daily.yml`이 하루 한 번 실행된다.

1. 서버에 보관한 데이터를 받는다.
2. SSH 터널로 서버의 PostgreSQL에 연결하고 `python -m coffee.pipeline daily`를 실행한다: 새 데이터 받기 → 가격과 날씨 저장 → 품질 검사 → 오늘의 예측 저장 → 새 기사 분류.
3. 새로 모은 데이터를 서버에 다시 올린다. 배치가 실패해도 이 단계는 실행한다.

품질 검사는 SQL 뷰 `data_quality`로 최근 100일의 데이터를 확인한다. 데이터를 고치지 않고 문제의 수만 집계한다. 가격 입력이 주로 60거래일 전까지의 값을 쓰므로 검사 기간은 그보다 조금 길게 잡았다.

| 종류 | 찾는 것 |
|---|---|
| 유효성 | 종가가 0 이하이거나 하루에 25% 넘게 움직인 날 (2005년 이후 가장 큰 움직임은 15.3%) |
| 완전성 | 종가 날짜의 간격이 5일 넘게 벌어진 곳, 산지 날씨가 하루라도 빠진 곳 |
| 최신성 | 종가는 7일, 날씨는 8일 넘게 새 값이 없는 데이터 |
| 정합성 | 예측에 적힌 기준일 종가가 가격 표와 다른 예측 |

문제가 생겼을 때는 이렇게 처리한다.

| 상황 | 처리 |
|---|---|
| 품질 검사에 걸림 | 경고를 남긴다. 최근 100일의 종가에 유효하지 않은 값이 있으면 예측을 저장하지 않는다. 매일 수집할 때는 최근 7일만 다시 받으므로, 그보다 오래된 값은 데이터를 수동으로 고친 뒤 `backfill`을 실행한다 |
| 데이터 하나를 못 받음 | 전에 받은 값으로 예측하고 경고를 남긴다. 너무 오래된 값(쓸 수 있게 된 뒤로 날씨는 4일, 환율과 유가는 14일이 넘게 지난 것)은 비워 둔다 |
| 종가가 늦음 | 예측을 저장하지 않고 경고를 남긴다 |
| 예약 시각(06:17 UTC) 전에 수동으로 실행 | 당일 나올 데이터가 아직 없다. 데이터와 뉴스만 받고 경고를 남긴다 |
| 뉴스 분류 실패 | 예측은 저장하고 분류하지 못한 기사는 다음 실행에서 다시 분류한다 |
| 같은 기준일에 두 번 실행(주말 포함) | 예약 실행만 그 기준일의 `live` 예측을 새 값으로 바꾼다 |

경고의 종료 코드는 3이고 Actions에서는 노란 경고로 보인다. 이유는 `pipeline_runs.message`와 화면의 "최근 실행"에 남는다.

## 검사와 배포

`.github/workflows/ci.yml`이 PR과 `main`에서 실행된다. Python 테스트(실제 PostgreSQL 사용)와 화면 테스트, 빌드를 하고, 컨테이너를 띄워 화면과 API가 응답하는지 확인한다.

`main`에서 모두 통과하면 배포한다. 이미지는 Actions에서 만들어 SSH로 보내고, 서버의 `coffee-deploy`가 나머지 단계를 실행한다.

1. 이미지를 받는다. 그 뒤에는 SSH가 끊겨도 끝까지 실행되고 기록은 `/srv/coffee/deploy.log`에 남는다.
2. DB를 `/srv/coffee/backups`에 백업한다.
3. `schema.sql`을 적용한다. 여러 번 적용해도 결과가 같다.
4. API와 화면을 새 이미지로 바꾸고 화면이 쓰는 주소를 모두 호출해 본다.
5. 하나라도 응답하지 않으면 이전 이미지로 되돌리고 실패로 끝낸다. 성공하면 백업은 최근 7개, 이미지는 바로 앞 버전까지만 남긴다.

배포와 매일의 배치는 동시에 실행되지 않고 차례를 기다린다. 기다리는 사이 `main`에 새 커밋이 들어오면 앞 커밋은 배포하지 않는다.

**새 모델을 배포한 뒤**에는 Actions에서 Daily pipeline을 `daily`, `backfill` 순서로 한 번씩 실행한다. `backfill`은 데이터를 새로 받지 않으므로 `daily`를 먼저 실행한다. `daily`는 가장 최근 거래일의 예측을 `live`로 남기고, `backfill`은 그날을 뺀 2022년부터의 예측을 채운다.

**되돌리기.** 문제가 된 커밋을 `git revert`해 `main`에 병합하면 이전 코드가 다시 배포된다. 스키마에서 지운 열까지 되살려야 하면 서버에서 `sudo -i`로 백업을 새 이름의 DB에 먼저 복원해 비교한다.

```bash
cd /srv/coffee && docker compose exec -T postgres createdb -U postgres -O coffee_pipeline coffee_restored
docker compose exec -T postgres pg_restore -U postgres -d coffee_restored < backups/<날짜>.dump
```

**서버를 새로 만들 때**와 `deploy/`의 구성 파일을 고친 뒤에는 관리자가 `deploy/prepare-vm.sh`를 실행한다(사용법은 파일 첫머리). Actions 계정이 `sudo`로 실행할 수 있는 명령은 `coffee-deploy` 하나다.

## 화면

Vue 3으로 만들었고 차트 라이브러리는 쓰지 않는다. 문장은 대부분 `content.js`, 계산은 `lib.js`에 있다.

- 매일 바뀌는 숫자(예측, 성적, 뉴스, 실행 기록)는 API에서 읽는다.
- 모델이나 노트북을 바꾸면 달라지는 숫자는 `research-data.json`과 화면의 문장에 있다. 고치는 순서는 위의 "새 모델을 올리는 순서"와 같다.
