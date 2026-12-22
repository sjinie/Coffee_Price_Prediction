<script setup>
import { computed, ref } from 'vue'
import { RESEARCH } from '../content.js'
import { HORIZONS, HORIZON_NAMES, barPath, formatPercent, linePath, linearScale } from '../lib.js'
import { useWidth } from '../useWidth.js'

// 성적은 /api/scores(SQL 뷰 forecast_outcomes)에서 읽는다. year가 null인 행이 전체 기간이다.
const props = defineProps({ scores: { type: Array, required: true }, history: { type: Object, required: true } })
const box = ref(null)
const width = useWidth(box)
const plot = ref(null)
const size = useWidth(plot, 420)
const H = 220, M = { top: 14, right: 8, bottom: 24, left: 36 }
const panel = computed(() => (width.value < 700 ? width.value : (width.value - 2 * 32) / 3))
const y = linearScale([0, 1], [H - M.bottom, M.top])
const past = computed(() => props.scores.filter(row => row.kind === 'backfill'))
const panels = computed(() => HORIZONS.map(h => {
  const rows = past.value.filter(row => row.horizon === h && row.year !== null), total = past.value.find(row => row.horizon === h && row.year === null)
  const slot = (panel.value - M.left - M.right) / Math.max(rows.length, 1)
  const cx = i => M.left + slot * (i + 0.5)
  return {
    h, total, line: linePath(rows.map((row, i) => [cx(i), y(row.in_range)])),
    years: rows.map((row, i) => ({ ...row, cx: cx(i), bar: barPath(cx(i), y(0), y(row.over_cap), Math.min(26, slot * 0.5), 3) })),
  }
}))
const live = computed(() => {
  const rows = HORIZONS.flatMap(h => props.history[h] ?? []).filter(row => row.kind === 'live')
  return { all: rows.length, done: rows.filter(row => row.actual_close !== null).length }
})
const COLORS = { 20: 'muted', 60: 'ink', 120: 'amber' }
const S = computed(() => Math.min(size.value, 380))
const c = computed(() => linearScale([0, 0.6], [36, S.value - 10]))
const cy = computed(() => linearScale([0, 0.6], [S.value - 30, 10]))
const calibration = computed(() => HORIZONS.map(h => ({ h, color: COLORS[h], points: RESEARCH.calibration[h].map(([said, happened]) => [c.value(said), cy.value(happened)]) })))
</script>

<template>
  <section id="results" class="block trust" aria-labelledby="trust-title">
    <div class="inner">
      <h2 id="trust-title" class="h2">상한은 대체로 지켜졌고, 2024년에는 뚫렸다</h2>
      <p class="prose lead">모델은 2021년까지만 배웠다. 그 뒤의 모든 날을 이 모델로 예측하고 실제 종가로 채점했다.</p>
      <ul class="keys"><li><i class="key line" />80% 범위 안에 든 비율 (목표 80%)</li><li><i class="key up" />상한을 넘은 비율 (목표 10%)</li></ul>
      <div v-if="past.length" ref="box" class="panels">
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
      <p v-else class="cap">성적을 불러오지 못했습니다.</p>
      <div class="pair trust-more">
        <figure ref="plot">
          <h3 class="h4">"모자랄 확률"은 말한 대로 일어났나</h3>
          <svg :width="S" :height="S - 10" role="img" aria-label="모델이 말한 초과 확률과 실제로 넘은 비율. 한 달 뒤는 대각선에 붙고, 석 달과 여섯 달 뒤는 실제가 더 높았다.">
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
          <figcaption class="cap">가로는 모델이 말한 확률, 세로는 실제로 넘은 비율이다. 점선 위는 위험을 낮게 말한 것이다. 예산을 그날 가격의 +0, 5, 10, 15, 20%로 잡았다. 2022–2026년.</figcaption>
        </figure>
        <dl class="facts-list">
          <div><dt>한 달 뒤</dt><dd>말한 확률과 실제가 3%p 안에서 맞았다.</dd></div>
          <div><dt>석 달, 여섯 달 뒤</dt><dd>위험을 최대 6%p, 7%p 낮게 말했다. 멀리 볼수록 예산을 조금 더 잡는 편이 안전하다.</dd></div>
          <div><dt>2024년</dt><dd>브라질 가뭄으로 값이 치솟은 해다. 여섯 달 뒤의 상한은 세 번에 한 번 넘었다. 평균이 7%여도 해마다 7%인 것은 아니다.</dd></div>
          <div><dt>진짜 시험은 지금부터</dt><dd v-if="live.all">매일 저장하는 실시간 예측이 {{ live.all }}건 쌓였고, 그중 {{ live.done }}건의 결과가 나왔다.</dd><dd v-else>지금 모델의 실시간 예측은 다음 거래일부터 쌓인다. 위 성적은 이미 지난 기간을 나중에 계산한 것이다.</dd></div>
        </dl>
      </div>
    </div>
  </section>
</template>
