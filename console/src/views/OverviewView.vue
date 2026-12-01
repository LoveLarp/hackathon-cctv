<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useAsync } from '../lib/useAsync'
import { formatTime, groupDigits, isoDay, startOfToday } from '../lib/format'
import { useParkingOccupancy } from '../lib/useParkingOccupancy'
import { useWords } from '../lib/words'
import CameraStatus from '../components/CameraStatus.vue'
import Icon from '../components/Icon.vue'
import LiveFrame from '../components/LiveFrame.vue'
import MetricCard from '../components/MetricCard.vue'
import OccupancyChart from '../components/OccupancyChart.vue'
import StateBlock from '../components/StateBlock.vue'

const { t } = useI18n()
const { en } = useWords()
const live = useLive()
const { request: occupancy, totals } = useParkingOccupancy()
const history = useAsync(() => {
  const from = startOfToday()
  return api.history({ from, to: from + 86400, limit: 5 })
})
const historyPoll = window.setInterval(() => void history.run(), 30000)
onBeforeUnmount(() => window.clearInterval(historyPoll))

const parkingLoading = computed(() => occupancy.loading.value && !occupancy.data.value)
const camerasLoading = computed(() => live.loading && !live.loaded)
const online = computed(() => live.cameras.filter((camera) => camera.enabled && camera.health.state === 'online'))
const issueCount = computed(() => live.cameras.filter((camera) => camera.enabled && camera.health.state !== 'online').length)
const preview = computed(() => online.value[0] ?? live.cameras.find((camera) => camera.enabled) ?? live.cameras[0])
const connected = computed(() => live.socketStatus === 'open')
const previewActive = ref(true)
const occupancyRate = computed(() => totals.value.total ? Math.round(totals.value.occupied / totals.value.total * 100) : null)
</script>

<template>
  <div class="page dashboard">
    <section class="welcome">
      <div class="welcome-copy">
        <h1>{{ t('dashboard.title') }}</h1>
        <p>{{ t('dashboard.intro') }}</p>
        <div class="welcome-actions">
          <RouterLink to="/live" class="btn hero-primary"><Icon name="camera" :size="19" />{{ t('dashboard.open_live') }}<Icon name="arrow" :size="16" /></RouterLink>
          <RouterLink to="/parking" class="btn hero-secondary">{{ t('nav.smart_parking') }}</RouterLink>
        </div>
      </div>
      <div class="city-plan" aria-hidden="true">
        <i class="road road-a" /><i class="road road-b" /><i class="road road-c" />
        <i class="block block-a" /><i class="block block-b" /><i class="block block-c" /><i class="block block-d" />
        <span class="plan-pin plan-camera"><Icon name="camera" :size="21" /></span>
        <span class="plan-pin plan-parking"><Icon name="parking" :size="22" /></span>
        <span class="plan-pin plan-signal"><Icon name="system" :size="19" /></span>
      </div>
    </section>

    <section class="metric-grid" :aria-label="t('nav.overview')">
      <MetricCard :label="t('dashboard.total_spaces')" :value="occupancy.data.value ? totals.total : null" icon="grid" :loading="parkingLoading" />
      <MetricCard :label="t('dashboard.available')" :value="occupancy.data.value ? totals.free : null" icon="parking" tone="ok" :loading="parkingLoading" />
      <MetricCard :label="t('dashboard.occupied')" :value="occupancy.data.value ? totals.occupied : null" icon="car" tone="due" :loading="parkingLoading"
        :detail="occupancyRate !== null ? t('dashboard.rate_label', { n: occupancyRate }) : undefined" />
      <MetricCard :label="t('dashboard.active_cameras')" :value="live.loaded ? online.length : null" icon="camera" :loading="camerasLoading"
        :detail="live.loaded ? t('dashboard.camera_total', { n: live.cameras.length }) : undefined" />
    </section>

    <div class="dashboard-grid">
      <section class="surface-card occupancy-card">
        <header class="card-head">
          <div><h2>{{ t('dashboard.parking_occupancy') }}</h2><p>{{ t('dashboard.occupancy_hint') }}</p></div>
          <RouterLink to="/parking" class="text-link">{{ t('dashboard.parking_details') }}<Icon name="chevron" :size="15" /></RouterLink>
        </header>
        <StateBlock :loading="parkingLoading" :error="occupancy.error.value"
          :empty="!!occupancy.data.value && !totals.total" :empty-title="t('pk.no_lots')" :empty-text="t('pk.no_lots_text')"
          icon="parking" shape="block" @retry="occupancy.run()">
          <OccupancyChart v-if="occupancy.data.value" :total="totals.total" :occupied="totals.occupied" :free="totals.free" />
        </StateBlock>
      </section>

      <section class="surface-card preview-card">
        <header class="card-head">
          <div><h2>{{ t('dashboard.camera_preview') }}</h2><p>{{ t('dashboard.preview_hint') }}</p></div>
          <RouterLink to="/live" class="text-link">{{ t('dashboard.all_feeds') }}<Icon name="chevron" :size="15" /></RouterLink>
        </header>
        <StateBlock :loading="camerasLoading" :error="live.error" :empty="live.loaded && !preview" :empty-title="t('wall.no_cameras')"
          icon="camera" shape="frame" @retry="live.loadCameras()">
          <template v-if="preview">
            <div class="preview-frame">
              <LiveFrame v-if="previewActive" :key="preview.id" :camera="preview" :zones="live.camZones(preview.id)"
                :tracks="live.camTracks(preview.id)" :sessions="live.camSessions(preview.id)" compact />
              <div v-else class="preview-paused"><Icon name="camera" :size="28" /><span>{{ t('dashboard.preview_paused') }}</span></div>
            </div>
            <div class="preview-foot">
              <div>
                <RouterLink :to="`/cameras/${preview.id}`" class="feed-name">{{ preview.name }}</RouterLink>
                <p class="small muted">
                  {{ t(preview.source_type === 'file' ? 'wall.recorded' : 'shell.live') }}<template v-if="preview.location"> · {{ preview.location }}</template>
                </p>
              </div>
              <CameraStatus :camera="preview" />
              <button class="btn btn-s btn-quiet btn-icon" type="button" :aria-label="t(previewActive ? 'dashboard.pause_preview' : 'dashboard.resume_preview')"
                :title="t(previewActive ? 'dashboard.pause_preview' : 'dashboard.resume_preview')" @click="previewActive = !previewActive">
                <Icon :name="previewActive ? 'pause' : 'play'" :size="16" />
              </button>
            </div>
          </template>
        </StateBlock>
      </section>

      <section class="surface-card activity-card">
        <header class="card-head">
          <div>
            <h2>{{ t('dashboard.recent_activity') }}</h2>
            <p>{{ history.data.value ? t('dashboard.recorded_today', { n: groupDigits(history.data.value.total) }) : t('dashboard.activity_hint') }}</p>
          </div>
          <RouterLink to="/history" class="text-link">{{ t('dashboard.view_history') }}<Icon name="chevron" :size="15" /></RouterLink>
        </header>
        <StateBlock :loading="history.loading.value && !history.data.value" :error="history.error.value"
          :empty="!!history.data.value && !history.data.value.items.length" :empty-title="t('dashboard.no_activity')"
          icon="history" :rows="3" @retry="history.run()">
          <ul class="activity-list">
            <li v-for="event in history.data.value?.items" :key="event.id">
              <span class="activity-icon"><Icon :name="event.module === 'parking' ? 'parking' : 'camera'" :size="16" /></span>
              <div class="activity-copy">
                <RouterLink :to="{ path: '/history', query: { camera_id: event.camera_id, day: isoDay(event.ts), snapshot: event.id } }" class="feed-name">{{ en('reason', event.reason) }}</RouterLink>
                <p class="muted small" :class="{ mono: !live.byId.has(event.camera_id) }">{{ live.byId.get(event.camera_id)?.name ?? `#${event.camera_id}` }}</p>
              </div>
              <time class="muted small num" :datetime="new Date(event.ts * 1000).toISOString()">{{ formatTime(event.ts) }}</time>
            </li>
          </ul>
        </StateBlock>
      </section>

      <section class="surface-card system-card">
        <header class="card-head">
          <div><h2>{{ t('dashboard.system_status') }}</h2><p>{{ t('dashboard.system_hint') }}</p></div>
          <RouterLink to="/system" class="text-link">{{ t('dashboard.system_details') }}<Icon name="chevron" :size="15" /></RouterLink>
        </header>
        <dl class="system-list">
          <div><dt><Icon name="system" :size="18" />{{ t('dashboard.connection') }}</dt>
            <dd><span class="chip" :class="connected ? 'ok' : 'warn'">{{ t(connected ? 'dashboard.connected' : 'shell.reconnecting') }}</span></dd></div>
          <div><dt><Icon name="camera" :size="18" />{{ t('dashboard.active_cameras') }}</dt>
            <dd class="num">{{ live.loaded ? online.length : '—' }}</dd></div>
          <div><dt><Icon name="unplug" :size="18" />{{ t('dashboard.camera_issues') }}</dt>
            <dd class="num" :class="{ 'issue-count': issueCount }">{{ live.loaded ? issueCount : '—' }}</dd></div>
        </dl>
      </section>
    </div>
  </div>
</template>

<style scoped>
.dashboard { display: grid; gap: 22px; }
.welcome {
  position: relative;
  isolation: isolate;
  display: flex;
  min-height: 209px;
  align-items: center;
  overflow: hidden;
  padding: clamp(24px, 3vw, 40px);
  border-radius: var(--r-l);
  background: var(--brand);
  color: white;
}
.welcome-copy { position: relative; z-index: 1; width: min(64ch, 69%); }
.welcome h1 { font-size: var(--fs-display); text-wrap: balance; }
.welcome p { max-width: 58ch; margin-top: 9px; color: var(--on-brand); }
.welcome-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 21px; }
.hero-primary { background: var(--brand-mint); border-color: var(--brand-mint); color: var(--brand); }
.hero-primary:hover { background: #c8eddc; border-color: #c8eddc; }
.hero-secondary { background: transparent; border-color: #7995a5; color: white; }
.hero-secondary:hover { background: var(--sidebar-active); }
.welcome :focus-visible { outline-color: var(--brand-mint); }

.city-plan {
  position: absolute;
  right: 0;
  top: 0;
  bottom: 0;
  width: 43%;
  overflow: hidden;
  background-image: linear-gradient(var(--sidebar-line) 1px, transparent 1px), linear-gradient(90deg, var(--sidebar-line) 1px, transparent 1px);
  background-size: 24px 24px;
  color: var(--brand-mint);
  mask-image: linear-gradient(90deg, transparent, black 24%);
}
.road, .block, .plan-pin { position: absolute; display: block; }
.road { opacity: .62; border: 2px solid #7695a5; border-radius: 22px; }
.road-a { width: 56%; height: 59%; right: 8%; top: -20%; }
.road-b { width: 83%; height: 58%; right: -12%; bottom: -19%; }
.road-c { width: 42%; height: 46%; right: 23%; top: 29%; border-color: var(--brand-mint); transform: rotate(-13deg); }
.block { border: 1px solid #789eac; border-radius: 8px; background: var(--sidebar-active); }
.block-a { width: 13%; height: 18%; right: 13%; top: 8%; }
.block-b { width: 17%; height: 16%; right: 25%; bottom: 10%; }
.block-c { width: 12%; height: 15%; right: 46%; top: 8%; }
.block-d { width: 10%; height: 16%; right: 4%; bottom: 13%; }
.plan-pin {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 1px solid #819ead;
  border-radius: 12px;
  background: var(--brand);
  box-shadow: 0 0 0 5px rgb(164 217 193 / .08);
}
.plan-camera { right: 56%; top: 28%; }
.plan-parking { right: 28%; top: 54%; background: var(--brand-mint); color: var(--brand); }
.plan-signal { right: 8%; top: 33%; }

.dashboard-grid { display: grid; grid-template-columns: minmax(0, 1.06fr) minmax(0, 1fr); gap: 20px; align-items: stretch; }
.occupancy-card { display: flex; flex-direction: column; }
.occupancy-card :deep(.occupancy-chart) { flex: 1; padding: 8px 0; }
.preview-frame { border: 1px solid var(--line); border-radius: var(--r-m); overflow: hidden; }
.preview-frame :deep(.frame) { border-radius: 0; }
.preview-frame :deep(.frame), .preview-paused { aspect-ratio: 16 / 9; width: 100%; }
.preview-paused { display: grid; place-content: center; justify-items: center; gap: 8px; background: var(--frame-bg); color: var(--on-frame); }
.preview-foot { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding-top: 12px; }
.preview-foot > div { flex: 1; min-width: min(120px, 100%); }
.feed-name { font-weight: var(--weight-semibold); text-decoration: none; overflow-wrap: anywhere; }
.feed-name:hover { text-decoration: underline; }
.activity-list, .system-list { margin: 0; padding: 0; list-style: none; }
.activity-list li, .system-list div { display: flex; align-items: center; gap: 10px; padding: 8px 0; }
.activity-list li + li, .system-list div + div { border-top: 1px solid var(--line); }
.activity-icon { display: grid; width: 32px; height: 32px; flex: none; place-items: center; border-radius: 8px; background: var(--accent-soft); color: var(--accent); }
.activity-copy { flex: 1; min-width: 0; }
.activity-copy p { overflow-wrap: anywhere; }
.system-list div { justify-content: space-between; min-height: 45px; }
.system-list dt { display: flex; align-items: center; gap: 8px; color: var(--ink-2); }
.system-list dd { margin: 0; font-weight: var(--weight-semibold); }
.issue-count { color: var(--warn); }
@media (max-width: 1100px) {
  .welcome-copy { width: 78%; }
}
@media (min-width: 961px) and (max-height: 820px) {
  .dashboard { gap: 16px; padding-top: 24px; }
  .welcome { min-height: 190px; padding-block: 24px; }
  .dashboard-grid { gap: 16px; }
  .occupancy-card :deep(.occupancy-chart) { flex: 0; }
  .occupancy-card :deep(.ring) { width: 148px; padding: 11px; }
}
@media (max-width: 680px) {
  .dashboard { gap: 16px; }
  .welcome-copy { width: 100%; }
  .city-plan { width: 55%; opacity: .25; }
  .plan-pin { display: none; }
  .dashboard-grid { grid-template-columns: minmax(0, 1fr); gap: 16px; }
}
</style>
