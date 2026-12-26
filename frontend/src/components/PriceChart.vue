<script setup>
import { computed, ref, watch } from 'vue'
import { bandPath, extent, formatNumber, formatPercent, isNumber, linePath, linearScale, nearestIndex, ticks, toTime } from '../lib.js'
import { useSize } from '../useWidth.js'

// 실제 종가 위에 지난 예측(목표일 기준)과 오늘의 예측을 겹친다. 첫 화면과 '하루치 예측' 구역이 함께 쓴다.
const props = defineProps({
  prices: { type: Array, required: true }, history: { type: Array, required: true },
  forecast: { type: Object, default: null },
  step: { type: Number, default: 0 },  // 0이면 전부 그린다. 1–4는 '하루치 예측'의 단계(style.css의 step-n)
})
const box = ref(null)
const { width, height: boxHeight } = useSize(box)
const hover = ref(null)
const M = { top: 30, right: 92, bottom: 34, left: 40 }
const height = computed(() => Math.max(240, boxHeight.value))
const bottom = computed(() => height.value - M.bottom)
const start = computed(() => props.prices[0]?.date)
const last = computed(() => props.prices.at(-1)?.date)
const past = computed(() => props.history.filter(row => row.target_date >= start.value && row.target_date <= last.value))
const byTarget = computed(() => new Map(past.value.map(row => [row.target_date, row])))
const x = computed(() => linearScale([toTime(start.value), toTime(props.forecast?.target_date ?? last.value)], [M.left, width.value - M.right]))
const yDomain = computed(() => extent([
  ...props.prices.map(row => row.close), ...past.value.flatMap(row => [row.price_low, row.price_high]),
  props.forecast?.price_low, props.forecast?.price_high,
]))
const y = computed(() => linearScale(yDomain.value, [bottom.value, M.top]))
const point = (date, value) => (isNumber(value) ? [x.value(toTime(date)), y.value(value)] : null)
const pricePath = computed(() => linePath(props.prices.map(row => point(row.date, row.close))))
const predPath = computed(() => linePath(past.value.map(row => point(row.target_date, row.predicted_price))))
const band = computed(() => bandPath(past.value.map(row => point(row.target_date, row.price_high)), past.value.map(row => point(row.target_date, row.price_low))))
const fanPath = row => `M${point(row.origin_date, row.origin_close)} L${point(row.target_date, row.price_high)} L${point(row.target_date, row.price_low)} Z`

const today = computed(() => {
  const row = props.forecast
  if (!row) return null
  const labels = [
    { value: row.price_high, text: `상한 ${formatNumber(row.price_high, 0)}`, strong: true },
    { value: row.predicted_price, text: `중앙값 ${formatNumber(row.predicted_price, 0)}` },
    { value: row.price_low, text: `하한 ${formatNumber(row.price_low, 0)}` },
  ].map(item => ({ ...item, y: y.value(item.value) }))
  for (let i = 1; i < labels.length; i += 1) labels[i].y = Math.max(labels[i].y, labels[i - 1].y + 17)
  return { row, labels, from: point(row.origin_date, row.origin_close), to: point(row.target_date, row.predicted_price), fan: fanPath(row) }
})
// 결과가 나온 예측 하나를 골라 '그날 알던 것 → 예측 → 실제'를 보여 준다
const story = computed(() => {
  if (!props.step) return null
  const done = props.history.filter(row => isNumber(row.actual_close) && row.origin_date >= start.value)
  const row = done[Math.floor(done.length * 0.55)]
  if (!row) return null
  const to = point(row.target_date, row.predicted_price), actual = point(row.target_date, row.actual_close)
  const near = Math.abs(to[1] - actual[1]) < 17
  return { row, from: point(row.origin_date, row.origin_close), to, actual, fan: fanPath(row), labelY: near ? actual[1] + (to[1] >= actual[1] ? 17 : -17) : to[1] }
})
const xTicks = computed(() => {
  const result = [], step = width.value < 600 ? 4 : 2
  const date = new Date(toTime(start.value))
  date.setUTCDate(1)
  for (; date.getTime() <= x.value.invert(width.value - M.right); date.setUTCMonth(date.getUTCMonth() + 1)) {
    if (date.getTime() >= toTime(start.value) && date.getUTCMonth() % step === 0) result.push({ time: date.getTime(), label: `${String(date.getUTCFullYear()).slice(2)}.${date.getUTCMonth() + 1}` })
  }
  return result
})
function onMove(event) {
  const rect = event.currentTarget.getBoundingClientRect()
  const time = x.value.invert((event.clientX - rect.left) * width.value / rect.width)
  if (props.forecast && time > toTime(last.value)) {
    hover.value = { left: x.value(toTime(props.forecast.target_date)), future: props.forecast }
    return
  }
  const row = props.prices[nearestIndex(props.prices.map(item => toTime(item.date)), time)]
  hover.value = { ...row, left: x.value(toTime(row.date)), past: byTarget.value.get(row.date) }
}
watch(() => props.forecast, () => { hover.value = null })
</script>

<template>
  <div ref="box" class="chart-box fill">
    <svg v-if="prices.length" :width="width" :height="height" role="img" :class="step ? `step-${step}` : null"
      :aria-label="`최근 1년의 커피 선물 종가와 ${forecast?.horizon ?? ''}거래일 예측 범위`"
      @pointermove="onMove" @pointerleave="hover = null" @pointercancel="hover = null">
      <g class="grid"><line v-for="tick in ticks(yDomain, 5)" :key="tick" :x1="M.left" :x2="width - M.right" :y1="y(tick)" :y2="y(tick)" /></g>
      <g class="axis-label">
        <text v-for="tick in ticks(yDomain, 5)" :key="tick" :x="M.left - 8" :y="y(tick) + 4" text-anchor="end">{{ tick }}</text>
        <text v-for="tick in xTicks" :key="tick.time" :x="x(tick.time)" :y="height - 10" text-anchor="middle">{{ tick.label }}</text>
        <text :x="M.left - 32" :y="M.top - 14">센트/파운드</text>
      </g>
      <g class="L-past"><path class="band" :d="band" /><path class="pred" :d="predPath" /></g>
      <path class="price enter" pathLength="1" :d="pricePath" />
      <template v-if="story">
        <g class="L-mask">
          <rect class="mask" :x="story.from[0] + 1" :y="M.top - 4" :width="Math.max(0, width - M.right - story.from[0] + 4)" :height="bottom - M.top + 4" />
          <line class="origin-rule" :x1="story.from[0]" :x2="story.from[0]" :y1="M.top" :y2="bottom" />
          <text class="note" :x="story.from[0] + 8" :y="M.top + 12">{{ story.row.origin_date }}에 알려진 값은 여기까지</text>
        </g>
        <g class="L-one">
          <path class="fan" :d="story.fan" />
          <line class="pred solid" :x1="story.from[0]" :y1="story.from[1]" :x2="story.to[0]" :y2="story.to[1]" />
          <circle class="pred-dot" r="4.5" :cx="story.to[0]" :cy="story.to[1]" />
          <circle class="actual-dot" r="4.5" :cx="story.actual[0]" :cy="story.actual[1]" />
          <text class="direct-label strong" :x="story.actual[0] + 10" :y="story.actual[1] + 4">실제 {{ formatNumber(story.row.actual_close, 0) }}</text>
          <text class="direct-label" :x="story.to[0] + 10" :y="story.labelY + 4">중앙값 {{ formatNumber(story.row.predicted_price, 0) }}</text>
        </g>
      </template>
      <g v-if="today" class="L-today">
        <path :key="forecast.horizon" class="fan enter" :d="today.fan" />
        <line class="origin-rule" :x1="today.from[0]" :x2="today.from[0]" :y1="M.top" :y2="bottom" />
        <line class="pred solid" :x1="today.from[0]" :y1="today.from[1]" :x2="today.to[0]" :y2="today.to[1]" />
        <circle class="pred-dot" r="4.5" :cx="today.to[0]" :cy="today.to[1]" />
        <text v-for="label in today.labels" :key="label.text" :class="['direct-label', { strong: label.strong }]" :x="width - M.right + 8" :y="label.y + 4">{{ label.text }}</text>
      </g>
      <line v-if="hover" class="crosshair" :x1="hover.left" :x2="hover.left" :y1="M.top" :y2="bottom" />
    </svg>
    <p v-else class="cap">표시할 가격 데이터가 없습니다.</p>
    <div v-if="hover" class="tip" :style="{ left: `${Math.max(0, Math.min(hover.left + 16, width - 280))}px` }">
      <template v-if="hover.future">
        <span class="tip-title">{{ hover.future.target_date }} 예측</span>
        <span>80% 범위 <b>{{ formatNumber(hover.future.price_low, 0) }}–{{ formatNumber(hover.future.price_high, 0) }}¢</b></span>
        <span>지금보다 비쌀 확률 {{ formatPercent(hover.future.prob_up) }}</span>
      </template>
      <template v-else>
        <span class="tip-title">{{ hover.date }}</span>
        <span>종가 <b>{{ formatNumber(hover.close) }}¢</b></span>
        <template v-if="hover.past">
          <span>{{ hover.past.origin_date }}까지의 데이터로 계산한 범위 {{ formatNumber(hover.past.price_low, 0) }}–{{ formatNumber(hover.past.price_high, 0) }}¢</span>
          <small>{{ hover.close > hover.past.price_high ? '상한을 넘음' : hover.close < hover.past.price_low ? '범위보다 쌈' : '범위 안' }}, {{ hover.past.kind === 'live' ? '그날 낸 예측' : '나중에 계산' }}</small>
        </template>
      </template>
    </div>
  </div>
</template>
