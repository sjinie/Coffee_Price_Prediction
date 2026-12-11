import test, { after } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

// 실제 Vue 파일을 기존 Vite 설정으로 읽는다. 브라우저 폭만 useWidth의 초기값(720px)을 쓴다.
const server = await createServer({
  root: fileURLToPath(new URL('..', import.meta.url)),
  configFile: fileURLToPath(new URL('../vite.config.js', import.meta.url)),
  server: { middlewareMode: true }, appType: 'custom',
})
after(() => server.close())
const { default: PriceChart } = await server.ssrLoadModule('/src/components/PriceChart.vue')
const { default: TrackRecord } = await server.ssrLoadModule('/src/components/TrackRecord.vue')
const forecast = { horizon: 20, origin_date: '2026-10-02', target_date: '2026-10-30', origin_close: 100,
  predicted_price: 105, price_low: 90, price_high: 110, prob_up: .6, kind: 'live', signal: 'buy' }
const props = { horizon: 20, prices: [{ date: '2026-10-02', close: 100 }, { date: '2026-10-05', close: 103 }], latest: [forecast], history: {20:[]} }

test('이력 조회 실패를 정상적인 성적 0건으로 표시하지 않는다', async () => {
  const html = await renderToString(createSSRApp(TrackRecord, { history: {}, failedHorizons: [60] }))
  assert.match(html, /60거래일<\/td><td[^>]*>기록 조회 실패/)
  assert.doesNotMatch(html, /60거래일<\/td><td[^>]*>0<\/td>/)
  assert.doesNotMatch(html, /아직 목표일이 지난 실시간 예측이 없습니다/)
})

test('첫 실시간 가격·범위·확률 관측 하나도 화면에 표식을 남긴다', async () => {
  const row = {...forecast, origin_date:'2026-09-04', target_date:'2026-10-02'}
  const history = [
    {...row, kind:'backfill', origin_date:'2026-09-01', target_date:'2026-09-29'},
    {...row, kind:'backfill', origin_date:'2026-09-02', target_date:'2026-09-30'}, row,
  ]
  const html = await renderToString(createSSRApp(PriceChart, {...props, prices:[{date:'2026-09-01',close:98},...props.prices],history:{20:history}}))
  assert.match(html, /<circle[^>]*class="[^"]*isolated-pred[^"]*live[^"]*"[^>]*r="3"/)
  assert.match(html, /<circle[^>]*class="[^"]*isolated-prob[^"]*live[^"]*"[^>]*r="3"/)
  assert.match(html, /<rect[^>]*class="[^"]*isolated-band[^"]*live[^"]*"[^>]*width="2"/)
})

test('예측이 오래돼도 기준일 이후 실제 종가를 툴팁으로 읽는다', async () => {
  let state
  const Capture = {...PriceChart, setup(p, context) { state = PriceChart.setup(p, context); return state }}
  await renderToString(createSSRApp(Capture, props))
  const date = Date.parse('2026-10-05T00:00:00Z')
  state.onMove({clientX:state.x.value(date),currentTarget:{getBoundingClientRect:()=>({left:0,width:720})}})
  assert.equal(state.hover.value.date, '2026-10-05')
  assert.equal(state.hover.value.close, 103)
  assert.equal(state.hover.value.future, undefined)
})

test('전체 가격이 빈 배열이면 2005년부터의 축을 꾸며 그리지 않는다', async () => {
  const AllPeriod = {...PriceChart, setup(p, context) {
    const state = PriceChart.setup(p, context)
    state.period.value = 'all'
    return state
  }}
  const html = await renderToString(createSSRApp(AllPeriod, {...props, allPrices:[]}))
  assert.ok(html.includes('이 기간에 표시할 가격 자료가 없습니다.'))
  assert.equal(html.includes('<svg'), false)
})

test('Why 섹션: 전체 가격 요청이 실패하면 계속 불러오는 중이라고 하지 않고 다시 시도를 준다', async () => {
  const { default: WhySection } = await server.ssrLoadModule('/src/components/WhySection.vue')
  const failed = await renderToString(createSSRApp(WhySection, {
    allPrices: null, fullError: '전체 가격을 불러오지 못했습니다.', weather: null, weatherFailed: true,
  }))
  assert.doesNotMatch(failed, /전체 가격을 불러오는 중입니다/)
  assert.match(failed, /전체 가격을 불러오지 못했습니다\.\s*<button[^>]*>다시 시도<\/button>/)

  const empty = await renderToString(createSSRApp(WhySection, { allPrices: [], weather: null }))
  assert.doesNotMatch(empty, /전체 가격을 불러오는 중입니다/)   // 빈 응답은 로딩이 아니다
  assert.match(empty, /표시할 가격 자료가 없습니다/)
})

test('Why 섹션: 장은 문제 정의부터 의사결정까지 정한 순서이고, 장마다 질문·방법·판단이 붙는다', async () => {
  const { default: WhySection } = await server.ssrLoadModule('/src/components/WhySection.vue')
  const html = await renderToString(createSSRApp(WhySection, { allPrices: [], weather: null }))
  const sides = [...html.matchAll(/<p class="side">([^<]+)<\/p>/g)].map(m => m[1])
  assert.deepEqual(sides, ['문제 정의', '데이터 탐색', '피처 선택', '영향 요인', '뉴스 분석', '평가', '결과', '변동성 예측', '시행착오', '의사결정'])
  assert.equal([...html.matchAll(/<dl class="qmj">/g)].length, 10)
  // 영향 요인 장은 네 방법 중 하나라도 확인된 요인만 그림의 행으로 그리고, 확인되지 않은 요인은 넣지 않는다
  const rowLabels = [...html.matchAll(/<text class="direct-label strong"[^>]*>([^<]+)<\/text>/g)].map(m => m[1])
  for (const name of ['브라질 고온', '헤알 환율', '투기 순포지션', '헤알 환율 · 120일', '미국 금리 · 20일']) {
    assert.ok(rowLabels.includes(name), `그림 행에 ${name}이(가) 없다`)
  }
  assert.doesNotMatch(html, /ENSO 상태/)
})

test('CRPS 막대: 값이 ±1% 안이면 0.5 간격 눈금을 소수로 적어 같은 글자가 겹치지 않는다', async () => {
  const { default: CrpsBars } = await server.ssrLoadModule('/src/components/CrpsBars.vue')
  const html = await renderToString(createSSRApp(CrpsBars, { metadata: null }))
  const ticks = [...html.matchAll(/text-anchor="middle">([^<]+)<\/text>/g)].map(m => m[1])
  assert.deepEqual(ticks, ['−1%', '−0.5%', '0', '+0.5%', '+1%'])
})

const apiModelFrom = version => {
  const dist = JSON.parse(
    readFileSync(fileURLToPath(new URL(`../../model_artifacts/${version}/distribution/metadata.json`, import.meta.url)), 'utf-8'),
  )
  return { model_version: dist.version, train_end: dist.train_end, metadata: { distribution: dist } }
}

test('Why 섹션: 활성 모델이 연구 버전과 다르면 평가 차트를 숨겨 이전 성적에 새 기간 범례가 붙지 않는다', async () => {
  const { default: WhySection } = await server.ssrLoadModule('/src/components/WhySection.vue')

  // 1. 일치하는 최신 버전(2026-12-08b): 2022–2026 연도별 재학습 평가 차트와 신호 적중률 차트를 표시한다
  const currentHtml = await renderToString(createSSRApp(WhySection, {
    allPrices: [], weather: null, model: apiModelFrom('2026-12-08b'),
  }))
  assert.doesNotMatch(currentHtml, /지금 서비스 중인 모델은/)
  assert.match(currentHtml, /리허설 2022-2026 \(연도별 재학습\)/)
  assert.match(currentHtml, /train_end = 2021-12-31/)
  for (const text of ['>−0.6%</text>', '>−4.0%</text>', '>−3.8%</text>', '>77%</text>', '>73%</text>', '>78%</text>', '>0.58</text>', '>0.70</text>', '>0.73</text>', '>55.1%</text>']) {
    assert.ok(currentHtml.includes(text), `최신 모델 렌더링에 ${text} 누락`)
  }

  // 2. 배포 전환 중 이전 버전(2026-12-08)이 활성인 경우: 안내만 띄우고 어긋나는 평가·신호 차트를 숨긴다
  const rolloutHtml = await renderToString(createSSRApp(WhySection, {
    allPrices: [], weather: null, model: apiModelFrom('2026-12-08'),
  }))
  assert.match(rolloutHtml, /아래 연구 결과는 모델 2026-12-08b 기준입니다\. 지금 서비스 중인 모델은 2026-12-08입니다\./)
  assert.match(rolloutHtml, /CRPS·80% 범위 적중률·AUC 차트를 숨겼습니다/)
  assert.match(rolloutHtml, /매수 신호 적중률 차트를 숨겼습니다/)
  assert.doesNotMatch(rolloutHtml, /리허설 2022-2026 \(연도별 재학습\)/)
  assert.doesNotMatch(rolloutHtml, /연도별 재학습\(walk-forward\) 평가 CRPS/)
  assert.doesNotMatch(rolloutHtml, /연도별 재학습 평가: 지평별 80% 범위에 실제 가격이 들어간 비율/)
  assert.doesNotMatch(rolloutHtml, /연도별 재학습 평가: 지평별 상승 확률의 AUC/)
  assert.doesNotMatch(rolloutHtml, /연도별 재학습 평가: 20일 매수 신호 적중률 vs 같은 날 늘 구매/)
  for (const staleValue of ['>+0.3%</text>', '>+2.0%</text>', '>0.35</text>', '>0.41</text>', '>0.18</text>']) {
    assert.ok(!rolloutHtml.includes(staleValue), `이전 모델 값 ${staleValue}가 새 기간 화면에 노출됨`)
  }
  const sides = [...rolloutHtml.matchAll(/<p class="side">([^<]+)<\/p>/g)].map(m => m[1])
  assert.deepEqual(sides, ['문제 정의', '데이터 탐색', '피처 선택', '영향 요인', '뉴스 분석', '평가', '결과', '변동성 예측', '시행착오', '의사결정'])
})

test('분석 한눈에: 가설마다 판정을 붙이고, 기각한 가설은 따로 표시하며, 핵심 요인 숫자는 노트북 26 결과에서 읽는다', async () => {
  const { default: AtAGlance } = await server.ssrLoadModule('/src/components/AtAGlance.vue')
  const { GLANCE, RESEARCH } = await server.ssrLoadModule('/src/research.js')
  const html = await renderToString(createSSRApp(AtAGlance))
  const rows = [...html.matchAll(/<li class="(yes|no|part)">/g)].map(m => m[1])
  assert.deepEqual(rows, GLANCE.hypotheses.map(h => h.kind))
  assert.ok(rows.includes('no') && rows.includes('yes'))
  // 블록 점검을 견딘 선행 신호(ic_robust)만 '미리 알려 줌'에 나온다
  const robust = RESEARCH.insights.drivers.factors.flatMap(f => f.ic_robust.map(h => `${f.name} ${h}일`))
  assert.ok(robust.length > 0)
  for (const name of robust) assert.match(html, new RegExp(name))
  assert.doesNotMatch(html, /미국 금리 20일/)
})
