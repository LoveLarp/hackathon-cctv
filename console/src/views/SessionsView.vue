<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { SessionDTO, SessionState } from '../api/types'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useAsync } from '../lib/useAsync'
import { dayStart, formatClock, formatDateTime, formatKzt, isoDay } from '../lib/format'
import { useWords } from '../lib/words'
import ParkingTabs from '../components/ParkingTabs.vue'
import StateBlock from '../components/StateBlock.vue'
import PlateText from '../components/PlateText.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'
import Icon from '../components/Icon.vue'

const live = useLive()
const s = useSession()
const { t } = useI18n()
const { describe, en } = useWords()
const state = ref<SessionState | ''>('')
const day = ref(isoDay(Date.now() / 1000))
const plate = ref('')
const query = computed(() => ({
  state: state.value || undefined,
  from: day.value ? dayStart(day.value) : undefined,
  to: day.value ? dayStart(day.value) + 86400 : undefined,
  plate: plate.value || undefined,
}))
const q = useAsync(() => api.sessions(query.value))
let timer: number | undefined
watch([state, day], () => void q.run())
watch(plate, () => {
  window.clearTimeout(timer)
  timer = window.setTimeout(() => void q.run(), 300)
})
const receipt = ref<number | null>(null)

// Open sessions keep counting: overlay the live ₸ from the socket.
const rows = computed<SessionDTO[]>(() => (q.data.value ?? []).map((x) => (!x.exit_ts && live.sessions[x.id] ? { ...x, ...live.sessions[x.id] } : x)))
const sum = computed(() => rows.value.reduce((a, x) => a + x.amount_kzt, 0))
function tone(x: SessionDTO): string {
  return x.state === 'billable' ? 'due' : x.state === 'grace' ? 'ok' : 'off'
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>{{ t('module.parking') }}</h1>
      <a class="btn" :href="api.sessionsExportUrl(query, s.lang)" target="_blank" rel="noopener"><Icon name="download" :size="16" />{{ t('common.export_csv') }}</a>
    </div>
    <ParkingTabs />
    <div class="toolbar">
      <label class="field"><span>{{ t('common.status') }}</span>
        <select v-model="state" class="select">
          <option value="">{{ t('common.all') }}</option>
          <option v-for="st in ['grace', 'billable', 'closed']" :key="st" :value="st">{{ en('session', st) }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t('common.day') }}</span><input v-model="day" class="input" type="date" /></label>
      <label class="field"><span>{{ t('common.plate') }}</span><input v-model="plate" class="input" type="search" :placeholder="t('common.plate_search')" /></label>
    </div>
    <StateBlock
      :loading="q.loading.value && !q.data.value"
      :error="q.error.value"
      :empty="!!q.data.value && !rows.length"
      :empty-title="t('pk.no_sessions')" icon="receipt"
      :empty-text="t('pk.no_sessions_text')"
      @retry="q.run()"
    >
      <div class="table-wrap">
        <table class="table num">
          <thead>
            <tr>
              <th>{{ t('common.plate') }}</th>
              <th>{{ t('common.vehicle') }}</th>
              <th>{{ t('pk.space') }}</th>
              <th>{{ t('pk.entry') }}</th>
              <th>{{ t('pk.exit') }}</th>
              <th class="r">{{ t('pk.duration') }}</th>
              <th>{{ t('plates.category') }}</th>
              <th>{{ t('common.status') }}</th>
              <th class="r">{{ t('pk.amount') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-for="x in rows" :key="x.id">
              <td><PlateText :plate="x.plate" size="s" /></td>
              <td class="small">{{ describe(x) }}</td>
              <td><b>{{ x.space_label }}</b><p class="small muted">{{ live.byId.get(x.camera_id)?.name }}</p></td>
              <td>{{ formatDateTime(x.entry_ts) }}</td>
              <td>{{ x.exit_ts ? formatDateTime(x.exit_ts) : '—' }}</td>
              <td class="r">{{ formatClock(x.duration_s) }}</td>
              <td class="small">{{ x.category ? en('category', x.category) : '—' }}</td>
              <td><span class="chip" :class="tone(x)">{{ en('session', x.state) }}</span></td>
              <td class="r"><b>{{ formatKzt(x.amount_kzt) }}</b></td>
              <td><button class="btn btn-s" type="button" @click="receipt = x.id"><Icon name="receipt" :size="14" />{{ t('pk.receipt') }}</button></td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <td colspan="8" class="muted">{{ t('pk.rows_total', { n: rows.length }) }}</td>
              <td class="r"><b>{{ formatKzt(sum) }}</b></td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
    </StateBlock>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" @changed="q.run()" />
  </div>
</template>

<style scoped>
.toolbar .field {
  min-width: 160px;
}
tfoot td {
  padding: 8px 10px;
  border-top: 1px solid var(--line-strong);
}
</style>
