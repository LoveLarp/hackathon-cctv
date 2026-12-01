<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { SessionDTO, SessionState } from '../api/types'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useAsync } from '../lib/useAsync'
import { dayStart, formatKzt, formatTime, isoDay } from '../lib/format'
import { useWords } from '../lib/words'
import ParkingTabs from '../components/ParkingTabs.vue'
import StateBlock from '../components/StateBlock.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'
import CarPhoto from '../components/CarPhoto.vue'
import Icon from '../components/Icon.vue'

const live = useLive()
const s = useSession()
const { t } = useI18n()
const { describe, duration, en } = useWords()
const state = ref<SessionState | ''>('')
const day = ref(isoDay(Date.now() / 1000))
function pref(): 'table' | 'cars' {
  try {
    return localStorage.getItem('console.sessions.view') === 'cars' ? 'cars' : 'table'
  } catch {
    return 'table'
  }
}
const view = ref<'table' | 'cars'>(pref())
watch(view, (v) => {
  try {
    localStorage.setItem('console.sessions.view', v)
  } catch {
    /* storage blocked */
  }
})
const query = computed(() => ({
  state: state.value || undefined,
  from: day.value ? dayStart(day.value) : undefined,
  to: day.value ? dayStart(day.value) + 86400 : undefined,
}))
const q = useAsync(() => api.sessions(query.value))
watch([state, day], () => {
  shown.value = PAGE
  void q.run()
})
const receipt = ref<number | null>(null)
const PAGE = 40
const shown = ref(PAGE)

// Open sessions keep counting: overlay the live ₸ from the socket.
const rows = computed<SessionDTO[]>(() => (q.data.value ?? []).map((x) => (!x.exit_ts && live.sessions[x.id] ? { ...x, ...live.sessions[x.id] } : x)))
const page = computed(() => rows.value.slice(0, shown.value))
const sum = computed(() => rows.value.reduce((a, x) => a + x.amount_kzt, 0))
const where = (x: SessionDTO) => {
  const cam = live.byId.get(x.camera_id)?.name
  return cam ? `${x.space_label} (${cam})` : x.space_label
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="spacer"><h1>{{ t('nav.sessions') }}</h1><p class="page-subtitle">{{ t('workspace.sessions') }}</p></div>
      <a class="btn" :href="api.sessionsExportUrl(query, s.lang)" target="_blank" rel="noopener"><Icon name="download" :size="16" />{{ t('common.export_csv') }}</a>
    </div>
    <ParkingTabs />
    <div class="toolbar">
      <div class="seg" role="group" :aria-label="t('pk.view')">
        <button type="button" :aria-pressed="view === 'table'" @click="view = 'table'">{{ t('pk.view_table') }}</button>
        <button type="button" :aria-pressed="view === 'cars'" @click="view = 'cars'">{{ t('pk.view_cars') }}</button>
      </div>
      <label class="field"><span>{{ t('common.status') }}</span>
        <select v-model="state" class="select" :aria-label="t('common.status')">
          <option value="">{{ t('pk.all_states') }}</option>
          <option v-for="st in ['grace', 'billable', 'closed']" :key="st" :value="st">{{ en('session', st) }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t('common.day') }}</span><input v-model="day" class="input" type="date" /></label>
      <span class="spacer" />
      <span v-if="rows.length" class="small muted num">{{ t('pk.rows_total', { n: rows.length }) }} · <b class="ink">{{ formatKzt(sum) }}</b></span>
    </div>
    <StateBlock
      :loading="q.loading.value && !q.data.value"
      :error="q.error.value"
      :empty="!!q.data.value && !rows.length"
      :empty-title="t('pk.no_sessions')" icon="receipt"
      :empty-text="t('pk.no_sessions_text')"
      @retry="q.run()"
    >
      <div v-if="view === 'table'" class="table-wrap">
        <table class="table num tight">
          <thead>
            <tr>
              <th>{{ t('pk.space') }}</th>
              <th>{{ t('common.vehicle') }}</th>
              <th>{{ t('pk.entry') }}</th>
              <th>{{ t('pk.exit') }}</th>
              <th class="r">{{ t('pk.duration') }}</th>
              <th class="r">{{ t('pk.amount') }}</th>
              <th><span class="sr-only">{{ t('pk.receipt') }}</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="x in page" :key="x.id">
              <td><b>{{ x.space_label }}</b> <span class="muted">({{ live.byId.get(x.camera_id)?.name }})</span></td>
              <td>{{ describe(x) }}<span v-if="x.category" class="muted"> · {{ en('category', x.category) }}</span></td>
              <td class="mono">{{ formatTime(x.entry_ts) }}</td>
              <td :class="x.exit_ts ? 'mono' : 'muted'">{{ x.exit_ts ? formatTime(x.exit_ts) : t('pk.still_parked') }}</td>
              <td class="r">{{ duration(x.duration_s) }}</td>
              <td class="r">
                <span v-if="x.state === 'grace'" class="muted">{{ en('session', 'grace') }}</span>
                <b v-else>{{ formatKzt(x.amount_kzt) }}</b>
              </td>
              <td class="r">
                <button class="btn btn-s btn-quiet btn-icon" type="button" :aria-label="t('pk.receipt')" :title="t('pk.receipt')" @click="receipt = x.id"><Icon name="receipt" :size="15" /></button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <ul v-else class="cars">
        <li v-for="x in page" :key="x.id">
          <button type="button" class="carbtn" @click="receipt = x.id">
            <CarPhoto :snapshot-id="x.space_snapshot_id ?? x.entry_snapshot_id" class="ph" />
            <span class="cline"><b>{{ where(x) }}</b></span>
            <span class="cline small">{{ describe(x) }}</span>
            <span class="cline small muted num"><span class="mono">{{ formatTime(x.entry_ts) }}</span>–<span :class="{ mono: x.exit_ts }">{{ x.exit_ts ? formatTime(x.exit_ts) : t('pk.still_parked') }}</span> · {{ duration(x.duration_s) }}</span>
            <span class="cline num"><b v-if="x.state !== 'grace'">{{ formatKzt(x.amount_kzt) }}</b><span v-else class="muted small">{{ en('session', 'grace') }}</span></span>
          </button>
        </li>
      </ul>
      <p v-if="rows.length > shown" class="more">
        <button class="btn" type="button" @click="shown += PAGE">{{ t('pk.show_more', { n: rows.length - shown }) }}</button>
      </p>
    </StateBlock>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" @changed="q.run()" />
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
}
.toolbar .field {
  min-width: 150px;
}
.ink {
  color: var(--ink);
}
.tight td {
  padding-top: 6px;
  padding-bottom: 6px;
  white-space: nowrap;
}
.cars {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 14px;
}
.carbtn {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  padding: 0 0 6px;
  border: 0;
  background: none;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.ph {
  margin-bottom: 6px;
}
.carbtn:hover .cline b {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.cline {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.more {
  margin-top: 14px;
  text-align: center;
}
</style>
