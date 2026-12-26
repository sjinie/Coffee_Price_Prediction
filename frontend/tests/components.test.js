import test, { after } from 'node:test'
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

// 실제 Vue 파일을 Vite 설정 그대로 읽어 서버에서 그린다. 폭은 useWidth의 초기값(720px)을 쓴다.
const server = await createServer({
  root: fileURLToPath(new URL('..', import.meta.url)),
  configFile: fileURLToPath(new URL('../vite.config.js', import.meta.url)),
  server: { middlewareMode: true }, appType: 'custom',
})
after(() => server.close())
const load = async name => (await server.ssrLoadModule(`/src/components/${name}.vue`)).default
const render = async (name, props) => {
  const html = await renderToString(createSSRApp(await load(name), props))
  assert.doesNotMatch(html, /NaN|undefined|Infinity/, `${name}에 계산되지 않은 값이 보인다`)
  return html
}

const quantiles = Array.from({ length: 19 }, (_, i) => 240 + 5 * i)
const forecast = (horizon, target) => ({
  horizon, origin_date: '2026-10-02', target_date: target, origin_close: 280, predicted_price: 285, price_low: 245, price_high: 325,
  quantiles, prob_up: 0.55, drivers: { 엘니뇨: 1.4, '브라질 비·가뭄': -0.5, '최근 가격': 0 }, kind: 'live',
})
const forecasts = [forecast(20, '2026-10-30'), forecast(60, '2026-12-29'), forecast(120, '2027-03-26')]
const prices = [{ date: '2026-10-01', close: 278 }, { date: '2026-10-02', close: 280 }, { date: '2026-10-05', close: 283 }]

test('예산 도구: 예산이 바뀌면 지평마다 모자랄 확률을 다시 말한다', async () => {
  const html = await render('BudgetTool', { forecasts, horizon: 60 })
  assert.match(html, /308¢[\s\S]*한 달 뒤 27%, 석 달 뒤 27%, 여섯 달 뒤 27%/)   // 처음 예산은 지금 가격의 110%
  const BudgetTool = await load('BudgetTool')
  const Moved = { ...BudgetTool, setup(p, context) { const state = BudgetTool.setup(p, context); state.budget.value = 325; return state } }
  assert.match(await renderToString(createSSRApp(Moved, { forecasts, horizon: 60 })), /한 달 뒤 10%/)   // 상한으로 잡으면 10%
  assert.match(html, /aria-valuetext="308센트. 모자랄 확률 한 달 뒤 27%/)      // 슬라이더를 옮기면 확률까지 읽어 준다
  assert.match(html, /석 달 뒤 가격의 중앙값을 지금보다 1\.8% 높게 예측한다/)
  assert.ok(html.indexOf('엘니뇨') < html.indexOf('브라질 비·가뭄'))  // 크게 옮긴 요인부터
  assert.doesNotMatch(html, /<dt>최근 가격/)                          // 옮기지 않은 요인은 적지 않는다
})

test('예산 도구: 모자랄 확률마다 그 상한을 버튼에 적는다', async () => {
  const html = await render('BudgetTool', { forecasts, horizon: 60 })
  assert.match(html, /20%면 315¢[\s\S]*10%면 325¢[\s\S]*5%면 330¢/)
})

test('세 방법 비교: 여섯 달 뒤의 비율과 여유를 방법마다 적는다', async () => {
  const html = await render('BudgetRules', {})
  for (const [name, over, margin] of [['최근 1년 기준', '26%', '37%'], ['고정 여유', '11%', '37%'], ['이 프로젝트의 모델', '7%', '41%']]) {
    const sixMonths = html.split('<tr').find(row => row.includes(name)).split('<td').at(-1)
    assert.ok(sixMonths.includes(`>${over}<`) && sixMonths.includes(`여유 ${margin}<`), name)
  }
})

test('첫 화면 카드의 큰 숫자는 예산 상한이다', async () => {
  const scores = [{ kind: 'live', horizon: 20, year: null, over_cap: 0.99 }, { kind: 'backfill', horizon: 20, year: 2024, over_cap: 0.33 }, { kind: 'backfill', horizon: 20, year: null, over_cap: 0.11 }]
  const html = await render('ForecastCards', { forecasts, horizon: 20, scores })
  assert.match(html, /325¢<small>예산 상한, 지금보다 \+16%/)
  assert.match(html, /상한을 넘은 날<\/span><span>11%/)
  assert.doesNotMatch(await render('ForecastCards', { forecasts, horizon: 20 }), /상한을 넘은 날/)   // 성적을 못 받으면 비워 둔다
  assert.equal([...html.matchAll(/aria-pressed="true"/g)].length, 1)
})

test('가격 차트: 예측이 없어도 종가를 그리고, 기준일 뒤에 나온 종가도 읽는다', async () => {
  assert.match(await render('PriceChart', { prices, history: [] }), /class="price enter"/)
  assert.match(await render('PriceChart', { prices: [], history: [] }), /표시할 가격 데이터가 없습니다/)
  const PriceChart = await load('PriceChart')
  let state
  const Capture = { ...PriceChart, setup(p, context) { state = PriceChart.setup(p, context); return state } }
  await renderToString(createSSRApp(Capture, { prices, history: [], forecast: forecasts[0] }))
  const event = date => ({ clientX: state.x.value(Date.parse(`${date}T00:00:00Z`)), currentTarget: { getBoundingClientRect: () => ({ left: 0, width: 720 }) } })
  state.onMove(event('2026-10-05'))
  assert.equal(state.hover.value.close, 283)
  state.onMove(event('2026-10-20'))
  assert.equal(state.hover.value.future.horizon, 20)
})

test('성적: 나중에 계산한 예측만 그리고, 그날 낸 예측은 따로 센다', async () => {
  const row = (kind, horizon, year, in_range, over_cap) => ({ kind, horizon, year, n: 250, in_range, over_cap, direction_hit: 0.6 })
  const scores = [20, 60, 120].flatMap(h => [row('backfill', h, null, 0.72, 0.09), row('backfill', h, 2024, 0.7, 0.33), row('live', h, null, 0.01, 0.99)])
  const history = { 20: [{ kind: 'live', actual_close: 280 }, { kind: 'live', actual_close: null }, { kind: 'backfill', actual_close: 1 }], 60: [], 120: [] }
  const html = await render('TrustSection', { scores, history })
  assert.match(html, /전체 72%, 상한 초과 9%/)
  assert.doesNotMatch(html, /99%/)
  assert.match(html, /실제로는 9%였다/)
  assert.match(html, /그날 낸 예측이 2건 누적됐다. 그중 1건의 결과가 나왔다/)
  const table = { horizon: 60, kind: 'backfill', price_low: 250, price_high: 325 }
  const rows = [['2026-01-05', 280], ['2026-01-30', 330], ['2026-02-27', 240], ['2026-03-02', null]]
    .map(([origin_date, actual_close]) => ({ ...table, origin_date, target_date: '2026-06-01', actual_close }))
  const monthly = await render('TrustSection', { scores, history: { 20: [], 60: rows, 120: [] } })
  assert.doesNotMatch(monthly, /2026-01-05|2026-03-02/)     // 달마다 결과가 나온 마지막 예측만
  assert.match(monthly, /2026-01-30[\s\S]*?상한을 넘음/)
  assert.match(monthly, /2026-02-27[\s\S]*?범위보다 쌈/)
})

test('성적: 받지 못한 것과 아직 없는 것을 다르게 말한다', async () => {
  const none = await render('TrustSection', { scores: [], history: { 20: [], 60: [], 120: [] } })
  assert.match(none, /아직 채점한 예측이 없다/)
  assert.match(none, /다음 거래일부터 누적된다/)
  const failed = await render('TrustSection', { scores: null, history: { 20: null, 60: [], 120: [] } })
  assert.match(failed, /성적을 불러오지 못했습니다/)
  assert.match(failed, /그날 낸 예측을 불러오지 못했습니다/)
})

test('뉴스: 실패하면 불러오는 중이라고 하지 않고 다시 시도를 준다', async () => {
  const week = Array.from({ length: 12 }, (_, i) => ({ date: `2026-10-${String(i + 1).padStart(2, '0')}`, close: 280 + 5 * i }))
  assert.match(await render('NewsSection', { prices: week, news: null }), /기사를 불러오는 중입니다/)
  const empty = await render('NewsSection', { prices: week, news: { articles: [], daily: [] } })
  assert.match(empty, /모은 기사가 없다/)                      // 모으지 않은 것을 "뉴스가 없었다"고 하지 않는다
  assert.doesNotMatch(empty, /없었다\.|0건/)
  const failed = await render('NewsSection', { prices: week, news: null, failed: true })
  assert.doesNotMatch(failed, /불러오는 중/)
  assert.match(failed, /다시 시도<\/button>/)
})

test('연간 시계: 실패하면 불러오는 중이라고 하지 않고 다시 시도를 준다', async () => {
  assert.match(await render('Seasons', { failed: false }), /불러오는 중입니다/)
  const failed = await render('Seasons', { failed: true })
  assert.doesNotMatch(failed, /불러오는 중/)
  assert.match(failed, /다시 시도<\/button>/)
})

test('데이터 없이도 그려지는 구역', async () => {
  assert.match(await render('NewsSection', { prices, news: null }), /class="chart-box"/)
  assert.match(await render('PipelineSection', { model: null, status: null }), /저장과 채점[\s\S]*운영하며 고친 것/)
  const check = (name, problems) => ({ name, kind: '유효성', rule: `${name} 검사`, problems, last_date: problems ? '2026-12-21' : null })
  const checked = await render('PipelineSection', { model: null, status: { runs: [], quality: [check('a', 0), check('b', 2)] } })
  assert.match(checked, /품질 검사 2개 \(최근 100일, 1개에서 문제를 찾음\)/)
  assert.match(checked, /a 검사[\s\S]*없음[\s\S]*b 검사[\s\S]*2건 \(2026-12-21\)/)
  assert.match(await render('TurnsSection', {}), /11일을 바꿨다/)
  assert.match(await render('HowItWorks', { prices, history: [], forecast: forecasts[0] }), /예측 시점에 알려진 값만 쓴다/)
})
