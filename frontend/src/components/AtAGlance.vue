<script setup>
import { CLAIMS } from '../content.js'
</script>

<template>
  <section id="summary" class="block glance" aria-labelledby="glance-title">
    <div class="inner">
      <h2 id="glance-title" class="h2">여섯 가지를 물었고, 이렇게 답했다</h2>
      <ul class="claims">
        <li v-for="item in CLAIMS" :key="item.q" :class="item.kind">
          <h3 class="claim">{{ item.q }}</h3>
          <p class="claim-answer">{{ item.a }}</p>
          <p class="claim-why">{{ item.why }} <a :href="item.href" target="_blank" rel="noopener noreferrer" :aria-label="`${item.q}: 분석 노트북`">노트북</a></p>
        </li>
      </ul>
    </div>
  </section>
</template>
