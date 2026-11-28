<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useAsync } from '../lib/useAsync'
import { formatKzt, formatTime, startOfToday } from '../lib/format'
import { useWords } from '../lib/words'
import ParkingTabs from '../components/ParkingTabs.vue'
import LotMap from '../components/LotMap.vue'
import SpacePanel from '../components/SpacePanel.vue'
import CarPhoto from '../components/CarPhoto.vue'
import StateBlock from '../components/StateBlock.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'

const live = useLive()
const { t } = useI18n()
const { describe, duration } = useWords()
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
const picked = ref<{ camera: number; zone: number } | null>(null)
const grace = computed(() => tariff.data.value?.grace_min ?? 15)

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
    <div v-if="occ.data.value" class="sumrow">
      <p class="summary num">
        <b>{{ totals.free }}</b> {{ t('pk.sum_free', { total: totals.total }) }} ·
        {{ t('pk.sum_owed') }} <b>{{ formatKzt(totals.owed) }}</b> ·
        {{ t('pk.sum_today') }} <b>{{ today.data.value ? formatKzt(todayKzt) : '…' }}</b>
      </p>
      <ul class="legend small" :aria-label="t('pk.legend')">
        <li><span class="sw free" />{{ t('pk.lg_free') }}</li>
        <li><span class="sw grace" />{{ t('pk.lg_grace') }}</li>
        <li><span class="sw paid" />{{ t('pk.lg_paid') }}</li>
      </ul>
    </div>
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
              <span v-if="lot.cam && lot.cam.health.state !== 'online'" class="chip" :class="lot.cam.health.state === 'offline' ? 'due' : 'warn'">{{ t(`health.${lot.cam.health.state}`) }}</span>
              <span class="num occ" :class="{ full: lot.occupied / Math.max(1, lot.total) >= 0.9 }">{{ t('pk.spaces_sub', { occ: lot.occupied, n: lot.total }) }}</span>
              <span class="owed num">{{ formatKzt(lot.owed) }}</span>
            </header>
            <p v-if="!lot.total" class="muted small">
              {{ t('pk.no_spaces') }} <RouterLink :to="`/cameras/${lot.camera_id}/geometry`">{{ t('cameras.draw') }}</RouterLink>
            </p>
            <LotMap
              v-else
              :zones="live.zones[lot.camera_id] ?? []"
              :sessions="lot.sessions"
              :grace-min="grace"
              :selected="picked?.camera === lot.camera_id ? picked.zone : null"
              @select="picked = { camera: lot.camera_id, zone: $event }"
            />
          </article>
        </StateBlock>
      </section>
      <aside class="rail">
        <SpacePanel
          v-if="picked"
          :key="`${picked.camera}-${picked.zone}`"
          :camera-id="picked.camera"
          :zone-id="picked.zone"
          :grace-min="grace"
          @close="picked = null"
          @receipt="receipt = $event"
        />
        <template v-else>
          <p class="muted">{{ t('pk.pick_space') }}</p>
          <h3 v-if="live.recentClosed.length" class="small sub">{{ t('pk.closed_recent') }}</h3>
          <ul class="left">
            <li v-for="x in live.recentClosed" :key="x.id">
              <button type="button" class="lrow" @click="receipt = x.id">
                <CarPhoto :snapshot-id="x.space_snapshot_id ?? x.entry_snapshot_id" class="thumb" />
                <span class="small">
                  <b>{{ x.space_label }}</b> · {{ describe(x) }}<br />
                  <span class="muted num">{{ x.exit_ts ? formatTime(x.exit_ts) : '' }} · {{ duration(x.duration_s) }}</span>
                </span>
                <b class="num small">{{ formatKzt(x.amount_kzt) }}</b>
              </button>
            </li>
          </ul>
        </template>
      </aside>
    </div>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" />
  </div>
</template>

<style scoped>
.sumrow {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 20px;
  margin-bottom: 18px;
}
.summary {
  color: var(--ink-2);
}
.summary b {
  color: var(--ink);
}
.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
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
.occ {
  color: var(--ink-2);
}
.occ.full {
  color: var(--warn);
  font-weight: 650;
}
.owed {
  font-weight: 700;
  min-width: 80px;
  text-align: right;
}
.legend {
  display: flex;
  gap: 16px;
  list-style: none;
  margin: 0;
  padding: 0;
  color: var(--ink-2);
}
.legend li {
  display: flex;
  align-items: center;
  gap: 6px;
}
/* swatches drawn like the bays on the map: a wide bay, not a tick box */
.sw {
  width: 20px;
  height: 11px;
  border-radius: 2px;
}
.sw.free {
  border: 1.5px dashed var(--line-field);
}
.sw.grace {
  background: var(--ok);
}
.sw.paid {
  background: var(--paid);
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
.sub {
  margin: 14px 0 4px;
  font-weight: 600;
}
.left {
  list-style: none;
  margin: 0;
  padding: 0;
}
.lrow {
  display: grid;
  grid-template-columns: 56px minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
  width: 100%;
  padding: 6px 2px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: none;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.lrow:hover {
  background: var(--hover);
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
