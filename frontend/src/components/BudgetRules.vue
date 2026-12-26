<script setup>
import { RESEARCH, RULES, notebook } from '../content.js'
import { HORIZONS, HORIZON_NAMES, formatPercent } from '../lib.js'

const scores = RESEARCH.budget_rules
</script>

<template>
  <section id="compare" class="block compare" aria-labelledby="compare-title">
    <div class="inner">
      <h2 id="compare-title" class="h2">여섯 달 뒤 예산은 최근 1년만 보고 잡을 때 가장 자주 모자랐다</h2>
      <p class="prose lead">예산의 여유를 정하는 세 방법을 2022–2026년 가격으로 견줬다. 셋 다 열 번에 한 번만 모자라게 맞춘 것이다. 위의 둘은 모델 없이도 할 수 있어 모델의 몫을 재는 잣대가 된다.</p>
      <table class="rules">
        <thead><tr><th scope="col">여유를 정하는 법</th><th v-for="h in HORIZONS" :key="h" scope="col">{{ HORIZON_NAMES[h] }}</th></tr></thead>
        <tbody>
          <tr v-for="rule in RULES" :key="rule.key" :class="`rule-${rule.key}`">
            <th scope="row">{{ rule.name }}<small>{{ rule.how }}</small></th>
            <td v-for="h in HORIZONS" :key="h">
              <span class="rate">{{ formatPercent(scores[rule.key][h].over) }}</span>
              <i class="rule-bar" :style="{ '--v': scores[rule.key][h].over }" />
              <small>여유 {{ formatPercent(scores[rule.key][h].margin) }}</small>
            </td>
          </tr>
        </tbody>
      </table>
      <ul class="keys"><li>큰 숫자: 예산이 모자란 날의 비율</li><li><i class="key goal-tick" />목표 10%</li><li>여유: 그날 가격에 더한 비율의 평균</li></ul>
      <div class="pair rules-more">
        <div>
          <h3 class="h3">여유의 크기보다 언제 두느냐가 달랐다</h3>
          <p class="prose">여섯 달 뒤를 보면 위의 두 방법은 평균 여유가 {{ formatPercent(scores.fixed[120].margin) }}로 같다. 최근 1년만 보면 잔잔했던 해 뒤에 여유를 적게 잡게 되고, 급등은 그 뒤에 왔기 때문으로 보인다. 2012–2021년에도 32%와 11%로 같은 순서였다. 2022–2026년의 한 달과 석 달 뒤에는 두 방법이 비슷했다.</p>
        </div>
        <div>
          <h3 class="h3">상한 하나만 필요하면 단순한 규칙으로도 된다</h3>
          <p class="prose">모자란 돈과 남은 돈을 함께 벌점으로 매기면 모델은 "늘 같은 여유"와 2012–2021년에 비겼고 2022–2026년에 4% 나았다. 분명한 차이가 아니다. 모델은 거기에 그날의 날씨, 엘니뇨, 환율 등으로 가운데를 조금 옮기고, 무엇이 옮겼는지 보여 준다. <a :href="notebook('05_budget')" target="_blank" rel="noopener noreferrer">노트북 05</a></p>
        </div>
      </div>
    </div>
  </section>
</template>
