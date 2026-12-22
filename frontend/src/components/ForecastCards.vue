<script setup>
import { onMounted, ref } from 'vue'
import { HORIZON_NAMES, formatNumber, formatPercent, formatSigned } from '../lib.js'

defineProps({ forecasts: { type: Array, required: true } })
const selected = defineModel('horizon', { type: Number, required: true })
const row = ref(null)
// 좁은 화면에서는 카드가 옆으로 넘어간다. 고른 카드를 먼저 보여 준다
onMounted(() => {
  const card = row.value.querySelector('[aria-pressed="true"]')
  if (card) row.value.scrollLeft = card.offsetLeft - row.value.offsetLeft
})
const day = date => `${Number(date.slice(5, 7))}월 ${Number(date.slice(8))}일`
</script>

<template>
  <div ref="row" class="hz-row" role="group" aria-label="언제 살지 고르면 위 그래프가 바뀝니다">
    <button v-for="item in forecasts" :key="item.horizon" type="button" class="hz" :aria-pressed="selected === item.horizon" @click="selected = item.horizon">
      <span class="hz-top"><span class="hz-h">{{ HORIZON_NAMES[item.horizon] }}</span><span class="cap">{{ day(item.target_date) }}</span></span>
      <span class="hz-price">{{ formatNumber(item.price_high, 0) }}¢<small>예산 상한, 지금보다 {{ formatSigned(100 * (item.price_high / item.origin_close - 1), 0) }}%</small></span>
      <span class="hz-rows">
        <span><span>80% 범위</span><span>{{ formatNumber(item.price_low, 0) }}–{{ formatNumber(item.price_high, 0) }}¢</span></span>
        <span><span>지금보다 비쌀 확률</span><span>{{ formatPercent(item.prob_up) }}</span></span>
      </span>
    </button>
  </div>
</template>
