<script setup>
import { computed, ref } from 'vue'
import { NEWS_FACTS, RESEARCH } from '../content.js'
import { PRESSURE_LABELS, biggestMoves, extent, formatSigned, linePath, linearScale, safeUrl, ticks, toTime } from '../lib.js'
import { useWidth } from '../useWidth.js'
import NewsLag from './NewsLag.vue'

const props = defineProps({ prices: { type: Array, required: true }, news: { type: Object, default: null }, failed: Boolean })  // news: {articles, daily}
const emit = defineEmits(['retry'])
const box = ref(null)
const width = useWidth(box)
const H = 300, M = { top: 20, right: 16, bottom: 26, left: 40 }
const x = computed(() => linearScale([toTime(props.prices[0].date), toTime(props.prices.at(-1).date)], [M.left, width.value - M.right]))
const domain = computed(() => extent(props.prices.map(row => row.close), 0.12))
const y = computed(() => linearScale(domain.value, [H - M.bottom, M.top]))
const at = row => [x.value(toTime(row.date)), y.value(row.close)]
const moves = computed(() => biggestMoves(props.prices, props.news?.articles ?? []).map((move, i) => ({
  ...move, no: i + 1, path: linePath(props.prices.slice(move.index - 5, move.index + 1).map(at)), end: at(move.to),
})))
const months = computed(() => {
  const step = width.value < 600 ? 4 : 2
  return props.prices.filter((row, i, all) => i && row.date.slice(0, 7) !== all[i - 1].date.slice(0, 7) && (Number(row.date.slice(5, 7)) - 1) % step === 0)
})
const latest = computed(() => (props.news?.articles ?? []).filter(a => a.important).slice(0, 5))
const short = date => `${Number(date.slice(5, 7))}월 ${Number(date.slice(8))}일`
</script>

<template>
  <section id="news" class="block news" aria-labelledby="news-title">
    <div class="inner">
      <h2 id="news-title" class="h2">뉴스로는 다음 가격을 알 수 없다</h2>
      <p class="prose lead">예측 시험 네 가지 중 하나도 통과하지 못해 예측 대신 설명에 쓴다. 지난 1년 중 가격이 가장 크게 움직인 다섯 주에 어떤 기사가 이유로 꼽혔는지 보여 준다. 기사가 원인이라는 뜻은 아니다.</p>
      <div class="news-grid">
        <div ref="box" class="chart-box">
          <svg :width="width" :height="H" role="img" aria-label="지난 1년의 커피 선물 종가와 가장 크게 움직인 다섯 주">
            <g class="grid"><line v-for="t in ticks(domain, 4)" :key="t" :x1="M.left" :x2="width - M.right" :y1="y(t)" :y2="y(t)" /></g>
            <g class="axis-label">
              <text v-for="t in ticks(domain, 4)" :key="t" :x="M.left - 8" :y="y(t) + 4" text-anchor="end">{{ t }}</text>
              <text v-for="row in months" :key="row.date" :x="x(toTime(row.date))" :y="H - 6" text-anchor="middle">{{ row.date.slice(2, 7).replace('-', '.') }}</text>
            </g>
            <path class="raw-line" :d="linePath(prices.map(row => (row.close ? at(row) : null)))" />
            <g v-for="move in moves" :key="move.no">
              <path :class="['move', move.side]" :d="move.path" />
              <text :class="['move-no', move.side]" :x="move.end[0]" :y="move.end[1] + (move.side === 'up' ? -12 : 22)" text-anchor="middle">{{ move.no }}</text>
            </g>
          </svg>
          <p class="cap">선물 만기가 바뀌는 날이 낀 주는 뺐다. 그날의 변화에는 두 계약의 가격 차이가 섞인다.</p>
        </div>
        <ol class="moves">
          <li v-for="move in moves" :key="move.no">
            <span :class="['move-no', move.side]">{{ move.no }}</span>
            <div>
              <p><b>{{ formatSigned(100 * move.change, 0) }}%</b> <span class="cap">{{ short(move.from.date) }} – {{ short(move.to.date) }}</span></p>
              <p v-if="!news" class="cap">{{ failed ? '' : '기사를 불러오는 중입니다.' }}</p>
              <p v-else-if="!news.articles.length" class="cap">모은 기사가 없다.</p>
              <p v-else-if="move.article" class="headline"><a v-if="safeUrl(move.article.url)" :href="safeUrl(move.article.url)" target="_blank" rel="noopener noreferrer">{{ move.article.title }}</a><template v-else>{{ move.article.title }}</template></p>
              <p v-else class="cap">같은 방향의 중요 뉴스가 없었다.</p>
              <p v-if="news?.articles.length" class="cap">같은 방향 {{ move.same }}건, 반대 방향 {{ move.opposite }}건</p>
            </div>
          </li>
        </ol>
      </div>
      <p v-if="failed && !news" class="cap" role="status">뉴스를 불러오지 못했습니다. <button class="text-button" type="button" @click="emit('retry')">다시 시도</button></p>
      <details>
        <summary>뉴스를 어떻게 분류하고 시험했나</summary>
        <div class="pair news-why">
          <figure>
            <h3 class="h4">다음 날부터는 우연과 구별되지 않는다</h3>
            <NewsLag :lag="RESEARCH.news.lag" />
            <figcaption class="cap">2022–2026년 중요 뉴스의 하루 압력과 앞뒤 날짜 수익률의 상관. 옅은 띠 안이 우연과 구별되지 않는 범위다.</figcaption>
          </figure>
          <dl class="facts-list"><div v-for="item in NEWS_FACTS" :key="item.term"><dt>{{ item.term }}</dt><dd>{{ item.text }}</dd></div></dl>
        </div>
      </details>
      <details v-if="latest.length">
        <summary>최근의 중요 뉴스 {{ latest.length }}건</summary>
        <ul class="articles">
          <li v-for="item in latest" :key="item.title"><span :class="['label', item.pressure]">{{ PRESSURE_LABELS[item.pressure] }}</span>
            <span><a v-if="safeUrl(item.url)" :href="safeUrl(item.url)" target="_blank" rel="noopener noreferrer">{{ item.title }}</a><template v-else>{{ item.title }}</template> <small class="muted">{{ short(item.day) }}, {{ item.source }}</small></span></li>
        </ul>
      </details>
    </div>
  </section>
</template>
