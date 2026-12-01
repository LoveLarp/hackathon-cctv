<script setup lang="ts">
import { onBeforeUnmount } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useAsync } from '../lib/useAsync'
import { formatTime, groupDigits } from '../lib/format'
import { useWords } from '../lib/words'
import StateBlock from '../components/StateBlock.vue'
import MetricCard from '../components/MetricCard.vue'
import Icon from '../components/Icon.vue'

const live = useLive()
const s = useSession()
const { t } = useI18n()
const { en } = useWords()
const h = useAsync(() => api.systemHealth())
const logs = useAsync(() => api.systemLogs(200), s.isAdmin)
const timer = window.setInterval(() => void h.run(), 5000)
onBeforeUnmount(() => window.clearInterval(timer))

function uptime(s: number): string {
  const d = Math.floor(s / 86400)
  const hh = Math.floor((s % 86400) / 3600)
  const m = Math.floor((s % 3600) / 60)
  return d ? t('time.d_h', { d, h: hh }) : t('time.h_m', { h: hh, m })
}
function tone(state: string): string {
  return { online: 'ok', connecting: 'warn', offline: 'due', disabled: 'off' }[state] ?? 'off'
}
function logTone(line: string): string {
  return line.includes(' ERROR ') ? 'due' : line.includes(' WARN ') ? 'warn' : ''
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="spacer"><h1>{{ t('system.title') }}</h1><p class="page-subtitle">{{ t('workspace.system') }}</p></div>
      <button class="btn" type="button" @click="h.run(); s.isAdmin && logs.run()"><Icon name="refresh" :size="16" />{{ t('common.refresh') }}</button>
    </div>
    <StateBlock :loading="h.loading.value && !h.data.value" :error="h.error.value" :rows="5" @retry="h.run()">
      <template v-if="h.data.value">
        <section class="metric-grid" :aria-label="t('dashboard.system_status')">
          <MetricCard :label="t('system.cpu')" :value="t('dashboard.percent', { n: h.data.value.cpu_pct })"
            icon="system" :tone="h.data.value.cpu_pct > 85 ? 'warn' : 'neutral'" />
          <MetricCard :label="t('system.mem')" :value="`${groupDigits(h.data.value.mem_mb)} MB`" icon="grid" />
          <MetricCard :label="t('system.uptime')" :value="uptime(h.data.value.uptime_s)" icon="history" compact />
          <MetricCard :label="t('dashboard.connection')" :value="t(live.socketStatus === 'open' ? 'dashboard.connected' : 'shell.reconnecting')"
            icon="signal" :tone="live.socketStatus === 'open' ? 'ok' : 'warn'" compact />
        </section>

        <section class="section">
          <h2>{{ t('system.workers') }}</h2>
          <div class="table-wrap">
            <table class="table num">
              <thead><tr><th>#</th><th>{{ t('system.busy') }}</th><th class="r">{{ t('system.infer_ms') }}</th></tr></thead>
              <tbody>
                <tr v-for="w in h.data.value.workers" :key="w.id">
                  <td class="mono">{{ w.id }}</td>
                  <td><span class="meter wide"><span :style="{ width: `${w.busy_pct}%` }" :class="{ hot: w.busy_pct > 90 }" /></span> <span class="mono">{{ w.busy_pct }}%</span></td>
                  <td class="r mono">{{ w.infer_ms }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="section">
          <h2>{{ t('common.all_cameras') }}</h2>
          <div class="table-wrap">
            <table class="table num">
              <thead><tr><th>{{ t('cameras.name') }}</th><th>{{ t('common.status') }}</th><th class="r">{{ t('health.fps') }}</th><th class="r">{{ t('health.latency') }}</th><th>{{ t('health.last_frame') }}</th><th class="r">{{ t('cameras.infer_size') }}</th><th>{{ t('cameras.source') }}</th></tr></thead>
              <tbody>
                <tr v-for="c in h.data.value.cameras" :key="c.id">
                  <td><RouterLink :to="`/cameras/${c.id}`" :class="{ mono: !live.byId.has(c.id) }">{{ live.byId.get(c.id)?.name ?? `#${c.id}` }}</RouterLink></td>
                  <td><span class="chip" :class="tone(c.state)">{{ t(`health.${c.state}`) }}</span></td>
                  <td class="r mono">{{ c.state === 'online' ? c.fps.toFixed(1) : '—' }}</td>
                  <td class="r mono">{{ c.state === 'online' ? `${c.latency_ms} ${t('health.ms')}` : '—' }}</td>
                  <td class="mono">{{ live.byId.get(c.id)?.health.last_frame_ts ? formatTime(live.byId.get(c.id)!.health.last_frame_ts, true) : '—' }}</td>
                  <td class="r mono">{{ live.byId.get(c.id) ? `${live.byId.get(c.id)!.infer_size} px` : '—' }}</td>
                  <td>{{ live.byId.get(c.id) ? en('source', live.byId.get(c.id)!.source_type) : '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
    </StateBlock>

    <section v-if="s.isAdmin" class="section">
      <h2>{{ t('system.logs') }}</h2>
      <StateBlock :loading="logs.loading.value && !logs.data.value" :error="logs.error.value" :empty="!!logs.data.value && !logs.data.value.length" :empty-title="t('system.no_logs')" icon="file" @retry="logs.run()">
        <pre class="logs mono"><span v-for="(l, i) in logs.data.value ?? []" :key="i" :class="logTone(l)">{{ l }}
</span></pre>
      </StateBlock>
    </section>
  </div>
</template>

<style scoped>
.meter {
  display: inline-block;
  width: 90px;
  height: 6px;
  background: var(--sunken);
  vertical-align: middle;
}
.meter.wide {
  width: 160px;
  margin-right: 8px;
}
.meter span {
  display: block;
  height: 100%;
  background: var(--ink-2);
}
.meter span.hot {
  background: var(--due);
}
.logs {
  margin: 0;
  padding: 12px;
  max-height: 420px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
  font-size: var(--fs-s);
  line-height: var(--lh-copy);
}
.logs .due {
  color: var(--due);
}
.logs .warn {
  color: var(--warn);
}
</style>
