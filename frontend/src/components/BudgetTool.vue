<script setup>
import { computed, ref } from 'vue'
import { HORIZON_NAMES, capAt, formatNumber, formatPercent, formatSigned, isNumber, linearScale, probText, quantileDots, stackDots, ticks, toKg } from '../lib.js'
import { useWidth } from '../useWidth.js'

// 예산을 옮기면 지평마다 모자랄 확률이 바뀐다. 점 20개가 분포이고, 예산선 오른쪽의 점이 모자라는 경우다.
const props = defineProps({ forecasts: { type: Array, required: true } })
const horizon = defineModel('horizon', { type: Number, required: true })
const box = ref(null)
const width = useWidth(box)
const DOT = 15, ROW = 116
const EDGE = 12, TOP = 24  // EDGE는 슬라이더 손잡이의 반지름이다. 예산선과 손잡이가 같은 자리에 온다
const close = computed(() => props.forecasts[0].origin_close)
const domain = computed(() => {
  const all = props.forecasts.flatMap(row => quantileDots(row.quantiles))
  return [Math.floor(Math.min(...all) / 10) * 10 - 10, Math.ceil(Math.max(...all) / 10) * 10 + 10]
})
const x = computed(() => linearScale(domain.value, [EDGE, width.value - EDGE]))
const budget = ref(Math.round(close.value * 1.1))
const rows = computed(() => props.forecasts.map((row, i) => {
  const base = TOP + (i + 1) * ROW - 18
  const values = quantileDots(row.quantiles)
  return {
    horizon: row.horizon, base, risk: probText(row.quantiles, budget.value),
    dots: stackDots(values.map(x.value), DOT).map((dot, k) => ({ cx: dot.x, cy: base - DOT / 2 - 1 - dot.level * DOT, over: values[k] > budget.value })),
  }
}))
const riskText = computed(() => rows.value.map(row => `${HORIZON_NAMES[row.horizon]} ${row.risk}`).join(', '))
const height = computed(() => TOP + props.forecasts.length * ROW + 22)
const labelLeft = computed(() => x.value(budget.value) > width.value - 90)
const current = computed(() => props.forecasts.find(row => row.horizon === horizon.value) ?? props.forecasts[0])
const picks = computed(() => [0.2, 0.1, 0.05].map(risk => ({ risk, budget: Math.round(capAt(current.value.quantiles, risk)) })))
const drivers = computed(() => Object.entries(current.value.drivers ?? {}).map(([name, value]) => ({ name, value }))
  .filter(item => Math.abs(item.value) >= 0.05).sort((a, b) => Math.abs(b.value) - Math.abs(a.value)))
const reach = computed(() => Math.max(1, ...drivers.value.map(item => Math.abs(item.value))))
const shift = computed(() => 100 * (current.value.predicted_price / current.value.origin_close - 1))
</script>

<template>
  <section class="block budget" aria-labelledby="budget-title">
    <div class="inner">
      <h2 id="budget-title" class="h2">내 예산이면 모자랄까</h2>
      <div class="budget-grid">
        <div>
          <div class="budget-head">
            <label for="budget" class="h4">뉴욕 선물 가격으로 잡은 예산 (1파운드)</label>
            <p><output for="budget" class="big">{{ budget }}¢</output> <span class="cap">1kg에 {{ toKg(budget).toFixed(2) }}달러, 지금({{ formatNumber(close, 0) }}¢)보다 {{ formatSigned(100 * (budget / close - 1), 0) }}%</span></p>
          </div>
          <div ref="box" class="chart-box">
            <svg :width="width" :height="height" role="img" :aria-label="`예산 ${budget}센트일 때 모자랄 확률: ${riskText}`">
              <g v-for="row in rows" :key="row.horizon">
                <line class="base" x1="0" :x2="width" :y1="row.base" :y2="row.base" />
                <circle v-for="(dot, i) in row.dots" :key="i" :class="['quantile', { over: dot.over }]" :r="DOT / 2 - 1" :cx="dot.cx" :cy="dot.cy" />
                <text class="row-name" x="0" :y="row.base - ROW + 40">{{ HORIZON_NAMES[row.horizon] }}</text>
                <text class="row-risk" :x="width" :y="row.base - ROW + 44" text-anchor="end">{{ row.risk }}</text>
              </g>
              <g class="axis-label"><text v-for="t in ticks(domain, 6)" :key="t" :x="x(t)" :y="height - 6" text-anchor="middle">{{ t }}</text></g>
              <line class="budget-line" :x1="x(budget)" :x2="x(budget)" y1="4" :y2="height - 22" />
              <text class="direct-label strong" :x="x(budget) + (labelLeft ? -8 : 8)" y="14" :text-anchor="labelLeft ? 'end' : 'start'">내 예산</text>
            </svg>
          </div>
          <input id="budget" v-model.number="budget" class="slider" type="range" :min="domain[0]" :max="domain[1]" step="1" :aria-valuetext="`${budget}센트. 모자랄 확률 ${riskText}`" />
          <p class="cap">점 하나가 5%의 가능성이다. 노란 점은 목표일의 가격이 내 예산을 넘는 경우이고, 오른쪽 숫자가 모자랄 확률이다. 실제 원두 값에는 환율, 산지 프리미엄, 운송비, 로스터의 마진이 더 붙는다.</p>
        </div>
        <div class="drivers">
          <div class="seg" role="group" aria-label="언제의 예측을 볼지">
            <button v-for="row in forecasts" :key="row.horizon" type="button" :aria-pressed="horizon === row.horizon" @click="horizon = row.horizon">{{ HORIZON_NAMES[row.horizon] }}</button>
          </div>
          <div class="risk">
            <h3 id="risk-title" class="h4">{{ HORIZON_NAMES[current.horizon] }}, 모자랄 확률을 몇 %까지 받아들일까</h3>
            <div class="seg" role="group" aria-labelledby="risk-title">
              <button v-for="pick in picks" :key="pick.risk" type="button" :aria-pressed="budget === pick.budget" @click="budget = pick.budget">{{ formatPercent(pick.risk) }}면 {{ pick.budget }}¢</button>
            </div>
            <p class="cap">첫 화면의 상한은 모자랄 확률이 10%인 가격이다. 10%는 비용 데이터로 구한 값이 아니라 만든 사람이 정한 값으로, 1달러가 모자랄 때의 손해를 1달러가 남을 때의 9배로 본 셈이다. 가끔 모자라도 괜찮은 가게라면 20%로 잡아 돈을 덜 묶어 둘 수 있다.</p>
          </div>
          <p class="h3">{{ HORIZON_NAMES[current.horizon] }} 가격의 중앙값을 지금{{ Math.abs(shift) < 0.05 ? '과 같게' : `보다 ${Math.abs(shift).toFixed(1)}% ${shift > 0 ? '높게' : '낮게'}` }} 예측한다.</p>
          <template v-if="drivers.length">
            <p class="cap">중앙값을 조정한 요인 (%). 왼쪽은 내리는 쪽, 오른쪽은 올리는 쪽</p>
            <dl class="driver-list">
              <div v-for="item in drivers" :key="item.name">
                <dt>{{ item.name }}</dt>
                <dd class="driver-bar"><i :class="item.value > 0 ? 'up' : 'down'" :style="{ width: `${50 * Math.abs(item.value) / reach}%` }" /></dd>
                <dd class="num">{{ formatSigned(item.value) }}</dd>
              </div>
            </dl>
          </template>
          <p v-else-if="isNumber(shift)" class="cap">중앙값을 뚜렷하게 조정한 요인이 없다.</p>
          <p class="cap">중앙값은 참고용이다. 예산을 정할 때는 모자랄 확률을 본다.</p>
        </div>
      </div>
    </div>
  </section>
</template>
