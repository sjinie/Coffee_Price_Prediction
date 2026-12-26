<script setup>
import { computed } from 'vue'
import { FIXES, PIPELINE, STACK } from '../content.js'
import { formatTime } from '../lib.js'

const props = defineProps({ model: { type: Object, default: null }, status: { type: Object, default: null } })
const STATUS = { success: '성공', warning: '경고', failed: '실패', running: '실행 중' }
const failing = computed(() => props.status?.quality?.filter(check => check.problems).length)
</script>

<template>
  <section id="pipeline" class="block pipeline" aria-labelledby="pipeline-title">
    <div class="inner">
      <h2 id="pipeline-title" class="h2">매일 자동으로 실행되고 실패하면 기록이 남는다</h2>
      <p class="prose lead">하루 한 번 GitHub Actions가 데이터를 모아 예측하고 서버의 PostgreSQL에 저장한다. 이 화면은 읽기 전용 API로 그 값을 읽는다. 2026년 10월 5일부터 12월 24일까지 81일 동안 예약 실행이 79번 있었고 모두 끝까지 마쳤다. 9번은 데이터나 뉴스 일부가 빠져 경고를 남겼다.</p>
      <ol class="stages">
        <li v-for="(stage, i) in PIPELINE" :key="stage.name">
          <p class="step-no">{{ i + 1 }} · {{ stage.where }}</p>
          <h3 class="h4">{{ stage.name }}</h3>
          <p>{{ stage.what }}</p>
          <p class="guard">{{ stage.guard }}</p>
        </li>
      </ol>
      <dl class="facts-list facts-row">
        <div><dt>쓴 도구</dt><dd>{{ STACK }}</dd></div>
        <div><dt>지금 서비스 중인 모델</dt><dd>{{ model ? `${model.model_version}, 2006–${model.train_end.slice(0, 4)}년의 데이터로 학습` : '-' }}</dd></div>
        <div><dt>최신 가격</dt><dd>{{ status?.latest_price_date ?? '-' }}</dd></div>
      </dl>
      <h3 class="h4 runs-title">운영하며 고친 것</h3>
      <ol class="turn-list fixes">
        <li v-for="(item, i) in FIXES" :key="item.what">
          <p class="step-no">{{ i + 1 }}</p>
          <h4 class="h4">{{ item.what }}</h4>
          <div><p>{{ item.why }}</p><p class="did">{{ item.fix }}</p></div>
        </li>
      </ol>
      <details v-if="status?.quality?.length">
        <summary>매일 하는 품질 검사 {{ status.quality.length }}개 (최근 100일, {{ failing ? `${failing}개에서 문제를 찾음` : '모두 통과' }})</summary>
        <div class="table-wrap"><table class="checks">
          <thead><tr><th>종류</th><th>찾는 것</th><th>결과</th></tr></thead>
          <tbody><tr v-for="check in status.quality" :key="check.name">
            <td>{{ check.kind }}</td><td>{{ check.rule }}</td>
            <td><span :class="['run', check.problems ? 'warning' : 'success']">{{ check.problems ? `${check.problems}건 (${check.last_date})` : '없음' }}</span></td>
          </tr></tbody>
        </table></div>
      </details>
      <details v-if="status?.runs?.length">
        <summary>최근 실행 {{ status.runs.length }}번</summary>
        <div class="table-wrap"><table>
          <thead><tr><th>시작 (한국 시각)</th><th>작업</th><th>결과</th><th>메모</th></tr></thead>
          <tbody><tr v-for="run in status.runs" :key="run.run_id">
            <td>{{ formatTime(run.started_at) }}</td><td>{{ run.command }}</td>
            <td><span :class="['run', run.status]">{{ STATUS[run.status] ?? run.status }}</span></td><td class="muted">{{ run.message ?? '' }}</td>
          </tr></tbody>
        </table></div>
      </details>
    </div>
  </section>
</template>
