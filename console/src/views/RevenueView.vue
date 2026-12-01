<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useSession } from '../stores/session'
import { useAsync } from '../lib/useAsync'
import { formatDate, formatKzt, groupDigits, localParts, startOfToday } from '../lib/format'
import ParkingTabs from '../components/ParkingTabs.vue'
import StateBlock from '../components/StateBlock.vue'
import MetricCard from '../components/MetricCard.vue'
import BarChart from '../components/BarChart.vue'
import Icon from '../components/Icon.vue'

const s = useSession()
const { t } = useI18n()
const days = ref(30)
const view = ref<'chart' | 'table'>('chart')
const q = useAsync(() => {
  const to = startOfToday() + 86400
  return api.revenue({ from: to - days.value * 86400, to, bucket: 'day' })
})
watch(days, () => void q.run())

const pts = computed(() => q.data.value ?? [])
const total = computed(() => pts.value.reduce((a, p) => a + p.amount_kzt, 0))
const sessions = computed(() => pts.value.reduce((a, p) => a + p.sessions, 0))
const avg = computed(() => (pts.value.length > 1 ? (total.value - (pts.value.at(-1)?.amount_kzt ?? 0)) / (pts.value.length - 1) : total.value))
const best = computed(() => pts.value.reduce((b, p) => (p.amount_kzt > (b?.amount_kzt ?? -1) ? p : b), pts.value[0]))
const empty = computed(() => !!q.data.value && pts.value.every((p) => p.amount_kzt === 0 && p.sessions === 0))
const dayLabel = (ts: number) => {
  const p = localParts(ts + 3600)
  return `${p.d}.${p.mo}`
}
const kztAxis = (v: number) => (v >= 1000 ? `${groupDigits(v / 1000)} ${t('revenue.k')}` : groupDigits(v))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="spacer"><h1>{{ t('nav.reports') }}</h1><p class="page-subtitle">{{ t('workspace.reports') }}</p></div>
      <a class="btn" :href="api.sessionsExportUrl({}, s.lang)" target="_blank" rel="noopener"><Icon name="download" :size="16" />{{ t('common.export_csv') }}</a>
    </div>
    <ParkingTabs />
    <div class="toolbar">
      <div class="seg" role="group" :aria-label="t('revenue.period')">
        <button v-for="d in [7, 30, 90]" :key="d" type="button" :aria-pressed="days === d" @click="days = d">{{ t('revenue.days', { n: d }) }}</button>
      </div>
      <div class="seg" role="group" :aria-label="t('revenue.view')">
        <button type="button" :aria-pressed="view === 'chart'" @click="view = 'chart'">{{ t('revenue.chart') }}</button>
        <button type="button" :aria-pressed="view === 'table'" @click="view = 'table'">{{ t('revenue.table') }}</button>
      </div>
    </div>
    <StateBlock
      :loading="q.loading.value && !q.data.value"
      :error="q.error.value"
      :empty="empty"
      :empty-title="t('revenue.empty')" icon="signal"
      :empty-text="t('revenue.empty_text')"
      shape="block"
      @retry="q.run()"
    >
      <section class="metric-grid report-metrics" :aria-label="t('nav.reports')">
        <MetricCard :label="t('revenue.amount')" :value="formatKzt(total)" icon="signal" :detail="t('revenue.days', { n: days })" />
        <MetricCard :label="t('nav.sessions')" :value="groupDigits(sessions)" icon="receipt" />
        <MetricCard :label="t('revenue.daily_average')" :value="formatKzt(avg)" icon="calendar" />
        <MetricCard :label="t('revenue.top_day')" :value="best ? formatKzt(best.amount_kzt) : null" icon="system">
          <template v-if="best" #detail><span class="mono">{{ formatDate(best.ts + 3600) }}</span></template>
        </MetricCard>
      </section>
      <template v-if="view === 'chart'">
        <section class="block surface-card">
          <h2>{{ t('revenue.by_day') }}</h2>
          <p class="small muted">{{ t('revenue.today_partial') }}</p>
          <BarChart :points="pts.map((p) => ({ ts: p.ts, value: p.amount_kzt }))" :label="t('revenue.by_day')" :fmt="kztAxis" :x-label="dayLabel" highlight-last />
        </section>
        <section class="block surface-card">
          <h2>{{ t('revenue.sessions_by_day') }}</h2>
          <BarChart :points="pts.map((p) => ({ ts: p.ts, value: p.sessions }))" :label="t('revenue.sessions_by_day')"
            :fmt="(v) => groupDigits(v)" :x-label="dayLabel" :height="150" highlight-last />
        </section>
      </template>
      <div v-else class="table-wrap">
        <table class="table num">
          <thead><tr><th>{{ t('common.day') }}</th><th class="r">{{ t('revenue.amount') }}</th><th class="r">{{ t('nav.sessions') }}</th></tr></thead>
          <tbody>
            <tr v-for="p in [...pts].reverse()" :key="p.ts">
              <td class="mono">{{ formatDate(p.ts + 3600) }}</td>
              <td class="r">{{ formatKzt(p.amount_kzt) }}</td>
              <td class="r">{{ p.sessions }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </StateBlock>
  </div>
</template>

<style scoped>
.report-metrics { margin-bottom: 20px; }
.block + .block {
  margin-top: 16px;
}
.block h2 {
  margin-bottom: 2px;
}
.block .small {
  margin-bottom: 8px;
}
</style>
