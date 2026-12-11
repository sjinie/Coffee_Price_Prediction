<script setup>
import { formatSigned } from '../lib.js'
import { GLANCE, RESEARCH } from '../research.js'

// 처음 온 사람이 첫 화면 다음에 바로 결과를 알 수 있게, 가설과 판정·데이터·모델·핵심 요인을 한 구역에 모은다.
// 핵심 요인의 숫자는 노트북 26 결과(research-data.json)에서 읽는다.
const LEDGER_URL = 'https://github.com/sjinie/Coffee_Price_Prediction/blob/main/docs/experiment_ledger.md'
const D = RESEARCH.insights.drivers
const concurrent = D.factors.filter(f => f.q < 0.05).sort((a, b) => Math.abs(b.beta) - Math.abs(a.beta))
const leading = D.factors.flatMap(f => f.ic_robust.map(h => `${f.name} ${h}일 ${formatSigned(f.ic[h], 2)}`))
</script>

<template>
  <section class="block glance" aria-labelledby="glance-title">
    <div class="inner">
      <h2 id="glance-title" class="h2">무엇을 시험했고, 무엇을 알았나</h2>
      <p class="prose glance-lead">{{ GLANCE.answer }}</p>
      <ul class="claims" aria-label="가설과 판정">
        <li v-for="h in GLANCE.hypotheses" :key="h.claim" :class="h.kind">
          <span class="claim">{{ h.claim }}</span>
          <span class="claim-result">{{ h.result }}</span>
          <span class="claim-verdict">{{ h.verdict }}</span>
        </li>
      </ul>
      <div class="cols3">
        <div>
          <h3 class="h4">데이터</h3>
          <dl class="facts-list compact"><div v-for="f in GLANCE.data" :key="f.term"><dt>{{ f.term }}</dt><dd>{{ f.text }}</dd></div></dl>
        </div>
        <div>
          <h3 class="h4">모델</h3>
          <dl class="facts-list compact"><div v-for="f in GLANCE.models" :key="f.term"><dt>{{ f.term }}</dt><dd>{{ f.text }}</dd></div></dl>
        </div>
        <div>
          <h3 class="h4">핵심 요인</h3>
          <dl class="facts-list compact">
            <div><dt>같은 달 보정 수익률과 함께 움직임(표준화 계수)</dt><dd>{{ concurrent.map(f => `${f.name} ${formatSigned(f.beta, 2)}`).join(', ') }}</dd></div>
            <div><dt>몇 달 뒤 보정 수익률과의 순위 상관(블록 점검을 견딘 것)</dt><dd>{{ leading.join(', ') }}</dd></div>
            <div><dt>변동 폭과의 연관(HAR-X 분석)</dt><dd>브라질 가뭄 일수는 세 지평 모두에서 양의 연관이 뚜렷했다. 위험 회피 심리(VIX)는 20일에서만 뚜렷했고, 2006–2013 표본이 그 결과를 이끌어 2014–2021에서는 사라졌다</dd></div>
          </dl>
        </div>
      </div>
      <p class="cap glance-more">핵심 요인은 2006–2021년 탐색 구간의 결과다. 실험 22개의 질문·결과·결정·이유는 <a :href="LEDGER_URL" target="_blank" rel="noopener noreferrer">실험 원장</a>에, 근거 그림은 아래 "왜 이렇게 만들었을까"에 있다.</p>
    </div>
  </section>
</template>
