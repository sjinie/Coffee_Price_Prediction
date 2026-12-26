<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import BudgetRules from './components/BudgetRules.vue'
import BudgetTool from './components/BudgetTool.vue'
import ForecastCards from './components/ForecastCards.vue'
import HowItWorks from './components/HowItWorks.vue'
import NewsSection from './components/NewsSection.vue'
import PipelineSection from './components/PipelineSection.vue'
import PriceChart from './components/PriceChart.vue'
import Seasons from './components/Seasons.vue'
import TrustSection from './components/TrustSection.vue'
import TurnsSection from './components/TurnsSection.vue'
import { LIMITS, QA, RESEARCH } from './content.js'
import { HORIZONS, formatPercent } from './lib.js'

const { recent, fixed } = RESEARCH.budget_rules

const loading = ref(true)
const failed = ref(false)
const data = ref(null)
const horizon = ref(60)
// 첫 화면을 그린 뒤에 받는 큰 자료: 2005년부터의 가격과 날씨, 1년 치 뉴스
const later = ref({ prices: null, weather: null, news: null })
const laterFailed = ref(false)
const forecast = computed(() => data.value?.latest.find(row => row.horizon === horizon.value) ?? null)

async function getJson(path) {
  const response = await fetch(path)
  if (!response.ok) throw new Error(`${path} ${response.status}`)
  return response.json()
}
async function load() {
  loading.value = true
  // 하나가 실패해도 나머지는 보여 준다
  const get = (path, fallback) => getJson(path).catch(() => { failed.value = true; return fallback })
  failed.value = false
  const [prices, latest, scores, model, status, ...histories] = await Promise.all([
    get('/api/prices?days=365', []), get('/api/forecasts/latest', []), get('/api/scores', null), get('/api/models', null), get('/api/status', null),
    ...HORIZONS.map(h => get(`/api/forecasts/history?horizon=${h}&days=600`, null)),
  ])
  data.value = { prices, latest, scores, model, status, history: Object.fromEntries(HORIZONS.map((h, i) => [h, histories[i]])) }
  loading.value = false
  loadLater()
}
async function loadLater() {
  laterFailed.value = false
  const get = (key, path) => getJson(path).then(value => { later.value = { ...later.value, [key]: value } }).catch(() => { laterFailed.value = true })
  await Promise.all([get('prices', '/api/prices?start=2005-01-01'), get('weather', '/api/weather?region=br_sul_minas'), get('news', '/api/news?days=365')])
}
onMounted(async () => {
  await load()
  await nextTick()
  // 구역은 자료를 받은 뒤에 생긴다. 주소에 #results 같은 구역이 있으면 그때 옮겨 간다
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: 'instant' })
})
</script>

<template>
  <a class="skip-link" href="#main">본문으로 바로 가기</a>
  <header class="hero">
    <div class="hero-head">
      <div>
        <p class="byline">홍석진 · 수집부터 화면까지 혼자 만든 데이터 분석 프로젝트 · Python, SQL, Vue</p>
        <h1>원두 예산, 얼마로&nbsp;잡을까</h1>
        <p class="hero-sub">원두 값의 바탕인 커피 선물 가격이 한 달, 석 달, 여섯 달 뒤 어디까지 오를 수 있는지 매일 계산한다. 그보다 비싸질 확률이 10%인 가격이 <b>예산 상한</b>이다.</p>
        <p class="hero-find">2022–2026년에 최근 1년만 보고 잡은 여섯 달 뒤 예산은 네 번에 한 번({{ formatPercent(recent[120].over) }}) 모자랐다. 모델 없이 2006–2021년 기록만 써도 모자란 날은 {{ formatPercent(fixed[120].over) }}로 줄었다. 평균 여유는 {{ formatPercent(fixed[120].margin) }}로 같았다.</p>
      </div>
      <div class="hero-meta">
        <nav aria-label="구역"><a href="#compare">비교</a><a href="#decisions">판단</a><a href="#results">성적</a><a href="#method">방법</a><a href="#pipeline">파이프라인</a><a href="#news">뉴스</a><a href="https://github.com/sjinie/Coffee_Price_Prediction" target="_blank" rel="noopener noreferrer">코드</a></nav>
        <p v-if="forecast" class="asof">{{ forecast.origin_date }} 종가 {{ forecast.origin_close.toFixed(1) }}¢ 기준</p>
        <ul class="keys" aria-label="범례">
          <li><i class="key line" />실제 종가</li><li><i class="key band" />지난 예측 범위(80%)</li><li><i class="key pred" />지난 예측 가운데</li><li><i class="key fan" />오늘의 예측</li>
        </ul>
      </div>
    </div>
    <div class="hero-chart">
      <p v-if="loading" class="cap" role="status">가격과 예측을 불러오는 중입니다.</p>
      <PriceChart v-else-if="data" :prices="data.prices" :history="data.history[horizon] ?? []" :forecast="forecast" />
    </div>
    <div class="hero-foot">
      <ForecastCards v-if="data?.latest.length" v-model:horizon="horizon" :forecasts="data.latest" :scores="data.scores" />
      <p v-if="failed" class="cap" role="status">일부 자료를 불러오지 못했습니다. 받은 자료만 보여 줍니다. <button class="text-button" type="button" @click="load">다시 시도</button></p>
    </div>
  </header>

  <main v-if="data" id="main">
    <BudgetRules />
    <TurnsSection />
    <BudgetTool v-if="data.latest.length" v-model:horizon="horizon" :forecasts="data.latest" />
    <TrustSection :scores="data.scores" :history="data.history" />
    <HowItWorks :prices="data.prices" :history="data.history[20] ?? []" :forecast="data.latest.find(row => row.horizon === 20)" />
    <PipelineSection :model="data.model" :status="data.status" />
    <Seasons :prices="later.prices" :weather="later.weather" :failed="laterFailed" @retry="loadLater" />
    <NewsSection v-if="data.prices.length" :prices="data.prices" :news="later.news" :failed="laterFailed" @retry="loadLater" />
    <section class="block closing" aria-labelledby="limits-title">
      <div class="inner pair">
        <div>
          <h2 id="limits-title" class="h2 smaller">아직 못 하는 것</h2>
          <ul class="dash-list"><li v-for="item in LIMITS" :key="item">{{ item }}</li></ul>
        </div>
        <div>
          <h2 class="h2 smaller">물어볼 만한 것</h2>
          <div class="qa-list"><details v-for="item in QA" :key="item.q"><summary>{{ item.q }}</summary><p>{{ item.a }}</p></details></div>
        </div>
      </div>
    </section>
  </main>

  <footer class="block cta">
    <div class="inner">
      <p class="name">홍석진</p>
      <p class="intro">MJU, Data Science</p>
      <div class="links">
        <a href="https://github.com/sjinie/Coffee_Price_Prediction" target="_blank" rel="noopener noreferrer"><small>이 프로젝트의 코드</small>Coffee_Price_Prediction</a>
        <a href="https://github.com/sjinie" target="_blank" rel="noopener noreferrer"><small>GitHub</small>github.com/sjinie</a>
        <a href="mailto:sjinie98@gmail.com"><small>이메일</small>sjinie98@gmail.com</a>
      </div>
      <p class="cap legal">개인 포트폴리오이며 투자 조언이 아니다. 가격은 Yahoo Finance의 KC=F 종가라 거래소의 공식 정산가와 다를 수 있다.</p>
    </div>
  </footer>
</template>
