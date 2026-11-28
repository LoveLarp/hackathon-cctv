<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useAsync } from '../lib/useAsync'
import { formatKzt, startOfToday } from '../lib/format'
import ParkingTabs from '../components/ParkingTabs.vue'
import LotMap from '../components/LotMap.vue'
import PkTape from '../components/PkTape.vue'
import StateBlock from '../components/StateBlock.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'

const live = useLive()
const { t } = useI18n()
const occ = useAsync(() => api.occupancy())
const tariff = useAsync(() => api.tariff())
const today = useAsync(() => api.revenue({ from: startOfToday(), to: startOfToday() + 86400, bucket: 'day' }))
const poll = window.setInterval(() => void occ.run(), 10000)
// "today" revenue: refresh a moment after a session closes (coalesced), and every minute so it rolls over at midnight
let todayTimer: number | undefined
function refreshTodaySoon(): void {
  window.clearTimeout(todayTimer)
  todayTimer = window.setTimeout(() => void today.run(), 1500)
}
const todayPoll = window.setInterval(() => void today.run(), 60000)
watch(() => live.events[0], (e) => {
  if (e?.type === 'session_close') refreshTodaySoon()
})
onBeforeUnmount(() => {
  window.clearInterval(poll)
  window.clearInterval(todayPoll)
  window.clearTimeout(todayTimer)
})
const receipt = ref<number | null>(null)

const lots = computed(() => (occ.data.value?.by_camera ?? []).map((c) => {
  const cam = live.byId.get(c.camera_id)
  const sessions = live.openSessions.filter((s) => s.camera_id === c.camera_id)
  const taken = new Set(sessions.map((s) => s.space_zone_id))
  const occupied = c.spaces.filter((s) => taken.has(s.zone_id) || s.state === 'occupied').length
  return { ...c, cam, sessions, occupied, total: c.spaces.length, owed: sessions.reduce((a, s) => a + s.amount_kzt, 0) }
}))
const totals = computed(() => {
  const total = lots.value.reduce((a, l) => a + l.total, 0)
  const occupied = lots.value.reduce((a, l) => a + l.occupied, 0)
  return { total, occupied, free: total - occupied, owed: live.openSessions.reduce((a, s) => a + s.amount_kzt, 0) }
})
const todayKzt = computed(() => (today.data.value ?? []).reduce((a, p) => a + p.amount_kzt, 0))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>{{ t('module.parking') }}</h1>
    </div>
    <ParkingTabs />
    <p v-if="occ.data.value" class="summary num">
      <b>{{ totals.free }}</b> {{ t('pk.sum_free', { total: totals.total }) }} ·
      {{ t('pk.sum_owed') }} <b>{{ formatKzt(totals.owed) }}</b> ·
      {{ t('pk.sum_today') }} <b>{{ today.data.value ? formatKzt(todayKzt) : '…' }}</b>
    </p>
    <div class="cols">
      <section>
        <StateBlock
          :loading="occ.loading.value && !occ.data.value"
          :error="occ.error.value"
          :empty="!!occ.data.value && !lots.length"
          :empty-title="t('pk.no_lots')" icon="parking"
          :empty-text="t('pk.no_lots_text')"
          shape="frame"
          @retry="occ.run()"
        >
          <template #empty-action>
            <RouterLink to="/cameras" class="btn">{{ t('nav.cameras') }}</RouterLink>
          </template>
          <article v-for="lot in lots" :key="lot.camera_id" class="lot">
            <header class="lot-head">
              <div>
                <h2>{{ lot.cam?.name ?? `#${lot.camera_id}` }}</h2>
                <p class="small muted">{{ lot.cam?.location }}</p>
              </div>
              <span v-if="lot.cam && lot.cam.health.state !== 'online'" class="chip warn">{{ t(`health.${lot.cam.health.state}`) }}</span>
              <div class="fill">
                <span class="num"><b>{{ lot.occupied }}</b> / {{ lot.total }}</span>
                <span class="meter" :aria-label="t('pk.occupancy')"><span :style="{ width: `${lot.total ? (lot.occupied / lot.total) * 100 : 0}%` }" :class="{ full: lot.occupied / Math.max(1, lot.total) >= 0.9 }" /></span>
              </div>
              <span class="owed num">{{ formatKzt(lot.owed) }}</span>
            </header>
            <p v-if="!lot.total" class="muted small">
              {{ t('pk.no_spaces') }} <RouterLink :to="`/cameras/${lot.camera_id}/geometry`">{{ t('cameras.draw') }}</RouterLink>
            </p>
            <LotMap v-else :zones="live.zones[lot.camera_id] ?? []" :sessions="lot.sessions" :grace-min="tariff.data.value?.grace_min ?? 15" @open="receipt = $event" />
            <ul class="legend small">
              <li><span class="sw free" />{{ t('pk.free') }}</li>
              <li><span class="sw taken" />{{ t('enum.session.grace') }}</li>
              <li><span class="sw due" />{{ t('enum.session.billable') }}</li>
            </ul>
          </article>
        </StateBlock>
      </section>
      <aside class="rail">
        <PkTape :grace-min="tariff.data.value?.grace_min ?? 15" @open="receipt = $event" />
      </aside>
    </div>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" />
  </div>
</template>

<style scoped>
.summary {
  margin-bottom: 18px;
  color: var(--ink-2);
}
.summary b {
  color: var(--ink);
}
.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  gap: 16px;
  align-items: start;
}
.lot + .lot {
  margin-top: 28px;
}
.lot-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin-bottom: 8px;
}
.lot-head > div:first-child {
  margin-right: auto;
}
.fill {
  display: flex;
  align-items: center;
  gap: 8px;
}
.meter {
  width: 120px;
  height: 6px;
  border-radius: var(--r-pill);
  overflow: hidden;
  background: var(--sunken);
}
.meter span {
  display: block;
  height: 100%;
  background: var(--ok);
}
.meter span.full {
  background: var(--due);
}
.owed {
  font-weight: 700;
  min-width: 80px;
  text-align: right;
}
.legend {
  display: flex;
  gap: 14px;
  list-style: none;
  margin: 6px 0 0;
  padding: 0;
  color: var(--muted);
}
.legend li {
  display: flex;
  align-items: center;
  gap: 5px;
}
.sw {
  width: 12px;
  height: 12px;
  border-radius: 3px;
  border: 1.5px solid var(--line-field);
}
.sw.taken {
  background: var(--ok);
  border-color: var(--ok);
}
.sw.due {
  background: var(--due);
  border-color: var(--due);
}
.rail {
  position: sticky;
  top: 66px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
  box-shadow: var(--shadow-card);
  max-height: calc(100vh - 80px);
  overflow-y: auto;
}
@media (max-width: 1000px) {
  .cols {
    grid-template-columns: minmax(0, 1fr);
  }
  .rail {
    position: static;
    max-height: none;
  }
}
</style>
