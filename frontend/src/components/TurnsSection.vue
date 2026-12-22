<script setup>
import { RESEARCH, TURNS } from '../content.js'
import CopSpike from './CopSpike.vue'
</script>

<template>
  <section class="block turns" aria-labelledby="turns-title">
    <div class="inner">
      <h2 id="turns-title" class="h2">방향을 바꾼 네 번</h2>
      <ol class="turn-list">
        <li v-for="(turn, i) in TURNS" :key="turn.title">
          <p class="step-no">{{ i + 1 }}</p>
          <h3 class="h3">{{ turn.title }}</h3>
          <div><p>{{ turn.saw }}</p><p class="did">{{ turn.did }}</p></div>
        </li>
      </ol>
      <div class="pair spike">
        <div class="spike-text">
          <h3 class="h3">자료도 틀린다</h3>
          <p class="prose">페소 환율이 하루 만에 0 가까이 떨어졌다가 다음 날 돌아온다. 실제로 일어난 일이 아니라 제공처의 오류 시세다. 그날 전까지의 변화 폭으로 울타리를 만들고, 스무 배를 벗어난 값만 직전 값으로 바꾼다.</p>
          <p class="prose">다음 날 값으로 잇는 보간은 쓰지 않는다. 그날에는 다음 날 값을 모르기 때문이다. 커피 가격은 받은 그대로 저장하고 보여 준다. 선물 만기가 바뀌는 날의 가짜 점프만 학습용 계열에서 뺀다.</p>
        </div>
        <CopSpike :fx="RESEARCH.fx_cop">달러당 콜롬비아 페소(Yahoo Finance), 2013–2016년. 이 기간에만 {{ RESEARCH.fx_cop.replaced.length }}일을 바꿨다.</CopSpike>
      </div>
    </div>
  </section>
</template>
