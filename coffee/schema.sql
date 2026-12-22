-- 커피 예측 서비스 스키마. `python -m coffee.pipeline migrate`가 소유자 계정으로 적용한다.
-- 여러 번 실행해도 결과가 같다. API는 SELECT 권한만 있는 계정으로 접속한다.

CREATE TABLE IF NOT EXISTS prices (
    date   date PRIMARY KEY,
    open   double precision,
    high   double precision,
    low    double precision,
    close  double precision NOT NULL,
    volume double precision
);

-- 산지 일별 기상(NASA POWER). 화면 전용이며 모델 피처는 계속 Parquet와 관측일 + 4일 규칙으로 만든다.
CREATE TABLE IF NOT EXISTS weather (
    region text NOT NULL,
    date   date NOT NULL,              -- 관측일(UTC)
    precip double precision,          -- PRECTOTCORR, mm/일
    t_mean double precision,           -- T2M, ℃
    t_min  double precision,           -- T2M_MIN, ℃
    t_max  double precision,           -- T2M_MAX, ℃
    PRIMARY KEY (region, date)
);

-- 저장한 모델(model_artifacts/<버전>). 서비스 중인 버전은 하나뿐이다.
CREATE TABLE IF NOT EXISTS models (
    model_version text PRIMARY KEY,
    train_end     date NOT NULL,
    metadata      jsonb NOT NULL,                  -- metadata.json: 지평별 구성·성적, 모델 파일의 해시
    is_active     boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS models_single_active ON models (is_active) WHERE is_active;

-- 기준일마다 낸 예측. live는 그날 낸 예측, backfill은 같은 모델로 나중에 계산한 과거 예측이다.
CREATE TABLE IF NOT EXISTS forecasts (
    model_version   text NOT NULL REFERENCES models,
    origin_date     date NOT NULL,
    horizon         smallint NOT NULL CHECK (horizon > 0),   -- 몇 거래일 뒤인가 (20, 60, 120)
    target_date     date NOT NULL,
    origin_close    double precision NOT NULL,     -- 기준일 종가
    predicted_price double precision,              -- 분포의 가운데(50%)
    price_low       double precision,              -- 80% 범위의 아래 끝(10%)
    price_high      double precision,              -- 80% 범위의 위 끝(90%). 화면의 예산 상한
    quantiles       double precision[],            -- 5%, 10%, …, 95% 지점의 가격 19개
    prob_up         double precision NOT NULL CHECK (prob_up BETWEEN 0 AND 1),
    vol_percentile  double precision CHECK (vol_percentile BETWEEN 0 AND 1),  -- 예측한 폭이 최근 3년에서 몇 번째인가
    drivers         jsonb,                         -- 요인 묶음별로 가운데를 몇 % 움직였나
    kind            text NOT NULL CHECK (kind IN ('live', 'backfill')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (model_version, origin_date, horizon),
    CHECK (target_date > origin_date),
    CHECK (price_low IS NULL OR price_low <= price_high)
);
-- 이전 스키마에서 올릴 때만 바뀐다. 구매 신호는 근거가 부족해 없앴다(docs/decisions.md).
ALTER TABLE forecasts
    DROP COLUMN IF EXISTS signal,
    DROP COLUMN IF EXISTS predicted_return,
    DROP COLUMN IF EXISTS predicted_vol,
    ADD COLUMN IF NOT EXISTS quantiles double precision[],
    ADD COLUMN IF NOT EXISTS drivers jsonb;

-- 결과가 나온 예측의 채점표. 화면의 성적과 README의 숫자는 모두 여기서 나온다.
CREATE OR REPLACE VIEW forecast_outcomes AS
SELECT f.model_version, f.kind, f.horizon, f.origin_date, f.target_date, f.origin_close,
       f.predicted_price, f.price_low, f.price_high, f.prob_up,
       p.close AS actual_close,
       p.close BETWEEN f.price_low AND f.price_high AS in_range,   -- 80% 범위 안에 들어왔나
       p.close > f.price_high AS over_cap,                         -- 예산 상한을 넘었나
       (p.close > f.origin_close) = (f.prob_up > 0.5) AS direction_hit
FROM forecasts f
JOIN prices p ON p.date = f.target_date
WHERE f.price_low IS NOT NULL;

-- Jev로 분류한 뉴스. 분포 모델의 희소 입력(news_score)을 만든다(노트북 07). 기사가 없는 날은 0이다.
CREATE TABLE IF NOT EXISTS news_articles (
    content_hash   text PRIMARY KEY,               -- sha256(제목 + "\n" + 요약)
    url            text NOT NULL,
    title          text NOT NULL,
    source         text NOT NULL,
    event_at       timestamptz NOT NULL,           -- 발행 시각
    analyzed_at    timestamptz NOT NULL,
    available_at   timestamptz NOT NULL,           -- 이 시각 이후에만 쓸 수 있다
    label          text NOT NULL CHECK (label IN ('bullish', 'bearish', 'neutral', 'uncertain')),
    p_bullish      double precision NOT NULL,
    p_bearish      double precision NOT NULL,
    p_neutral      double precision NOT NULL,
    p_uncertain    double precision NOT NULL,
    relevance      double precision NOT NULL,
    confidence     double precision NOT NULL,
    model          text NOT NULL,
    prompt_version text NOT NULL,
    cost_usd       double precision NOT NULL DEFAULT 0  -- 새 파이프라인이 쓴 요청 비용(보관 분석은 0)
);
CREATE INDEX IF NOT EXISTS news_articles_event_at ON news_articles (event_at);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    command     text NOT NULL,
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status      text NOT NULL CHECK (status IN ('running', 'success', 'warning', 'failed')),
    steps       jsonb NOT NULL DEFAULT '[]',
    message     text
);
