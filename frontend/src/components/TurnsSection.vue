<script setup>
import { RESEARCH, TURNS } from '../content.js'
import CopSpike from './CopSpike.vue'
</script>

<template>
  <section id="decisions" class="block turns" aria-labelledby="turns-title">
    <div class="inner">
      <h2 id="turns-title" class="h2">방향을 바꾼 네 번</h2>
      <ol class="turn-list">
        <li v-for="(turn, i) in TURNS" :key="turn.title">
          <p class="step-no">{{ i + 1 }}</p>
          <h3 class="h3">{{ turn.title }}</h3>
          <div><p>{{ turn.saw }}</p><p class="did">{{ turn.did }} <a :href="turn.href" target="_blank" rel="noopener noreferrer">{{ turn.link }}</a></p></div>
        </li>
      </ol>
      <div class="pair spike">
        <div class="spike-text">
          <h3 class="h3">자료도 틀린다</h3>
          <p class="prose">예측 범위의 폭이 하루만 수만으로 튀었다. 입력을 거슬러 올라가니 1,900대여야 할 페소 환율이 3.67로 적혀 있었다. 제공처의 오류 시세였다.</p>
          <p class="prose">그 전까지의 변화로 울타리를 만들고, 크게 벗어난 값만 직전 값으로 바꾼다. 앞뒤를 잇는 보간은 그날에는 모르는 다음 날 값을 쓰게 되므로 하지 않는다. 커피 가격은 고치지 않고 받은 그대로 저장한다.</p>
        </div>
        <CopSpike :fx="RESEARCH.fx_cop">달러당 콜롬비아 페소(Yahoo Finance), 2013–2016년. 이 기간에만 {{ RESEARCH.fx_cop.replaced.length }}일을 바꿨다.</CopSpike>
      </div>
    </div>
  </section>
</template>
