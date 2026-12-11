<script setup>
import { computed } from 'vue'
import {
  HORIZONS, extremeWeek, formatPercent, formatSigned, isNumber, seasonality, weeklyAnomalyGrid, weeklyRainGrid,
  weeklyReturnGrid,
} from '../lib.js'
import { DECISIONS, FINDINGS, MODEL_VERSION, NEWS_FACTS, NOTES, RESEARCH, VOLATILITY, VOLATILITY_NOTE } from '../research.js'
import CopSpike from './CopSpike.vue'
import CrpsBars from './CrpsBars.vue'
import DecisionSpec from './DecisionSpec.vue'
import DotPlot from './DotPlot.vue'
import FeatureUnits from './FeatureUnits.vue'
import LongPrice from './LongPrice.vue'
import NewsLag from './NewsLag.vue'
import WalkForward from './WalkForward.vue'
import WhyChapter from './WhyChapter.vue'
import YearClock from './YearClock.vue'

const props = defineProps({
  allPrices: { type: Array, default: null },
  weather: { type: Object, default: null },
  weatherFailed: Boolean,
  fullError: { type: String, default: '' },
  model: { type: Object, default: null },
  forecast: { type: Object, default: null },
})
const emit = defineEmits(['retry-prices', 'retry-weather'])
const metadata = computed(() => props.model?.metadata ?? null)
// 연간 시계는 끝까지 관측한 해만 쓴다(올해는 아직 52주가 차지 않았다)
const years = computed(() => {
  const last = Number((props.allPrices?.at(-1)?.date ?? props.forecast?.origin_date ?? '2026').slice(0, 4)) - 1
  return Array.from({ length: last - 2005 + 1 }, (_, i) => 2005 + i)
})
const returnGrid = computed(() => (props.allPrices ? weeklyReturnGrid(props.allPrices, years.value) : null))
const rainGrid = computed(() => (props.weather ? weeklyRainGrid(props.weather, years.value) : null))
// 이상기후: 최저기온은 서리·한파, 최고기온은 폭염이 드러나도록 같은 주 평년과의 차이로 그린다
const TEMPS = [
  { kind: 'tmin', key: 't_min', name: '최저기온', lowest: true, note: '서리·한파가' },
  { kind: 'tmax', key: 't_max', name: '최고기온', lowest: false, note: '폭염이' },
]
const temps = computed(() => TEMPS.map(t => {
  const grid = props.weather ? weeklyAnomalyGrid(props.weather, years.value, t.key) : null
  const extreme = grid && extremeWeek(grid, years.value, t.lowest)
  const start = extreme && new Date(Date.UTC(extreme.year, 0, 1 + extreme.week * 7))
  return { ...t, grid, extreme, when: start ? `${extreme.year}년 ${start.getUTCMonth() + 1}월 ${start.getUTCDate()}일부터 한 주` : '' }
}))
// 자료마다 불러오는 중, 실패(다시 시도), 빈 응답을 구별한다. 실패를 '불러오는 중'으로 남겨 두지 않는다.
const hasValues = grid => Boolean(grid?.some(row => row.some(isNumber)))
const priceState = computed(() => (props.allPrices?.length ? 'ready' : props.fullError ? 'error' : props.allPrices ? 'empty' : 'loading'))
const weatherState = computed(() => (hasValues(rainGrid.value) ? 'ready' : props.weatherFailed ? 'error' : props.weather ? 'empty' : 'loading'))
const PRICE_TEXT = { loading: '전체 가격을 불러오는 중입니다.', error: '전체 가격을 불러오지 못했습니다.', empty: '표시할 가격 자료가 없습니다.' }
const WEATHER_TEXT = { loading: '산지 기상 자료를 불러오는 중입니다.', error: '산지 기상 자료를 불러오지 못했습니다.', empty: '표시할 기상 자료가 없습니다.' }
const consistency = grid => { const value = grid && seasonality(grid); return value === null || value === undefined ? '-' : value.toFixed(2) }
const activeVersion = computed(() => props.model?.model_version ?? props.model?.metadata?.distribution?.version ?? null)
const stale = computed(() => Boolean(activeVersion.value && activeVersion.value !== MODEL_VERSION))

// 그림 축과 숫자 형식
const pct = digits => v => `${formatSigned(v, digits)}%`
const plain = digits => v => `${v.toFixed(digits)}%`
const PERIODS = [['dev', '탐색(연도별 재학습)', 'muted'], ['holdout', '리허설(연도별 재학습)', 'amber']]
const periodSeries = PERIODS.map(([key, name, color]) => ({ key, name, color }))
const P = RESEARCH.periods
const R = RESEARCH.results

// 문제 정의: 탐색 마감(2005–2021, 기준일·목표일 ≤ 2021-12-31)에서 h거래일(20·60·120) 뒤 보정 가격이 움직인 폭
// coffee.portfolio가 모델 목표 y_h(월물 교체 점프 제거)와 같은 거래 세션 달력으로 계산한다
const moveRows = HORIZONS.map(h => ({ label: `${h}일`, values: RESEARCH.moves[h] }))
// 피처·방법론 단계별 기여 (ΔRMSE% vs Naive)
const ladderRows = R.ablation.steps.map((step, i) => ({
  label: step,
  values: Object.fromEntries(HORIZONS.map(h => [`h${h}`, R.ablation[h][i]])),
}))
// 결과·의사결정: 모델 metadata의 구간별 성적
const byPeriod = (h, field, scale = 1) => Object.fromEntries(PERIODS.map(([key]) => {
  const value = metadata.value?.distribution?.horizons?.[h]?.[key]?.[field]
  return [key, isNumber(value) ? value * scale : null]
}))
const metricRows = (field, scale) => HORIZONS.map(h => ({ label: `${h}일`, values: byPeriod(h, field, scale) }))
const signalRows = computed(() => PERIODS.map(([key, name]) => {
  const item = metadata.value?.distribution?.horizons?.[20]?.[key]
  const value = field => (isNumber(item?.[field]) ? item[field] * 100 : null)
  return { label: name, values: { precision: value('signal_precision'), always: value('signal_up_rate') } }
}))
const hasSignals = computed(() => signalRows.value.some(row => isNumber(row.values.precision)))
const purchaseRows = R.purchase.map(row => ({ label: `${row.horizon}일`, values: row }))
const returnStageRows = HORIZONS.map(h => ({
  label: `${h}일`,
  values: { before: R.ablation[h][0], after: R.ablation[h][2] },
}))
// 영향 요인(노트북 26): 네 방법 중 하나라도 확인된 요인만 그린다
const D = RESEARCH.insights.drivers
const shownFactors = D.factors.filter(f => f.verdict !== '확인 안 됨').sort((a, b) => b.beta - a.beta)
const betaRows = shownFactors.map(f => ({ label: f.name, values: { beta: f.beta } }))
const betaSignificant = shownFactors.filter(f => f.q < 0.05).map(f => f.name).join(', ')
// 미리 알려 준 신호: 블록 bootstrap 95% 구간이 0을 포함하지 않은 (요인, 지평)만 한 줄씩
const icRows = D.factors.flatMap(f => f.ic_sig.map(h => ({
  label: `${f.name} · ${h}일`, values: { [f.ic_robust.includes(h) ? 'robust' : 'weak']: f.ic[h] },
})))
  .sort((a, b) => b.values.ic - a.values.ic)
const VERDICT_ORDER = ['동시·선행 모두', '동시만', '선행만']
const verdictFacts = VERDICT_ORDER.map(v => ({ term: v, text: D.factors.filter(f => f.verdict === v).map(f => f.name).join(', ') || '없음' }))
// 변동성(노트북 27): 평가 장의 HAR 그림과 같은 눈금(직전 변동성 대비 RMSE 감소율, 클수록 좋음)
const TS = RESEARCH.insights.time_series
const VOL_MODELS = [['garch', 'GARCH(1,1)', 'amber'], ['har', 'HAR(연구용 기준선)', 'ink']]  // EWMA·결합은 아래 목록에 적는다
const volSeries = VOL_MODELS.map(([key, name, color]) => ({ key, name, color }))
const volRows = period => HORIZONS.map(h => ({
  label: `${h}일`, values: Object.fromEntries(VOL_MODELS.map(([key]) => [key, -TS.volatility[period][h][key]])),
}))
const flowRange = model => {
  const values = TS.flow.filter(row => row.model === model).map(row => -row.rmse_pct)  // 감소율: 클수록 좋다(변동성 그림과 같은 방향)
  return `${formatSigned(Math.min(...values), 1)}% ~ ${formatSigned(Math.max(...values), 1)}%`
}
const evaluationNotes = {
  ...NOTES.evaluation,
  method: `${P.train_start.slice(0, 4)}년부터 학습하고 탐색(${P.development.join('–')}년)과 평가(리허설 ${P.holdout.join('–')}년) 구간 모두 매년 직전 해 말까지 다시 학습하는 walk-forward로 검증했다(예: 2026년 예측은 2025년 말까지 확정 타깃 사용). 2027–2030년 봉인 구간은 열지 않았으며, 실제 서비스용 동결 모델(${MODEL_VERSION})의 학습 마감일은 train_end = ${P.development[1]}-12-31로 별도 고정해 ${P.forward_start.slice(0, 4)}년부터 예측을 기록한다.`,
}
</script>

<template>
  <section class="block why" aria-labelledby="why-title">
    <div class="inner">
      <h2 id="why-title" class="h2">왜 이렇게 만들었을까</h2>
      <p v-if="stale" class="notice" role="status">아래 연구 결과는 모델 {{ MODEL_VERSION }} 기준입니다. 지금 서비스 중인 모델은 {{ activeVersion }}입니다.</p>

      <WhyChapter side="문제 정의" :finding="FINDINGS.problem" :notes="NOTES.problem">
        <figure v-if="priceState === 'ready'"><LongPrice :prices="allPrices" /><figcaption class="cap">KC=F 주간 종가(센트/파운드), 2005년부터.</figcaption></figure>
        <p v-else class="cap" role="status">{{ PRICE_TEXT[priceState] }} <button v-if="priceState === 'error'" class="text-button" type="button" @click="emit('retry-prices')">다시 시도</button></p>
        <DotPlot :rows="moveRows" :domain="[-40, 60]" :format="pct(0)" label="지평별 h거래일 뒤 가격 변화의 하위 10%, 중앙값, 상위 10%"
          :series="[{ key: 'q10', name: '하위 10%', color: 'cyan' }, { key: 'q50', name: '중앙값', color: 'ink' }, { key: 'q90', name: '상위 10%', color: 'amber' }]">
          2005–{{ P.development[1] }}년 탐색 마감(기준일·목표일 ≤ {{ P.development[1] }}-12-31) 거래일에서 잰 h거래일 뒤 보정 가격 변화. 20거래일 뒤에는 {{ formatPercent(RESEARCH.moves[20].big) }}, 120거래일 뒤에는 {{ formatPercent(RESEARCH.moves[120].big) }}의 날에 가격이 10% 넘게 움직였다.
        </DotPlot>
      </WhyChapter>

      <WhyChapter side="데이터 탐색" :finding="FINDINGS.seasons" :notes="NOTES.seasons">
        <div class="clocks">
          <figure class="clock-figure">
            <YearClock v-if="weatherState === 'ready'" :grid="rainGrid" :years="years" kind="rain" label="브라질 남미나스 산지의 주간 강수 연간 시계" />
            <p v-else class="clock-empty cap" role="status"><span>{{ WEATHER_TEXT[weatherState] }} <button v-if="weatherState === 'error'" class="text-button" type="button" @click="emit('retry-weather')">다시 시도</button></span></p>
            <div class="ramp"><span>적음</span><i class="ramp-rain" /><span>많음</span></div>
            <p v-if="weatherState === 'ready'" class="big">{{ consistency(rainGrid) }}</p>
            <figcaption class="cap">브라질 남미나스 산지의 주간 강수(7일 기준). 숫자는 한 해의 모양이 나머지 해들의 평균과 얼마나 닮았는지(상관의 중앙값)다.</figcaption>
          </figure>
          <figure v-for="t in temps" :key="t.kind" class="clock-figure">
            <YearClock v-if="weatherState === 'ready' && hasValues(t.grid)" :grid="t.grid" :years="years" :kind="t.kind" :label="`브라질 남미나스 산지의 주간 ${t.name} 편차 연간 시계`" />
            <p v-else class="clock-empty cap" role="status"><span>{{ WEATHER_TEXT[weatherState === 'ready' ? 'empty' : weatherState] }} <button v-if="weatherState === 'error'" class="text-button" type="button" @click="emit('retry-weather')">다시 시도</button></span></p>
            <div class="ramp"><span>평년보다 추움</span><i class="ramp-return" /><span>더움</span></div>
            <p v-if="t.extreme" class="big">{{ formatSigned(t.extreme.value, 1) }}℃</p>
            <figcaption class="cap">{{ t.name }}이 같은 주 평년({{ years[0] }}–{{ years.at(-1) }}년 평균)보다 얼마나 높거나 낮았는지. {{ t.note }} 드러난다. 숫자는 평년에서 가장 크게 벗어난 주({{ t.when }})의 값이다.</figcaption>
          </figure>
        </div>
        <div class="clocks">
          <figure class="clock-figure">
            <YearClock v-if="priceState === 'ready' && hasValues(returnGrid)" :grid="returnGrid" :years="years" kind="return" label="KC=F 주간 로그수익률 연간 시계" />
            <p v-else class="clock-empty cap" role="status"><span>{{ PRICE_TEXT[priceState === 'ready' ? 'empty' : priceState] }} <button v-if="priceState === 'error'" class="text-button" type="button" @click="emit('retry-prices')">다시 시도</button></span></p>
            <div class="ramp"><span>하락</span><i class="ramp-return" /><span>상승</span></div>
            <p v-if="priceState === 'ready' && hasValues(returnGrid)" class="big">{{ consistency(returnGrid) }}</p>
            <figcaption class="cap">KC=F 주간 로그수익률. 숫자는 강수와 같은 방법으로 잰 해마다의 닮은 정도다.</figcaption>
          </figure>
        </div>
        <p class="cap">고리 하나가 한 해다. 안쪽이 {{ years[0] }}년, 바깥이 {{ years.at(-1) }}년이고 12시 방향에서 1월이 시작한다.</p>
      </WhyChapter>

      <WhyChapter side="피처 선택" :finding="FINDINGS.features" :notes="NOTES.features">
        <figure>
          <FeatureUnits :groups="RESEARCH.feature_groups" :metadata="metadata" />
          <figcaption class="cap">칸 하나가 다중공선성을 해소한 압축 서빙 피처 36개(`COMPRESSED_SERVING_FEATURES`) 중 하나다(실제 사용 피처는 모델 metadata에서 읽는다).</figcaption>
        </figure>
        <DotPlot :rows="ladderRows" :domain="[-4, 10]" :format="pct(1)" :tick-format="pct(0)" :label-width="148"
          label="단계별로 피처와 통계 방법론을 더했을 때 Naive 대비 RMSE 변화"
          :series="HORIZONS.map((h, i) => ({ key: `h${h}`, name: `${h}일`, color: ['muted', 'amber', 'cyan'][i] }))">
          Naive(수익률 0) 대비 회귀 RMSE 변화(%). 0보다 왼쪽이면 Naive보다 예측 오차가 작다(노트북 18–21).
        </DotPlot>
      </WhyChapter>

      <WhyChapter side="영향 요인" :finding="FINDINGS.drivers" :notes="NOTES.drivers">
        <div class="pair">
          <DotPlot :rows="betaRows" :domain="[-0.4, 0.4]" :format="v => formatSigned(v, 2)" :tick-format="v => formatSigned(v, 1)" :label-width="128"
            label="같은 달 커피 수익률에 대한 요인의 표준화 회귀계수" :series="[{ key: 'beta', name: '같은 달의 관계(표준화 계수)', color: 'amber' }]">
            {{ D.months }}개월(2006–2021) 월별 다중회귀의 표준화 계수(R² {{ D.r2 }}). 요인이 1표준편차 움직인 달에 커피 수익률이 몇 표준편차 움직였는지다. 오른쪽이면 함께 올랐다. BH 보정 뒤 유의한 것은 {{ betaSignificant }}이다.
          </DotPlot>
          <DotPlot :rows="icRows" :domain="[-0.2, 0.2]" :format="v => formatSigned(v, 2)" :tick-format="v => formatSigned(v, 1)" :label-width="176"
            label="몇 달 뒤 수익률을 미리 알려 준 요인과 지평의 순위 상관"
            :series="[{ key: 'robust', name: '블록 2h·3h에서도 유의', color: 'cyan' }, { key: 'weak', name: '사전 규칙(블록 h)에서만 유의', color: 'muted' }]">
            오늘의 요인 값과 h거래일 뒤 보정 수익률의 순위 상관(IC). 사전 규칙(블록 bootstrap 95% 구간이 0을 포함하지 않음)을 통과한 조합만 그렸다. 오른쪽이면 요인이 높을 때 그 뒤 가격이 올랐다. 39개 조합을 보았으므로 우연히 한두 개는 유의할 수 있다. 시점을 어긋낸 위약 검정의 유의 비율은 {{ (D.placebo_rate * 100).toFixed(1) }}%였다.
          </DotPlot>
        </div>
        <dl class="facts-list compact">
          <div><dt>묶음별 같은 달 설명력(빼면 줄어드는 R²)</dt><dd>{{ D.groups.map(g => `${g.group} ${g.dr2.toFixed(3)}(p ${g.p < 0.001 ? '< 0.001' : g.p.toFixed(3)})`).join(', ') }}. p는 묶음 계수가 모두 0이라는 가설의 HAC Wald 검정</dd></div>
          <div v-for="f in verdictFacts" :key="f.term"><dt>{{ f.term }}</dt><dd>{{ f.text }}</dd></div>
          <div v-for="s in D.serving_important" :key="`${s.horizon}-${s.group}`"><dt>예측 모델이 기댄 묶음(사후 분석)</dt><dd>{{ s.horizon }}일 {{ s.group }}: 10개 연도 중 {{ s.years }}개에서 섞으면 오차가 늘었다(평균 +{{ s.pct }}%)</dd></div>
        </dl>
      </WhyChapter>

      <WhyChapter side="뉴스 분석" :finding="FINDINGS.news" :notes="NOTES.news">
        <div class="split">
          <figure>
            <NewsLag :lag="RESEARCH.news_lag" />
            <figcaption class="cap">거래일 t의 뉴스 점수와 t+k일 수익률의 상관. 옅은 띠는 상관이 0일 때의 ±2 표준오차다.</figcaption>
          </figure>
          <dl class="facts-list"><div v-for="f in NEWS_FACTS" :key="f.term"><dt>{{ f.term }}</dt><dd>{{ f.text }}</dd></div></dl>
        </div>
        <DotPlot v-if="Object.keys(R.news_ablation).length" :rows="HORIZONS.filter(h => R.news_ablation[h]).map(h => ({ label: `${h}일`, values: R.news_ablation[h] }))" :domain="[-1, 1]" :format="pct(2)" :tick-format="pct(1)"
          label="이전 5·20·60 분포 모델에서 뉴스만 빼고 다시 계산한 CRPS 변화" :series="[['holdout', '2022–2025 참고', 'amber'], ['forward', '2026 참고', 'cyan']].map(([key, name, color]) => ({ key, name, color }))">
          이전 5·20·60 분포 모델(07)에서 뉴스 점수를 뺐을 때의 CRPS 변화(%). 0.25% 안쪽이라 20·60·120일 새 모델 입력에서는 제외하고 참고 패널로만 표시한다.
        </DotPlot>
      </WhyChapter>

      <WhyChapter side="평가" :finding="FINDINGS.evaluation" :notes="evaluationNotes">
        <div class="split">
          <figure>
            <ul class="keys"><li><i class="key sq train" />학습</li><li><i class="key sq dev" />탐색 평가</li><li><i class="key sq holdout" />리허설 평가, 1회</li><li><i class="key sq forward" />실시간 기록</li></ul>
            <WalkForward :periods="P" />
          </figure>
          <dl class="facts-list">
            <div><dt>분포의 점수</dt><dd>CRPS, 예측 분포 전체와 실제 가격의 거리</dd></div>
            <div><dt>분포의 기준선</dt><dd>현재가 유지(μ=0) + HAR 변동성 폭</dd></div>
            <div><dt>방향의 기준선</dt><dd>학습 구간의 상승 비율</dd></div>
          </dl>
        </div>
        <DotPlot :rows="VOLATILITY.map(r => ({ label: `${r.horizon}일`, values: r }))" :domain="[-25, 30]" :format="v => `${v}%`"
          label="지평별 HAR 변동성의 직전 변동성 대비 RMSE 감소율" :series="periodSeries">
          {{ VOLATILITY_NOTE }}
        </DotPlot>
      </WhyChapter>

      <WhyChapter side="결과" :finding="FINDINGS.results" :notes="NOTES.results">
        <template v-if="!stale">
          <figure>
            <ul class="keys"><li><i class="key sq dev" />탐색 {{ P.development.join('-') }} (연도별 재학습)</li><li><i class="key sq holdout" />리허설 {{ P.holdout.join('-') }} (연도별 재학습)</li></ul>
            <CrpsBars :metadata="metadata" />
            <figcaption class="cap">연도별 재학습(walk-forward) 평가에서 현재가 유지 + HAR 변동성 폭(B1 기준선) 대비 CRPS 변화(%). 0보다 왼쪽이면 예측 분포가 실제 가격에 더 가까웠다(동결 모델 {{ activeVersion ?? MODEL_VERSION }} 학습 마감일: train_end = {{ model?.train_end ?? `${P.development[1]}-12-31` }}).</figcaption>
          </figure>
          <div class="pair">
            <DotPlot :rows="metricRows('coverage80', 100)" :domain="[55, 100]" :reference="80" :format="plain(0)"
              label="연도별 재학습 평가: 지평별 80% 범위에 실제 가격이 들어간 비율" :series="periodSeries">
              연도별 재학습(walk-forward) 평가에서 80% 범위에 실제 가격이 들어간 비율. 세로선이 목표 80%다.
            </DotPlot>
            <DotPlot :rows="metricRows('auc', 1)" :domain="[0.3, 0.9]" :reference="0.5" :format="v => v.toFixed(2)" :tick-format="v => v.toFixed(1)"
              label="연도별 재학습 평가: 지평별 상승 확률의 AUC" :series="periodSeries">
              연도별 재학습(walk-forward) 평가에서 상승 확률로 오른 날과 내린 날을 가른 정도(AUC). 세로선 0.5가 동전 던지기다. 2022–2026년 연도별 재학습 평가에서 AUC는 20·60·120일 0.58·0.70·0.73을 기록했다.
            </DotPlot>
          </div>
        </template>
        <p v-else class="cap" role="status">현재 서비스 중인 모델({{ activeVersion }})과 화면 기준 모델({{ MODEL_VERSION }})이 달라, 평가 기간이 어긋나지 않도록 CRPS·80% 범위 적중률·AUC 차트를 숨겼습니다. 모델 전환이 완료되면 {{ MODEL_VERSION }} 기준 차트가 표시됩니다.</p>
      </WhyChapter>

      <WhyChapter side="변동성 예측" :finding="FINDINGS.volatility" :notes="NOTES.volatility">
        <div class="pair">
          <DotPlot v-for="[period, title] in [['탐색', '탐색 2012–2021'], ['평가', '평가 2022–2026']]" :key="period"
            :rows="volRows(period)" :domain="[-40, 25]" :format="v => `${formatSigned(v, 1)}%`" :tick-format="v => `${v}%`"
            :label="`${title}: 변동성 모형의 직전 변동성 대비 RMSE 감소율`" :series="volSeries">
            {{ title }} 연도별 재학습. 직전 h거래일 변동성을 그대로 쓰는 것보다 로그 변동성 RMSE가 몇 % 줄었는지다. 오른쪽일수록 좋다. HAR은 미래 실현 변동성을 맞히는 연구용 Ridge 기준선이고, 서빙 범위의 폭(같은 입력을 쓰되 h일 수익률의 CRPS로 학습한 추정량)과는 다르다.
          </DotPlot>
        </div>
        <dl class="facts-list compact">
          <div><dt>가격 흐름(1·3·6개월, 랜덤워크 대비 RMSE 감소율)</dt><dd>ARIMA {{ flowRange('ARIMA') }}, 지수평활 {{ flowRange('ETS') }}, 추세 랜덤워크 {{ flowRange('RW+drift') }}. 랜덤워크를 유의하게 이긴 모형 없음</dd></div>
          <div><dt>다른 변동성 후보(20·60·120일, 직전 변동성 대비 RMSE 감소율)</dt><dd>결합(EWMA·GARCH·HAR) 탐색 {{ HORIZONS.map(h => `${formatSigned(-TS.volatility['탐색'][h].combo, 1)}%`).join(' · ') }}, 평가 {{ HORIZONS.map(h => `${formatSigned(-TS.volatility['평가'][h].combo, 1)}%`).join(' · ') }}. EWMA 평가 {{ HORIZONS.map(h => `${formatSigned(-TS.volatility['평가'][h].ewma, 1)}%`).join(' · ') }}</dd></div>
          <div><dt>변동성 충격의 반감기(GARCH)</dt><dd>약 {{ Math.round(TS.garch_half_life) }}거래일. 크게 출렁이기 시작하면 한두 달 이어진다</dd></div>
          <div><dt>교체 후보(노트북 27·28)</dt><dd>{{ TS.replace_har.length ? TS.replace_har.join(', ') : '없음. 위 그림의 HAR은 연구용 기준선이다. 서빙 범위의 실제 폭을 GARCH로 바꾼 시험(노트북 28)도 탐색에서는 나았지만 평가 구간 20·60일에서 확인되지 않았다' }}</dd></div>
        </dl>
      </WhyChapter>

      <WhyChapter side="시행착오" :finding="FINDINGS.fixes" :notes="NOTES.fixes">
        <div class="pair">
          <DotPlot :rows="returnStageRows" :domain="[-4, 10]" :format="pct(1)" :tick-format="pct(0)"
            label="피처 확장·통계 방법론 적용 전후의 Naive 대비 탐색 구간 RMSE 변화"
            :series="[{ key: 'before', name: '1_기본45 트리', color: 'muted' }, { key: 'after', name: '통계방법론 대표(탐색)', color: 'amber' }]">
            비중심화 원시 트리(1_기본45)와 통계 방법론(CT-Mean · TS_CatBoost 중심화) 적용 후의 Naive 대비 탐색 구간 RMSE(%). 0보다 왼쪽일수록 오차가 작다.
          </DotPlot>
          <CopSpike :fx="RESEARCH.fx_cop">
            환율 오류 시세: Yahoo 페소 환율(COP/USD). 흐린 선이 원자료, 흰 선이 이상치 규칙을 거친 값이다. 이 기간에 원자료가 하루 만에 크게 떨어졌다 돌아온 {{ RESEARCH.fx_cop.replaced.length }}일을 직전 값으로 바꿨다.
          </CopSpike>
        </div>
        <ol class="fixes" aria-label="방향을 바꾼 결정, 시간 순서">
          <li v-for="d in DECISIONS" :key="d.when + d.title" class="fix"><h4><span class="when">{{ d.when }}</span>{{ d.title }}</h4><p>{{ d.why }}</p></li>
        </ol>
      </WhyChapter>

      <WhyChapter side="의사결정" :finding="FINDINGS.decision" :notes="NOTES.decision">
        <div class="pair">
          <DotPlot v-if="!stale && hasSignals" :rows="signalRows" :domain="[40, 70]" :reference="50" :format="plain(1)" :tick-format="plain(0)" :label-width="64"
            label="연도별 재학습 평가: 20일 매수 신호 적중률 vs 같은 날 늘 구매"
            :series="[{ key: 'precision', name: '신호 적중률', color: 'amber' }, { key: 'always', name: '같은 날 늘 구매', color: 'muted' }]">
            20일 지평의 연도별 재학습(walk-forward) 평가에서 매수 신호를 낸 날의 적중률과, 그날들에 늘 구매라고 했을 때의 적중률.
          </DotPlot>
          <p v-else-if="stale" class="cap" role="status">현재 서비스 중인 모델({{ activeVersion }})과 화면 기준 모델({{ MODEL_VERSION }})이 달라, 평가 기간이 어긋나지 않도록 매수 신호 적중률 차트를 숨겼습니다.</p>
          <p v-else class="cap">세 지평 모두 매수 기준 0.5(상승 확률 50%) 기준으로 구매/미루기 자동 신호를 복구했으며, 아래 소급·실시간 적중 기록에서 신호별 실제 적중률을 확인할 수 있습니다.</p>
          <DotPlot :rows="purchaseRows" :domain="[-3, 9]" :format="pct(2)" :tick-format="pct(0)" :label-width="56"
            label="연도별 재학습 평가: 카페 원두 재고 구매 시뮬레이션 절감률"
            :series="[{ key: 'explore', name: `탐색(${P.development.join('–')})`, color: 'amber' }, { key: 'rehearsal', name: `평가(${P.holdout.join('–')})`, color: 'muted' }]">
            연도별 재학습(walk-forward) 평가에서 예측 수익률이 양이면 선매수, 음이면 이연하는 카페 재고 구매 시뮬레이션(threshold=0)의 정기 구매 대비 절감률(%). 0보다 오른쪽이 비용 절감이다.
          </DotPlot>
        </div>
        <DecisionSpec :forecast="forecast" :metadata="metadata" />
      </WhyChapter>
    </div>
  </section>
</template>
