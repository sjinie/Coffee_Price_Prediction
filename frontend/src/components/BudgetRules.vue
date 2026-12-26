<script setup>
import { RESEARCH, RULES, notebook } from '../content.js'
import { HORIZONS, HORIZON_NAMES, formatPercent } from '../lib.js'

const scores = RESEARCH.budget_rules
</script>

<template>
  <section id="compare" class="block compare" aria-labelledby="compare-title">
    <div class="inner">
      <h2 id="compare-title" class="h2">최근 1년만 보고 잡은 여섯&nbsp;달&nbsp;뒤 예산이 가장 자주 모자랐다</h2>
      <p class="prose lead">예산의 여유를 정하는 세 방법을 2022–2026년 가격으로 비교했다. 세 방법 모두 모자란 날을 10%로 맞추는 것이 목표다. 표의 첫 두 줄은 모델 없이도 쓸 수 있는 방법이라 모델이 꼭 필요한지 판단하는 기준이 된다.</p>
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
      <ul class="keys"><li>큰 숫자: 예산이 모자란 날(실제 가격이 상한을 넘은 날)의 비율</li><li><i class="key goal-tick" />목표 10%</li><li>여유: 예측한 날의 가격보다 평균 몇 % 더 잡았는지</li></ul>
      <div class="pair rules-more">
        <div>
          <h3 class="h3">평균 여유가 같아도 언제 넉넉히 잡느냐가 달랐다</h3>
          <p class="prose">2022–2026년의 여섯 달 뒤 예산을 보면 첫 두 방법의 평균 여유는 {{ formatPercent(scores.fixed[120].margin) }}로 같다. 그런데 최근 1년만 본 쪽이 더 자주 모자랐다. 가격이 내린 뒤에는 여유를 적게 잡고 크게 오른 뒤에야 늘리기 때문으로 보인다. 2012–2021년에는 고정 여유도 해마다 전년까지의 기록으로 정해 비교했다. 최근 1년 기준은 여유가 17%로 고정 여유(36%)보다 작았고, 모자란 날은 각각 32%와 11%였다. 겹치지 않는 여섯 달은 2022–2026년에 9번쯤이라 표본은 적다.</p>
        </div>
        <div>
          <h3 class="h3">상한만 필요하다면 단순한 규칙을 써도 된다</h3>
          <p class="prose">모자란 돈과 남은 돈에 벌점을 매겨 한 달, 석 달, 여섯 달의 벌점을 평균하면, 모델은 2012–2021년에는 "고정 여유"와 비겼고 2022–2026년에는 4% 나았다. 뚜렷한 차이는 아니다. 모델은 예측한 날의 날씨, 엘니뇨, 환율 등에 맞춰 예측 분포의 중앙값을 조금 조정하고, 무엇 때문에 조정했는지 보여 준다. <a :href="notebook('05_budget')" target="_blank" rel="noopener noreferrer">노트북 05</a></p>
        </div>
      </div>
    </div>
  </section>
</template>
