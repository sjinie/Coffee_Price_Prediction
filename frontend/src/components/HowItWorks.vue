<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { activeStep, extent, isNumber, linePath, linearScale } from '../lib.js'
import { RESEARCH, SPARKS, STEPS } from '../content.js'
import PriceChart from './PriceChart.vue'

defineProps({ prices: { type: Array, required: true }, history: { type: Array, required: true }, forecast: { type: Object, default: null } })

// 스크롤하면 문장이 하나씩 쌓이고, 오른쪽(좁은 화면은 위) 차트가 단계마다 한 겹씩 바뀐다(style.css의 step-n).
function sparkPath(values = []) {
  const x = linearScale([0, Math.max(values.length - 1, 1)], [0, 200])
  const y = linearScale(extent(values, 0), [54, 2])
  return linePath(values.map((v, i) => (isNumber(v) ? [x(i), y(v)] : null)))
}

const step = ref(1)
const stepList = ref(null)
const stage = ref(null)
let observer, sizeObserver
function watchSteps() {
  observer?.disconnect()
  const items = [...stepList.value.querySelectorAll('[data-step]')]
  if (matchMedia('(max-width: 860px)').matches) {
    // 좁은 화면: 차트가 위에 고정되므로 차트 바로 아래에서 온전히 보이는 첫 문단이 현재 단계다.
    // 관찰은 문단이 차트 아래 영역에 들어오고 나가는 순간을 알려 주는 용도이고, 판정은 activeStep이 한다.
    const paragraphs = items.map(li => li.firstElementChild)
    const update = () => {
      const found = activeStep(paragraphs.map((p, i) => {
        const r = p.getBoundingClientRect()
        return { step: Number(items[i].dataset.step), top: r.top, bottom: r.bottom }
      }), stage.value.getBoundingClientRect().bottom, innerHeight)
      if (found) step.value = found
    }
    observer = new IntersectionObserver(update, { rootMargin: `-${stage.value.offsetHeight}px 0px 0px 0px`, threshold: [0, 1] })
    paragraphs.forEach(p => observer.observe(p))
  } else {
    // 넓은 화면: 차트가 옆에 고정되므로 화면 가운데 띠를 지나는 문장이 현재 단계다
    observer = new IntersectionObserver(entries => entries.forEach(entry => {
      if (entry.isIntersecting) step.value = Number(entry.target.dataset.step)
    }), { rootMargin: '-45% 0px -45% 0px' })
    items.forEach(li => observer.observe(li))
  }
}
onMounted(() => {
  // 화면 폭이나 고정 차트 높이가 바뀌면(넓은↔좁은 배치 전환 포함) 관찰을 다시 건다
  sizeObserver = new ResizeObserver(watchSteps)
  sizeObserver.observe(stage.value)
})
onBeforeUnmount(() => { observer?.disconnect(); sizeObserver?.disconnect() })
</script>

<template>
  <section id="method" class="block how" aria-labelledby="how-title">
    <div class="inner">
      <h2 id="how-title" class="h2">하루치 예측은 이렇게 만들어진다</h2>
      <div class="sparks">
        <figure v-for="item in SPARKS" :key="item.key" class="spark">
          <svg viewBox="0 0 200 56" preserveAspectRatio="none" aria-hidden="true"><path :d="sparkPath(RESEARCH.sparks[item.key])" /></svg>
          <figcaption><span class="spark-name">{{ item.name }}</span><span class="cap">{{ item.when }}</span></figcaption>
        </figure>
      </div>
      <div class="scrolly">
        <div ref="stage" class="stage">
          <PriceChart :step="step" :prices="prices" :history="history" :forecast="forecast" />
        </div>
        <ol ref="stepList" class="steps">
          <li v-for="(item, i) in STEPS" :key="i" :data-step="i + 1" :class="{ on: step === i + 1, seen: step >= i + 1 }">
            <div>
              <p class="step-no">{{ i + 1 }} · {{ item.title }}</p>
              <p>{{ item.text }}</p>
              <ul v-if="item.legend" class="keys" aria-label="차트 읽는 법">
                <li><i class="key line" />실제 종가</li>
                <li><i class="key pred" />그날까지의 자료로 계산한 가운데 가격</li>
                <li><i class="key band" />그날까지의 자료로 계산한 80% 범위</li>
              </ul>
            </div>
          </li>
        </ol>
      </div>
    </div>
  </section>
</template>
