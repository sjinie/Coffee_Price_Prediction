<script setup>
import { computed } from 'vue'
import { extremeWeek, formatSigned, isNumber, seasonality, weeklyAnomalyGrid, weeklyRainGrid, weeklyReturnGrid } from '../lib.js'
import { RESEARCH, notebook } from '../content.js'
import YearClock from './YearClock.vue'

const props = defineProps({ prices: { type: Array, default: null }, weather: { type: Object, default: null }, failed: Boolean })
const emit = defineEmits(['retry'])
// 52주를 모두 관측한 해만 그린다(올해는 뺀다)
const years = computed(() => {
  const last = Number((props.prices?.at(-1)?.date ?? '2026').slice(0, 4)) - 1
  return Array.from({ length: last - 2004 }, (_, i) => 2005 + i)
})
const clocks = computed(() => {
  if (!props.prices || !props.weather) return null
  const rain = weeklyRainGrid(props.weather, years.value), cold = weeklyAnomalyGrid(props.weather, years.value, 't_min')
  const price = weeklyReturnGrid(props.prices, years.value), july = cold[years.value.indexOf(2021)].map((value, week) => (week >= 25 && week <= 30 ? value : null))
  const frost = extremeWeek([july], [2021], true)
  const alike = grid => (isNumber(seasonality(grid)) ? seasonality(grid).toFixed(2) : '-')
  return [
    { kind: 'rain', grid: rain, name: '브라질 산지의 비', big: alike(rain), ramp: ['적음', '많음'], unit: '해마다 닮은 정도 (1이면 똑같다)', text: '비는 해마다 같은 철에 온다. 그래서 "이맘때치고 얼마나 적은가"를 모델에 넣는다.' },
    { kind: 'tmin', grid: cold, name: '최저기온, 평년과의 차이', big: frost ? `${formatSigned(frost.value, 1)}℃` : '-', ramp: ['추움', '더움'], unit: '2021년 7월의 가장 추웠던 주', text: '파란 칸은 평년보다 추웠던 주다. 2021년 7월 20일에 시작한 한파 때 커피 선물 가격이 일주일 만에 34% 올랐다(만기가 바뀐 하루를 빼면 26%). 그해 겨울의 다른 한파 두 번 때는 가격이 내렸다.' },
    { kind: 'return', grid: price, name: '커피 선물의 주간 등락', big: alike(price), ramp: ['하락', '상승'], unit: '해마다 닮은 정도 (1이면 똑같다)', text: '가격은 계절을 타지 않는다. "가을엔 싸다" 같은 규칙은 이 데이터에서 찾지 못했다.' },
  ]
})
</script>

<template>
  <section class="block seasons" aria-labelledby="seasons-title">
    <div class="inner">
      <h2 id="seasons-title" class="h2">비는 계절을 타지만 가격은 타지 않는다</h2>
      <p class="prose lead">고리 하나가 한 해다. 안쪽이 {{ years[0] }}년, 바깥이 {{ years.at(-1) }}년이고 12시 방향에서 1월이 시작한다.</p>
      <div v-if="clocks" class="clocks">
        <figure v-for="clock in clocks" :key="clock.kind" class="clock-figure">
          <YearClock :grid="clock.grid" :years="years" :kind="clock.kind" :label="`${clock.name}, 연도와 주별`" />
          <div class="clock-key"><span class="h4">{{ clock.name }}</span><span class="ramp"><span>{{ clock.ramp[0] }}</span><i :class="clock.kind === 'rain' ? 'ramp-rain' : 'ramp-return'" /><span>{{ clock.ramp[1] }}</span></span></div>
          <p><span class="big">{{ clock.big }}</span> <span class="cap">{{ clock.unit }}</span></p>
          <figcaption class="prose small">{{ clock.text }}</figcaption>
        </figure>
      </div>
      <p v-else-if="failed" class="cap lead" role="status">날씨와 가격을 불러오지 못했습니다. <button class="text-button" type="button" @click="emit('retry')">다시 시도</button></p>
      <p v-else class="cap lead" role="status">2005년부터의 날씨와 가격을 불러오는 중입니다.</p>
      <p class="prose lead">날씨와 엘니뇨는 여섯 달 뒤 예측에 도움이 됐다. 학습에 쓰지 않은 2022–2026년에 "지금 가격 그대로"보다 오차가 {{ Math.abs(RESEARCH.gain[120]).toFixed(1) }}% 작았다. 한 달 뒤 예측은 {{ Math.abs(RESEARCH.gain[20]).toFixed(1) }}%로 거의 차이가 없고, 2001–2005년에는 여섯 달 뒤 예측의 이득도 없어 항상 통하는 관계로 보지는 않는다. <a :href="notebook('04_model')" target="_blank" rel="noopener noreferrer">노트북 04</a></p>
    </div>
  </section>
</template>
