<script setup>
import { computed, ref } from 'vue'
import { RESEARCH } from '../content.js'
import { HORIZONS, HORIZON_NAMES, barPath, formatNumber, formatPercent, linePath, linearScale } from '../lib.js'
import { useWidth } from '../useWidth.js'

// 성적은 /api/scores(SQL 뷰 forecast_outcomes)에서 읽는다. year가 null인 행이 전체 기간이다.
const props = defineProps({ scores: { type: Array, default: null }, history: { type: Object, required: true } })
const box = ref(null)
const width = useWidth(box)
const plot = ref(null)
const size = useWidth(plot, 420)
const H = 220, M = { top: 14, right: 8, bottom: 24, left: 36 }
// 860px는 style.css에서 .panels를 한 줄로 쌓는 너비와 같다
const panel = computed(() => (globalThis.innerWidth <= 860 ? width.value : (width.value - 2 * 32) / 3))
const y = linearScale([0, 1], [H - M.bottom, M.top])
const past = computed(() => (props.scores ?? []).filter(row => row.kind === 'backfill'))
const panels = computed(() => HORIZONS.map(h => {
  const rows = past.value.filter(row => row.horizon === h && row.year !== null), total = past.value.find(row => row.horizon === h && row.year === null)
  const slot = (panel.value - M.left - M.right) / Math.max(rows.length, 1)
  const cx = i => M.left + slot * (i + 0.5)
  return {
    h, total, line: linePath(rows.map((row, i) => [cx(i), y(row.in_range)])),
    years: rows.map((row, i) => ({ ...row, cx: cx(i), bar: barPath(cx(i), y(0), y(row.over_cap), Math.min(26, slot * 0.5), 3) })),
  }
}))
// 세 지평에서 상한을 넘은 비율의 가장 작은 값과 큰 값
const overCap = computed(() => {
  const rates = panels.value.filter(p => p.total).map(p => Math.round(100 * p.total.over_cap))
  return rates.length ? `${[...new Set([Math.min(...rates), Math.max(...rates)])].join('–')}%` : null
})
const live = computed(() => {
  if (HORIZONS.some(h => !props.history[h])) return null  // 받지 못한 것과 아직 없는 것을 구별한다
  const rows = HORIZONS.flatMap(h => props.history[h]).filter(row => row.kind === 'live')
  return { all: rows.length, done: rows.filter(row => row.actual_close !== null).length }
})
// 그래프로 볼 수 없는 사람도 같은 기록을 읽게, 달마다 마지막 예측을 표로도 보여 준다
const monthly = computed(() => [...new Map((props.history[60] ?? []).filter(row => row.actual_close !== null).map(row => [row.origin_date.slice(0, 7), row])).values()].reverse())
const COLORS = { 20: 'muted', 60: 'ink', 120: 'amber' }
const S = computed(() => Math.min(size.value, 380))
const c = computed(() => linearScale([0, 0.6], [36, S.value - 10]))
const cy = computed(() => linearScale([0, 0.6], [S.value - 30, 10]))
const calibration = computed(() => HORIZONS.map(h => ({ h, color: COLORS[h], points: RESEARCH.calibration[h].map(([said, happened]) => [c.value(said), cy.value(happened)]) })))
</script>

<template>
  <section id="results" class="block trust" aria-labelledby="trust-title">
    <div class="inner">
      <h2 id="trust-title" class="h2">{{ overCap ? `넘을 확률을 10%로 예측했고, 실제로는 ${overCap}였다` : '넘을 확률 10%는 맞았나' }}</h2>
      <p class="h3 lead">평균은 목표에 가까웠지만 급등기에는 약했다. 2024년에 낸 여섯 달 뒤 예측에서는 실제 가격이 세 번에 한 번 상한을 넘었다.</p>
      <p class="prose lead">모델은 2021년까지의 데이터로만 학습했다. 그 뒤의 모든 날을 그날까지의 데이터로 예측해 실제 종가로 채점했다(지난 기간이라 나중에 한꺼번에 계산했다). 범위를 벗어난 날은 예상보다 싸진 쪽이 더 많았다. 가로축은 예측한 해다.</p>
      <ul class="keys"><li><i class="key line" />80% 범위 안에 든 비율 (목표 80%)</li><li><i class="key up" />상한을 넘은 비율 (목표 10%)</li></ul>
      <div ref="box">
      <div v-if="past.length" class="panels">
        <figure v-for="p in panels" :key="p.h">
          <figcaption><span class="h4">{{ HORIZON_NAMES[p.h] }}</span><span v-if="p.total" class="cap">전체 {{ formatPercent(p.total.in_range) }}, 상한 초과 {{ formatPercent(p.total.over_cap) }}</span></figcaption>
          <svg :width="panel" :height="H" role="img" :aria-label="`${HORIZON_NAMES[p.h]}: ${p.years.map(r => `${r.year}년 범위 안 ${formatPercent(r.in_range)}, 상한 초과 ${formatPercent(r.over_cap)}`).join('; ')}`">
            <g class="grid"><line v-for="v in [0, 0.5, 1]" :key="v" :x1="M.left" :x2="panel - M.right" :y1="y(v)" :y2="y(v)" /></g>
            <g class="goal"><line v-for="v in [0.1, 0.8]" :key="v" :x1="M.left" :x2="panel - M.right" :y1="y(v)" :y2="y(v)" /></g>
            <g class="axis-label">
              <text v-for="v in [0.1, 0.8]" :key="v" :x="M.left - 6" :y="y(v) + 4" text-anchor="end">{{ formatPercent(v) }}</text>
              <text v-for="row in p.years" :key="row.year" :x="row.cx" :y="H - 6" text-anchor="middle">{{ row.year }}</text>
            </g>
            <path v-for="row in p.years" :key="row.year" class="bar up" :d="row.bar"><title>{{ row.year }}년 상한 초과 {{ formatPercent(row.over_cap) }} ({{ row.n }}일)</title></path>
            <path class="price" :d="p.line" />
            <circle v-for="row in p.years" :key="`d${row.year}`" class="actual-dot" r="4.5" :cx="row.cx" :cy="y(row.in_range)"><title>{{ row.year }}년 범위 안 {{ formatPercent(row.in_range) }} ({{ row.n }}일)</title></circle>
          </svg>
        </figure>
      </div>
      <p v-else class="cap">{{ scores ? '아직 채점한 예측이 없다.' : '성적을 불러오지 못했습니다.' }}</p>
      </div>
      <details v-if="monthly.length">
        <summary>석 달 뒤 예측과 실제를 표로 보기</summary>
        <div class="table-wrap"><table>
          <thead><tr><th>예측한 날</th><th>목표일</th><th>80% 범위 (¢)</th><th>실제 (¢)</th><th>결과</th></tr></thead>
          <tbody><tr v-for="row in monthly" :key="row.origin_date">
            <td>{{ row.origin_date }}</td><td>{{ row.target_date }}</td><td>{{ formatNumber(row.price_low, 0) }}–{{ formatNumber(row.price_high, 0) }}</td><td>{{ formatNumber(row.actual_close, 0) }}</td>
            <td>{{ row.actual_close > row.price_high ? '상한을 넘음' : row.actual_close < row.price_low ? '범위보다 쌈' : '범위 안' }}</td>
          </tr></tbody>
        </table></div>
      </details>
      <div class="pair trust-more">
        <figure ref="plot">
          <h3 class="h4">"모자랄 확률"은 예측한 대로 일어났나</h3>
          <svg :width="S" :height="S - 10" role="img" aria-label="모델이 예측한 초과 확률과 실제로 넘은 비율. 한 달 뒤 예측은 대각선에 붙고, 석 달과 여섯 달 뒤 예측은 실제 비율이 더 높았다.">
            <g class="grid"><line v-for="v in [0, 0.2, 0.4, 0.6]" :key="v" :x1="c(0)" :x2="c(0.6)" :y1="cy(v)" :y2="cy(v)" /></g>
            <g class="axis-label">
              <text v-for="v in [0, 0.2, 0.4, 0.6]" :key="`y${v}`" :x="c(0) - 6" :y="cy(v) + 4" text-anchor="end">{{ formatPercent(v) }}</text>
              <text v-for="v in [0.2, 0.4, 0.6]" :key="`x${v}`" :x="c(v)" :y="cy(0) + 18" text-anchor="middle">{{ formatPercent(v) }}</text>
            </g>
            <line class="diagonal" :x1="c(0)" :y1="cy(0)" :x2="c(0.6)" :y2="cy(0.6)" />
            <g v-for="line in calibration" :key="line.h">
              <path :class="['cal', `c-${line.color}`]" :d="linePath(line.points)" />
              <circle v-for="(p, i) in line.points" :key="i" :class="['dot', `c-${line.color}`]" r="4.5" :cx="p[0]" :cy="p[1]" />
            </g>
          </svg>
          <ul class="keys"><li v-for="line in calibration" :key="line.h"><i :class="['key', 'dot', `c-${line.color}`]" />{{ HORIZON_NAMES[line.h] }}</li></ul>
          <figcaption class="cap">가로는 모델이 예측한 확률, 세로는 실제로 넘은 비율이다. 점선 위는 위험을 낮게 예측한 것이다. 2022–2026년의 결과이며 예산은 예측한 날 가격보다 0, 5, 10, 15, 20% 높게 잡았다.</figcaption>
        </figure>
        <dl class="facts-list">
          <div><dt>확률은 얼마나 맞았나</dt><dd>한 달 뒤 확률은 실제와 5%p 안에서 맞았다. 석 달과 여섯 달 뒤는 위험을 최대 7%p 낮게 예측했다. 가격이 내린 날이 많던 2012–2021년에는 반대로 최대 11%p 높게 예측했다.</dd></div>
          <div><dt>범위가 가장 많이 빗나간 해</dt><dd>2025년이다. 실제 가격의 80%가 들어와야 할 범위에 57–60%만 들어왔다.</dd></div>
          <div><dt>앞으로의 검증</dt><dd v-if="!live">그날 낸 예측을 불러오지 못했습니다.</dd><dd v-else-if="live.all">지금 모델로 바꾼 뒤 날마다 그날 낸 예측이 {{ live.all }}건 누적됐다. {{ live.done ? `그중 ${live.done}건의 결과가 나왔다.` : '첫 결과는 한 달이 지나야 나온다.' }}</dd><dd v-else>지금 모델이 그날그날 내는 예측은 다음 거래일부터 누적된다.</dd></div>
        </dl>
      </div>
    </div>
  </section>
</template>
