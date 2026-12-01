<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useAsync } from '../lib/useAsync'
import { useParkingOccupancy } from '../lib/useParkingOccupancy'
import { formatDateTime, formatKzt, startOfToday } from '../lib/format'
import { useWords } from '../lib/words'
import CarPhoto from '../components/CarPhoto.vue'
import CameraStatus from '../components/CameraStatus.vue'
import Icon from '../components/Icon.vue'
import LotMap from '../components/LotMap.vue'
import MetricCard from '../components/MetricCard.vue'
import OccupancyChart from '../components/OccupancyChart.vue'
import ParkingTabs from '../components/ParkingTabs.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'
import SpacePanel from '../components/SpacePanel.vue'
import StateBlock from '../components/StateBlock.vue'

const live = useLive()
const { t } = useI18n()
const { describe, duration } = useWords()
const { request: occ, lots, totals } = useParkingOccupancy()
const tariff = useAsync(() => api.tariff())
const closed = useAsync(() => api.sessions({ state: 'closed', limit: 8 }))
const today = useAsync(() => {
  const from = startOfToday()
  return api.revenue({ from, to: from + 86400, bucket: 'day' })
})
let todayTimer: number | undefined
const todayPoll = window.setInterval(() => void today.run(), 60000)
watch(() => live.events[0], (event) => {
  if (event?.type !== 'session_close') return
  window.clearTimeout(todayTimer)
  todayTimer = window.setTimeout(() => void today.run(), 1500)
})
onBeforeUnmount(() => {
  window.clearInterval(todayPoll)
  window.clearTimeout(todayTimer)
})

const receipt = ref<number | null>(null)
const picked = ref<{ camera: number; zone: number } | null>(null)
const detail = ref<HTMLElement>()
const grace = computed(() => tariff.data.value?.grace_min ?? 15)
const loading = computed(() => occ.loading.value && !occ.data.value)
const displayedLots = computed(() => [...lots.value].sort((a, b) => Number(!!b.total) - Number(!!a.total)))
const todayKzt = computed(() => (today.data.value ?? []).reduce((amount, point) => amount + point.amount_kzt, 0))
const recent = computed(() => {
  const sessions = new Map((closed.data.value ?? []).map((session) => [session.id, session]))
  for (const session of live.recentClosed) sessions.set(session.id, session)
  return [...sessions.values()].sort((a, b) => (b.exit_ts ?? 0) - (a.exit_ts ?? 0)).slice(0, 6)
})
const occupancyRate = computed(() => totals.value.total ? Math.round(totals.value.occupied / totals.value.total * 100) : null)

async function pickSpace(camera: number, zone: number): Promise<void> {
  picked.value = { camera, zone }
  if (window.matchMedia('(max-width: 1030px)').matches) {
    await nextTick()
    detail.value?.focus()
    detail.value?.scrollIntoView({ block: 'start' })
  }
}
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div><h1>{{ t('nav.smart_parking') }}</h1><p class="page-subtitle">{{ t('parking_ui.subtitle') }}</p></div>
    </header>
    <ParkingTabs />

    <section class="metric-grid parking-metrics" :aria-label="t('dashboard.parking_occupancy')">
      <MetricCard :label="t('dashboard.available')" :value="occ.data.value ? totals.free : null" icon="parking" tone="ok" :loading="loading" />
      <MetricCard :label="t('dashboard.occupied')" :value="occ.data.value ? totals.occupied : null" icon="car" tone="due" :loading="loading"
        :detail="occupancyRate !== null ? t('dashboard.rate_label', { n: occupancyRate }) : undefined" />
      <MetricCard :label="t('parking_ui.outstanding')" :value="occ.data.value ? formatKzt(totals.owed) : null" icon="receipt" :loading="loading" />
      <MetricCard :label="t('parking_ui.today')" :value="today.data.value ? formatKzt(todayKzt) : null" icon="signal" :loading="today.loading.value && !today.data.value" />
    </section>

    <div class="parking-layout">
      <section aria-labelledby="lots-heading">
        <header class="card-head lot-list-heading">
          <div><h2 id="lots-heading">{{ t('parking_ui.lots') }}</h2><p>{{ t('pk.pick_space') }}</p></div>
        </header>
        <ul v-if="lots.some((lot) => lot.total)" class="legend small" :aria-label="t('pk.legend')">
          <li><span class="swatch free" />{{ t('dashboard.available') }}</li>
          <li><span class="swatch grace" />{{ t('parking_ui.in_grace') }}</li>
          <li><span class="swatch occupied" />{{ t('dashboard.occupied') }}</li>
          <li><span class="swatch paid" />{{ t('parking_ui.billable') }}</li>
        </ul>
        <StateBlock :loading="loading" :error="occ.error.value" :empty="!!occ.data.value && !lots.length"
          :empty-title="t('pk.no_lots')" icon="parking" :empty-text="t('pk.no_lots_text')" shape="frame" @retry="occ.run()">
          <template #empty-action><RouterLink to="/cameras" class="btn">{{ t('nav.cameras') }}</RouterLink></template>
          <article v-for="lot in displayedLots" :key="lot.camera_id" class="surface-card lot-card">
            <header class="card-head">
              <div>
                <h3 :class="{ mono: !lot.cam }">{{ lot.cam?.name ?? `#${lot.camera_id}` }}</h3>
                <p v-if="lot.cam?.location">{{ lot.cam.location }}</p>
              </div>
              <CameraStatus v-if="lot.cam" :camera="lot.cam" />
            </header>
            <p v-if="!lot.total" class="muted small">
              {{ t('pk.no_spaces') }} <RouterLink :to="`/cameras/${lot.camera_id}/geometry`">{{ t('cameras.draw') }}</RouterLink>
            </p>
            <template v-else>
              <LotMap :zones="live.camZones(lot.camera_id)" :sessions="lot.sessions" :spaces="lot.spaces" :grace-min="grace"
                :selected="picked?.camera === lot.camera_id ? picked.zone : null" @select="pickSpace(lot.camera_id, $event)" />
              <footer class="lot-foot">
                <span class="chip ok">{{ t('parking_ui.available_count', { n: lot.total - lot.occupied }) }}</span>
                <span class="muted small num">{{ t('pk.spaces_sub', { occ: lot.occupied, n: lot.total }) }}</span>
                <span class="spacer" />
                <RouterLink :to="`/cameras/${lot.camera_id}`" class="text-link">{{ t('dashboard.camera_preview') }}<Icon name="chevron" :size="15" /></RouterLink>
              </footer>
            </template>
          </article>
        </StateBlock>
      </section>

      <aside class="parking-rail">
        <section v-if="picked" ref="detail" class="surface-card space-detail" tabindex="-1" :aria-label="t('pk.space')">
          <SpacePanel :key="`${picked.camera}-${picked.zone}`" :camera-id="picked.camera" :zone-id="picked.zone"
            :grace-min="grace" @close="picked = null" @receipt="receipt = $event" />
        </section>
        <section v-else-if="occ.data.value" class="surface-card">
          <header class="card-head"><div><h2>{{ t('dashboard.parking_occupancy') }}</h2><p>{{ t('dashboard.occupancy_hint') }}</p></div></header>
          <OccupancyChart :total="totals.total" :occupied="totals.occupied" :free="totals.free" compact />
        </section>
        <section class="surface-card tariff-card">
          <header class="card-head">
            <h2>{{ t('nav.tariff') }}</h2>
            <RouterLink to="/parking/tariff" class="text-link">{{ t('parking_ui.tariff_details') }}<Icon name="chevron" :size="15" /></RouterLink>
          </header>
          <StateBlock :loading="tariff.loading.value && !tariff.data.value" :error="tariff.error.value" :rows="2" @retry="tariff.run()">
            <p v-if="tariff.data.value">{{ t('pk.tariff_line', {
              grace: tariff.data.value.grace_min, day: formatKzt(tariff.data.value.day_rate), night: formatKzt(tariff.data.value.night_rate),
            }) }}</p>
          </StateBlock>
        </section>
      </aside>
    </div>

    <section class="surface-card activity">
      <header class="card-head">
        <h2>{{ t('parking_ui.recent_sessions') }}</h2>
        <RouterLink to="/parking/sessions" class="text-link">{{ t('nav.sessions') }}<Icon name="chevron" :size="15" /></RouterLink>
      </header>
      <StateBlock :loading="closed.loading.value && !recent.length" :error="recent.length ? null : closed.error.value"
        :empty="!!closed.data.value && !recent.length" :empty-title="t('parking_ui.no_departures')" icon="receipt" :rows="3" @retry="closed.run()">
        <ul class="departures">
          <li v-for="session in recent" :key="session.id">
            <button type="button" class="session-row" @click="receipt = session.id">
              <CarPhoto :snapshot-id="session.space_snapshot_id ?? session.entry_snapshot_id" />
              <span class="session-label">
                <b>{{ session.space_label }}</b> · {{ describe(session) }}<br />
                <span class="muted small num"><span v-if="session.exit_ts" class="mono">{{ formatDateTime(session.exit_ts) }}</span> · {{ duration(session.duration_s) }}</span>
              </span>
              <b class="num">{{ formatKzt(session.amount_kzt) }}</b>
              <Icon name="chevron" :size="15" />
            </button>
          </li>
        </ul>
      </StateBlock>
    </section>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" />
  </div>
</template>

<style scoped>
.parking-metrics { margin: 20px 0 24px; }
.parking-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(235px, 30%); gap: 20px; align-items: start; }
.parking-rail { position: sticky; top: calc(var(--top-height) + 16px); display: grid; gap: 16px; }
.parking-rail:has(.space-detail) { max-height: calc(100dvh - var(--top-height) - 32px); overflow: auto; }
.lot-list-heading { padding: 1px 0; }
.lot-list-heading p { color: var(--muted-on-ground); }
.lot-card + .lot-card { margin-top: 16px; }
.lot-card h3 { font-size: var(--fs-l); }
.lot-card :deep(.lot) { border: 1px solid var(--line); }
.lot-foot { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 12px; }
.legend { display: flex; flex-wrap: wrap; gap: 8px 16px; margin: 0 0 16px; padding: 0; color: var(--ink-2); list-style: none; }
.legend li { display: flex; align-items: center; gap: 6px; }
.swatch { width: 12px; height: 12px; flex: none; border-radius: 3px; }
.swatch.free { background: var(--available-color); }
.swatch.grace { background: var(--warning-color); }
.swatch.occupied { border: 2px dashed var(--occupied-color); }
.swatch.paid { background: var(--occupied-color); }
.space-detail { scroll-margin-top: calc(var(--top-height) + 12px); }
.tariff-card p { color: var(--ink-2); }
.activity { margin-top: 24px; }
.departures { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 0; padding: 0; list-style: none; }
.departures li { min-width: 0; }
.session-row {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr) auto 15px;
  width: 100%;
  align-items: center;
  gap: 8px;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: var(--r-s);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  font-size: var(--fs-s);
  text-align: left;
  cursor: pointer;
}
.session-row:hover { background: var(--hover); }
.session-label { overflow-wrap: anywhere; }

@media (max-width: 1030px) {
  .parking-layout { grid-template-columns: minmax(0, 1fr); }
  .parking-rail, .parking-rail:has(.space-detail) { position: static; max-height: none; overflow: visible; }
}
@media (max-width: 680px) {
  .departures { grid-template-columns: minmax(0, 1fr); }
}
</style>
